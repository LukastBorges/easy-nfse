"""Sincronização com o Ambiente Nacional (ADN): distribuição por NSU (docs/eventos/plano.md, F4, R-ADN-*).

Traz as notas que o documento emitiu fora do app e os eventos das notas conhecidas. Não importa `app` (importação
circular): quem roda em segundo plano e marca a emissão em andamento é a rota, que passa o cliente do ADN pronto.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from typing import Callable
from zoneinfo import ZoneInfo

import httpx

from . import storage
from .adn import AdnClient, AdnError, DocAdn, RotaIndisponivel
from .eventos import EventoError
from .importers import nfse_xml
from .util import doc as doc_norm

log = logging.getLogger(__name__)
TZ = ZoneInfo("America/Sao_Paulo")
PAUSA = 0.3  # segundos entre chamadas ao ADN (R-API-9)
MAX_LOTES = 200  # por execução (R-API-9)
DIAS_PRIMEIRO_NSU = 31  # R-API-8: dias tentados a partir da data escolhida


def chave_nsu(ambiente: str, documento: str) -> str:
    return f"{ambiente}|{documento}"  # R-ADN-1: Config.adn_nsu / adn_sincronizado_em


@dataclass
class ResumoSync:
    ambiente: str = ""
    documento: str = ""
    rodando: bool = False
    lotes: int = 0
    notas_novas: int = 0
    eventos_novos: int = 0
    ignorados: int = 0
    nsu: int | None = None
    erro: str = ""
    aviso: str = ""
    tentar_mais_tarde: bool = False
    iniciado_em: str = ""
    terminado_em: str = ""
    tipos_ignorados: dict[str, int] = field(default_factory=dict)

    def ignorar(self, motivo: str) -> None:
        self.ignorados += 1
        self.tipos_ignorados[motivo] = self.tipos_ignorados.get(motivo, 0) + 1

    def to_dict(self) -> dict:
        return asdict(self)


def nsu_inicial(cli: AdnClient, inicio: date | None, *, pausa: float = PAUSA) -> int | None:
    """R-ADN-3 / R-API-8: 0 para "desde o início"; para uma data, o NSU anterior ao primeiro daquele dia (o NSU do
    caminho é exclusive). Rota inexistente → 0. Sem documento em 31 dias (ou até hoje) → None: não sincronize."""
    if inicio is None:
        return 0
    hoje = datetime.now(TZ).date()
    for i in range(DIAS_PRIMEIRO_NSU):
        dia = inicio + timedelta(days=i)
        if dia > hoje:
            break
        try:
            primeiro = cli.primeiro_nsu(dia)
        except RotaIndisponivel:
            return 0
        if primeiro is not None:
            return max(primeiro - 1, 0)
        time.sleep(pausa)
    return None


def _emissao(chave: str):
    return storage.find_emissao(chave) or storage.find_emissao(doc_norm(chave))


def _processar(item: DocAdn, documento: str, r: ResumoSync) -> None:
    tipo = (item.tipo_documento or "").upper()
    if tipo == "NFSE":  # R-ADN-4
        try:
            if nfse_xml.emitente(item.xml) != documento:
                r.ignorar("recebidas")  # o documento é tomador ou intermediário (R-ADN-6)
                return
            nova = nfse_xml.emissao_de_nfse(item.xml)
        except (nfse_xml.XMLImportError, ValueError) as exc:
            log.warning("NFS-e do NSU %s ilegível: %s", item.nsu, exc)
            r.ignorar("ilegiveis")
            return
        existente = _emissao(nova.chave_acesso or item.chave)
        if existente:  # R-CHV-3: nota do app que volta pelo ADN não vira outra linha
            if existente.pasta and not (storage.DATA_DIR / existente.pasta / "nfse.xml").exists():
                storage.guardar_nfse_xml(existente, item.xml)
            return
        storage.save_emissao(nova, None, item.xml, {"origem": "adn", "nsu": item.nsu})
        r.notas_novas += 1
    elif tipo == "EVENTO":  # R-ADN-5
        e = _emissao(item.chave)
        if not e:
            r.ignorar("eventos de notas desconhecidas")
            return
        antes = {ev.id for ev in storage.eventos_de(e.chave_acesso) if not ev.provisorio}
        try:
            ev = storage.salvar_evento(e.chave_acesso, item.xml)
        except (EventoError, ValueError) as exc:
            log.warning("evento do NSU %s ignorado: %s", item.nsu, exc)
            r.ignorar("ilegiveis")
            return
        if ev.id not in antes:
            r.eventos_novos += 1
            storage.invalidar_danfse(e)
    else:  # R-ADN-5a: DPS, PEDIDO_REGISTRO_EVENTO, CNC, NENHUM ou desconhecido
        r.ignorar(tipo.lower() or "sem tipo")


def _gravar_nsu(chave: str, nsu: int, terminou: bool = False) -> None:
    def fn(cfg):
        cfg.adn_nsu[chave] = nsu
        if terminou:
            cfg.adn_sincronizado_em[chave] = datetime.now(TZ).isoformat(timespec="seconds")
    storage.atualizar_config(fn)  # sob a trava: não apaga o que outra thread gravou (D7)


def sincronizar(cli: AdnClient, ambiente: str, documento: str, inicio: date | None = None, *,
                resumo: ResumoSync | None = None, pausa: float = PAUSA, max_lotes: int = MAX_LOTES) -> ResumoSync:
    """R-ADN-2: busca os lotes depois do NSU salvo, processa e grava o maior NSU **depois** de processar cada lote,
    até o fim da fila, um erro, um pedido de espera (429/503) ou o limite de lotes. `inicio` só vale na primeira vez
    (None = desde o início)."""
    r = resumo or ResumoSync()
    r.ambiente, r.documento = ambiente, documento
    chave = chave_nsu(ambiente, documento)
    try:
        nsu = storage.load_config().adn_nsu.get(chave)
        if nsu is None:
            nsu = nsu_inicial(cli, inicio, pausa=pausa)
            if nsu is None:
                r.aviso = (f"O Ambiente Nacional não tem documentos nos {DIAS_PRIMEIRO_NSU} dias a partir de "
                           f"{inicio:%d/%m/%Y}. Escolha outra data ou sincronize desde o início.")
                return r
            _gravar_nsu(chave, nsu)
        r.nsu = nsu
        for _ in range(max_lotes):
            lote = cli.dfe(nsu)
            if lote.fim:  # R-API-6
                _gravar_nsu(chave, nsu, terminou=True)
                return r
            for item in lote.itens:
                _processar(item, documento, r)
            maior = max((i.nsu for i in lote.itens), default=nsu)
            if maior <= nsu:  # lote sem avanço: evita laço infinito
                r.aviso = "O Ambiente Nacional devolveu um lote sem avançar a fila. Tente mais tarde."
                return r
            nsu = maior
            _gravar_nsu(chave, nsu)
            r.lotes, r.nsu = r.lotes + 1, nsu
            time.sleep(pausa)
        r.aviso = f"Parei depois de {max_lotes} lotes. Sincronize de novo para continuar de onde parou."
    except AdnError as exc:
        r.erro = "; ".join(exc.mensagens)
        r.tentar_mais_tarde = exc.tentar_mais_tarde
    except httpx.HTTPError as exc:
        r.erro = f"Sem conexão com o Ambiente Nacional ({type(exc).__name__}). Tente de novo em instantes."
    return r


# --- execução em segundo plano (uma por vez; padrão de atualizacao.py) ------------------------

_trava = threading.Lock()
_estado = ResumoSync()


def estado() -> ResumoSync:
    return _estado


def iniciar(tarefa: Callable[[ResumoSync], None], ambiente: str, documento: str,
            executar: Callable[[Callable[[], None]], None]) -> bool:
    """Roda `tarefa(resumo)` com `executar` (uma thread, na app). False se já há uma sincronização rodando."""
    global _estado
    if not _trava.acquire(blocking=False):
        return False
    _estado = ResumoSync(ambiente=ambiente, documento=documento, rodando=True,
                         iniciado_em=datetime.now(TZ).isoformat(timespec="seconds"))
    resumo = _estado

    def rodar():
        try:
            tarefa(resumo)
        except Exception as exc:  # noqa: BLE001 — a thread nunca deixa exceção escapar
            log.exception("sincronização com o ADN falhou")
            resumo.erro = resumo.erro or f"A sincronização falhou: {exc}"
        finally:
            resumo.rodando = False
            resumo.terminado_em = datetime.now(TZ).isoformat(timespec="seconds")
            _trava.release()

    try:
        executar(rodar)
    except Exception:
        resumo.rodando = False
        _trava.release()
        raise
    return True
