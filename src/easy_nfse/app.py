"""Aplicação web (FastAPI + Jinja + htmx)."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import threading
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup
from pydantic import ValidationError

from . import (adn, atualizacao, danfse, dominios, dps, estatisticas, eventos, ibge, importers, ptax, sefin,
               sincronizacao, storage)
from .certificado import Certificado, CertificadoError
from .models import CertificadoSalvo, Config, Emissao, Prestador, Template, Tomador
from .sefin import CONSULTA_PUBLICA, SefinClient, SefinError
from .util import digits, fmt_doc, fmt_money, parse_money, split_municipio_uf, strip_accents
from .util import doc as doc_norm
from .util import documento_da_chave

BASE = Path(__file__).parent
@asynccontextmanager
async def _ciclo_de_vida(_app):
    atualizacao.iniciar_em_segundo_plano()
    yield


app = FastAPI(title="easy-nfse", docs_url=None, redoc_url=None, lifespan=_ciclo_de_vida)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
views = Jinja2Templates(directory=BASE / "templates")
views.env.filters["money"] = fmt_money
views.env.filters["doc"] = fmt_doc
views.env.filters["data"] = lambda d: d.strftime("%d/%m/%Y") if d else ""
views.env.filters["datahora"] = lambda d: d.strftime("%d/%m/%Y %H:%M") if d else ""
views.env.globals["consulta_publica"] = lambda chave: CONSULTA_PUBLICA.format(chave=chave)


@lru_cache(maxsize=64)
def _versao_estatico(caminho: str, mtime_ns: int) -> str:
    return hashlib.sha256((BASE / "static" / caminho).read_bytes()).hexdigest()[:10]


def estatico(caminho: str) -> str:
    """URL de um arquivo de static/ com a versão do conteúdo (?v=…). Sem ela, o navegador reaproveita por dias uma
    cópia antiga do app.js (cache heurístico: o StaticFiles não manda Cache-Control) e as telas novas ficam com o
    JavaScript velho: botões que não fazem nada."""
    arquivo = BASE / "static" / caminho
    try:
        return f"/static/{caminho}?v={_versao_estatico(caminho, arquivo.stat().st_mtime_ns)}"
    except OSError:
        return f"/static/{caminho}"


views.env.globals["estatico"] = estatico
views.env.globals["MOTIVOS_SUBST"] = dps.MOTIVOS_SUBST


@lru_cache
def _svg_icone(nome: str) -> str:
    return (BASE / "static" / "vendor" / "tabler-icons" / f"{nome}.svg").read_text(encoding="utf-8").strip()


def icone(nome: str, cls: str = "size-4 shrink-0") -> Markup:
    """Ícone Tabler embutido no HTML (herda a cor do texto). Novos: rode scripts/icones_tabler.py."""
    return Markup(_svg_icone(nome).replace("<svg ", f'<svg class="{cls}" aria-hidden="true" ', 1))


views.env.globals["icone"] = icone

OP_SIMP_NAC = {"1": "Não optante", "2": "MEI", "3": "ME/EPP (Simples Nacional)"}
REG_AP_TRIB_SN = {
    "1": "Tributos federais e municipal pelo SN",
    "2": "Federais pelo SN, ISSQN fora do SN",
    "3": "Federais e municipal fora do SN",
}
REG_ESP_TRIB = {
    "0": "Nenhum", "1": "Ato Cooperado", "2": "Estimativa", "3": "Microempresa Municipal",
    "4": "Notário ou Registrador", "5": "Profissional Autônomo", "6": "Sociedade de Profissionais", "9": "Outros",
}
TRIB_ISSQN = {"1": "Operação tributável", "2": "Imunidade", "3": "Exportação de serviço", "4": "Não incidência"}
TP_RET_ISSQN = {"1": "Não retido", "2": "Retido pelo tomador", "3": "Retido pelo intermediário"}
TP_IMUNIDADE = {
    "0": "Imunidade (tipo não informado)", "1": "Patrimônio, renda ou serviços (art. 150, VI, a)",
    "2": "Templos de qualquer culto (art. 150, VI, b)",
    "3": "Partidos, sindicatos, educação e assistência social (art. 150, VI, c)",
    "4": "Livros, jornais e periódicos (art. 150, VI, d)", "5": "Fonogramas e videofonogramas (art. 150, VI, e)",
}
PAISES_EXT = {k: v for k, v in dominios.paises().items() if k != "BR"}
views.env.globals.update(
    PAISES=dominios.paises(),
    PAISES_EXT=PAISES_EXT,
    MOEDAS={k: f"{iso} · {nome}" for k, (iso, nome) in dominios.MOEDAS.items()},
    MOEDA_ISO={k: iso for k, (iso, _) in dominios.MOEDAS.items()},
    MD_PRESTACAO=dominios.opcoes("TSModoPrestacao"),
    VINC_PREST=dominios.opcoes("TSVincPrest"),
    MEC_COMEX_P=dominios.opcoes("TSMecAFComExPrest"),
    MEC_COMEX_T=dominios.opcoes("TSMecAFComExToma"),
    MOV_TEMP_BENS=dominios.opcoes("TSMovTempBens"),
    MDIC=dominios.opcoes("TSEnvMDIC", sem_desconhecido=False),
    C_NAO_NIF={k: v for k, v in dominios.opcoes("TSCodNaoNIF").items() if k != "0"},
    OP_SIMP_NAC=OP_SIMP_NAC, REG_AP_TRIB_SN=REG_AP_TRIB_SN, REG_ESP_TRIB=REG_ESP_TRIB,
    TRIB_ISSQN=TRIB_ISSQN, TP_RET_ISSQN=TP_RET_ISSQN, TP_IMUNIDADE=TP_IMUNIDADE,
)


# --------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------

def _abrir_certificado(s: CertificadoSalvo) -> Certificado:
    data = storage.load_certificate(s.id)
    if not data:
        raise CertificadoError(f"O arquivo {s.arquivo or 'do certificado'} não está mais na pasta de dados. "
                               "Remova-o e envie de novo.")
    return Certificado.load(data, storage.cert_password(s))


DIAS_AVISO_VALIDADE = 30  # avisa que o certificado vai vencer com esta antecedência


def _guardar_dados(s: CertificadoSalvo, c: Certificado) -> None:
    s.titular, s.documento, s.validade, s.impressao = c.titular, c.documento, c.validade, c.impressao


def info_certificados(cfg: Config) -> list[dict]:
    """Certificados salvos, com os dados guardados no config.json (sem decifrar os .pfx).

    Certificado salvo antes de existirem esses dados (ou migrado da versão de um certificado só) é aberto uma vez
    e os dados ficam guardados; se não abrir, vem com `ok` falso e o motivo em `erro`.
    """
    infos, mudou = [], False
    for s in cfg.certificados:
        base = {"id": s.id, "arquivo": s.arquivo, "documento": s.documento, "vencido": False}
        try:
            if not s.validade:
                _guardar_dados(s, _abrir_certificado(s))
                mudou = True
            elif not storage.load_certificate(s.id):
                raise CertificadoError(f"O arquivo {s.arquivo or 'do certificado'} não está mais na pasta de dados. "
                                       "Remova-o e envie de novo.")
        except CertificadoError as exc:
            infos.append({**base, "ok": False, "erro": str(exc)})
            continue
        dias = (s.validade - datetime.now(timezone.utc)).days
        infos.append({**base, "ok": True, "titular": s.titular, "documento": s.documento, "validade": s.validade,
                      "vencido": dias < 0, "dias": dias, "vence_em_breve": 0 <= dias <= DIAS_AVISO_VALIDADE})
    if mudou:  # grava só os dados lidos dos certificados, sobre o config atual (outra thread pode ter gravado)
        lidos = {s.id: s for s in cfg.certificados if s.validade}

        def completar(atual: Config) -> None:
            for s in atual.certificados:
                if s.id in lidos and not s.validade:
                    s.titular, s.documento, s.validade, s.impressao = (
                        lidos[s.id].titular, lidos[s.id].documento, lidos[s.id].validade, lidos[s.id].impressao)

        storage.atualizar_config(completar)
    return infos


def _avancar_numeracao(chave_num: str, n_dps: int) -> None:
    """O nDPS só avança quando a Sefin aceita (ou a DPS já existe): grava sobre o config atual."""
    def avancar(c: Config) -> None:
        c.numeracao[chave_num] = max(c.numeracao.get(chave_num, 0), n_dps)
    storage.atualizar_config(avancar)


def abrir_certificado(cfg: Config, cert_id: str) -> Certificado:
    """Abre o .pfx para assinar ou conectar à Sefin."""
    salvo = next((c for c in cfg.certificados if c.id == cert_id), None)
    if not salvo:
        raise CertificadoError("Certificado não encontrado.")
    return _abrir_certificado(salvo)


def certificado_do_prestador(certs: list[dict], p: Prestador) -> dict | None:
    """O certificado escolhido no prestador ou, no automático, o mais novo do CNPJ/CPF dele."""
    if p.certificado_id:
        escolhido = next((c for c in certs if c["id"] == p.certificado_id), None)
        if escolhido:
            return escolhido
    doc = doc_norm(p.documento)
    candidatos = [c for c in certs if c["ok"] and doc and c["documento"] == doc]
    return max(candidatos, key=lambda c: (not c["vencido"], c["validade"]), default=None)


def problema_certificado(certs: list[dict], p: Prestador, cert: dict | None) -> str:
    """Por que o prestador não pode emitir com esse certificado ("" se pode)."""
    if not certs:
        return "Nenhum certificado digital configurado."
    if not cert:
        return (f"Nenhum certificado de {fmt_doc(p.documento) or 'prestador'} (prestador). "
                "Adicione o certificado A1 dele em Configurações.")
    if not cert["ok"]:
        return cert["erro"]
    if cert["vencido"]:
        return f"O certificado de {cert['titular']} está vencido."
    if cert["documento"] and doc_norm(p.documento) != cert["documento"]:
        return (f"O certificado é de {fmt_doc(cert['documento'])}, mas o prestador é "
                f"{fmt_doc(p.documento)}. A Sefin exige o certificado do emitente (E0718).")
    return ""


def criar_sefin(cert, ambiente: str, *, versao: str, verificar_tls: bool = True, timeout: float = 60) -> SefinClient:
    """Cliente da Sefin usado pelas rotas (os testes trocam esta função por uma que devolve um cliente falso)."""
    return SefinClient(cert, ambiente, versao=versao, verificar_tls=verificar_tls, timeout=timeout)


def criar_adn(cert, ambiente: str, *, verificar_tls: bool = True, timeout: float = 60) -> adn.AdnClient:
    """Cliente do ADN (distribuição) usado pelas rotas; os testes trocam por um falso."""
    return adn.AdnClient(cert, ambiente, verificar_tls=verificar_tls, timeout=timeout)


log = logging.getLogger(__name__)
LEIAUTE_EMERGENCIA = "EASY_NFSE_LEIAUTE_PRODUCAO"  # "1.01" = modo de emergência (sai no 1º PR depois de 01/01/2027)


def versao_emissao(cfg: Config) -> str:
    """Leiaute de emissão: sempre 1.02; 1.01 só no modo de emergência em Produção (docs/leiaute-102/plano.md, L2)."""
    if cfg.ambiente == "1" and os.environ.get(LEIAUTE_EMERGENCIA, "").strip() == "1.01":
        return "1.01"
    return "1.02"


def erros_template(t: Template, versao: str) -> list[str]:
    """Pendências que impedem emitir: cadastros ausentes e as regras da DPS (`dps.validar_template`)."""
    if not t.prestador.id:
        return ["Escolha o prestador (emitente) do template."]
    erros = [] if not t.tomador_id or t.tomador else ["O tomador do template não existe mais: escolha outro."]
    return erros + dps.validar_template(t, versao)


def rotulo_prestador(p: Prestador) -> str:
    return " · ".join(x for x in (p.nome, fmt_doc(p.documento)) if x) or "Prestador sem nome"


def rotulo_tomador(to: Tomador) -> str:
    if to.exterior:
        quem = ("NIF " + to.documento) if to.documento else PAISES_EXT.get(to.endereco.pais, "Exterior")
    else:
        quem = fmt_doc(to.documento)
    return " · ".join(x for x in (to.nome, quem) if x) or "Tomador sem nome"


def url_emissao(t: Template, substituir: str = "") -> str:
    """Página de emissão mantendo o prestador e o tomador escolhidos para a nota (e o modo substituição)."""
    url = f"/templates/{t.id}?prestador_id={t.prestador_id}&tomador_id={t.tomador_id or 'sem'}"
    return url + (f"&substituir={substituir}" if substituir else "")


def resumo_ibscbs(t: Template, d: dps.DadosEmissao) -> str:
    """O que vai no grupo IBS/CBS desta nota, para a revisão."""
    if not dps.envia_ibscbs(t, d.competencia, d.versao):
        if d.versao != "1.02" or d.competencia < dps.INICIO_IBSCBS:
            return "Não vai na nota."
        return f"Não vai na nota (obrigatório a partir da competência {dps.obrigacao_ibscbs(t):%m/%Y})."
    cst, cclass, ind_op = dps.classificacao_ibscbs(t)
    if (cst, cclass) == dps.IBSCBS_EXPORTACAO:
        return "Exportação de serviço, imune (CST 410 / cClassTrib 410004)."
    texto = f"CST {cst} / cClassTrib {cclass}" if cst else "Classificação não escolhida"
    return texto + (f", indicador da operação {ind_op}." if ind_op else ".")


views.env.globals.update(rotulo_prestador=rotulo_prestador, rotulo_tomador=rotulo_tomador, url_emissao=url_emissao,
                         resumo_ibscbs=resumo_ibscbs, PERFIS_IBSCBS=dps.PERFIS_IBSCBS,
                         perfil_ibscbs=dps.perfil_ibscbs, obrigacao_ibscbs=dps.obrigacao_ibscbs)


def render(request: Request, nome: str, status_code: int = 200, **ctx: Any) -> HTMLResponse:
    cfg = ctx.pop("cfg", None) or storage.load_config()
    return views.TemplateResponse(request, nome, {"cfg": cfg, "atualizacao": atualizacao.status(), **ctx},
                                  status_code=status_code)


_emitindo = 0  # emissões em andamento: a atualização não pode reiniciar o app no meio de uma
_emitindo_trava = threading.Lock()


@contextmanager
def _emissao_em_andamento():
    global _emitindo
    with _emitindo_trava:
        _emitindo += 1
    try:
        yield
    finally:
        with _emitindo_trava:
            _emitindo -= 1


def hx_redirect(url: str) -> Response:
    return Response(status_code=204, headers={"HX-Redirect": url})


# Bases onde procurar uma nota pela chave: a chave não diz o ambiente nem a versão do leiaute (L3, L4)
BASES_CONSULTA = (("1", "1.02"), ("1", "1.01"), ("2", "1.02"))


def baixar_xml(cfg: Config):
    """Função que baixa o XML de uma NFS-e pela chave (Produção nas duas bases; se falhar, Produção restrita).

    Tenta cada certificado, primeiro os do emitente (o CNPJ/CPF dele faz parte da chave).
    """
    certs = [c for c in info_certificados(cfg) if c["ok"]]
    if not certs:
        return None

    def baixar(chave: str) -> bytes:
        ultimo: Exception | None = None
        for c in sorted(certs, key=lambda c: not (c["documento"] and c["documento"] in chave)):
            for amb, versao in BASES_CONSULTA:
                try:
                    with criar_sefin(abrir_certificado(cfg, c["id"]), amb, versao=versao,
                                     verificar_tls=cfg.verificar_tls, timeout=30) as cli:
                        return cli.consultar_nfse(chave)
                except (SefinError, CertificadoError, httpx.HTTPError) as exc:
                    ultimo = exc
        raise ultimo or RuntimeError("falha ao consultar")

    return baixar


def proximo_numero(cfg: Config, t: Template) -> int:
    return cfg.numeracao.get(Config.chave_numeracao(cfg.ambiente, doc_norm(t.prestador.documento), cfg.serie), 0) + 1


def get_template_or_404(template_id: str) -> Template:
    try:
        return storage.get_template(template_id)
    except KeyError:
        raise HTTPException(404, "Template não encontrado")


def _unflatten(form) -> dict:
    out: dict = {}
    for chave, valor in form.multi_items():
        if not isinstance(valor, str):
            continue
        alvo = out
        partes = chave.split(".")
        for p in partes[:-1]:
            alvo = alvo.setdefault(p, {})
        alvo[partes[-1]] = valor.strip()
    return out


def _resolver_municipio(cod: str, texto: str) -> tuple[str, str]:
    """Se o código IBGE estiver vazio, tenta resolver pelo texto "Cidade/UF"."""
    cod = digits(cod)
    if len(cod) == 7:
        return cod, texto or ibge.nome(cod)
    nome, uf = split_municipio_uf(texto)
    return (ibge.codigo(nome, uf) or "", texto) if nome else ("", texto)


# --------------------------------------------------------------------------------------
# páginas
# --------------------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def index(request: Request, prestador_id: str = "", tomador_id: str = ""):
    """Home: boas-vindas (sem templates) ou atalhos de emissão + últimas emissões.

    Com `prestador_id`/`tomador_id` (vindo de Cadastros → Emitir), os cards levam o cadastro para a emissão,
    trocando o do template.
    """
    cfg = storage.load_config()
    emissoes = storage.list_emissoes()
    ultimas: dict[str, Emissao] = {}
    for e in emissoes:  # mais recentes primeiro
        ultimas.setdefault(e.template_id, e)
    templates = storage.list_templates()
    # templates usados recentemente primeiro
    templates.sort(key=lambda t: ultimas[t.id].emitida_em if t.id in ultimas else t.atualizado_em, reverse=True)
    certs = info_certificados(cfg)
    escolhido = _escolha_da_emissao(prestador_id, tomador_id)
    cert_templates = {}  # id do template → (certificado, problema que impede emitir)
    for t in templates:
        p = escolhido["prestador"] or t.prestador
        c = certificado_do_prestador(certs, p)
        cert_templates[t.id] = (c, problema_certificado(certs, p, c))
    return render(request, "index.html", cfg=cfg, templates=templates, ultimas=ultimas, emissoes=emissoes[:5],
                  situacoes=situacoes(),
                  certs=certs, cert_templates=cert_templates, escolhido=escolhido, **_filtros(templates))


def _escolha_da_emissao(prestador_id: str, tomador_id: str) -> dict:
    """Cadastro escolhido para emitir com qualquer template (vindo de Cadastros → Emitir)."""
    out: dict[str, Any] = {"prestador": None, "tomador": None, "query": ""}
    try:
        if prestador_id:
            out["prestador"] = storage.get_prestador(prestador_id)
            out["query"] = f"?prestador_id={prestador_id}"
        elif tomador_id:
            out["tomador"] = storage.get_tomador(tomador_id)
            out["query"] = f"?tomador_id={tomador_id}"
    except KeyError:
        pass
    return out


def _filtros(templates: list[Template]) -> dict:
    """Prestadores e tomadores usados pelos templates, para os filtros das listas."""
    prestadores = {t.prestador.id: t.prestador for t in templates if t.prestador.id}
    tomadores = {t.tomador.id: t.tomador for t in templates if t.tomador}
    ordem = lambda c: strip_accents(c.nome).casefold()  # noqa: E731
    return {"filtro_prestadores": sorted(prestadores.values(), key=ordem),
            "filtro_tomadores": sorted(tomadores.values(), key=ordem),
            "filtro_sem_tomador": any(not t.tomador for t in templates)}


@app.get("/templates", response_class=HTMLResponse)
def lista_templates(request: Request):
    """Importação de notas e gestão dos templates."""
    cfg = storage.load_config()
    templates = storage.list_templates()
    return render(request, "templates.html", cfg=cfg, templates=templates, certs=info_certificados(cfg),
                  **_filtros(templates))


@app.post("/importar")
async def importar(request: Request, arquivo: UploadFile):
    cfg = storage.load_config()
    data = await arquivo.read()
    if not data:
        return render(request, "partials/erro.html", mensagens=["Selecione um arquivo PDF ou XML."])
    if len(data) > 15 * 1024 * 1024:
        return render(request, "partials/erro.html", mensagens=["Arquivo grande demais (máx. 15 MB)."])
    try:
        t = importers.de_arquivo(data, arquivo.filename or "nota", baixar_xml=baixar_xml(cfg))
    except importers.ImportacaoError as exc:
        return render(request, "partials/erro.html", mensagens=[str(exc)])
    return hx_redirect(f"/templates/{t.id}/editar?importado=1")


@app.post("/importar/chave")
def importar_chave(request: Request, chave: str = Form(...)):
    cfg = storage.load_config()
    try:
        baixar = baixar_xml(cfg)
        if not baixar:
            raise importers.ImportacaoError("Configure o certificado digital para importar pela chave.")
        t = importers.de_chave(chave, baixar)
    except (importers.ImportacaoError, SefinError, CertificadoError, httpx.HTTPError) as exc:
        return render(request, "partials/erro.html", mensagens=[f"Não foi possível importar: {exc}"])
    return hx_redirect(f"/templates/{t.id}/editar?importado=1")


def _form_template(request: Request, t: Template, status_code: int = 200, **ctx) -> HTMLResponse:
    cfg = storage.load_config()
    certs = info_certificados(cfg)
    return render(request, "template_form.html", status_code, cfg=cfg, t=t, certs=certs,
                  prestadores=storage.list_prestadores(), tomadores=storage.list_tomadores(), **ctx)


@app.get("/templates/{template_id}/editar", response_class=HTMLResponse)
def editar(request: Request, template_id: str, importado: int = 0):
    t = get_template_or_404(template_id)
    return _form_template(request, t, importado=bool(importado),
                          erros=erros_template(t, versao_emissao(storage.load_config())))


@app.post("/templates/{template_id}")
async def salvar(request: Request, template_id: str):
    atual = get_template_or_404(template_id)
    dados = _unflatten(await request.form())
    base = atual.model_dump()  # sem `prestador`/`tomador`: o template guarda só os ids dos cadastros
    prestador_id = dados.get("prestador_id", atual.prestador_id)
    tomador_id = dados.get("tomador_id", atual.tomador_id)
    if prestador_id not in {p.id for p in storage.list_prestadores()}:
        prestador_id = ""
    if tomador_id not in {to.id for to in storage.list_tomadores()}:
        tomador_id = ""
    base.update(nome=dados.get("nome") or atual.nome, ultimo_valor=atual.ultimo_valor,
                prestador_id=prestador_id, tomador_id=tomador_id)
    for secao in ("servico", "tributacao", "com_ext", "ibscbs"):
        base[secao].update(dados.get(secao, {}))
    if dados.get("servico", {}).get("local_tipo") == "brasil":
        base["servico"]["pais_prestacao"] = ""
    base["servico"].pop("local_tipo", None)
    try:
        t = Template.model_validate(base)
    except ValidationError as exc:
        erros = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
        return _form_template(request, atual, 422, erros=erros)
    storage.resolver([t])

    s = t.servico
    s.cod_municipio_prestacao, s.municipio_prestacao = _resolver_municipio(s.cod_municipio_prestacao, s.municipio_prestacao)
    if s.pais_prestacao:
        s.cod_municipio_prestacao = s.municipio_prestacao = ""
    if t.tributacao.trib_issqn == "3":  # exportação: sem retenção nem alíquota (campos ficam ocultos)
        t.tributacao.tp_ret_issqn, t.tributacao.p_aliq = "1", ""
    else:
        t.tributacao.pais_resultado = ""
    if t.tributacao.trib_issqn == "3" and not t.tributacao.pais_resultado and t.tomador_exterior:
        t.tributacao.pais_resultado = t.tomador.endereco.pais
    s.c_trib_nac, s.c_trib_mun, s.c_nbs = digits(s.c_trib_nac), digits(s.c_trib_mun), digits(s.c_nbs)
    t.atualizado_em = datetime.now()
    t.avisos = []
    storage.save_template(t)

    erros = erros_template(t, versao_emissao(storage.load_config()))
    if erros:
        return _form_template(request, t, erros=erros, salvo=True)
    return RedirectResponse(f"/templates/{t.id}", status_code=303)


@app.post("/templates/{template_id}/excluir")
def excluir(request: Request, template_id: str):
    storage.delete_template(template_id)
    if request.headers.get("HX-Request"):  # exclusão pela lista: remove só a linha
        return Response("", headers={"HX-Refresh": "true"} if not storage.list_templates() else {})
    return RedirectResponse("/templates", status_code=303)


@app.post("/templates/{template_id}/duplicar")
def duplicar(template_id: str):
    t = get_template_or_404(template_id)
    novo = t.model_copy(update={"id": storage.new_id(), "nome": f"{t.nome} (cópia)",
                                "criado_em": datetime.now(), "atualizado_em": datetime.now()}, deep=True)
    storage.save_template(novo)
    return RedirectResponse(f"/templates/{novo.id}/editar", status_code=303)


# --------------------------------------------------------------------------------------
# cadastros (prestadores e tomadores)
# --------------------------------------------------------------------------------------

def _normalizar_prestador(p: Prestador) -> None:
    p.cod_municipio, p.municipio = _resolver_municipio(p.cod_municipio, p.municipio)
    p.documento, p.fone = doc_norm(p.documento), digits(p.fone)


def _normalizar_tomador(to: Tomador) -> None:
    e = to.endereco
    if to.tipo_doc == "NIF":
        if e.pais == "BR":
            e.pais = ""
        e.cep = e.cod_municipio = e.municipio = ""
    else:
        e.pais = e.cod_postal = e.cidade = e.estado_prov = ""
        to.c_nao_nif = ""
        to.documento = doc_norm(to.documento)
        if e.preenchido() or e.municipio:
            e.cod_municipio, e.municipio = _resolver_municipio(e.cod_municipio, e.municipio)
    to.fone, e.cep = digits(to.fone), digits(e.cep)


CADASTROS = {
    "prestadores": {
        "papel": "prestador", "modelo": Prestador, "titulo": "Prestadores", "listar": storage.list_prestadores,
        "obter": storage.get_prestador, "gravar": storage.save_prestador, "apagar": storage.delete_prestador,
        "chave": storage.chave_prestador, "validar": dps.validar_prestador, "normalizar": _normalizar_prestador,
        "rotulo": rotulo_prestador,
    },
    "tomadores": {
        "papel": "tomador", "modelo": Tomador, "titulo": "Tomadores", "listar": storage.list_tomadores,
        "obter": storage.get_tomador, "gravar": storage.save_tomador, "apagar": storage.delete_tomador,
        "chave": storage.chave_tomador, "validar": dps.validar_tomador, "normalizar": _normalizar_tomador,
        "rotulo": rotulo_tomador,
    },
}


def _cadastro(tipo: str) -> dict:
    if tipo not in CADASTROS:
        raise HTTPException(404, "Página não encontrada")
    return {**CADASTROS[tipo], "tipo": tipo}


def _obter(cad: dict, ident: str):
    try:
        return cad["obter"](ident)
    except KeyError:
        raise HTTPException(404, "Cadastro não encontrado")


def _usos(cad: dict, templates: list[Template]) -> dict[str, list[Template]]:
    """id do cadastro → templates que apontam para ele."""
    campo = f"{cad['papel']}_id"
    usos: dict[str, list[Template]] = {}
    for t in templates:
        if getattr(t, campo):
            usos.setdefault(getattr(t, campo), []).append(t)
    return usos


def _voltar_seguro(voltar: str) -> str:
    """Só caminhos locais (evita redirecionar para outro site)."""
    return voltar if voltar.startswith("/") and not voltar.startswith("//") else ""


@app.get("/cadastros")
def cadastros():
    return RedirectResponse("/cadastros/tomadores", status_code=303)


@app.get("/cadastros/{tipo}", response_class=HTMLResponse)
def lista_cadastros(request: Request, tipo: str, ok: str = "", erro: str = ""):
    cad = _cadastro(tipo)
    cfg = storage.load_config()
    certs = info_certificados(cfg)
    usos = _usos(cad, storage.list_templates())
    linhas = []
    for c in cad["listar"]():
        linha = {"c": c, "usos": usos.get(c.id, []), "pendencias": cad["validar"](c)}
        if cad["papel"] == "prestador":
            linha["cert"] = certificado_do_prestador(certs, c)
            linha["problema_cert"] = problema_certificado(certs, c, linha["cert"])
        linhas.append(linha)
    totais = {"prestadores": len(storage.list_prestadores()), "tomadores": len(storage.list_tomadores())}  # nas abas
    return render(request, "cadastros.html", cfg=cfg, cad=cad, linhas=linhas, ok=ok, erro=erro, totais=totais)


def _form_cadastro(request: Request, cad: dict, c, dialogo: bool, voltar: str = "", status_code: int = 200,
                   **ctx) -> HTMLResponse:
    cfg = storage.load_config()
    certs = info_certificados(cfg)
    extra = {}
    if cad["papel"] == "prestador":
        automatico = certificado_do_prestador(certs, c.model_copy(update={"certificado_id": ""}))
        extra = {"certs": certs, "cert_automatico": automatico}
    nome = "partials/cadastro_dialogo.html" if dialogo else "cadastro.html"
    return render(request, nome, status_code, cfg=cfg, cad=cad, c=c, voltar=voltar,
                  usos=_usos(cad, storage.list_templates()).get(c.id, []) if c.id else [], **extra, **ctx)


@app.get("/cadastros/{tipo}/novo", response_class=HTMLResponse)
def novo_cadastro(request: Request, tipo: str, dialogo: int = 0, voltar: str = ""):
    cad = _cadastro(tipo)
    return _form_cadastro(request, cad, cad["modelo"](), bool(dialogo), _voltar_seguro(voltar))


@app.get("/cadastros/{tipo}/resumo", response_class=HTMLResponse)
def resumo_cadastro(request: Request, tipo: str):
    """Resumo do cadastro escolhido num select (formulário do template)."""
    cad = _cadastro(tipo)
    ident = request.query_params.get(f"{cad['papel']}_id", "")
    try:
        c = cad["obter"](ident) if ident else None
    except KeyError:
        c = None
    return render(request, "partials/resumo_cadastro.html", **_ctx_resumo(cad["papel"], c))


def _ctx_resumo(papel: str, c) -> dict:
    ctx: dict[str, Any] = {"papel": papel, "c": c, "pendencias": []}
    if c is None:
        return ctx
    ctx["pendencias"] = (dps.validar_prestador if papel == "prestador" else dps.validar_tomador)(c)
    if papel == "prestador":
        certs = info_certificados(storage.load_config())
        ctx["cert"] = certificado_do_prestador(certs, c)
        ctx["problema_cert"] = problema_certificado(certs, c, ctx["cert"])
    return ctx


views.env.globals["ctx_resumo"] = _ctx_resumo


@app.get("/cadastros/{tipo}/{ident}", response_class=HTMLResponse)
def editar_cadastro(request: Request, tipo: str, ident: str, dialogo: int = 0, voltar: str = ""):
    cad = _cadastro(tipo)
    c = _obter(cad, ident)
    return _form_cadastro(request, cad, c, bool(dialogo), _voltar_seguro(voltar), pendencias=cad["validar"](c))


@app.post("/cadastros/{tipo}", response_class=HTMLResponse)
async def criar_cadastro(request: Request, tipo: str):
    return await _salvar_cadastro(request, _cadastro(tipo), None)


@app.post("/cadastros/{tipo}/{ident}", response_class=HTMLResponse)
async def salvar_cadastro(request: Request, tipo: str, ident: str):
    cad = _cadastro(tipo)
    return await _salvar_cadastro(request, cad, _obter(cad, ident))


async def _salvar_cadastro(request: Request, cad: dict, atual) -> Response:
    papel = cad["papel"]
    dados = _unflatten(await request.form())
    dialogo = dados.get("dialogo") == "1"
    voltar = _voltar_seguro(dados.get("voltar", ""))
    base = (atual or cad["modelo"]()).model_dump()
    campos = dados.get(papel, {})
    if "endereco" in base:
        base["endereco"].update(campos.pop("endereco", {}))
    base.update(campos)
    if papel == "prestador":
        cert_id = dados.get("certificado_id", "")
        base["certificado_id"] = cert_id if cert_id in {c.id for c in storage.load_config().certificados} else ""
        if atual and doc_norm(atual.documento):  # numeração e certificado dependem do documento: não muda
            base.update(tipo_doc=atual.tipo_doc, documento=atual.documento)
    try:
        c = cad["modelo"].model_validate(base)
    except ValidationError as exc:
        erros = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
        return _form_cadastro(request, cad, atual or cad["modelo"](), dialogo, voltar, 200 if dialogo else 422,
                              erros=erros)
    cad["normalizar"](c)

    chave = cad["chave"](c)
    if not chave:
        erro = ("Informe o CNPJ/CPF do prestador." if papel == "prestador" else
                "Informe o documento do tomador (no exterior sem NIF, o nome e o país).")
        return _form_cadastro(request, cad, c, dialogo, voltar, 200 if dialogo else 422, erros=[erro])
    repetido = next((x for x in cad["listar"]() if x.id != c.id and cad["chave"](x) == chave), None)
    if repetido:
        return _form_cadastro(request, cad, c, dialogo, voltar, 200 if dialogo else 422,
                              erros=[f"Já existe o cadastro {cad['rotulo'](repetido)}: use-o em vez de criar outro."])

    agora = datetime.now()
    if not c.id:
        c.id, c.criado_em = storage.new_id(), agora
    c.atualizado_em = agora
    cad["gravar"](c)

    if dialogo:  # formulário aberto a partir do template ou da emissão: o app.js atualiza o select
        evento = {"cadastro-salvo": {"papel": papel, "id": c.id, "rotulo": cad["rotulo"](c),
                                     "tipo": getattr(c, "tipo_doc", "")}}
        return Response(status_code=204, headers={"HX-Trigger": json.dumps(evento)})
    pendencias = cad["validar"](c)
    # a mudança vale para todos os templates do cadastro: mostra os que ficaram com pendência
    versao = versao_emissao(storage.load_config())
    afetados = [t.nome for t in _usos(cad, storage.list_templates()).get(c.id, []) if erros_template(t, versao)]
    if pendencias or afetados:
        return _form_cadastro(request, cad, c, False, voltar, pendencias=pendencias, afetados=afetados, salvo=True)
    return RedirectResponse(voltar or f"/cadastros/{cad['tipo']}?ok=" + quote(f"{cad['rotulo'](c)} salvo."),
                            status_code=303)


@app.post("/cadastros/{tipo}/{ident}/excluir")
def excluir_cadastro(tipo: str, ident: str):
    cad = _cadastro(tipo)
    c = _obter(cad, ident)
    usos = _usos(cad, storage.list_templates()).get(c.id, [])
    if usos:
        nomes = ", ".join(t.nome for t in usos)
        msg = f"{cad['rotulo'](c)} é usado pelos templates {nomes}. Troque-o nesses templates antes de excluir."
        return RedirectResponse(f"/cadastros/{tipo}?erro=" + quote(msg), status_code=303)
    cad["apagar"](c.id)
    return RedirectResponse(f"/cadastros/{tipo}?ok=" + quote(f"{cad['rotulo'](c)} excluído."), status_code=303)


# --------------------------------------------------------------------------------------
# emissão
# --------------------------------------------------------------------------------------

def _para_emissao(t: Template, prestador_id: str | None, tomador_id: str | None) -> Template:
    """O template com o prestador e o tomador escolhidos na hora de emitir (None = os do template).

    Sem tomador é `tomador_id="sem"` (o FastAPI trata campo de formulário vazio como ausente). Só a emissão usa
    a troca; o template continua apontando para os seus cadastros.
    """
    try:
        if prestador_id is not None and prestador_id != t.prestador_id:
            p = storage.get_prestador(prestador_id)
            t = t.model_copy(update={"prestador_id": p.id, "prestador": p})
        tomador_id = "" if tomador_id == "sem" else tomador_id
        if tomador_id is not None and tomador_id != t.tomador_id:
            to = storage.get_tomador(tomador_id) if tomador_id else None
            t = t.model_copy(update={"tomador_id": tomador_id, "tomador": to})
    except KeyError:
        raise HTTPException(404, "Cadastro não encontrado")
    return t


@app.get("/templates/{template_id}", response_class=HTMLResponse)
def pagina_emissao(request: Request, template_id: str, prestador_id: str | None = None,
                   tomador_id: str | None = None, substituir: str = ""):
    cfg = storage.load_config()
    original = get_template_or_404(template_id)
    q = request.query_params  # valores já digitados, quando a página é recarregada pela troca de cadastro
    digitado = {k: q.get(k, "") for k in ("competencia", "valor", "valor_moeda", "descricao", "subst_c_motivo",
                                          "subst_x_motivo")}
    subst = None
    if substituir:  # F3: o prestador é o do template (mesmo emitente) e o tomador, o da nota original
        subst = _contexto_substituicao(cfg, original, substituir)
        prestador_id = None
        if "original" in subst:
            o = subst["original"]
            if tomador_id is None or "tomador" in subst["travados"]:
                tomador_id = subst["tomador_id"] or "sem"
            padrao = {"competencia": o.competencia.isoformat() if o.competencia else "",
                      "valor": (fmt_money(o.valor)[3:] if o.valor is not None else ""),
                      "valor_moeda": str(subst["e"].valor_moeda or o.valor_moeda or ""), "descricao": o.descricao}
            for k, v in padrao.items():
                if not digitado[k] or (k == "competencia") or (k == "valor" and "valor" in subst["travados"]):
                    digitado[k] = v
    t = _para_emissao(original, prestador_id, tomador_id)
    certs = info_certificados(cfg)
    cert = certificado_do_prestador(certs, t.prestador)
    versao = versao_emissao(cfg)
    return render(request, "emitir.html", cfg=cfg, t=t, original=original, n_dps=proximo_numero(cfg, t),
                  hoje=date.today(), erros=erros_template(t, versao), cert=cert, versao=versao,
                  problema_cert=problema_certificado(certs, t.prestador, cert),
                  prestadores=storage.list_prestadores(), tomadores=storage.list_tomadores(), digitado=digitado,
                  subst=subst, substituir=substituir,
                  emissoes=[e for e in storage.list_emissoes() if e.template_id == t.id][:5], situacoes=situacoes())


def _dados_emissao(cfg: Config, t: Template, competencia: str, valor: str, descricao: str,
                   n_dps: int | None = None, valor_moeda: str = "") -> dps.DadosEmissao:
    versao = versao_emissao(cfg)
    if pendencias := erros_template(t, versao):
        raise dps.DPSError(pendencias)
    erros = []
    try:
        comp = date.fromisoformat(competencia)
    except ValueError:
        comp = None
        erros.append("Informe a data de competência.")
    v = parse_money(valor)
    if v is None:
        erros.append("Informe o valor do serviço.")
    if erros:
        raise dps.DPSError(erros)
    return dps.DadosEmissao(competencia=comp, valor=v, descricao=descricao, serie=cfg.serie,
                            n_dps=n_dps or proximo_numero(cfg, t), ambiente=cfg.ambiente, versao=versao,
                            valor_moeda=parse_money(valor_moeda) if t.exige_com_ext else None)


@app.post("/templates/{template_id}/revisar", response_class=HTMLResponse)
def revisar(request: Request, template_id: str, competencia: str = Form(""), valor: str = Form(""),
            descricao: str = Form(""), valor_moeda: str = Form(""), prestador_id: str | None = Form(None),
            tomador_id: str | None = Form(None), substituir: str = Form(""), subst_c_motivo: str = Form(""),
            subst_x_motivo: str = Form(""), subst_confirma: str = Form("")):
    cfg = storage.load_config()
    t = _para_emissao(get_template_or_404(template_id), prestador_id, tomador_id)
    original = None
    try:
        d = _dados_emissao(cfg, t, competencia, valor, descricao, valor_moeda=valor_moeda)
        if substituir:
            original = _preparar_substituicao(cfg, t, d, substituir, subst_c_motivo, subst_x_motivo, subst_confirma)
        root, ident = dps.montar(t, d)
    except dps.DPSError as exc:
        return render(request, "partials/erro.html", t=t, mensagens=exc.erros, substituir=substituir)
    certs = info_certificados(cfg)
    cert = certificado_do_prestador(certs, t.prestador)
    alertas = [p] if (p := problema_certificado(certs, t.prestador, cert)) else []
    xml = dps.serializar(root).decode()
    return render(request, "partials/revisao.html", cfg=cfg, t=t, d=d, id_dps=ident, xml=xml, alertas=alertas,
                  cert=cert, pode_emitir=not alertas, substituida=original[0] if original else None,
                  substituir=substituir, subst_confirma=subst_confirma)


def _dps_em_outra_versao(cfg: Config, cert, ident: str, versao: str) -> str | None:
    """L7(b): se a última emissão desta numeração (ambiente, emitente, série) foi em outro leiaute, a DPS pode já
    existir na base daquele leiaute (timeout + troca de versão). Devolve a chave da nota existente, se houver.

    A numeração é única para as duas versões e não há fonte sobre E0014 entre endpoints: na dúvida, consulta.
    """
    prefixo = ident[:25]  # "DPS" + cMun + tpInsc + inscrição
    ultima = next((e for e in storage.list_emissoes()
                   if e.ambiente == cfg.ambiente and e.id_dps[:25] == prefixo and int(e.serie) == int(cfg.serie)), None)
    if not ultima or ultima.versao_leiaute == versao:
        return None
    if sefin.base_sefin(cfg.ambiente, ultima.versao_leiaute) == sefin.base_sefin(cfg.ambiente, versao):
        return None  # mesma base: o E0014 da própria emissão cobre
    try:
        with criar_sefin(cert, cfg.ambiente, versao=ultima.versao_leiaute, verificar_tls=cfg.verificar_tls,
                         timeout=30) as cli:
            return cli.consultar_dps(ident)
    except (SefinError, httpx.HTTPError):
        return None  # sem resposta: segue para a emissão normal (o E0014 continua valendo na base atual)


@app.post("/templates/{template_id}/emitir", response_class=HTMLResponse)
def emitir(request: Request, template_id: str, competencia: str = Form(""), valor: str = Form(""),
           descricao: str = Form(""), n_dps: int = Form(...), ambiente: str = Form(...),
           versao: str = Form(""), valor_moeda: str = Form(""), prestador_id: str | None = Form(None),
           tomador_id: str | None = Form(None), substituir: str = Form(""), subst_c_motivo: str = Form(""),
           subst_x_motivo: str = Form(""), subst_confirma: str = Form("")):
    cfg = storage.load_config()
    original = get_template_or_404(template_id)
    t = _para_emissao(original, prestador_id, tomador_id)
    if ambiente != cfg.ambiente:
        return render(request, "partials/erro.html",
                      mensagens=["O ambiente mudou desde a revisão. Revise a emissão novamente."])
    if versao != versao_emissao(cfg):  # L7(a): a mesma DPS não pode ir a um endpoint diferente do revisado
        return render(request, "partials/erro.html",
                      mensagens=["O leiaute mudou desde a revisão. Revise a emissão novamente."])
    try:
        certs = info_certificados(cfg)
        info = certificado_do_prestador(certs, t.prestador)
        if not (info and info["ok"]):
            raise CertificadoError(problema_certificado(certs, t.prestador, info))
        cert = abrir_certificado(cfg, info["id"])
        d = _dados_emissao(cfg, t, competencia, valor, descricao, n_dps=n_dps, valor_moeda=valor_moeda)
        substituida, nota_original = None, None
        if substituir:  # F3: revalida tudo no servidor (o formulário pode ter sido alterado)
            substituida, nota_original = _preparar_substituicao(cfg, t, d, substituir, subst_c_motivo,
                                                                subst_x_motivo, subst_confirma)
        root, ident = dps.montar(t, d)
        assinado = cert.assinar(root, ident)
        dps.validar_xsd(assinado, d.versao)
        xml = dps.serializar(assinado)
    except (dps.DPSError, CertificadoError) as exc:
        return render(request, "partials/erro.html", t=t, mensagens=getattr(exc, "erros", [str(exc)]),
                      substituir=substituir)

    chave_num = Config.chave_numeracao(cfg.ambiente, doc_norm(t.prestador.documento), cfg.serie)
    try:
        with _emissao_em_andamento(), criar_sefin(cert, cfg.ambiente, versao=d.versao,
                                                  verificar_tls=cfg.verificar_tls) as cli:
            if existente := _dps_em_outra_versao(cfg, cert, ident, d.versao):  # L7(b)
                _avancar_numeracao(chave_num, n_dps)
                return render(request, "partials/duplicada.html", t=t, n_dps=n_dps, chave=existente, mensagens=[
                    "Esta DPS já gerou uma nota no leiaute anterior. A numeração avançou; revise e emita de novo "
                    "se ainda precisar de uma nota nova."])
            try:
                res = cli.emitir(xml)
            except SefinError as exc:
                if "E0014" in exc.codigos:  # DPS já usada: talvez uma emissão anterior sem resposta
                    _avancar_numeracao(chave_num, n_dps)
                    existente = None
                    try:
                        existente = cli.consultar_dps(ident)
                    except (SefinError, httpx.HTTPError):
                        pass
                    # substituta cuja resposta se perdeu: registra como se a resposta tivesse chegado (F3, passo 6)
                    res = _substituta_recuperada(cli, existente, ident, substituida) if substituida else None
                    if res is None:
                        return render(request, "partials/duplicada.html", t=t, n_dps=n_dps, chave=existente,
                                      mensagens=exc.mensagens, substituir=substituir)
                else:
                    raise
    except SefinError as exc:
        textos = eventos.explicar_substituicao(exc.codigos, nota_original.versao) if nota_original else []
        return render(request, "partials/erro.html", t=t, titulo="A Sefin rejeitou a DPS", substituir=substituir,
                      mensagens=textos + dps.explicar_rejeicao(exc.codigos, cfg.ambiente, d.versao) + exc.mensagens)
    except httpx.TimeoutException:
        return render(request, "partials/erro.html", t=t, titulo="Sem resposta da Sefin", mensagens=[
            "A requisição expirou e não sabemos se a nota foi gerada.",
            f"Tente emitir de novo: a mesma numeração (DPS nº {n_dps}) será usada, então a Sefin "
            "recusará uma duplicata (E0014) e mostraremos a nota existente.",
        ])
    except httpx.HTTPError as exc:
        dica = " Se for erro de certificado TLS do servidor, veja Configurações." if "CERTIFICATE" in str(exc).upper() else ""
        return render(request, "partials/erro.html", t=t, titulo="Falha de conexão com a Sefin",
                      mensagens=[f"{type(exc).__name__}: {exc}.{dica}"])

    _avancar_numeracao(chave_num, n_dps)
    numero_nfse = ""
    if res.nfse_xml:
        from lxml import etree
        found = etree.fromstring(res.nfse_xml).xpath("//*[local-name()='nNFSe']/text()")
        numero_nfse = found[0] if found else ""
    emissao = storage.find_emissao(res.chave_acesso)  # R-CHV-3: substituta recuperada já registrada
    if not emissao:
        emissao = storage.save_emissao(
            Emissao(chave_acesso=res.chave_acesso, numero_nfse=numero_nfse, id_dps=ident, serie=cfg.serie,
                    n_dps=n_dps, ambiente=cfg.ambiente, template_id=t.id, template_nome=t.nome,
                    prestador_id=t.prestador_id, tomador_id=t.tomador_id,
                    tomador=t.tomador.nome if t.tomador else "", valor=str(d.valor),
                    valor_moeda=str(d.valor_moeda) if d.valor_moeda else "",
                    moeda=dominios.MOEDAS.get(t.com_ext.tp_moeda, (t.com_ext.tp_moeda,))[0] if d.valor_moeda else "",
                    competencia=d.competencia.isoformat(), versao_leiaute=d.versao,
                    chave_substituida=substituida.chave_acesso if substituida else ""),
            xml, res.nfse_xml, res.resposta,
        )
    if substituida:
        registrar_substituicao(cfg, substituida, emissao.chave_acesso)  # R-SUB-8
    if res.nfse_xml:
        try:  # o PDF é um extra: falha aqui não pode esconder que a nota foi emitida
            (storage.DATA_DIR / emissao.pasta / "danfse.pdf").write_bytes(danfse.gerar(res.nfse_xml))
        except Exception:  # noqa: BLE001
            pass
    original.ultimo_valor = str(d.valor)
    if d.valor_moeda:
        original.ultimo_valor_moeda = str(d.valor_moeda)
    original.atualizado_em = datetime.now()
    storage.save_template(original)
    return render(request, "partials/sucesso.html", cfg=cfg, t=t, e=emissao, alertas=res.alertas,
                  substituida=substituida)


def _substituta_recuperada(cli: SefinClient, chave: str | None, ident: str,
                           substituida: Emissao) -> sefin.ResultadoEmissao | None:
    """E0014 em modo substituição: se a DPS já gerou a substituta desta nota, devolve o resultado como se a resposta
    da emissão tivesse chegado (senão None, e vale a tela de DPS já usada)."""
    if not chave:
        return None
    try:
        nfse = cli.consultar_nfse(chave)
    except (SefinError, httpx.HTTPError):
        return None
    if doc_norm(dps.ch_substda(nfse)) != doc_norm(substituida.chave_acesso):
        return None
    return sefin.ResultadoEmissao(chave_acesso=chave, id_dps=ident, nfse_xml=nfse, alertas=[
        "Esta substituta já tinha sido gerada numa tentativa anterior (E0014): a nota foi registrada agora."])


@app.get("/cotacao")
def cotacao(moeda: str, data: str):
    """PTAX de venda (fechamento) do último dia útil até `data`, para converter o valor em R$."""
    iso = dominios.MOEDAS.get(moeda, (None,))[0]
    if not iso:
        return {"erro": "Moeda sem cotação PTAX disponível; informe o valor em R$ manualmente."}
    try:
        c = ptax.cotacao(iso, date.fromisoformat(data))
    except ValueError:
        return {"erro": "Data inválida."}
    except (httpx.HTTPError, ptax.PTAXError) as exc:
        return {"erro": f"Não consegui consultar a PTAX: {exc}"}
    return {"moeda": iso, "taxa": str(c.venda), "data": c.data.isoformat(), "data_br": c.data.strftime("%d/%m/%Y")}


# --------------------------------------------------------------------------------------
# histórico e arquivos
# --------------------------------------------------------------------------------------

def _data(texto: str) -> date | None:
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


def _proxima_dps(cfg: Config, emissoes: list[Emissao]) -> dict | None:
    """Próximo nº da DPS do prestador da última nota no ambiente atual (ou do primeiro cadastrado)."""
    prestadores = {p.id: p for p in storage.list_prestadores() if doc_norm(p.documento)}
    if not prestadores:
        return None
    ultima = next((e.prestador_id for e in emissoes if e.ambiente == cfg.ambiente and e.prestador_id in prestadores),
                  None)
    p = prestadores[ultima] if ultima else next(iter(prestadores.values()))
    return {"prestador": p, "outros": len(prestadores) - 1, **_numeracao(cfg, doc_norm(p.documento))}


# --------------------------------------------------------------------------------------
# eventos da nota: situação (docs/eventos/plano.md, F1)
# --------------------------------------------------------------------------------------

PLANO_B = ("101101", "105102", "101103", "105104", "105105", "305101")  # tipos consultados na Sefin, um a um
NOTA_RECENTE = timedelta(days=30)  # o ADN pode ainda não ter os eventos de uma nota nova (dúvida 11.6)


def certificado_para_evento(certs: list[dict], doc: str) -> dict | None:
    """D4: o certificado do documento exato (não vencido, de validade mais longa); na falta, um da mesma raiz de
    CNPJ (8 primeiros caracteres). Não use `problema_certificado`, que é regra da emissão (E0718)."""
    validos = [c for c in certs if c["ok"] and not c["vencido"] and c["documento"]]
    candidatos = [c for c in validos if c["documento"] == doc]
    if not candidatos and len(doc) == 14:
        candidatos = [c for c in validos if len(c["documento"]) == 14 and c["documento"][:8] == doc[:8]]
    return max(candidatos, key=lambda c: c["validade"], default=None)


def situacoes() -> dict[str, eventos.Situacao]:
    """Situação de cada nota com eventos conhecidos, numa leitura do índice (sem abrir .pfx nem a rede)."""
    return {chave: eventos.situacao([eventos.EventoLido.from_dict(d) for d in item.get("eventos", [])])
            for chave, item in storage.indice_eventos().items()}


def _guardar_evento(chave: str, xml: bytes) -> None:
    try:
        storage.salvar_evento(chave, xml)
    except (eventos.EventoError, ValueError) as exc:  # um evento ilegível não impede guardar os outros
        log.warning("evento da nota %s ignorado: %s", chave, exc)


def atualizar_eventos(cfg: Config, e: Emissao) -> list[eventos.EventoLido]:
    """Busca os eventos da nota no ADN e, se ele falhar (ou estiver atrasado numa nota recente), na Sefin, tipo a
    tipo (plano B). Usa o ambiente e a versão da nota (D3) e o certificado do documento da chave (D4)."""
    chave = e.chave_acesso
    doc = documento_da_chave(chave)
    info = certificado_para_evento(info_certificados(cfg), doc)
    if not info:
        raise CertificadoError(f"Adicione o certificado de {fmt_doc(doc)} em Configurações para consultar esta nota.")
    cert = abrir_certificado(cfg, info["id"])
    antes = {ev.id for ev in storage.eventos_de(chave)}
    tipos_b: tuple[str, ...] = ()
    try:
        with criar_adn(cert, e.ambiente, verificar_tls=cfg.verificar_tls, timeout=30) as cli:
            docs = cli.eventos_da_nota(chave)
        for d in docs:
            _guardar_evento(chave, d.xml)
        if not docs and datetime.now() - e.emitida_em < NOTA_RECENTE:
            tipos_b = ("101101", "105102")
    except (adn.AdnError, httpx.HTTPError) as exc:  # inclui E2241 (o ADN não reconhece o certificado)
        log.info("ADN indisponível para a nota %s (%s): plano B na Sefin", chave, exc)
        tipos_b = PLANO_B
    if tipos_b:
        versao = "1.02" if e.ambiente == "2" else e.versao_leiaute  # a restrita só aceita 1.02 (base única)
        with criar_sefin(cert, e.ambiente, versao=versao, verificar_tls=cfg.verificar_tls, timeout=30) as cli:
            for tipo in tipos_b:
                if xml := cli.consultar_evento(chave, tipo):
                    _guardar_evento(chave, xml)
    storage.marcar_atualizado(chave)
    depois = storage.eventos_de(chave)
    if {ev.id for ev in depois} != antes:
        storage.invalidar_danfse(e)  # a marca d'água pode ter mudado
    return depois


def _emissao_ou_404(chave: str) -> Emissao:
    e = storage.find_emissao(chave) or storage.find_emissao(doc_norm(chave))
    if not e:
        raise HTTPException(404, "Nota não encontrada.")
    return e


def _detalhes(request: Request, e: Emissao, **ctx: Any) -> HTMLResponse:
    evs = storage.eventos_de(e.chave_acesso)
    s = eventos.situacao(evs)
    item = storage.indice_eventos().get(e.chave_acesso, {})
    substituta = storage.find_emissao(s.ch_substituta) if s.ch_substituta else None
    original = storage.find_emissao(e.chave_substituida) if e.chave_substituida else None
    return render(request, "partials/nota_detalhes.html", e=e, eventos=evs, situacao=s,
                  atualizado_em=item.get("atualizado_em", ""), substituta=substituta, original=original,
                  acoes=acoes_da_nota(storage.load_config(), e, s), **ctx)


# --------------------------------------------------------------------------------------
# cancelamento e análise fiscal (docs/eventos/plano.md, F2)
# --------------------------------------------------------------------------------------

ATUALIZAR_ANTES = timedelta(minutes=10)  # R-CAN-3: eventos consultados há mais tempo são atualizados antes do pedido
EVENTO_JA_EXISTE = {"E0840", "E0848", "E0802"}  # R-CAN-6: confira na Sefin, nunca pelo texto da mensagem


class EnvioIncerto(Exception):
    """O pedido pode ter chegado à Sefin, mas não houve resposta e o evento não foi encontrado (R-CAN-6)."""


def _versao_evento(e: Emissao) -> str:
    return "1.02" if e.ambiente == "2" else e.versao_leiaute  # R-PED-1: a restrita só aceita pedido 1.02


def permissao_evento(e: Emissao, tipo: str, s: eventos.Situacao) -> tuple[bool, str]:
    """Se a nota admite o pedido pelos eventos conhecidos (R-CAN-2/4, R-ANA-1) e pela liberação em Produção (D8)."""
    if e.ambiente == "1" and not eventos.liberado_em_producao(tipo):
        return False, eventos.bloqueio_producao(tipo)
    return (eventos.pode_cancelar if tipo == "101101" else eventos.pode_pedir_analise)(s)


def acoes_da_nota(cfg: Config, e: Emissao, s: eventos.Situacao) -> dict:
    """Botões do diálogo da nota: cancelar (habilitado ou com o motivo) e, quando o cancelamento direto está
    bloqueado por algo que ainda permite, a análise fiscal (R-ANA-2)."""
    doc = documento_da_chave(e.chave_acesso)
    cert = certificado_para_evento(info_certificados(cfg), doc) if doc else None
    cancelar, analise = permissao_evento(e, "101101", s), permissao_evento(e, "101103", s)
    return {
        "mostrar": s.estado not in ("cancelada", "substituida"),
        "cancelar": cancelar,
        "analise": not cancelar[0] and analise[0],
        "sem_certificado": "" if cert else (f"Adicione o certificado de {fmt_doc(doc)} em Configurações para "
                                            "registrar eventos desta nota."),
        "substituir": permissao_substituir(cfg, e, s),
    }


def _evento_registrado(e: Emissao, tipo: str, xml: bytes | None, c_motivo: str = "",
                       x_motivo: str = "") -> eventos.EventoLido:
    """R-CAN-7: grava o evento devolvido e apaga o DANFSe guardado. Sem XML legível, registra um provisório
    (R-SIT-5), trocado pelo real na próxima atualização."""
    ev = None
    if xml:
        try:
            ev = storage.salvar_evento(e.chave_acesso, xml)
        except (eventos.EventoError, ValueError) as exc:
            log.warning("evento aceito pela Sefin, mas ilegível (%s): registrando provisório", exc)
    if ev is None:
        ev = storage.registrar_provisorio(e.chave_acesso, tipo, c_motivo=c_motivo,
                                          x_motivo=eventos.normalizar_motivo(x_motivo) if x_motivo else "")
    storage.invalidar_danfse(e)
    return ev


def _evento_existente(cli: SefinClient, chave: str, tipo: str) -> bytes | None:
    try:
        return cli.consultar_evento(chave, tipo, 1)
    except (SefinError, httpx.HTTPError) as exc:
        log.info("não consegui conferir o evento %s da nota %s: %s", tipo, chave, exc)
        return None


def registrar_evento_da_nota(cfg: Config, e: Emissao, tipo: str, c_motivo: str, x_motivo: str) -> eventos.EventoLido:
    """Cancelamento (101101) ou análise fiscal (101103) de uma nota, na Sefin que a gerou (D3), com o certificado
    do documento da chave (D4). Levanta EventoError (recusa local), CertificadoError, SefinError ou EnvioIncerto."""
    chave = e.chave_acesso
    ok, motivo = permissao_evento(e, tipo, eventos.situacao(storage.eventos_de(chave)))
    if not ok:
        raise eventos.EventoError([motivo])
    doc = documento_da_chave(chave)
    info = certificado_para_evento(info_certificados(cfg), doc)
    if not info:
        raise CertificadoError(f"Adicione o certificado de {fmt_doc(doc)} em Configurações para registrar eventos "
                               "desta nota.")
    versao = _versao_evento(e)
    root, ident = eventos.montar_pedido(chave, tipo, doc, e.ambiente, c_motivo, x_motivo, versao=versao)
    cert = abrir_certificado(cfg, info["id"])
    xml = dps.serializar(cert.assinar(root, ident))
    storage.salvar_pedido(chave, ident, xml)
    with criar_sefin(cert, e.ambiente, versao=versao, verificar_tls=cfg.verificar_tls) as cli:
        try:
            res = cli.registrar_evento(chave, xml)
        except httpx.HTTPError as exc:  # R-CAN-6: o pedido pode ter chegado; confira antes de oferecer outra tentativa
            log.info("sem resposta da Sefin ao pedido %s: %s", ident, exc)
            if existente := _evento_existente(cli, chave, tipo):
                return _evento_registrado(e, tipo, existente)
            raise EnvioIncerto(f"Não houve resposta da Sefin ({type(exc).__name__}) e o evento não foi encontrado. "
                               "Tente de novo: se a Sefin já tiver registrado, o app reconhece.") from exc
        except SefinError as exc:
            if exc.codigos & EVENTO_JA_EXISTE and (existente := _evento_existente(cli, chave, tipo)):
                return _evento_registrado(e, tipo, existente)
            raise
    return _evento_registrado(e, tipo, res.evento_xml, c_motivo, x_motivo)


def _desatualizado(atualizado_em: str) -> bool:
    try:
        quando = datetime.fromisoformat(atualizado_em)
    except ValueError:
        return True
    if quando.tzinfo is None:
        quando = quando.astimezone()
    return datetime.now(timezone.utc) - quando > ATUALIZAR_ANTES


def _form_evento(request: Request, e: Emissao, tipo: str, **ctx: Any) -> HTMLResponse:
    s = eventos.situacao(storage.eventos_de(e.chave_acesso))
    permitido, bloqueio = permissao_evento(e, tipo, s)
    return render(request, "partials/nota_evento.html", e=e, tipo=tipo, situacao=s, permitido=permitido,
                  bloqueio=bloqueio, motivos=eventos.MOTIVOS, **ctx)


@app.get("/emissoes/{chave}/cancelar", response_class=HTMLResponse)
def nota_cancelar_form(request: Request, chave: str, tipo: str = "101101", c_motivo: str = "", x_motivo: str = ""):
    if tipo not in eventos.PEDIDOS:
        raise HTTPException(404)
    e = _emissao_ou_404(chave)
    aviso, atualizou = "", False
    if _desatualizado(storage.indice_eventos().get(e.chave_acesso, {}).get("atualizado_em", "")):  # R-CAN-3
        try:
            with _emissao_em_andamento():
                atualizar_eventos(storage.load_config(), e)
            atualizou = True
        except (CertificadoError, SefinError, httpx.HTTPError) as exc:
            log.info("situação da nota %s não atualizada antes do pedido: %s", e.chave_acesso, exc)
            aviso = ("Não consegui conferir a situação da nota agora; ela pode estar desatualizada. A Sefin confere "
                     "de novo ao receber o pedido.")
    resp = _form_evento(request, e, tipo, aviso=aviso, c_motivo=c_motivo, x_motivo=x_motivo)
    if atualizou:
        resp.headers["HX-Trigger"] = json.dumps({"nota-atualizada": {"chave": e.chave_acesso}})
    return resp


@app.post("/emissoes/{chave}/cancelar", response_class=HTMLResponse)
def nota_cancelar(request: Request, chave: str, tipo: str = Form("101101"), c_motivo: str = Form(""),
                  x_motivo: str = Form("")):
    if tipo not in eventos.PEDIDOS:
        raise HTTPException(400)
    e = _emissao_ou_404(chave)
    cfg = storage.load_config()
    digitado = {"c_motivo": c_motivo, "x_motivo": x_motivo}
    with _emissao_em_andamento():  # D6
        try:
            ev = registrar_evento_da_nota(cfg, e, tipo, c_motivo, x_motivo)
        except eventos.EventoError as exc:
            return _form_evento(request, e, tipo, erros=exc.erros, titulo_erro="Confira o pedido", **digitado)
        except CertificadoError as exc:
            return _form_evento(request, e, tipo, erros=[str(exc)], titulo_erro="Certificado", **digitado)
        except EnvioIncerto as exc:
            return _form_evento(request, e, tipo, erros=[str(exc)], incerto=True,
                                titulo_erro="Não sei se a Sefin recebeu o pedido", **digitado)
        except SefinError as exc:
            codigos = exc.codigos
            textos = eventos.explicar(codigos, documento_da_chave(e.chave_acesso))
            if codigos & EVENTO_JA_EXISTE:  # R-CAN-6: o evento não é deste tipo; descubra qual é
                try:
                    atualizar_eventos(cfg, e)
                    _, motivo = permissao_evento(e, tipo, eventos.situacao(storage.eventos_de(e.chave_acesso)))
                    if motivo:
                        textos.append(motivo)
                except (CertificadoError, SefinError, httpx.HTTPError) as erro:
                    log.info("situação não atualizada depois da recusa: %s", erro)
            analise = tipo == "101101" and bool(codigos & eventos.ANALISE_COMO_SAIDA)
            if analise and e.ambiente == "1" and not eventos.liberado_em_producao("101103"):
                textos.append(eventos.bloqueio_producao("101103") + " Até lá, peça na prefeitura.")
                analise = False
            return _form_evento(request, e, tipo, erros=textos + [f"Sefin: {m}" for m in exc.mensagens],
                                titulo_erro="A Sefin recusou o pedido", oferecer_analise=analise, **digitado)
    if tipo == "101101":
        ok = "Nota cancelada."
    else:
        ok = "Pedido de cancelamento por análise fiscal enviado. A prefeitura decide; até lá a nota continua válida."
    if ev.provisorio:
        ok += " A Sefin aceitou o pedido; o registro completo aparece na próxima atualização da situação."
    resp = _detalhes(request, e, ok=ok)
    resp.headers["HX-Trigger"] = json.dumps({"nota-atualizada": {"chave": e.chave_acesso}})
    return resp


@app.get("/emissoes/{chave}/detalhes", response_class=HTMLResponse)
def nota_detalhes(request: Request, chave: str):
    return _detalhes(request, _emissao_ou_404(chave))


@app.post("/emissoes/{chave}/eventos/atualizar", response_class=HTMLResponse)
def nota_atualizar(request: Request, chave: str):
    e = _emissao_ou_404(chave)
    cfg = storage.load_config()
    try:
        with _emissao_em_andamento():
            atualizar_eventos(cfg, e)
    except CertificadoError as exc:
        return _detalhes(request, e, erro=str(exc))
    except SefinError as exc:
        return _detalhes(request, e, erro="A Sefin recusou a consulta: " + "; ".join(exc.mensagens))
    except httpx.HTTPError as exc:
        return _detalhes(request, e, erro=f"Sem conexão com a Sefin e o Ambiente Nacional ({type(exc).__name__}). "
                                          "Tente de novo em instantes.")
    resp = _detalhes(request, e, ok="Situação atualizada.")
    resp.headers["HX-Trigger"] = json.dumps({"nota-atualizada": {"chave": e.chave_acesso}})
    return resp


@app.get("/emissoes/{chave}/eventos/{arquivo}")
def baixar_evento(chave: str, arquivo: str):
    e = _emissao_ou_404(chave)
    ev = next((x for x in storage.eventos_de(e.chave_acesso)
               if not x.provisorio and x.arquivo and Path(x.arquivo).name == arquivo), None)
    if not ev:
        raise HTTPException(404)
    path = (storage.DATA_DIR / ev.arquivo).resolve()
    if storage.DATA_DIR not in path.parents or not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="application/xml", filename=f"evento-{arquivo}")


# --------------------------------------------------------------------------------------
# substituição (docs/eventos/plano.md, F3): uma DPS nova com o grupo subst; a Sefin gera o 105102
# --------------------------------------------------------------------------------------

ESPERAS_EVENTO_SUBST = (5, 20, 60)  # segundos antes de cada busca do 105102 real, depois da substituição (R-SUB-8)


def permissao_substituir(cfg: Config, e: Emissao, s: eventos.Situacao) -> tuple[bool, str]:
    """Se a nota pode ser substituída agora: modo de emergência (R-SUB-10), D8, eventos (R-SUB-4) e ambiente."""
    if versao_emissao(cfg) == "1.01":
        return False, "Substituição indisponível no modo de emergência do leiaute 1.01."
    if e.ambiente == "1" and not eventos.liberado_em_producao("substituicao"):
        return False, eventos.bloqueio_producao("substituicao")
    ok, motivo = eventos.pode_substituir(s)
    if not ok:
        return False, motivo
    if cfg.ambiente != e.ambiente:
        nome = "Produção" if e.ambiente == "1" else "Produção restrita"
        return False, f"Esta nota é de {nome}; mude o ambiente em Configurações para substituí-la."
    return True, ""


def nfse_original(cfg: Config, e: Emissao) -> bytes:
    """XML da nota a substituir: o guardado na pasta da nota ou, se faltar, baixado pela chave (e guardado)."""
    if e.pasta and (arquivo := storage.DATA_DIR / e.pasta / "nfse.xml").exists():
        return arquivo.read_bytes()
    baixar = baixar_xml(cfg)
    if not baixar:
        raise CertificadoError("Adicione um certificado em Configurações para baixar o XML da nota original.")
    xml = baixar(e.chave_acesso)
    storage.guardar_nfse_xml(e, xml)
    return xml


def _original(cfg: Config, e: Emissao) -> dps.NotaOriginal:
    try:
        return dps.ler_original(nfse_original(cfg, e))
    except (CertificadoError, SefinError, httpx.HTTPError, RuntimeError) as exc:
        raise dps.DPSError([f"Não consegui obter o XML da nota original: {exc}"]) from exc


def template_da_substituicao(e: Emissao) -> Template | None:
    """O template que emitiu a nota, se ainda existe e é do mesmo emitente (documento da chave)."""
    if not e.template_id:
        return None
    try:
        t = storage.get_template(e.template_id)
    except KeyError:
        return None
    return t if t.prestador and doc_norm(t.prestador.documento) == documento_da_chave(e.chave_acesso) else None


def _tomador_da_original(e: Emissao, o: dps.NotaOriginal) -> str:
    """Cadastro do tomador da nota original ("" = sem tomador): o usado na emissão, se ainda é o mesmo; senão o
    cadastro com a mesma chave, criado a partir do XML se não houver (como o importador)."""
    if not o.tomador or not o.tomador.tipo_doc:
        return ""
    chave = storage.chave_tomador(o.tomador)
    if e.tomador_id:
        try:
            atual = storage.get_tomador(e.tomador_id)
            if storage.chave_tomador(atual) == chave:
                return atual.id
        except KeyError:
            pass
    tomador, _, _ = storage.vincular_tomador(o.tomador)
    return tomador.id


def _contexto_substituicao(cfg: Config, t: Template, chave: str) -> dict:
    """Dados da página de emissão em modo substituição. Com `bloqueio`, a página mostra o motivo e não o formulário."""
    e = _emissao_ou_404(chave)
    ctx: dict[str, Any] = {"e": e, "motivos": dps.MOTIVOS_SUBST}
    ok, motivo = permissao_substituir(cfg, e, eventos.situacao(storage.eventos_de(e.chave_acesso)))
    if not ok:
        return {**ctx, "bloqueio": motivo}
    try:
        o = _original(cfg, e)
    except dps.DPSError as exc:
        return {**ctx, "bloqueio": exc.erros[0]}
    codigo, travados = dps.travas_substituicao(o, t.prestador.op_simp_nac if t.prestador else "")
    return {**ctx, "original": o, "codigo": codigo, "travados": travados, "tomador_id": _tomador_da_original(e, o),
            "simples_mudou": bool(t.prestador) and o.op_simp_nac != t.prestador.op_simp_nac}


def _preparar_substituicao(cfg: Config, t: Template, d: dps.DadosEmissao, chave: str, c_motivo: str,
                           x_motivo: str, confirma: str) -> tuple[Emissao, dps.NotaOriginal]:
    """Revalida no servidor (não confia no formulário) e põe o grupo subst em `d`. Levanta DPSError."""
    e = storage.find_emissao(chave) or storage.find_emissao(doc_norm(chave))
    if not e:
        raise dps.DPSError(["A nota a substituir não está no histórico deste app."])
    ok, motivo = permissao_substituir(cfg, e, eventos.situacao(storage.eventos_de(e.chave_acesso)))
    if not ok:
        raise dps.DPSError([motivo])
    o = _original(cfg, e)
    d.subst = dps.Substituicao(chave=e.chave_acesso, c_motivo=c_motivo, x_motivo=x_motivo)
    dps.validar_substituicao(o, t, d, confirmou_simples=confirma == "1")
    return e, o


def _em_segundo_plano(fn) -> None:
    threading.Thread(target=fn, daemon=True).start()


def _buscar_evento_substituicao(cfg: Config, original: Emissao) -> None:
    """R-SUB-8: tenta trocar o 105102 provisório pelo evento real, na Sefin da nota original (D3)."""
    import time
    info = certificado_para_evento(info_certificados(cfg), documento_da_chave(original.chave_acesso))
    if not info:
        return
    for espera in ESPERAS_EVENTO_SUBST:
        time.sleep(espera)
        try:
            cert = abrir_certificado(cfg, info["id"])
            with criar_sefin(cert, original.ambiente, versao=_versao_evento(original),
                             verificar_tls=cfg.verificar_tls, timeout=30) as cli:
                if xml := cli.consultar_evento(original.chave_acesso, "105102"):
                    _guardar_evento(original.chave_acesso, xml)
                    storage.invalidar_danfse(original)
                    return
        except (CertificadoError, SefinError, httpx.HTTPError) as exc:
            log.info("105102 da nota %s ainda não disponível: %s", original.chave_acesso, exc)


def registrar_substituicao(cfg: Config, original: Emissao, nova: str) -> None:
    """R-SUB-8: a original fica substituída (provisório até ler o 105102 real) e perde o DANFSe guardado."""
    storage.registrar_provisorio(original.chave_acesso, "105102", ch_substituta=nova)
    storage.invalidar_danfse(original)
    _em_segundo_plano(lambda: _buscar_evento_substituicao(cfg, original))


@app.get("/emissoes/{chave}/substituir", response_class=HTMLResponse)
def nota_substituir(request: Request, chave: str):
    e = _emissao_ou_404(chave)
    cfg = storage.load_config()
    ok, motivo = permissao_substituir(cfg, e, eventos.situacao(storage.eventos_de(e.chave_acesso)))
    if not ok:
        return _detalhes(request, e, erro=motivo, erro_titulo="Não é possível substituir")
    if t := template_da_substituicao(e):
        return hx_redirect(f"/templates/{t.id}?substituir={e.chave_acesso}")
    return render(request, "partials/nota_substituir_template.html", e=e)


@app.post("/emissoes/{chave}/substituir/template", response_class=HTMLResponse)
def nota_substituir_template(request: Request, chave: str):
    """Sem o template que emitiu a nota: cria um a partir do XML dela (como o importador) e segue para a emissão."""
    e = _emissao_ou_404(chave)
    cfg = storage.load_config()
    try:
        xml = nfse_original(cfg, e)
        t = importers.criar_template(importers.nfse_xml.parse(xml), f"NFS-e {e.numero_nfse or e.chave_acesso}")
    except (CertificadoError, SefinError, httpx.HTTPError, RuntimeError, importers.nfse_xml.XMLImportError) as exc:
        return render(request, "partials/nota_substituir_template.html", e=e, erro=str(exc))
    return hx_redirect(f"/templates/{t.id}?substituir={e.chave_acesso}")


def _historico(request: Request, periodo: str = "ano", de: str = "", ate: str = "", **ctx: Any) -> HTMLResponse:
    cfg = storage.load_config()
    emissoes = storage.list_emissoes()
    sits = situacoes()
    resumo = estatisticas.resumir(emissoes, periodo, de=_data(de), ate=_data(ate),
                                  situacoes={k: v.estado for k, v in sits.items()})
    return render(request, "historico.html", cfg=cfg, emissoes=emissoes, resumo=resumo, situacoes=sits,
                  periodos=estatisticas.PERIODOS, proxima=_proxima_dps(cfg, emissoes), **ctx)


@app.get("/historico", response_class=HTMLResponse)
def historico(request: Request, periodo: str = "ano", de: str = "", ate: str = ""):
    return _historico(request, periodo, de, ate)


@app.get("/emissoes/{chave}/{arquivo}")
def baixar_arquivo(chave: str, arquivo: str, download: int = 0):
    e = storage.find_emissao(chave)
    if not e or arquivo not in ("nfse.xml", "dps.xml", "danfse.pdf"):
        raise HTTPException(404)
    pasta = (storage.DATA_DIR / e.pasta).resolve()
    if storage.DATA_DIR not in pasta.parents:
        raise HTTPException(404)
    path = pasta / arquivo
    if arquivo == "danfse.pdf":
        xml = pasta / "nfse.xml"
        if not path.exists() and xml.exists():  # apagado quando a situação muda (storage.invalidar_danfse)
            estado = eventos.situacao(storage.eventos_de(e.chave_acesso)).estado
            path.write_bytes(danfse.gerar(xml.read_bytes(), situacao=estado if estado in danfse.MARCAS else None))
        nome = f"NFS-e {e.numero_nfse or chave} - {e.tomador or e.template_nome}.pdf".replace("/", "-")
        if not path.exists():
            raise HTTPException(404, "XML da NFS-e não disponível para gerar o PDF.")
        return FileResponse(path, media_type="application/pdf", filename=nome,
                            content_disposition_type="attachment" if download else "inline")
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="application/xml", filename=f"{arquivo[:-4]}-{chave}.xml")


@app.post("/danfse")
async def danfse_de_xml(request: Request, arquivo: UploadFile):
    """Gera o DANFSe (PDF) de qualquer XML de NFS-e do padrão nacional."""
    data = await arquivo.read()
    try:
        pdf = danfse.gerar(data)
    except Exception:  # noqa: BLE001
        return _historico(request, status_code=422,
                          erro="Não consegui gerar o PDF: o arquivo não parece ser o XML de uma NFS-e do padrão nacional.")
    nome = (arquivo.filename or "nfse").rsplit(".", 1)[0] + ".pdf"
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{nome}"'})


# --------------------------------------------------------------------------------------
# configurações
# --------------------------------------------------------------------------------------

def _numeracao(cfg: Config, doc: str) -> dict:
    chave = Config.chave_numeracao(cfg.ambiente, doc, cfg.serie)
    ultimo = cfg.numeracao.get(chave, 0)
    return {"chave": chave, "doc": doc, "ultimo": ultimo, "proximo": ultimo + 1}


def _estado_certificado(c: dict) -> str:
    if not c["ok"]:
        return "erro"
    return "vencido" if c["vencido"] else ("vencendo" if c["vence_em_breve"] else "valido")


def _pagina_config(request: Request, cfg: Config | None = None, **ctx):
    cfg = cfg or storage.load_config()
    certs = info_certificados(cfg)
    prestadores = storage.list_prestadores()
    usos: dict[str, list[str]] = {}  # id do certificado → prestadores que o usam
    for p in prestadores:
        if c := certificado_do_prestador(certs, p):
            usos.setdefault(c["id"], []).append(p.nome or fmt_doc(p.documento))
    ordem = {"erro": 0, "vencido": 1, "vencendo": 2, "valido": 3}
    linhas = []  # um certificado por linha, com a numeração da DPS do CNPJ/CPF dele
    for c in certs:
        estado = _estado_certificado(c)
        linhas.append({**c, "estado": estado, "usos": usos.get(c["id"], []),
                       "numeracao": _numeracao(cfg, c["documento"]) if c["documento"] else None})
    linhas.sort(key=lambda c: (ordem[c["estado"]], strip_accents(c.get("titular") or c["arquivo"]).casefold()))
    # prestadores sem certificado também têm numeração (ajustável antes de adicionar o certificado)
    docs_cert = {c["documento"] for c in certs if c["documento"]}
    sem_cert = []
    for p in prestadores:
        d = doc_norm(p.documento)
        if d and d not in docs_cert and d not in {n["doc"] for n in sem_cert}:
            sem_cert.append({**_numeracao(cfg, d), "nome": p.nome})
    chaves = {c["numeracao"]["chave"] for c in linhas if c["numeracao"]} | {n["chave"] for n in sem_cert}
    outros = sorted((k, v) for k, v in cfg.numeracao.items() if k not in chaves)
    return render(request, "config.html", cfg=cfg, linhas=linhas, sem_cert=sem_cert, numeracao_outros=outros,
                  data_dir=storage.DATA_DIR, **_ctx_adn(cfg, certs), **ctx)


# --------------------------------------------------------------------------------------
# sincronização com o Ambiente Nacional (docs/eventos/plano.md, F4)
# --------------------------------------------------------------------------------------

def linhas_adn(cfg: Config, certs: list[dict]) -> list[dict]:
    """Um documento por linha (R-ADN-1): o certificado válido de validade mais longa, no ambiente atual."""
    melhores: dict[str, dict] = {}
    for c in certs:
        if c["ok"] and not c["vencido"] and c["documento"]:
            atual = melhores.get(c["documento"])
            if atual is None or c["validade"] > atual["validade"]:
                melhores[c["documento"]] = c
    linhas = []
    for documento, c in sorted(melhores.items(), key=lambda x: strip_accents(x[1].get("titular") or "").casefold()):
        chave = sincronizacao.chave_nsu(cfg.ambiente, documento)
        linhas.append({"id": c["id"], "titular": c.get("titular", ""), "documento": documento,
                       "nsu": cfg.adn_nsu.get(chave), "sincronizado_em": cfg.adn_sincronizado_em.get(chave, "")})
    return linhas


def _ctx_adn(cfg: Config, certs: list[dict] | None = None) -> dict:
    return {"adn_linhas": linhas_adn(cfg, certs if certs is not None else info_certificados(cfg)),
            "adn_estado": sincronizacao.estado(), "inicio_padrao": date(date.today().year, 1, 1)}


def _adn(request: Request, **ctx: Any) -> HTMLResponse:
    cfg = storage.load_config()
    return render(request, "partials/adn.html", cfg=cfg, **_ctx_adn(cfg), **ctx)


@app.get("/adn/estado", response_class=HTMLResponse)
def adn_estado(request: Request):
    return _adn(request)


@app.post("/adn/sincronizar", response_class=HTMLResponse)
def adn_sincronizar(request: Request, certificado_id: str = Form(...), inicio: str = Form("data"),
                    data: str = Form("")):
    cfg = storage.load_config()
    info = next((c for c in info_certificados(cfg) if c["id"] == certificado_id and c["ok"] and not c["vencido"]
                 and c["documento"]), None)
    if not info:
        return _adn(request, adn_erro="Certificado não encontrado ou vencido. Confira a lista de certificados.")
    documento = info["documento"]
    inicio_d = None if inicio == "inicio" else (_data(data) or date(date.today().year, 1, 1))  # R-ADN-3

    def tarefa(resumo: sincronizacao.ResumoSync) -> None:
        cert = abrir_certificado(cfg, info["id"])
        with _emissao_em_andamento(), criar_adn(cert, cfg.ambiente, verificar_tls=cfg.verificar_tls) as cli:  # D6
            sincronizacao.sincronizar(cli, cfg.ambiente, documento, inicio_d, resumo=resumo)

    if not sincronizacao.iniciar(tarefa, cfg.ambiente, documento, _em_segundo_plano):
        return _adn(request, adn_erro="Já há uma sincronização em andamento. Espere ela terminar.")
    resp = _adn(request)
    if not sincronizacao.estado().rodando:  # terminou na hora (ex.: nada novo): atualiza listas abertas
        resp.headers["HX-Trigger"] = "nota-atualizada"
    return resp


@app.get("/configuracoes", response_class=HTMLResponse)
def configuracoes(request: Request):
    return _pagina_config(request)


@app.post("/configuracoes", response_class=HTMLResponse)
def salvar_configuracoes(request: Request, ambiente: str = Form(...), serie: str = Form("1"),
                         verificar_tls: str = Form("")):
    cfg = storage.load_config()
    serie_d = digits(serie)
    if not serie_d or not 1 <= int(serie_d) <= 49999:
        return _pagina_config(request, cfg, erro="A série deve estar entre 1 e 49999 (faixa de aplicativo próprio).")
    if ambiente not in ("1", "2"):
        return _pagina_config(request, cfg, erro="Ambiente inválido.")
    def gravar(c: Config) -> None:
        c.ambiente, c.serie, c.verificar_tls = ambiente, str(int(serie_d)), verificar_tls == "1"

    cfg = storage.atualizar_config(gravar)
    return _pagina_config(request, cfg, ok="Configurações salvas.")


@app.post("/configuracoes/certificados", response_class=HTMLResponse)
async def adicionar_certificado(request: Request, arquivo: UploadFile, senha: str = Form("")):
    cfg = storage.load_config()
    data = await arquivo.read()
    try:
        c = Certificado.load(data, storage.cert_password(CertificadoSalvo(id="", senha=senha)))
    except CertificadoError as exc:
        return _pagina_config(request, cfg, erro=str(exc))
    # o mesmo certificado enviado de novo (ex.: senha trocada) substitui o anterior em vez de duplicar
    info_certificados(cfg)  # garante a impressão digital dos certificados antigos (e grava)

    def gravar(atual: Config) -> None:
        salvo = next((s for s in atual.certificados if s.impressao == c.impressao), None)
        if not salvo:
            salvo = CertificadoSalvo(id=storage.new_id())
            atual.certificados.append(salvo)
        salvo.arquivo, salvo.senha = arquivo.filename or "certificado.pfx", senha
        _guardar_dados(salvo, c)
        storage.save_certificate(salvo.id, data)

    cfg = storage.atualizar_config(gravar)
    aviso = " Atenção: este certificado está vencido." if c.vencido else ""
    return _pagina_config(request, cfg, ok=f"Certificado de {c.titular} salvo.{aviso}")


@app.post("/configuracoes/certificados/{cert_id}/excluir", response_class=HTMLResponse)
def excluir_certificado(request: Request, cert_id: str):
    try:
        storage.delete_certificate(cert_id)
    except KeyError:
        raise HTTPException(404)
    def remover(atual: Config) -> None:
        atual.certificados = [c for c in atual.certificados if c.id != cert_id]

    cfg = storage.atualizar_config(remover)
    for p in storage.list_prestadores():  # prestadores que o escolheram voltam ao automático
        if p.certificado_id == cert_id:
            p.certificado_id = ""
            storage.save_prestador(p)
    return _pagina_config(request, cfg, ok="Certificado removido.")


@app.post("/configuracoes/numeracao", response_class=HTMLResponse)
def salvar_numeracao(request: Request, chave: str = Form(...), ultimo: int = Form(...)):
    cfg = storage.load_config()
    if not re.fullmatch(r"[12]\|[0-9A-Z]{11,14}\|\d{1,5}", chave) or ultimo < 0:
        return _pagina_config(request, cfg, erro="Numeração inválida.")
    cfg = storage.atualizar_config(lambda c: c.numeracao.__setitem__(chave, ultimo))
    return _pagina_config(request, cfg, ok=f"Numeração atualizada: a próxima DPS será a nº {ultimo + 1}.")


@app.post("/configuracoes/certificados/{cert_id}/testar", response_class=HTMLResponse)
def testar_conexao(request: Request, cert_id: str):
    cfg = storage.load_config()
    try:
        with criar_sefin(abrir_certificado(cfg, cert_id), cfg.ambiente, versao=versao_emissao(cfg),
                         verificar_tls=cfg.verificar_tls, timeout=20) as cli:
            ok, status = cli.testar()
    except (CertificadoError, httpx.HTTPError) as exc:
        return render(request, "partials/teste.html", ok=False, msg=f"{type(exc).__name__}: {exc}")
    if ok:
        return render(request, "partials/teste.html", ok=True, msg=f"Conexão mTLS OK (HTTP {status}).")
    return render(request, "partials/teste.html", ok=False,
                  msg=f"A Sefin respondeu HTTP {status}. Verifique se o certificado é ICP-Brasil válido.")


# --------------------------------------------------------------------------------------
# atualização do app
# --------------------------------------------------------------------------------------

@app.post("/atualizacao/verificar", response_class=HTMLResponse)
def verificar_atualizacao(request: Request):
    try:
        atualizacao.verificar(forcar=True)
    except (httpx.HTTPError, atualizacao.AtualizacaoError, ValueError) as exc:
        return render(request, "partials/atualizacao.html", erro=f"Não consegui consultar as versões: {exc}")
    st = atualizacao.status()
    if st["nova"] and st["instalavel"] and not st["pronta"]:  # baixa em segundo plano (~50 MB)
        threading.Thread(target=atualizacao.verificar_e_baixar, kwargs={"forcar": True}, daemon=True).start()
        st["baixando"] = True  # a thread pode ainda não ter pegado a trava
    return render(request, "partials/atualizacao.html", atualizacao=st)


@app.get("/atualizacao/estado", response_class=HTMLResponse)
def estado_atualizacao(request: Request):
    """Consultado a cada poucos segundos pelo aviso enquanto o download está em andamento."""
    return render(request, "partials/atualizacao.html")


@app.post("/atualizacao/automatica", response_class=HTMLResponse)
def atualizacao_automatica(ativa: str = Form("")):
    """Liga/desliga a checagem automática (caixa no diálogo Sobre; salva ao marcar/desmarcar)."""
    cfg = storage.atualizar_config(lambda c: setattr(c, "verificar_atualizacoes", ativa == "1"))
    if cfg.verificar_atualizacoes:  # ligou: já verifica, sem esperar o próximo ciclo
        threading.Thread(target=atualizacao.verificar_e_baixar, daemon=True).start()
    texto = "Ligada. Preferência salva." if cfg.verificar_atualizacoes else "Desligada. Preferência salva."
    return HTMLResponse(f'<span class="text-sucesso">{texto}</span>')


@app.post("/atualizacao/instalar", response_class=HTMLResponse)
def instalar_atualizacao(request: Request):
    if _emitindo:
        return render(request, "partials/atualizacao.html", erro="Há uma emissão em andamento. Tente de novo quando terminar.")
    try:
        atualizacao.instalar()
    except (atualizacao.AtualizacaoError, OSError, subprocess.SubprocessError) as exc:
        return render(request, "partials/atualizacao.html", erro=f"Não foi possível instalar: {exc}")
    threading.Timer(1.5, os._exit, [0]).start()  # dá tempo de a resposta chegar; o script reabre o app
    return render(request, "partials/atualizacao.html", instalando=True)


@app.get("/notas", response_class=HTMLResponse)
def notas_de_atualizacao(request: Request):
    return render(request, "partials/notas.html", nova=atualizacao.notas_da_versao_nova(),
                  versoes=atualizacao.changelog())


@app.post("/atualizacao/dispensar")
def dispensar_aviso_atualizacao():
    atualizacao.dispensar_aviso()
    return Response("")
