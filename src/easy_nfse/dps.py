"""Montagem e validação da DPS (Declaração de Prestação de Serviço), leiautes 1.01 e 1.02.

A emissão é no 1.02 (NT 009); o 1.01 é só o modo de emergência em Produção, até 01/01/2027
(docs/leiaute-102/plano.md, L2).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from lxml import etree

from . import __version__
from . import dominios
from .models import Prestador, Template, Tomador
from .util import cnpj_valido, cpf_valido, digits, doc, xml_text

NS = "http://www.sped.fazenda.gov.br/nfse"
VERSOES = ("1.01", "1.02")
XSD_DIR = Path(__file__).parent / "xsd"
TZ = ZoneInfo("America/Sao_Paulo")


class DPSError(Exception):
    def __init__(self, erros: list[str]):
        super().__init__("; ".join(erros))
        self.erros = erros


@dataclass
class Substituicao:
    """Grupo `subst` da DPS que substitui uma NFS-e (docs/eventos/plano.md, R-SUB-1)."""
    chave: str  # chSubstda: chave da nota substituída
    c_motivo: str = "99"
    x_motivo: str = ""


@dataclass
class DadosEmissao:
    competencia: date
    valor: Decimal
    descricao: str
    serie: str
    n_dps: int
    ambiente: str
    versao: str  # leiaute da DPS: "1.02" (ou "1.01" no modo de emergência)
    valor_moeda: Decimal | None = None  # valor na moeda estrangeira (exportação)
    dh_emi: datetime | None = None
    subst: Substituicao | None = None


def ver_aplic() -> str:
    """Versão do aplicativo na DPS e no pedido de evento: TSVerAplic aceita no máximo 20 caracteres."""
    return f"easy-nfse-{__version__}"[:20]


def id_dps(t: Template, serie: str, n_dps: int) -> str:
    p = t.prestador
    tipo = "2" if p.tipo_doc == "CNPJ" else "1"
    return f"DPS{p.cod_municipio}{tipo}{doc(p.documento).zfill(14)}{int(serie):05d}{n_dps:015d}"


def validar_prestador(p: Prestador) -> list[str]:
    """Regras do cadastro do prestador (valem para qualquer template que o use)."""
    erros: list[str] = []
    d = doc(p.documento)
    if p.tipo_doc == "CNPJ" and not cnpj_valido(d):
        erros.append("CNPJ do prestador inválido.")
    if p.tipo_doc == "CPF" and not cpf_valido(d):
        erros.append("CPF do prestador inválido.")
    if len(digits(p.cod_municipio)) != 7:
        erros.append("Código IBGE do município do prestador (emissor) não informado.")
    if p.op_simp_nac == "3" and not p.reg_ap_trib_sn:
        erros.append("Informe o regime de apuração do Simples Nacional (ME/EPP).")
    return erros


def validar_tomador(to: Tomador) -> list[str]:
    """Regras do cadastro do tomador (valem para qualquer template que o use)."""
    erros: list[str] = []
    dt = doc(to.documento)
    if to.tipo_doc == "CNPJ" and not cnpj_valido(dt):
        erros.append("CNPJ do tomador inválido.")
    if to.tipo_doc == "CPF" and not cpf_valido(dt):
        erros.append("CPF do tomador inválido.")
    if to.tipo_doc == "NIF" and not to.documento.strip() and to.c_nao_nif not in ("1", "2"):
        erros.append("Tomador do exterior: informe o NIF ou o motivo para não informá-lo.")
    if not to.nome.strip():
        erros.append("Nome do tomador é obrigatório.")
    e = to.endereco
    if e.exterior and e.pais not in dominios.paises():
        erros.append("País do endereço do tomador inválido: escolha o país na lista (E0246).")
    if to.tipo_doc == "NIF":
        if not e.exterior:
            erros.append("Tomador do exterior: informe o país do endereço (diferente de Brasil).")
        elif not e.completo():
            erros.append("Endereço do tomador no exterior incompleto (código postal, cidade, estado/província e logradouro).")
    elif e.exterior:
        erros.append("Tomador com CPF/CNPJ deve ter endereço no Brasil; para exterior, use NIF.")
    elif e.preenchido() and not e.completo():
        erros.append("Endereço do tomador incompleto (CEP, município, logradouro, número e bairro).")
    return erros


def validar_template(t: Template, versao: str) -> list[str]:
    """Regras que conseguimos checar antes de enviar (evita rejeições óbvias).

    `versao` é o leiaute da emissão: as regras novas do 1.02 só valem nele (o 1.01 é só o modo de emergência).
    """
    p, s, tr = t.prestador, t.servico, t.tributacao
    erros = validar_prestador(p)
    if versao == "1.02" and p.op_simp_nac == "2" and s.c_trib_mun:
        erros.append("MEI não informa o código de tributação municipal: deixe o campo vazio no template (E0313).")
    if versao == "1.02":
        erros += _regras_ibscbs(t)
    if p.op_simp_nac == "3" and not tr.p_tot_trib_sn:
        erros.append("ME/EPP: informe o percentual aproximado de tributos do Simples Nacional.")
    if len(digits(s.c_trib_nac)) != 6:
        erros.append("Código de tributação nacional deve ter 6 dígitos (ex.: 010101).")
    if s.c_trib_mun and len(digits(s.c_trib_mun)) != 3:
        erros.append("Código de tributação municipal deve ter 3 dígitos.")
    if s.c_nbs and len(digits(s.c_nbs)) != 9:
        erros.append("Código NBS deve ter 9 dígitos.")
    if s.pais_prestacao:
        if s.pais_prestacao == "BR":
            erros.append("Para prestação no Brasil, informe o município (não o país).")
    elif len(digits(s.cod_municipio_prestacao)) != 7:
        erros.append("Código IBGE do local da prestação não informado.")
    if tr.trib_issqn == "2" and not tr.tp_imunidade:
        erros.append("Informe o tipo de imunidade.")
    if tr.trib_issqn in ("2", "3", "4"):
        if p.reg_esp_trib not in ("", "0"):
            erros.append("Com imunidade, exportação ou não incidência, o regime especial deve ser 'Nenhum' (E0172).")
        if tr.tp_ret_issqn != "1":
            erros.append("Com imunidade, exportação ou não incidência, o ISSQN não pode ser retido.")
    if tr.trib_issqn == "3" and tr.p_aliq:
        erros.append("Não informe alíquota de ISSQN para exportação de serviço.")
    if t.tomador_exterior and tr.trib_issqn == "3" and not s.pais_prestacao and not tr.pais_resultado:
        erros.append("Exportação com prestação no Brasil: informe o país onde ocorre o resultado do serviço (E0590).")
    if tr.pais_resultado == "BR":
        erros.append("O país do resultado da exportação não pode ser o Brasil.")
    if t.tomador and t.tomador.tipo_doc:
        erros += validar_tomador(t.tomador)
    if t.exige_com_ext:
        if len(digits(s.c_nbs)) != 9:
            erros.append("Exportação/tomador do exterior: o código NBS é obrigatório (E0318).")
        c = t.com_ext
        if len(digits(c.tp_moeda)) != 3:
            erros.append("Comércio exterior: informe a moeda (código BACEN de 3 dígitos).")
        if versao == "1.01":
            if c.mov_temp_bens == "2" and not c.n_duimp:
                erros.append("Comércio exterior: informe o número da DI (E0352).")
        else:
            erros += _regras_com_ext_102(c)
    return erros


def _regras_com_ext_102(c) -> list[str]:
    """Movimentação temporária de bens × DUIMP/DU-E no leiaute 1.02 (E0352, E0354, E0356; tamanhos do XSD)."""
    erros = []
    duimp, due = xml_text(c.n_duimp), xml_text(c.n_due)
    if duimp and len(duimp) != 15:
        erros.append("Comércio exterior: o número da DUIMP tem 15 caracteres.")
    if due and len(due) != 14:
        erros.append("Comércio exterior: o número da DU-E tem 14 caracteres.")
    if c.mov_temp_bens == "1" and (duimp or due):
        erros.append("Comércio exterior: sem movimentação temporária de bens, não informe DUIMP nem DU-E (E0354).")
    if c.mov_temp_bens == "2" and not duimp:
        erros.append("Comércio exterior: informe o número da DUIMP (E0352).")
    if c.mov_temp_bens == "3" and not due:
        erros.append("Comércio exterior: informe o número da DU-E (E0356).")
    return erros


def _sub(parent: etree._Element, tag: str, text: str | None = None) -> etree._Element:
    el = etree.SubElement(parent, f"{{{NS}}}{tag}")
    if text is not None:
        el.text = text
    return el


def _opt(parent: etree._Element, tag: str, text: str | None) -> None:
    if text:
        _sub(parent, tag, text)


def _dec(value: str | Decimal) -> str:
    return f"{Decimal(str(value).replace(',', '.')):.2f}"


# --- IBS/CBS (docs/leiaute-102/plano.md, seção 3.3) ------------------------------------
# Exportação (R-IBS-2): CST 410 (imunidade e não incidência) e cClassTrib 410004, confirmado pelo dono; sem cIndOp
# (E0859) e sem gIBSCBS (E0961). Integral (R-IBS-3): CST 000 / 000001 com cIndOp (E0860).
IBSCBS_EXPORTACAO = ("410", "410004")
IBSCBS_INTEGRAL = ("000", "000001")
INICIO_IBSCBS = date(2026, 1, 1)  # E0850: só a partir desta competência
# cIndOp em que o local da operação é o endereço do adquirente: exigem tomador com CPF/CNPJ e endereço no Brasil (E0239)
IND_OP_ADQUIRENTE = {"100301", "100501"}
SUBITENS_MARCO = ("0103", "0105", "0109")  # TI com obrigação em 01/03/2027 (Ato Conjunto RFB/CGIBS 7/2026)
PERFIS_IBSCBS = {
    "": "Automático (pela tributação do ISSQN)",
    "exportacao": "Exportação de serviço, imune (CST 410 / cClassTrib 410004)",
    "integral": "Tributação integral (CST 000 / cClassTrib 000001)",
    "manual": "Outra classificação",
}


def perfil_ibscbs(t: Template) -> str:
    """Perfil efetivo (R-IBS-6): o escolhido ou, no automático, o que a tributação do ISSQN indica."""
    if t.ibscbs.perfil:
        return t.ibscbs.perfil
    if t.tributacao.trib_issqn == "3":
        return "exportacao"
    if t.tributacao.trib_issqn == "1" and not t.tomador_exterior:
        return "integral"
    return "manual"


def c_ind_op_sugerido(c_trib_nac: str) -> str:
    """Anexo VIII (não vinculante): licenciamento (1.05) → 100501; demais serviços de TI → 100301."""
    return "100501" if digits(c_trib_nac).startswith("0105") else "100301"


def obrigacao_ibscbs(t: Template) -> date:
    """Competência a partir da qual o IBS/CBS é obrigatório na NFS-e (Ato Conjunto RFB/CGIBS 4 e 7/2026)."""
    marco = digits(t.servico.c_trib_nac)[:4] in SUBITENS_MARCO
    if t.prestador.op_simp_nac in ("2", "3"):  # Simples Nacional (MEI e ME/EPP)
        return date(2027, 3, 1) if marco else date(2027, 1, 1)
    return date(2027, 3, 1) if marco else date(2026, 10, 1)


def envia_ibscbs(t: Template, competencia: date, versao: str) -> bool:
    """R-IBS-1: nunca antes de 01/2026 (E0850); exportação sempre (exceto MEI); o resto só a partir da obrigação.

    Conferido na Produção restrita em 14/12/2026: a E0855 não recusa nota do Simples sem o grupo.
    """
    if versao != "1.02" or competencia < INICIO_IBSCBS:
        return False
    if perfil_ibscbs(t) == "exportacao" and t.prestador.op_simp_nac != "2":
        return True
    return competencia >= obrigacao_ibscbs(t)


def classificacao_ibscbs(t: Template) -> tuple[str, str, str]:
    """(CST, cClassTrib, cIndOp) que vão na nota; vazios no perfil manual não preenchido."""
    perfil, ib = perfil_ibscbs(t), t.ibscbs
    if perfil == "exportacao":
        return (*IBSCBS_EXPORTACAO, "")
    if perfil == "integral":
        return (*IBSCBS_INTEGRAL, digits(ib.c_ind_op) or c_ind_op_sugerido(t.servico.c_trib_nac))
    return digits(ib.cst), digits(ib.c_class_trib), digits(ib.c_ind_op)


def _regras_ibscbs(t: Template) -> list[str]:
    """Regras da classificação escolhida que valem sempre (as que dependem da competência ficam em `montar`)."""
    erros = []
    escolhido, trib = t.ibscbs.perfil, t.tributacao.trib_issqn
    if escolhido == "exportacao" and trib != "3":
        erros.append("IBS/CBS: o perfil de exportação é só para exportação de serviço (tributação do ISSQN).")
    if escolhido == "integral" and trib == "3":
        erros.append("IBS/CBS: exportação de serviço usa o perfil de exportação, não a tributação integral.")
    cst, cclass, ind_op = classificacao_ibscbs(t)
    if ind_op and len(ind_op) != 6:
        erros.append("IBS/CBS: o código indicador da operação (cIndOp) tem 6 dígitos.")
    if perfil_ibscbs(t) == "manual" and (cst or cclass):
        if len(cst) != 3 or len(cclass) != 6:
            erros.append("IBS/CBS: informe o CST (3 dígitos) e o cClassTrib (6 dígitos).")
        elif cclass[:3] != cst:
            erros.append("IBS/CBS: os 3 primeiros dígitos do cClassTrib devem ser iguais ao CST (E0959).")
    return erros


def _tomador_nacional(t: Template) -> bool:
    to = t.tomador
    return bool(to and to.tipo_doc in ("CNPJ", "CPF") and not to.endereco.exterior and to.endereco.completo())


def montar(t: Template, d: DadosEmissao) -> tuple[etree._Element, str]:
    """Monta o XML (sem assinatura) no leiaute `d.versao`. Retorna (raiz <DPS>, Id do infDPS)."""
    if d.versao not in VERSOES:
        raise ValueError(f"leiaute {d.versao!r} desconhecido")
    v102 = d.versao == "1.02"
    erros = validar_template(t, d.versao)
    if d.valor <= 0:
        erros.append("O valor do serviço deve ser maior que zero.")
    dh_emi = d.dh_emi or (datetime.now(TZ) - timedelta(minutes=1))  # margem p/ relógio (E0008)
    if d.competencia > dh_emi.date():
        erros.append("A data de competência não pode ser posterior à data de emissão (hoje).")
    if not d.descricao.strip():
        erros.append("A descrição do serviço é obrigatória.")
    if t.exige_com_ext and (d.valor_moeda is None or d.valor_moeda <= 0):
        erros.append("Informe o valor do serviço na moeda estrangeira.")
    ibscbs = envia_ibscbs(t, d.competencia, d.versao)
    if ibscbs:
        cst, cclass, ind_op = classificacao_ibscbs(t)
        if not (cst and cclass):
            erros.append("Escolha a classificação de IBS/CBS (CST/cClassTrib) deste serviço no template: a partir "
                         "desta competência ela é obrigatória.")
        if ind_op in IND_OP_ADQUIRENTE and not _tomador_nacional(t):
            erros.append("Com IBS/CBS tributado no endereço do tomador, informe um tomador com CPF/CNPJ e endereço "
                         "completo no Brasil (E0239).")
    x_motivo_subst = ""
    if d.subst:
        erros += _erros_subst(d.subst)
        if d.subst.x_motivo.strip():
            from .eventos import EventoError, normalizar_motivo
            try:
                x_motivo_subst = normalizar_motivo(d.subst.x_motivo)
            except EventoError as exc:
                erros += [m.replace("do motivo", "do motivo da substituição") for m in exc.erros]
    if erros:
        raise DPSError(erros)

    p, s, tr = t.prestador, t.servico, t.tributacao
    ident = id_dps(t, d.serie, d.n_dps)

    root = etree.Element(f"{{{NS}}}DPS", nsmap={None: NS}, versao=d.versao)
    inf = _sub(root, "infDPS")
    inf.set("Id", ident)
    _sub(inf, "tpAmb", d.ambiente)
    _sub(inf, "dhEmi", dh_emi.isoformat(timespec="seconds"))
    _sub(inf, "verAplic", ver_aplic())
    _sub(inf, "serie", str(int(d.serie)))
    _sub(inf, "nDPS", str(d.n_dps))
    _sub(inf, "dCompet", d.competencia.isoformat())
    _sub(inf, "tpEmit", "1")
    if v102:
        _sub(inf, "finNFSe", "0")  # NFS-e regular (o XSD 1.02 só aceita 0)
    _sub(inf, "cLocEmi", p.cod_municipio)
    if d.subst:  # R-SUB-1: entre cLocEmi e prest
        subst = _sub(inf, "subst")
        _sub(subst, "chSubstda", doc(d.subst.chave))
        _sub(subst, "cMotivo", d.subst.c_motivo)
        if x_motivo_subst:
            _sub(subst, "xMotivo", x_motivo_subst)

    prest = _sub(inf, "prest")
    _sub(prest, p.tipo_doc, doc(p.documento))
    _opt(prest, "IM", xml_text(p.im))
    _opt(prest, "fone", digits(p.fone))
    _opt(prest, "email", xml_text(p.email))
    reg = _sub(prest, "regTrib")
    _sub(reg, "opSimpNac", p.op_simp_nac)
    if p.op_simp_nac == "3":
        _sub(reg, "regApTribSN", p.reg_ap_trib_sn)
    _sub(reg, "regEspTrib", p.reg_esp_trib or "0")

    if t.tomador and t.tomador.tipo_doc:
        to = t.tomador
        toma = _sub(inf, "toma")
        if to.tipo_doc == "NIF":
            if to.documento.strip():
                _sub(toma, "NIF", xml_text(to.documento)[:40])
            else:
                _sub(toma, "cNaoNIF", to.c_nao_nif)
        else:
            _sub(toma, to.tipo_doc, doc(to.documento))
        _opt(toma, "IM", xml_text(to.im))
        _sub(toma, "xNome", xml_text(to.nome))
        e = to.endereco
        if e.completo():
            end = _sub(toma, "end")
            if e.exterior:
                ext = _sub(end, "endExt")
                _sub(ext, "cPais", e.pais)
                _sub(ext, "cEndPost", xml_text(e.cod_postal)[:11])
                _sub(ext, "xCidade", xml_text(e.cidade)[:60])
                _sub(ext, "xEstProvReg", xml_text(e.estado_prov)[:60])
            else:
                nac = _sub(end, "endNac")
                _sub(nac, "cMun", digits(e.cod_municipio))
                _sub(nac, "CEP", digits(e.cep))
            _sub(end, "xLgr", xml_text(e.logradouro))
            # no exterior nem sempre há número/bairro, mas o leiaute exige os campos
            _sub(end, "nro", xml_text(e.numero) or "S/N")
            _opt(end, "xCpl", xml_text(e.complemento))
            _sub(end, "xBairro", xml_text(e.bairro) or "-")
        _opt(toma, "fone", digits(to.fone))
        _opt(toma, "email", xml_text(to.email))
    if v102:
        _sub(inf, "indDest", "0")  # o destinatário é o próprio tomador; o app não envia `dest` (E0908)

    serv = _sub(inf, "serv")
    loc = _sub(serv, "locPrest")
    if s.pais_prestacao:
        _sub(loc, "cPaisPrestacao", s.pais_prestacao)
    else:
        _sub(loc, "cLocPrestacao", digits(s.cod_municipio_prestacao))
    cserv = _sub(serv, "cServ")
    _sub(cserv, "cTribNac", digits(s.c_trib_nac))
    _opt(cserv, "cTribMun", digits(s.c_trib_mun))
    descricao = xml_text(d.descricao, multiline=True)[:2000]
    if v102:  # no 1.02 a descrição vem depois do NBS
        _opt(cserv, "cNBS", digits(s.c_nbs))
        _sub(cserv, "xDescServ", descricao)
    else:
        _sub(cserv, "xDescServ", descricao)
        _opt(cserv, "cNBS", digits(s.c_nbs))
    if t.exige_com_ext:
        c = t.com_ext
        com = _sub(serv, "comExt")
        _sub(com, "mdPrestacao", c.md_prestacao)
        _sub(com, "vincPrest", c.vinc_prest)
        _sub(com, "tpMoeda", digits(c.tp_moeda))
        if not v102:  # o 1.02 não tem vServMoeda: o valor em moeda fica só no histórico do app (R-DPS-5)
            _sub(com, "vServMoeda", _dec(d.valor_moeda))
        _sub(com, "mecAFComexP", c.mec_af_comex_p)
        _sub(com, "mecAFComexT", c.mec_af_comex_t)
        _sub(com, "movTempBens", c.mov_temp_bens)
        if v102:
            _opt(com, "nDUIMP", xml_text(c.n_duimp))
            _opt(com, "nDUE", xml_text(c.n_due))
        else:
            _opt(com, "nDI", xml_text(c.n_duimp)[:12])
            _opt(com, "nRE", xml_text(c.n_due)[:12])
        _sub(com, "mdic", c.mdic)

    valores = _sub(inf, "valores")
    vsp = _sub(valores, "vServPrest")
    _sub(vsp, "vServ", _dec(d.valor))
    trib = _sub(valores, "trib")
    tmun = _sub(trib, "tribMun")
    _sub(tmun, "tribISSQN", tr.trib_issqn)
    # cPaisResult: só na exportação com prestação no Brasil (E0590/E0591)
    if tr.trib_issqn == "3" and tr.pais_resultado and not s.pais_prestacao:
        _sub(tmun, "cPaisResult", tr.pais_resultado)
    if tr.trib_issqn == "2":
        _sub(tmun, "tpImunidade", tr.tp_imunidade)
    _sub(tmun, "tpRetISSQN", tr.tp_ret_issqn)
    if tr.p_aliq:
        _sub(tmun, "pAliq", _dec(tr.p_aliq))
    tot = _sub(trib, "totTrib")
    if p.op_simp_nac == "3":
        _sub(tot, "pTotTribSN", _dec(tr.p_tot_trib_sn))
    else:
        _sub(tot, "indTotTrib", "0")

    if ibscbs:
        ibs = _sub(inf, "IBSCBS")
        _opt(ibs, "cIndOp", ind_op)
        trib_ibs = _sub(_sub(ibs, "valores"), "trib")
        _sub(trib_ibs, "CST", cst)
        _sub(trib_ibs, "cClassTrib", cclass)

    validar_xsd(root, d.versao)
    return root, ident


# --- substituição (docs/eventos/plano.md, seção 3.6) ------------------------------------

MOTIVOS_SUBST = {  # R-SUB-2 (literal do XSD)
    "01": "Desenquadramento de NFS-e do Simples Nacional",
    "02": "Enquadramento de NFS-e no Simples Nacional",
    "03": "Inclusão Retroativa de Imunidade/Isenção para NFS-e",
    "04": "Exclusão Retroativa de Imunidade/Isenção para NFS-e",
    "05": "Rejeição de NFS-e pelo tomador ou pelo intermediário se responsável pelo recolhimento do tributo",
    "99": "Outros",
}
# R-SUB-5: (opSimpNac da original, a substituta é Não Optante?) -> código da regra
TRAVAS_SUBST = {("1", True): "E0059", ("1", False): "E0060", ("2", True): "E0062", ("2", False): "E0061",
                ("3", True): "E0064", ("3", False): "E0063"}
CAMPOS_TRAVADOS_NAO_OPTANTE = frozenset({"competencia", "c_trib_nac", "c_trib_mun", "local"})
CAMPOS_TRAVADOS_SIMPLES = frozenset({"competencia", "tomador", "valor"})


def _erros_subst(sub: Substituicao) -> list[str]:
    from .util import chave_valida
    erros = []
    if not chave_valida(doc(sub.chave)):
        erros.append("Chave de acesso da nota substituída inválida.")
    if sub.c_motivo not in MOTIVOS_SUBST:
        erros.append("Escolha o motivo da substituição.")
    elif sub.c_motivo == "99" and not sub.x_motivo.strip():
        erros.append("Com o motivo 'Outros', descreva o motivo da substituição (E0078).")
    return erros


@dataclass
class NotaOriginal:
    """O que a substituição compara com a nota original, lido do XML dela (R-SUB-5)."""
    chave: str
    numero: str
    op_simp_nac: str
    competencia: date | None
    valor: Decimal | None
    valor_moeda: Decimal | None
    descricao: str
    c_trib_nac: str
    c_trib_mun: str
    local: str  # "mun:<cMun>" ou "pais:<ISO2>"
    tomador_id: str  # identificação do tomador: "CNPJ:…", "CPF:…", "NIF:…" ou "" (não identificado, cNaoNIF)
    tomador: Tomador | None
    versao: str  # atributo versao da DPS da nota


def identificacao_tomador(to: Tomador | None) -> str:
    """R-SUB-5: tomador identificado = CPF, CNPJ ou NIF. cNaoNIF (exterior sem NIF) não conta."""
    if not to or not to.documento.strip():
        return ""
    numero = to.documento.strip().upper() if to.tipo_doc == "NIF" else doc(to.documento)
    return f"{to.tipo_doc}:{numero}"


def _local(cod_municipio: str, pais: str) -> str:
    return f"pais:{pais}" if pais else f"mun:{digits(cod_municipio)}"


def ler_original(xml: bytes) -> NotaOriginal:
    """Lê a nota a substituir (XML da NFS-e, dos dois leiautes), sem validar no XSD."""
    from .importers import nfse_xml
    from .util import parse_money
    try:
        k = nfse_xml.parse(xml)
    except nfse_xml.XMLImportError as exc:
        raise DPSError([f"Não consegui ler o XML da nota original: {exc}"]) from exc
    root = etree.fromstring(xml, etree.XMLParser(resolve_entities=False, no_network=True))
    dps_el = (root.xpath("//*[local-name()='DPS']") or [None])[0]
    s, o = k["servico"], k["origem"]
    try:
        comp = date.fromisoformat(o.competencia)
    except ValueError:
        comp = None
    return NotaOriginal(
        chave=doc(o.chave_acesso), numero=o.numero_nfse, op_simp_nac=k["prestador"].op_simp_nac,
        competencia=comp, valor=parse_money(k["ultimo_valor"]) if k["ultimo_valor"] else None,
        valor_moeda=parse_money(k["ultimo_valor_moeda"]) if k["ultimo_valor_moeda"] else None,
        descricao=s.descricao, c_trib_nac=digits(s.c_trib_nac), c_trib_mun=digits(s.c_trib_mun),
        local=_local(s.cod_municipio_prestacao, s.pais_prestacao),
        tomador_id=identificacao_tomador(k["tomador"]), tomador=k["tomador"],
        versao=dps_el.get("versao", "") if dps_el is not None else "",
    )


def ch_substda(xml: bytes) -> str:
    """Chave da nota que esta NFS-e substitui (DPS/infDPS/subst/chSubstda), ou ""."""
    root = etree.fromstring(xml, etree.XMLParser(resolve_entities=False, no_network=True))
    achados = root.xpath("//*[local-name()='subst']/*[local-name()='chSubstda']/text()")
    return achados[0].strip() if achados else ""


def travas_substituicao(original: NotaOriginal, op_substituta: str) -> tuple[str, frozenset[str]]:
    """R-SUB-5: (código da regra, campos que não podem mudar). O tomador só trava se a original o identificava."""
    nao_optante = op_substituta == "1"
    codigo = TRAVAS_SUBST.get((original.op_simp_nac, nao_optante), "")
    campos = CAMPOS_TRAVADOS_NAO_OPTANTE if nao_optante else CAMPOS_TRAVADOS_SIMPLES
    if not original.tomador_id:
        campos = campos - {"tomador"}
    return codigo, campos


def validar_substituicao(original: NotaOriginal, t: Template, d: DadosEmissao, *,
                         confirmou_simples: bool = False) -> None:
    """Recusa local do que a Sefin recusaria na substituta (R-SUB-3, R-SUB-5, R-SUB-6). Levanta DPSError."""
    p = t.prestador
    erros = []
    chave = original.chave
    if (chave[:7] != p.cod_municipio or chave[8] != ("2" if p.tipo_doc == "CNPJ" else "1")
            or chave[9:23] != doc(p.documento).zfill(14)):
        erros.append("A nota a substituir é de outro emitente ou município. Escolha uma nota deste prestador "
                     "(E0042).")
    if original.op_simp_nac != p.op_simp_nac and not confirmou_simples:
        comp = original.competencia.strftime("%m/%Y") if original.competencia else "da nota"
        erros.append(f"A opção do Simples do prestador mudou desde esta nota. Só substitua se a mudança vale para "
                     f"a competência {comp} (motivos 01/02) e confirme na tela de emissão.")
    codigo, travados = travas_substituicao(original, p.op_simp_nac)
    corrigir = "Para corrigir, cancele esta nota e emita outra."
    if "competencia" in travados and original.competencia and d.competencia != original.competencia:
        erros.append(f"A competência não pode mudar na substituição ({codigo}). {corrigir}")
    if "valor" in travados and original.valor is not None and d.valor != original.valor:
        erros.append(f"O valor do serviço não pode mudar na substituição ({codigo}). {corrigir}")
    if "tomador" in travados and identificacao_tomador(t.tomador) != original.tomador_id:
        erros.append(f"O tomador (CPF, CNPJ ou NIF) não pode mudar na substituição ({codigo}). O nome e o "
                     f"endereço podem. {corrigir}")
    s = t.servico
    if "c_trib_nac" in travados and digits(s.c_trib_nac) != original.c_trib_nac:
        erros.append(f"O código de tributação nacional não pode mudar na substituição ({codigo}). {corrigir}")
    if "c_trib_mun" in travados and digits(s.c_trib_mun) != original.c_trib_mun:
        erros.append(f"O código de tributação municipal não pode mudar na substituição ({codigo}). {corrigir}")
    if "local" in travados and _local(s.cod_municipio_prestacao, s.pais_prestacao) != original.local:
        erros.append(f"O local da prestação não pode mudar na substituição ({codigo}). {corrigir}")
    if erros:
        raise DPSError(erros)


@lru_cache(maxsize=None)
def _schema(versao: str, nome: str) -> etree.XMLSchema:
    """Esquema oficial `xsd/<versao>/<nome>_v<versao>.xsd` (cada versão do leiaute tem a sua pasta)."""
    parser = etree.XMLParser(no_network=True, load_dtd=False, resolve_entities=False)
    return etree.XMLSchema(etree.parse(str(XSD_DIR / versao / f"{nome}_v{versao}.xsd"), parser))


def validar_xsd(root: etree._Element, versao: str, nome: str = "DPS") -> None:
    schema = _schema(versao, nome)
    if not schema.validate(root):
        raise DPSError([f"XSD: {e.message}" for e in schema.error_log])


def serializar(root: etree._Element) -> bytes:
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


# Rejeições da Sefin que pedem explicação além do texto dela (docs/leiaute-102/plano.md, seção 3.7). O texto original
# da Sefin continua sendo mostrado depois destas dicas.
_DICAS = {
    "E0855": "A Sefin exige as informações de IBS/CBS para esta competência. Confira a tributação do template (E0855).",
    "E0850": "IBS/CBS só pode ser informado para competência a partir de 01/2026 (E0850). É um defeito do app: "
             "reporte o problema.",
    "E0313": "MEI não informa código de tributação municipal. Deixe o campo vazio no template (E0313).",
    "E0335": "A moeda não é aceita pelo Banco Central para esta competência (E0335).",
    "E0242": "Tomador no exterior precisa do endereço no exterior (E0242).",
    "E0246": "País do tomador inválido (E0246). Escolha o país na lista.",
    "E0653": "O CEP do tomador não existe ou não é do município informado. Corrija o endereço do tomador (E0653).",
    "E1000": "A calculadora de IBS/CBS da Sefin recusou a nota (E1000).",
}
_DICAS_GRUPOS = (
    (("E0859", "E0860", "E0901"), "O código indicador da operação (cIndOp) não combina com a classificação tributária "
                                  "do IBS/CBS ({c})."),
    (("E0958", "E0959", "E0961", "E0964", "E0965", "E0971", "E0972"),
     "A classificação tributária do IBS/CBS foi recusada ({c}). Confira CST e cClassTrib."),
    (("E0239", "E0243"), "Com IBS/CBS tributado no endereço do tomador, informe um tomador com CPF/CNPJ e endereço no "
                         "Brasil ({c})."),
    (("E0244", "E0245"), "O município do tomador não confere com o cadastro dele na Receita (CNPJ/CPF). Corrija o "
                         "endereço do tomador ({c})."),
    (("E0241", "E0237"), "Com retenção do ISSQN ou incidência no tomador, informe um tomador com CPF/CNPJ e endereço "
                         "no Brasil ({c})."),
    (("E0352", "E0354", "E0356"), "Número de DUIMP/DU-E incompatível com a movimentação temporária de bens ({c}). "
                                  "Confira o comércio exterior do template."),
    (("E0908", "E0910", "E0923"), "Destinatário da operação inconsistente ({c}). É um defeito do app: reporte o "
                                  "problema."),
    (("E0001", "E1260"), "A Sefin deixou de aceitar o leiaute 1.01. Remova a variável EASY_NFSE_LEIAUTE_PRODUCAO "
                         "para voltar ao 1.02 ({c})."),
)


def explicar_rejeicao(codigos: set[str], ambiente: str, versao: str) -> list[str]:
    """Dicas do que fazer para os códigos de rejeição conhecidos, na ordem da tabela."""
    dicas = []
    if "E1235" in codigos:
        if ambiente == "2":
            dicas.append("A Sefin recusou o leiaute. A Produção restrita só aceita o leiaute 1.02 (E1235).")
        elif versao == "1.01":
            dicas.append("A Sefin recusou o leiaute 1.01. Se ela deixou de aceitá-lo, remova a variável "
                         "EASY_NFSE_LEIAUTE_PRODUCAO para voltar ao 1.02; senão, reporte o problema (E1235).")
        else:
            dicas.append("O documento saiu fora do esquema da Sefin. É um defeito do app: reporte o problema (E1235).")
    dicas += [texto for cod, texto in _DICAS.items() if cod in codigos]
    for grupo, texto in _DICAS_GRUPOS:
        achados = [c for c in grupo if c in codigos]
        if achados:
            dicas.append(texto.format(c=", ".join(achados)))
    return dicas
