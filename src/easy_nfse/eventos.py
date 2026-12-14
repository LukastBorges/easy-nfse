"""Eventos da NFS-e: pedido de registro (cancelamento, análise fiscal), leitura e situação da nota.

Regras em docs/eventos/plano.md (R-PED-*, R-SIT-*, R-CAN-*, R-ANA-*, R-SUB-4). A NFS-e é imutável: cancelada,
substituída ou em análise só se descobre pelos eventos.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta

from lxml import etree

from . import dps
from .util import chave_valida, doc

log = logging.getLogger(__name__)

# D8: cada operação só vale para notas de Produção restrita até o dono conferi-la lá (docs/eventos/plano.md, seção 10).
# "101101" = cancelamento (conferido em 14/12/2026), "substituicao" = F3 (liberada pelo dono em 14/12/2026),
# "101103" = análise fiscal (ainda travada).
LIBERADOS_EM_PRODUCAO = frozenset({"101101", "substituicao"})
NOMES_OPERACAO = {"101101": "O cancelamento", "101103": "O pedido de análise fiscal", "substituicao": "A substituição"}


def liberado_em_producao(operacao: str) -> bool:
    return operacao in LIBERADOS_EM_PRODUCAO


def bloqueio_producao(operacao: str) -> str:
    nome = NOMES_OPERACAO[operacao]
    fim = "a" if nome.startswith("A ") else "o"
    return f"{nome} em Produção será liberad{fim} depois de testad{fim} em Produção restrita."


@dataclass(frozen=True)
class TipoEvento:
    nome: str  # nome para a tela; para 101101 e 101103 é também o xDesc exigido pelo XSD (literal)
    adn: str  # TipoEvento na distribuição do ADN (só informativo: o tipo vem sempre do XML)


TIPOS = {
    "101101": TipoEvento("Cancelamento de NFS-e", "CANCELAMENTO"),
    "101103": TipoEvento("Solicitação de Análise Fiscal para Cancelamento de NFS-e",
                         "SOLICITACAO_CANCELAMENTO_ANALISE_FISCAL"),
    "105102": TipoEvento("Cancelamento de NFS-e por Substituição", "CANCELAMENTO_POR_SUBSTITUICAO"),
    "105104": TipoEvento("Cancelamento de NFS-e Deferido por Análise Fiscal", "CANCELAMENTO_DEFERIDO_ANALISE_FISCAL"),
    "105105": TipoEvento("Cancelamento de NFS-e Indeferido por Análise Fiscal",
                         "CANCELAMENTO_INDEFERIDO_ANALISE_FISCAL"),
    "202201": TipoEvento("Confirmação do Prestador", "CONFIRMACAO_PRESTADOR"),
    "203202": TipoEvento("Confirmação do Tomador", "CONFIRMACAO_TOMADOR"),
    "204203": TipoEvento("Confirmação do Intermediário", "CONFIRMACAO_INTERMEDIARIO"),
    "205204": TipoEvento("Confirmação Tácita", "CONFIRMACAO_TACITA"),
    "202205": TipoEvento("Rejeição do Prestador", "REJEICAO_PRESTADOR"),
    "203206": TipoEvento("Rejeição do Tomador", "REJEICAO_TOMADOR"),
    "204207": TipoEvento("Rejeição do Intermediário", "REJEICAO_INTERMEDIARIO"),
    "205208": TipoEvento("Anulação da Rejeição", "ANULACAO_REJEICAO"),
    "305101": TipoEvento("Cancelamento de NFS-e por Ofício", "CANCELAMENTO_POR_OFICIO"),
    "305102": TipoEvento("Bloqueio de NFS-e por Ofício", "BLOQUEIO_POR_OFICIO"),
    "305103": TipoEvento("Desbloqueio de NFS-e por Ofício", "DESBLOQUEIO_POR_OFICIO"),
}
PEDIDOS = ("101101", "101103")  # os únicos que o app envia
MOTIVOS = {"1": "Erro na Emissão", "2": "Serviço não Prestado", "9": "Outros"}  # e101101 e e101103

CANCELAMENTOS = {"101101", "105104", "305101"}
CONFIRMACOES = {"202201": "prestador", "203202": "tomador", "204203": "intermediário"}
REJEICOES = {"202205", "203206", "204207"}


class EventoError(Exception):
    def __init__(self, erros: list[str]):
        super().__init__("; ".join(erros))
        self.erros = erros


# --- texto livre (R-PED-11) ------------------------------------------------------------

_TROCAS = {"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "…": "..."}


def normalizar_motivo(texto: str, minimo: int = 15, maximo: int = 255) -> str:
    """xMotivo no padrão TSString: Latin-1, sem quebra de linha, sem espaço nas pontas, 15 a 255 caracteres."""
    s = unicodedata.normalize("NFC", texto or "")  # texto colado no macOS vem decomposto (acento separado)
    for de, para in _TROCAS.items():
        s = s.replace(de, para)
    s = re.sub(r"\s+", " ", s).strip()
    fora = sorted({c for c in s if not 0x20 <= ord(c) <= 0xFF})
    if fora:
        lista = " ".join(f"“{c}”" for c in fora)
        raise EventoError([f"A Sefin não aceita estes caracteres na descrição: {lista}. Troque-os ou apague-os."])
    if len(s) < minimo:
        raise EventoError([f"Descreva o motivo com pelo menos {minimo} caracteres (agora são {len(s)})."])
    if len(s) > maximo:
        raise EventoError([f"A descrição do motivo pode ter no máximo {maximo} caracteres (agora são {len(s)})."])
    return s


# --- pedido de registro de evento (R-PED-1 a R-PED-12) ---------------------------------

def _sub(parent: etree._Element, tag: str, text: str | None = None) -> etree._Element:
    el = etree.SubElement(parent, f"{{{dps.NS}}}{tag}")
    if text is not None:
        el.text = text
    return el


def montar_pedido(chave: str, tipo: str, autor_doc: str, ambiente: str, c_motivo: str, x_motivo: str, *,
                  versao: str, agora: datetime | None = None) -> tuple[etree._Element, str]:
    """pedRegEvento (sem assinatura) de cancelamento (101101) ou análise fiscal (101103). Retorna (raiz, Id).

    `versao` é a do pedido: a da nota, ou 1.02 na Produção restrita (R-PED-1). Assine com
    `Certificado.assinar(raiz, id)`: a Signature fica como irmã de infPedReg (R-PED-8).
    """
    chave, autor = doc(chave), doc(autor_doc)
    erros = []
    if tipo not in PEDIDOS:
        raise ValueError(f"evento {tipo!r} não é enviado pelo app")
    if versao not in dps.VERSOES:
        raise ValueError(f"leiaute {versao!r} desconhecido")
    if not chave_valida(chave) or (versao == "1.01" and not chave.isdigit()):
        erros.append("Chave de acesso inválida para este leiaute.")
    if len(autor) not in (11, 14):
        erros.append("Documento do emitente (autor do evento) inválido.")
    if c_motivo not in MOTIVOS:
        erros.append("Escolha o motivo.")
    try:
        motivo = normalizar_motivo(x_motivo)
    except EventoError as exc:
        erros += exc.erros
    if erros:
        raise EventoError(erros)

    ident = f"PRE{chave}{tipo}"
    dh = (agora or datetime.now(dps.TZ)) - timedelta(minutes=1)  # margem para o relógio (E1843)
    root = etree.Element(f"{{{dps.NS}}}pedRegEvento", nsmap={None: dps.NS}, versao=versao)
    inf = _sub(root, "infPedReg")
    inf.set("Id", ident)
    _sub(inf, "tpAmb", ambiente)
    _sub(inf, "verAplic", dps.ver_aplic())
    _sub(inf, "dhEvento", dh.astimezone(dps.TZ).isoformat(timespec="seconds"))
    _sub(inf, "CNPJAutor" if len(autor) == 14 else "CPFAutor", autor)
    _sub(inf, "chNFSe", chave)
    grupo = _sub(inf, f"e{tipo}")
    _sub(grupo, "xDesc", TIPOS[tipo].nome)
    _sub(grupo, "cMotivo", c_motivo)
    _sub(grupo, "xMotivo", motivo)
    try:
        dps.validar_xsd(root, versao, "pedRegEvento")
    except dps.DPSError as exc:
        raise EventoError(exc.erros) from exc
    return root, ident


# --- leitura de eventos (R-SIT-3, D9: tolerante, sem XSD) --------------------------------

@dataclass
class EventoLido:
    id: str
    tipo: str
    chave: str = ""
    n_seq: int = 1
    dh_proc: str = ""
    c_motivo: str = ""
    x_motivo: str = ""
    ch_substituta: str = ""  # 105102
    cod_evento_bloqueado: str = ""  # 305102 (com o "e", ex.: e101101)
    id_bloqueio: str = ""  # 305103: idBloqOfic
    arquivo: str = ""  # caminho do XML, relativo à pasta de dados
    provisorio: bool = False  # registrado pelo app antes de ler o evento real (R-SIT-5)

    @property
    def nome(self) -> str:
        return TIPOS[self.tipo].nome if self.tipo in TIPOS else f"Evento {self.tipo}"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "EventoLido":
        campos = cls.__dataclass_fields__
        return cls(**{k: v for k, v in d.items() if k in campos})


def _filho(el: etree._Element | None, nome: str) -> etree._Element | None:
    if el is None:
        return None
    achados = el.xpath(f"./*[local-name()='{nome}']")
    return achados[0] if achados else None


def _txt(el: etree._Element | None, *caminho: str) -> str:
    for nome in caminho:
        el = _filho(el, nome)
    return (el.text or "").strip() if el is not None else ""


def ler_evento(xml: bytes) -> EventoLido:
    """Lê um evento (`<evento>` devolvido pela Sefin ou pelo ADN), sem validar no XSD."""
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    try:
        root = etree.fromstring(xml, parser)
    except etree.XMLSyntaxError as exc:
        raise EventoError([f"XML do evento inválido: {exc}"]) from exc
    inf = _filho(root, "infEvento")
    ped = _filho(_filho(inf, "pedRegEvento"), "infPedReg")
    if inf is None or ped is None:
        raise EventoError(["O XML não é um evento de NFS-e."])
    grupo = next((c for c in ped if re.fullmatch(r"e\d{6}", etree.QName(c).localname)), None)
    id_ped = ped.get("Id", "")
    tipo = etree.QName(grupo).localname[1:] if grupo is not None else id_ped[-6:]
    if grupo is not None and id_ped and id_ped[-6:] != tipo:
        log.warning("evento %s: grupo e%s diferente do código no Id do pedido", inf.get("Id"), tipo)
    try:
        n_seq = int(_txt(inf, "nSeqEvento") or 1)
    except ValueError:
        n_seq = 1
    return EventoLido(
        id=inf.get("Id", ""), tipo=tipo, chave=_txt(ped, "chNFSe"), n_seq=n_seq, dh_proc=_txt(inf, "dhProc"),
        c_motivo=_txt(grupo, "cMotivo"), x_motivo=_txt(grupo, "xMotivo"), ch_substituta=_txt(grupo, "chSubstituta"),
        cod_evento_bloqueado=_txt(grupo, "codEvento"), id_bloqueio=_txt(grupo, "idBloqOfic"),
    )


# --- situação (R-SIT-1, R-SIT-2) e o que é permitido (R-CAN-2/4, R-ANA-1/2, R-SUB-4) -----

@dataclass
class Situacao:
    estado: str = "autorizada"  # autorizada | cancelada | substituida | analise_pendente
    ch_substituta: str = ""
    indeferida: bool = False
    confirmada: list[str] = field(default_factory=list)  # quem confirmou: prestador, tomador, intermediário
    confirmada_tacita: bool = False
    rejeitada: bool = False
    anulacao_rejeicao: bool = False
    bloqueios: set[str] = field(default_factory=set)  # codEvento bloqueados por ofício e ainda sem desbloqueio


def situacao(eventos: list[EventoLido]) -> Situacao:
    tipos = {e.tipo for e in eventos}
    s = Situacao()
    desbloqueados = {e.id_bloqueio for e in eventos if e.tipo == "305103"}
    s.bloqueios = {e.cod_evento_bloqueado for e in eventos if e.tipo == "305102"
                   and e.id.removeprefix("EVT") not in desbloqueados and e.cod_evento_bloqueado}
    cancelada = bool(tipos & CANCELAMENTOS)
    if "105102" in tipos:
        if cancelada:
            log.warning("nota com cancelamento e cancelamento por substituição: mostrando substituída")
        s.estado = "substituida"
        s.ch_substituta = next(e.ch_substituta for e in eventos if e.tipo == "105102")
    elif cancelada:
        s.estado = "cancelada"
    elif "101103" in tipos and not tipos & {"105104", "105105"}:
        s.estado = "analise_pendente"
    s.indeferida = "105105" in tipos
    s.confirmada = [quem for cod, quem in CONFIRMACOES.items() if cod in tipos]
    s.confirmada_tacita = "205204" in tipos
    s.rejeitada = bool(tipos & REJEICOES)
    s.anulacao_rejeicao = "205208" in tipos
    return s


def _final(s: Situacao) -> str:
    """Motivo comum quando a nota já não admite cancelamento, análise nem substituição."""
    if s.estado == "substituida":
        return "A nota já foi substituída."
    if s.estado == "cancelada":
        return "A nota já está cancelada."
    if s.estado == "analise_pendente":
        return "Há um pedido de cancelamento por análise fiscal em andamento. Aguarde a resposta da prefeitura."
    if s.indeferida:
        return "A prefeitura indeferiu o cancelamento desta nota; ela não pode mais ser cancelada nem substituída."
    return ""


def _confirmada(s: Situacao) -> str:
    quem = " e ".join(f"pelo {q}" for q in s.confirmada)
    return f"Esta nota já foi confirmada ({quem}). Para cancelar, procure a prefeitura."


def pode_cancelar(s: Situacao) -> tuple[bool, str]:
    """R-CAN-2/4. Os bloqueios que ainda permitem a análise fiscal sugerem esse caminho (R-ANA-2)."""
    if motivo := _final(s):
        return False, motivo
    if s.confirmada:
        return False, _confirmada(s)
    analise = " Você pode pedir o cancelamento por análise fiscal."
    if s.confirmada_tacita:
        return False, "A nota foi confirmada tacitamente e não pode ser cancelada direto." + analise
    if s.anulacao_rejeicao:
        return False, "A rejeição da nota foi anulada e ela não pode ser cancelada direto." + analise
    if "e101101" in s.bloqueios:
        return False, "A prefeitura bloqueou o cancelamento desta nota." + analise
    return True, ""


def pode_pedir_analise(s: Situacao) -> tuple[bool, str]:
    """R-ANA-1: aceita sem eventos, depois de confirmação tácita, rejeições, anulação ou bloqueios."""
    if motivo := _final(s):
        return False, motivo
    if s.confirmada:
        return False, _confirmada(s)
    return True, ""


def sugerir_analise(s: Situacao) -> bool:
    """R-ANA-2: o cancelamento está bloqueado só por motivos que ainda permitem a análise fiscal."""
    return not pode_cancelar(s)[0] and pode_pedir_analise(s)[0]


def pode_substituir(s: Situacao) -> tuple[bool, str]:
    """R-SUB-4 (vale o Anexo I quando contradiz a matriz do Anexo II nas confirmações)."""
    if motivo := _final(s):
        return False, motivo
    if s.confirmada:
        quem = " e ".join(f"pelo {q}" for q in s.confirmada)
        return False, f"A nota já foi confirmada ({quem}) e não pode ser substituída (E0070)."
    if s.confirmada_tacita:
        return False, "A nota foi confirmada tacitamente e não pode ser substituída (E0072)."
    if "e105102" in s.bloqueios:
        return False, "A prefeitura bloqueou a substituição desta nota (E0076)."
    return True, ""


# --- mensagens de rejeição (docs/eventos/plano.md, seção 3.9) ---------------------------

MENSAGENS = {
    ("E0714", "E1980"): "A Sefin recusou a assinatura do pedido. Isso é um defeito do app: reporte o problema (E0714).",
    ("E0715", "E0716", "E1983", "E1986", "E1200", "E1201", "E1202", "E1203", "E1204", "E1205", "E1206", "E1207",
     "E1208", "E1209"): "O certificado foi recusado (vencido, revogado ou fora do padrão ICP-Brasil). Confira em "
                        "Configurações ({c}).",
    ("E0717", "E1989", "E1225", "E1226", "E1228", "E1229", "E1242", "E1827"):
        "O pedido saiu com defeito de formato. É um defeito do app: reporte o problema ({c}).",
    ("E0812", "E0815"): "Use o certificado do documento {doc} (ou de outro estabelecimento da mesma raiz de CNPJ) "
                        "para esta nota ({c}).",
    ("E1991",): "Use o certificado do próprio documento {doc} (a Sefin não aceitou o de outro estabelecimento) "
                "(E1991).",
    ("E0813", "E0816"): "O autor do pedido não é quem pode registrar este evento. É um defeito do app: reporte o "
                        "problema ({c}).",
    ("E1843",): "A data do pedido ficou no futuro. Confira o relógio do computador e tente de novo (E1843).",
    ("E1260", "E1825"): "Esta versão do leiaute não é mais aceita. Atualize o app ({c}).",
    ("E1831",): "A nota ainda não chegou ao Ambiente Nacional. Espere alguns minutos e tente de novo (E1831).",
    ("E1845", "E0831"): "Esta nota é de outro ambiente. Isso é um defeito do app: reporte o problema ({c}).",
    ("E0840",): "Não é possível cancelar: a nota já tem outro evento que impede. Atualize a situação (E0840).",
    ("E0848",): "Não é possível pedir a análise fiscal: a nota já tem outro evento que impede (E0848).",
    ("E0822",): "O prazo de cancelamento definido pela prefeitura acabou. Você pode pedir o cancelamento por análise "
                "fiscal (E0822).",
    ("E0823",): "O valor da nota passa do limite de cancelamento direto da prefeitura. Peça o cancelamento por "
                "análise fiscal (E0823).",
    ("E0824",): "A prefeitura não permite cancelar direto nota sem tomador identificado. Peça o cancelamento por "
                "análise fiscal (E0824).",
    ("E0820", "E0844", "E0846", "E0066", "E0076"): "A prefeitura bloqueou este evento para esta nota. Procure a "
                                                   "prefeitura ({c}).",
    ("E0827", "E0074"): "A nota já tem tributos recolhidos. Procure a prefeitura ({c}).",
    ("E2210", "E2211", "E2212", "E2213", "E2214"): "O certificado foi recusado pelo Ambiente Nacional. Confira em "
                                                   "Configurações ({c}).",
    ("E2241",): "O Ambiente Nacional não reconhece este certificado como parte da nota. Use o certificado do "
                "documento {doc} (E2241).",
    ("E2243", "E2244", "E2245", "E2246", "E2247"): "Consulta recusada pelo Ambiente Nacional ({c}). Reporte o "
                                                   "problema.",
    ("E999",): "Falha no Ambiente Nacional. Tente mais tarde (E999).",
}
ANALISE_COMO_SAIDA = {"E0822", "E0823", "E0824"}  # R-CAN-5: a mensagem oferece a análise fiscal


def explicar(codigos: set[str], doc_emitente: str = "") -> list[str]:
    """Textos da seção 3.9 para os códigos de rejeição conhecidos (o texto da Sefin vem depois, na tela)."""
    from .util import fmt_doc
    textos = []
    for grupo, texto in MENSAGENS.items():
        achados = [c for c in grupo if c in codigos]
        if achados:
            textos.append(texto.format(c=", ".join(achados), doc=fmt_doc(doc_emitente) or "do emitente"))
    return textos


# --- rejeições da substituta (docs/eventos/plano.md, seções 3.6 e 3.9) --------------------

MENSAGENS_SUBST = {
    ("E0042",): "A nota a substituir é de outro emitente ou município. Escolha uma nota deste prestador (E0042).",
    ("E0044",): "A Sefin não encontrou a nota a substituir neste ambiente (E0044).",
    ("E0046",): "A nota a substituir já foi cancelada ou substituída. Atualize a situação (E0046).",
    ("E0050",): "O prazo de substituição definido pela prefeitura acabou. Cancele (ou peça análise fiscal) e emita "
                "outra (E0050).",
    ("E0056",): "A prefeitura não permite substituir nota sem tomador identificado (CPF/CNPJ/NIF). Cancele esta nota "
                "e emita outra (E0056).",
    ("E0058",): "A prefeitura não permite mudar o tomador ou o intermediário na substituição (E0058).",
    ("E0059", "E0060", "E0061", "E0062", "E0063", "E0064"):
        "A Sefin não aceita mudar esses campos na substituição ({c}). Para mudá-los, cancele esta nota e emita outra.",
    ("E0160",): "A opção do Simples Nacional do prestador não confere com o cadastro do Simples na competência da "
                "nota. Confira o cadastro do prestador (E0160).",
    ("E0065",): "Esta nota foi gerada por outro sistema emissor e não pode ser substituída por aqui (E0065).",
    ("E0068",): "Há um pedido de análise fiscal em andamento para esta nota. Aguarde a resposta da prefeitura (E0068).",
    ("E0070", "E0072"): "A nota já foi confirmada (pelo tomador ou tacitamente) e não pode ser substituída ({c}).",
    ("E0078",): "Com o motivo 'Outros', descreva o motivo da substituição (E0078).",
    ("E0066", "E0076", "E0846"): "A prefeitura bloqueou a substituição desta nota. Procure a prefeitura ({c}).",
    ("E0074",): "A nota já tem tributos recolhidos. Procure a prefeitura (E0074).",
}
LEIAUTE_ANTIGO = ("Esta nota foi emitida no leiaute antigo e a Sefin não permite substituí-la pelo novo. Cancele esta "
                  "nota e emita outra.")


def explicar_substituicao(codigos: set[str], versao_original: str) -> list[str]:
    """Textos para a rejeição de uma substituta. Original 1.01 recusada com E0044/E0065: cancele e emita outra
    (R-SUB-10). Para E0059–E0064 vale a descrição que a Sefin devolveu, mostrada depois deste texto (R-SUB-5)."""
    if versao_original == "1.01" and codigos & {"E0044", "E0065"}:
        return [LEIAUTE_ANTIGO + f" ({', '.join(sorted(codigos & {'E0044', 'E0065'}))})"]
    textos = []
    for grupo, texto in MENSAGENS_SUBST.items():
        achados = [c for c in grupo if c in codigos]
        if achados:
            textos.append(texto.format(c=", ".join(achados)))
    return textos
