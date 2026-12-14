"""Geração do DANFSe v2.1 (PDF) a partir do XML da NFS-e, conforme a NT 008 v1.03 (SE/CGNFS-e).

Desde 03/08/2026 a API oficial de DANFSe foi suspensa: cada sistema emissor gera o seu. Lê os dois leiautes
(1.01 e 1.02, docs/leiaute-102/plano.md, L10); campos que a nota não tiver saem com "-" (NT 008, nota 14).
"""

from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from lxml import etree
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import Color, black
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from . import dominios, ibge
from .sefin import CONSULTA_PUBLICA
from .util import UF_POR_CODIGO, digits, fmt_doc, fmt_money

LOGO = Path(__file__).parent / "static" / "nfse-logo.png"
CINZA = Color(0.95, 0.95, 0.95)
VERMELHO = Color(0.85, 0, 0)

L, R = 0.30 * cm, 20.70 * cm  # margens do corpo (NT 008, item 2.4.5)
COL = (R - L) / 4
FONTE, NEGRITO = "Helvetica", "Helvetica-Bold"

OP_SIMP_NAC = {"1": "Não Optante", "2": "Optante - Microempreendedor Individual (MEI)",
               "3": "Optante - Microempresa ou Empresa de Pequeno Porte (ME/EPP)"}
REG_AP_TRIB_SN = {
    "1": "Regime de apuração dos tributos federais e municipal pelo Simples Nacional",
    "2": "Regime de apuração dos tributos federais pelo SN e o ISSQN pela NFS-e conforme respectiva legislação municipal do tributo",
    "3": "Regime de apuração dos tributos federais e municipal pela NFS-e conforme respectivas legislações federal e municipal de cada tributo",
}
REG_ESP = {"0": "Nenhum", "1": "Ato Cooperado (Cooperativa)", "2": "Estimativa", "3": "Microempresa Municipal",
           "4": "Notário ou Registrador", "5": "Profissional Autônomo", "6": "Sociedade de Profissionais", "9": "Outros"}
TRIB_ISSQN = {"1": "Operação Tributável", "2": "Imunidade", "3": "Exportação de Serviço", "4": "Não Incidência"}
RET_ISSQN = {"1": "Não Retido", "2": "Retido pelo Tomador", "3": "Retido pelo Intermediário"}
EMITENTE = {"1": "Prestador", "2": "Tomador", "3": "Intermediário"}
FINALIDADE = {"0": "NFS-e regular", "1": "NFS-e de crédito", "2": "NFS-e de débito"}
# cStat do leiaute (TStat): não existe "cancelada"; isso vem dos eventos (marca d'água, abaixo)
SITUACAO = {"100": "NFS-e Gerada", "102": "NFS-e de Decisão Judicial ou Administrativa", "103": "NFS-e Avulsa",
            "107": "NFS-e MEI"}
# Marca d'água da NT 008 (itens 2.5.1 e 2.5.2), pela situação da nota (docs/eventos/plano.md, R-DAN-1)
MARCAS = {"cancelada": "CANCELADA", "substituida": "SUBSTITUÍDA"}


def _marca_dagua(c: Canvas, texto: str) -> None:
    """Na diagonal, subindo da esquerda para a direita, por cima do conteúdo, cinza K35, Helvetica (como a Arial
    da NT 008) e com no mínimo 50 pt: aqui 80 pt, ou o que couber na diagonal da página."""
    largura, altura = A4
    c.saveState()
    c.setFillGray(0.65)  # K35 = 35% de preto
    tamanho = 80
    while tamanho > 50 and c.stringWidth(texto, "Helvetica-Bold", tamanho) > 0.85 * (largura ** 2 + altura ** 2) ** 0.5:
        tamanho -= 2
    c.setFont("Helvetica-Bold", tamanho)
    c.translate(largura / 2, altura / 2)
    c.rotate(55)
    c.drawCentredString(0, -tamanho / 3, texto)
    c.restoreState()


def _corta(texto: str, limite: int) -> str:
    """Descrição acima do limite da NT 008 (tabela 2.4.5): corta e põe reticências."""
    return texto if len(texto) <= limite else texto[:limite] + "..."


def _situacao_cstat(cstat: str) -> str:
    """Descrição do cStat; acima de 37 caracteres, corta com "..." (NT 008, tabela 2.4.5)."""
    return _corta(SITUACAO.get(cstat, _d(cstat)), 37)


# --------------------------------------------------------------------------------------
# leitura do XML
# --------------------------------------------------------------------------------------

class _X:
    """Acesso a elementos do XML ignorando namespace: x("DPS/infDPS/prest/CNPJ")."""

    def __init__(self, el):
        self.el = el

    def find(self, path: str):
        if self.el is None:
            return None
        found = self.el.xpath("./" + "/".join(f"*[local-name()='{p}']" for p in path.split("/")))
        return found[0] if found else None

    def __call__(self, path: str) -> str:
        f = self.find(path)
        return (f.text or "").strip() if f is not None else ""

    def sub(self, path: str) -> "_X":
        return _X(self.find(path))


def _d(v: str) -> str:
    return v or "-"


def _money(v: str) -> str:
    return fmt_money(Decimal(v)) if v else "-"


def _soma(*valores: str) -> str:
    """Soma dos valores presentes ("" se nenhum): para os campos que a NT 008 manda somar."""
    presentes = [Decimal(v) for v in valores if v]
    return str(sum(presentes)) if presentes else ""


def _pct(v: str) -> str:
    return f"{Decimal(v):.2f}".replace(".", ",") + "%" if v else "-"


def _data(v: str) -> str:
    return datetime.fromisoformat(v).strftime("%d/%m/%Y") if v else "-"


def _datahora(v: str) -> str:
    return datetime.fromisoformat(v).strftime("%d/%m/%Y %H:%M:%S") if v else "-"


def _fone(v: str) -> str:
    d = digits(v)
    if len(d) in (10, 11):
        return f"({d[:2]}) {d[2:-4]}-{d[-4:]}"
    return d or "-"


def _cep(v: str) -> str:
    d = digits(v)
    return f"{d[:5]}-{d[5:]}" if len(d) == 8 else _d(v)


def _nbs(v: str) -> str:
    d = digits(v)
    return f"{d[0]}.{d[1:5]}.{d[5:7]}.{d[7:]}" if len(d) == 9 else "-"


def _ctrib(v: str) -> str:
    d = digits(v)
    return f"{d[:2]}.{d[2:4]}.{d[4:]}" if len(d) == 6 else _d(v)


def _municipio(cod: str, nome: str = "") -> str:
    uf = UF_POR_CODIGO.get((cod or "")[:2], "")
    if not nome and cod:
        nome = ibge.nome(cod).split("/")[0] or cod  # sem acesso ao IBGE, mostra o código
    return f"{nome} / {uf}" if nome and uf else _d(nome)


def _endereco(e: _X) -> str:
    partes = [e("xLgr"), e("nro"), e("xCpl"), e("xBairro")]
    return ", ".join(p for p in partes if p) or "-"


def _finalidade(d: "_X", n: "_X") -> str:
    """finNFSe na raiz do infDPS (1.02) ou dentro do IBSCBS (1.01-RTC); nota 1.01 sem o campo: "-"."""
    fin = d("finNFSe") or d("IBSCBS/finNFSe")
    if fin:
        return FINALIDADE.get(fin, fin)
    return "NFS-e regular" if n.find("IBSCBS") is not None else "-"


def _pessoa(p: _X) -> dict:
    """Bloco de prestador/tomador do DPS (para o emitente usamos infNFSe/emit)."""
    doc = p("CNPJ") or p("CPF")
    nif = p("NIF") or p("cNaoNIF")
    end = p.sub("end")
    if end.find("endExt") is not None:
        ext = end.sub("endExt")
        pais = dominios.paises().get(ext("cPais"), ext("cPais"))
        mun = " / ".join(x for x in (ext("xCidade"), ext("xEstProvReg"), pais) if x)
        ibge_cep = f"{ext('cEndPost')} (ext)" if ext("cEndPost") else "-"
    elif end.find("endNac") is not None:
        cmun = end("endNac/cMun")
        mun = _municipio(cmun)
        ibge_cep = f"{cmun} / {_cep(end('endNac/CEP'))}"
    else:
        mun, ibge_cep = "-", "-"
    return {
        "doc": fmt_doc(doc) if doc else _d(nif),
        "im": _d(p("IM")),
        "fone": _fone(p("fone")),
        "nome": _d(p("xNome")),
        "mun": mun,
        "ibge_cep": ibge_cep,
        "end": _endereco(end) if end.el is not None else "-",
        "email": _d(p("email")),
    }


# --------------------------------------------------------------------------------------
# desenho
# --------------------------------------------------------------------------------------

class _Pagina:
    def __init__(self, c: Canvas):
        self.c = c
        self.y = A4[1] - 0.30 * cm  # cursor (de cima para baixo)

    # -- primitivas --------------------------------------------------------------------
    def linha(self, espessura: float = 0.5) -> None:
        self.c.setLineWidth(espessura)
        self.c.line(L, self.y, R, self.y)

    def _wrap(self, texto: str, largura: float, fonte: str, tam: float) -> list[str]:
        linhas: list[str] = []
        for paragrafo in (texto or "-").split("\n"):
            linhas.extend(simpleSplit(paragrafo, fonte, tam, largura) or [""])
        return linhas

    def _altura(self, celulas) -> float:
        alt = 0.0
        for rotulo, valor, span, opts in celulas:
            larg = COL * span - 0.2 * cm
            n = len(self._wrap(valor, larg, opts.get("fonte_valor", FONTE), opts.get("tam_valor", 7)))
            alt = max(alt, (8 if rotulo else 0) + n * 8.2 + 3)
        return alt

    def linha_celulas(self, celulas, sombra: set[int] | None = None) -> None:
        """celulas: lista de (rótulo, valor, colunas, opções). Desenha uma linha de até 4 colunas."""
        celulas = [(c + ({},))[:4] if len(c) == 3 else c for c in celulas]
        alt = self._altura(celulas)
        x = L
        for i, (rotulo, valor, span, opts) in enumerate(celulas):
            larg = COL * span
            if sombra and i in sombra:
                self.c.setFillColor(CINZA)
                self.c.rect(x, self.y - alt, larg, alt, stroke=0, fill=1)
                self.c.setFillColor(black)
            ty = self.y - 7.5
            if rotulo:
                self.c.setFont(NEGRITO, opts.get("tam_rotulo", 6))
                self.c.drawString(x + 0.12 * cm, ty, rotulo)
                ty -= 8
            if opts.get("titulo"):  # célula do título do bloco: o título é desenhado à parte, sem o "-" de vazio
                x += larg
                continue
            fonte_v, tam_v = opts.get("fonte_valor", FONTE), opts.get("tam_valor", 7)
            self.c.setFont(fonte_v, tam_v)
            for ln in self._wrap(valor, larg - 0.2 * cm, fonte_v, tam_v):
                self.c.drawString(x + 0.12 * cm, ty, ln)
                ty -= 8.2
            x += larg
        self.y -= alt

    def titulo_bloco(self, titulo: str, celulas) -> None:
        """Primeira linha de um bloco: título (coluna 1, sombreado) + campos."""
        self.linha()
        cel = [("", "", 1, {"titulo": True})] + list(celulas)
        alt = self._altura([(c + ({},))[:4] if len(c) == 3 else c for c in cel])
        self.c.setFillColor(CINZA)
        self.c.rect(L, self.y - alt, COL, alt, stroke=0, fill=1)
        self.c.setFillColor(black)
        tam = 7.0  # NT 008: títulos de bloco em 7 pt; reduz se não couber na coluna
        while tam > 5 and stringWidth(titulo, NEGRITO, tam) > COL - 0.25 * cm:
            tam -= 0.25
        self.c.setFont(NEGRITO, tam)
        self.c.drawString(L + 0.12 * cm, self.y - 9, titulo)
        self.linha_celulas(cel)

    def faixa(self, texto: str) -> None:
        """Bloco suprimido (ex.: "INTERMEDIÁRIO ... NÃO IDENTIFICADO NA NFS-e")."""
        self.linha()
        self.c.setFont(FONTE, 7)
        self.c.drawCentredString((L + R) / 2, self.y - 8, texto)
        self.y -= 11

    def texto_largo(self, rotulo: str, valor: str, tam: float = 7) -> None:
        self.linha_celulas([(rotulo, valor, 4, {"tam_valor": tam})])


LIMITE_INFO = 2000  # NT 008: informações complementares


def _informacoes(d: _X, n: _X, s: _X, v: _X) -> str:
    """Informações complementares na ordem da NT 008, separadas por " | ", com os totais aproximados por último.
    Passando do limite, só o "Inf. Cont." (xInfComp) é abreviado; os demais saem completos."""
    ic = s.sub("infoCompl")
    partes: list[str] = []
    if d("subst/chSubstda"):  # nota 8
        partes.append("NFS-e Subst.: " + d("subst/chSubstda"))
    if ic("docRef"):
        partes.append("Doc. Ref.: " + ic("docRef"))
    obra = s.sub("obra")  # nota 9
    for rotulo, caminho in (("Cód. Obra", "cObra"), ("CIB", "cCIB"), ("CEP", "end/CEP"), ("CEP Ext.", "end/endExt/cEndPost")):
        if obra(caminho):
            partes.append(f"Inf. Obra - {rotulo}: {obra(caminho)}")
    inscricoes = [obra("inscImobFisc")] if obra("inscImobFisc") else []
    imovel = d.find("IBSCBS/imovel")  # nota 10: uma ou mais unidades imobiliárias
    for un in (imovel.xpath("./*[local-name()='gUnidImob']") if imovel is not None else []):
        u = _X(un)
        for rotulo, caminho in (("CIB", "cCIB"), ("CEP", "end/CEP")):
            if u(caminho):
                partes.append(f"Inf. Imóvel - {rotulo}: {u(caminho)}")
        if u("inscImobFisc"):
            inscricoes.append(u("inscImobFisc"))
    partes += [f"Insc. Imob.: {i}" for i in inscricoes]
    if s("atvEvento/idAtvEvt"):  # nota 11
        partes.append("Cod. Evt.: " + s("atvEvento/idAtvEvt"))
    if ic("idDocTec"):
        partes.append("Doc. Tec.: " + ic("idDocTec"))
    if ic("xPed"):
        partes.append("Núm. Ped.: " + ic("xPed"))
    itens = [(x.text or "").strip() for x in (ic.el.xpath("./*[local-name()='gItemPed']/*[local-name()='xItemPed']")
                                              if ic.el is not None else [])]
    if any(itens):
        partes.append("Item Ped.: " + ", ".join(i for i in itens if i))
    if n("xOutInf"):
        partes.append("Inf. A. T. Mun.: " + n("xOutInf"))
    ce = s.sub("comExt")
    if ce("vServMoeda"):  # R-DAN-7: só no 1.01 (o 1.02 não tem o campo); o vFatura do 1.02 é opcional
        moeda = dominios.MOEDAS.get(ce("tpMoeda"), (f"moeda {ce('tpMoeda')}",))[0]
        partes.append(f"Comércio exterior: valor do serviço em moeda estrangeira {moeda} "
                      f"{fmt_money(Decimal(ce('vServMoeda')))[3:]}")
    elif ce("vFatura"):
        moeda = dominios.MOEDAS.get(ce("tpMoeda"), (f"moeda {ce('tpMoeda')}",))[0]
        partes.append(f"Comércio exterior: valor da fatura em moeda estrangeira {moeda} "
                      f"{fmt_money(Decimal(ce('vFatura')))[3:]}")

    tot = v.sub("trib/totTrib")  # nota 12: obrigatório
    prefixo = "Totais Aproximados dos Tributos cfe. Lei nº 12.741/2012: "
    if tot("pTotTribSN"):
        totais = prefixo + f"Alíquota no Simples Nacional: {_pct(tot('pTotTribSN'))}"
    elif tot.find("vTotTrib") is not None:
        totais = prefixo + (f"Federais: {_money(tot('vTotTrib/vTotTribFed'))}; Estaduais: "
                            f"{_money(tot('vTotTrib/vTotTribEst'))}; Municipais: {_money(tot('vTotTrib/vTotTribMun'))}")
    elif tot.find("pTotTrib") is not None:
        totais = prefixo + (f"Federais: {_pct(tot('pTotTrib/pTotTribFed'))}; Estaduais: "
                            f"{_pct(tot('pTotTrib/pTotTribEst'))}; Municipais: {_pct(tot('pTotTrib/pTotTribMun'))}")
    else:
        totais = prefixo + "Federais: -; Estaduais: -; Municipais: -"

    sep = " | "
    demais = sep.join(partes + [totais])
    inf_cont = ic("xInfComp")
    if inf_cont:
        espaco = LIMITE_INFO - len(demais) - len(sep) - len("Inf. Cont.: ")
        if espaco < len(inf_cont):
            inf_cont = inf_cont[:max(espaco - 3, 0)] + "..."
        return sep.join(["Inf. Cont.: " + inf_cont, demais])
    return demais


def gerar(nfse_xml: bytes, situacao: str | None = None) -> bytes:
    """Gera o PDF do DANFSe para o XML de uma NFS-e do padrão nacional.

    `situacao` ("cancelada" ou "substituida") vem dos eventos da nota e põe a marca d'água da NT 008; o XML da nota
    não muda com cancelamento nem substituição.
    """
    root = etree.fromstring(nfse_xml, etree.XMLParser(resolve_entities=False, no_network=True))
    inf_el = root.xpath("//*[local-name()='infNFSe']")
    if not inf_el:
        raise ValueError("XML sem infNFSe: não é uma NFS-e.")
    n = _X(inf_el[0])
    d = n.sub("DPS/infDPS")
    chave = (inf_el[0].get("Id") or "").removeprefix("NFS")
    homologacao = d("tpAmb") == "2"

    buf = io.BytesIO()
    c = Canvas(buf, pagesize=A4)
    c.setTitle(f"DANFSe {n('nNFSe')} - {chave}")
    c.setAuthor("easy-nfse")
    pg = _Pagina(c)

    # --- cabeçalho -------------------------------------------------------------------
    topo = pg.y
    alt_cab = 1.16 * cm
    c.setFillColor(CINZA)
    c.rect(L, topo - alt_cab, R - L, alt_cab, stroke=0, fill=1)
    c.setFillColor(black)
    if LOGO.exists():
        c.drawImage(ImageReader(str(LOGO)), 0.49 * cm, topo - 0.14 * cm - 0.85 * cm, width=4.0 * cm,
                    height=0.85 * cm, preserveAspectRatio=True, anchor="w", mask="auto")
    c.setFont(NEGRITO, 9)
    c.drawCentredString(10.5 * cm, topo - 0.42 * cm, "DANFSe v2.1")  # R-DAN-1: para todas as notas
    c.drawCentredString(10.5 * cm, topo - 0.78 * cm, "Documento Auxiliar da NFS-e")
    if homologacao:
        c.setFillColor(VERMELHO)
        c.drawCentredString(10.5 * cm, topo - 1.10 * cm, "NFS-e SEM VALIDADE JURÍDICA")
        c.setFillColor(black)
    uf_emi = n("emit/enderNac/UF")
    c.setFont(FONTE, 8)
    c.drawString(15.62 * cm, topo - 0.40 * cm, f"Município: {n('xLocEmi')}{' - ' + uf_emi if uf_emi else ''}")
    c.setFont(FONTE, 6)
    c.drawString(15.62 * cm, topo - 0.70 * cm, f"Ambiente Gerador: {n('ambGer')}")
    c.drawString(15.62 * cm, topo - 0.95 * cm, f"Tipo de Ambiente: {d('tpAmb')}")
    pg.y = topo - alt_cab

    # --- identificação ---------------------------------------------------------------
    pg.linha()
    ident_topo = pg.y
    rot = {"tam_rotulo": 7}
    pg.linha_celulas([("CHAVE DE ACESSO DA NFS-e", chave, 3, {**rot, "tam_valor": 8})])
    pg.linha_celulas([
        ("NÚMERO DA NFS-e", n("nNFSe"), 1, rot),
        ("COMPETÊNCIA DA NFS-e", _data(d("dCompet")), 1, rot),
        ("DATA E HORA DA EMISSÃO DA NFS-e", _datahora(n("dhProc")), 1, rot),
    ])
    pg.linha_celulas([
        ("NÚMERO DA DPS", d("nDPS"), 1, rot),
        ("SÉRIE DA DPS", d("serie"), 1, rot),
        ("DATA E HORA DA EMISSÃO DA DPS", _datahora(d("dhEmi")), 1, rot),
    ])
    pg.linha_celulas([
        ("EMITENTE DA NFS-e", EMITENTE.get(d("tpEmit"), "-"), 1, rot),
        ("SITUAÇÃO DA NFS-e", _situacao_cstat(n("cStat")), 1, rot),
        ("FINALIDADE", _finalidade(d, n), 1, rot),
    ], sombra={0})
    # QR Code (x = 17,48 cm; y = 1,67 cm; mín. 1,52 cm)
    qr = QrCodeWidget(CONSULTA_PUBLICA.format(chave=chave))
    b = qr.getBounds()
    lado = 1.6 * cm
    dr = Drawing(lado, lado, transform=[lado / (b[2] - b[0]), 0, 0, lado / (b[3] - b[1]), 0, 0])
    dr.add(qr)
    renderPDF.draw(dr, c, 17.48 * cm, ident_topo - 0.12 * cm - lado)
    c.setFont(FONTE, 6)
    for i, t in enumerate(("A autenticidade desta NFS-e pode ser verificada",
                           "pela leitura deste código QR ou pela consulta da",
                           "chave de acesso no portal nacional da NFS-e")):
        c.drawString(15.62 * cm, ident_topo - 0.12 * cm - lado - 0.30 * cm - i * 7, t)
    pg.y = min(pg.y, ident_topo - 0.12 * cm - lado - 0.30 * cm - 2 * 7 - 4)

    # --- prestador (emitente) ----------------------------------------------------------
    e = n.sub("emit")
    prest = d.sub("prest")
    end_e = e.sub("enderNac")
    pg.titulo_bloco("PRESTADOR / FORNECEDOR", [
        ("CNPJ / CPF / NIF", fmt_doc(e("CNPJ") or e("CPF")), 1),
        ("Indicador Municipal (Inscrição)", _d(e("IM") or prest("IM")), 1),
        ("Telefone", _fone(e("fone") or prest("fone")), 1),
    ])
    pg.linha_celulas([
        ("Nome / Nome Empresarial", _d(e("xNome")), 2),
        ("Município / Sigla UF", _municipio(end_e("cMun"), n("xLocEmi")), 1),
        ("Código IBGE / CEP", f"{end_e('cMun')} / {_cep(end_e('CEP'))}", 1),
    ])
    pg.linha_celulas([
        ("Endereço", _endereco(end_e), 2),
        ("E-mail", _d(e("email") or prest("email")), 2),
    ])
    op_simp_nac = prest("regTrib/opSimpNac")
    pg.linha_celulas([  # R-DAN-3a: regApIBSCBSSN chega com a release 4 do Simples Nacional; até lá, "-"
        ("Simples Nacional na Data de Competência", _corta(OP_SIMP_NAC.get(op_simp_nac, "-"), 37), 1),
        ("Regime de Apuração Tributária pelo SN", _corta(REG_AP_TRIB_SN.get(prest("regTrib/regApTribSN"), "-"), 77), 2),
        ("Reg. Apur. Tributária pelo SN para IBS/CBS", _corta(_d(prest("regTrib/regApIBSCBSSN")), 37), 1),
    ])

    # --- tomador / destinatário / intermediário ----------------------------------------
    if d.find("toma") is not None:
        t = _pessoa(d.sub("toma"))
        pg.titulo_bloco("TOMADOR / ADQUIRENTE", [
            ("CNPJ / CPF / NIF", t["doc"], 1), ("Indicador Municipal (Inscrição)", t["im"], 1),
            ("Telefone", t["fone"], 1),
        ])
        pg.linha_celulas([("Nome / Nome Empresarial", t["nome"], 2), ("Município / Sigla UF", t["mun"], 1),
                          ("Código IBGE / CEP", t["ibge_cep"], 1)])
        pg.linha_celulas([("Endereço", t["end"], 2), ("E-mail", t["email"], 2)])
    else:
        pg.faixa("TOMADOR/ADQUIRENTE DA OPERAÇÃO NÃO IDENTIFICADO NA NFS-e")
    ind_dest = d("indDest") or d("IBSCBS/indDest")  # 1.02 na raiz do infDPS; 1.01-RTC dentro do IBSCBS
    dest_el = d.sub("dest") if d.find("dest") is not None else d.sub("IBSCBS/dest")
    if ind_dest == "0":
        pg.faixa("O DESTINATÁRIO É O PRÓPRIO TOMADOR/ADQUIRENTE DA OPERAÇÃO")
    elif ind_dest == "1" and dest_el.el is not None:
        dd = _pessoa(dest_el)
        pg.titulo_bloco("DESTINATÁRIO DA OPERAÇÃO", [
            ("CNPJ / CPF / NIF", dd["doc"], 1), ("Telefone", dd["fone"], 1),
        ])
        pg.linha_celulas([("Nome / Nome Empresarial", dd["nome"], 2), ("Município / Sigla UF", dd["mun"], 1),
                          ("Código IBGE / CEP", dd["ibge_cep"], 1)])
        pg.linha_celulas([("Endereço", dd["end"], 2), ("E-mail", dd["email"], 2)])
    else:
        pg.faixa("DESTINATÁRIO DA OPERAÇÃO NÃO IDENTIFICADO NA NFS-e")
    if d.find("interm") is not None:
        i = _pessoa(d.sub("interm"))
        pg.titulo_bloco("INTERMEDIÁRIO DA OPERAÇÃO", [
            ("CNPJ / CPF / NIF", i["doc"], 1), ("Indicador Municipal (Inscrição)", i["im"], 1), ("Telefone", i["fone"], 1),
        ])
        pg.linha_celulas([("Nome / Nome Empresarial", i["nome"], 2), ("Município / Sigla UF", i["mun"], 1),
                          ("Código IBGE / CEP", i["ibge_cep"], 1)])
    else:
        pg.faixa("INTERMEDIÁRIO DA OPERAÇÃO NÃO IDENTIFICADO NA NFS-e")

    # --- serviço -------------------------------------------------------------------------
    s = d.sub("serv")
    cod_mun = s("cServ/cTribMun")
    pais_prest = s("locPrest/cPaisPrestacao")
    if pais_prest:
        local = f"- / - / {dominios.paises().get(pais_prest, pais_prest)}"
    else:
        local = f"{_municipio(s('locPrest/cLocPrestacao'), n('xLocPrestacao'))} / -"
    pg.titulo_bloco("SERVIÇO PRESTADO", [
        ("Código de Tributação Nacional/Municipal", f"{_ctrib(s('cServ/cTribNac'))}{' / ' + cod_mun if cod_mun else ''}", 1),
        ("Código da NBS", _nbs(s("cServ/cNBS")), 1),
        ("Local da Prestação / Sigla UF / País", local, 1),
    ])
    pg.texto_largo("", n("xTribMun") or n("xTribNac"))
    if s("cServ/cAtvSN"):  # R-DAN-3a: release 4; a linha pode ser suprimida sem dados (NT 008, nota 6)
        pg.texto_largo("Código da Atividade do Simples Nacional", _corta(s("cServ/cAtvSN"), 167))
    pg.texto_largo("Descrição do Serviço", s("cServ/xDescServ"))

    # --- tributação municipal -------------------------------------------------------------
    v = d.sub("valores")
    tm = v.sub("trib/tribMun")
    vn = n.sub("valores")
    incid = _municipio(n("cLocIncid"), n("xLocIncid")) if n("cLocIncid") else "-"
    pg.titulo_bloco("TRIBUTAÇÃO MUNICIPAL (ISSQN)", [
        ("Tipo de Tributação do ISSQN", TRIB_ISSQN.get(tm("tribISSQN"), "-"), 1),
        ("Município / Sigla UF / País de Incidência do ISSQN", incid, 2),
    ])
    reg_esp = prest("regTrib/regEspTrib")
    if (reg_esp and reg_esp != "0") or tm("tpImunidade") or tm.find("exigSusp") is not None:
        pg.linha_celulas([
            ("Regime Especial de Tributação do ISSQN", REG_ESP.get(reg_esp, "-"), 1),
            ("Tipo de Imunidade do ISSQN", _d(tm("tpImunidade")), 1),
            ("Suspensão da Exigibilidade do ISSQN", "Sim" if tm.find("exigSusp") is not None else "Não", 1),
            ("Número Processo Suspensão", _d(tm("exigSusp/nProcesso")), 1),
        ])
    # NT 009 (2.3): vDedRed virou vAjusteBC e vCalcDR virou vCalcAjusteBCISSQN; lê os dois leiautes.
    ib, ibn = d.sub("IBSCBS"), n.sub("IBSCBS")  # grupo da DPS (o que o emitente informou) e o calculado na NFS-e
    ajuste_bc = v.find("vDedRed") is not None or v.find("vAjusteBC") is not None
    # R-DAN-6: "Total de Ajustes" = ajuste do ISSQN + ajuste da base do IBS/CBS
    total_ajustes = _soma(vn("vCalcDR") or vn("vCalcAjusteBCISSQN") or v("vAjusteBC/vAjusteBCISSQN"),
                          ibn("valores/vCalcAjusteBCIBSCBS"))
    if tm.find("BM") is not None or ajuste_bc or total_ajustes or v("vDescCondIncond/vDescIncond"):
        pg.linha_celulas([
            ("Benefício Municipal", _d(tm("BM/nBM")), 1),
            ("Cálculo do BM", _money(vn("vCalcBM")), 1),
            ("Total de Ajustes (Deduções/Reduções)", _money(total_ajustes), 1),
            ("Desconto Incondicionado", _money(v("vDescCondIncond/vDescIncond")), 1),
        ])
    pg.linha_celulas([
        ("BC ISSQN", _money(vn("vBC")), 1),
        ("Alíquota Aplicada", _pct(vn("pAliqAplic")), 1),
        ("Retenção do ISSQN", RET_ISSQN.get(tm("tpRetISSQN"), "-"), 1),
        ("ISSQN Apurado", _money(vn("vISSQN")), 1),
    ])

    # --- tributação federal ---------------------------------------------------------------
    tf = v.sub("trib/tribFed")
    pg.titulo_bloco("TRIBUTAÇÃO FEDERAL (EXCETO CBS)", [
        ("IRRF", _money(tf("vRetIRRF")), 1),
        ("Contribuição Previdenciária - Retida", _money(tf("vRetCP")), 1),
        ("Contribuições Sociais - Retidas", _money(tf("vRetCSLL")), 1),
    ])
    if d("dCompet")[:4] <= "2026":  # NT 008, nota 7: só para competências até o fim de 2026
        pg.linha_celulas([
            ("PIS - Débito Apuração Própria", _money(tf("piscofins/vPis")), 1),
            ("COFINS - Débito Apuração Própria", _money(tf("piscofins/vCofins")), 1),
            ("Descrição Contrib. Sociais - Retidas", "-", 2),
        ])

    # --- IBS / CBS (R-DAN-4; NT 008, item 2.1.10) ---------------------------------------------
    # CST/cClassTrib: em IBSCBS/valores/trib no 1.02; dentro de gIBSCBS no 1.01-RTC (L10)
    cst = ib("valores/trib/CST") or ib("valores/trib/gIBSCBS/CST")
    cclass = ib("valores/trib/cClassTrib") or ib("valores/trib/gIBSCBS/cClassTrib")
    loc_incid = ibn("cLocalidadeIncid")
    pg.titulo_bloco("TRIBUTAÇÃO IBS / CBS", [
        ("CST / cClassTrib", f"{_d(cst)} / {_d(cclass)}", 1),
        ("Indicador de Operação / Código IBGE Incidência / Município Incidência / Sigla UF",
         " / ".join((_d(ib("cIndOp")), _d(loc_incid), _d(ibn("xLocalidadeIncid")),
                     _d(UF_POR_CODIGO.get(loc_incid[:2], "")))), 2),
    ])
    ajustes_ibs = ""
    if ib.el is not None:  # somatório da NT, apresentado sem o sinal
        ajustes_ibs = _soma(v("vDescCondIncond/vDescIncond"), ibn("valores/vCalcAjusteBCIBSCBS"), vn("vISSQN"),
                            tf("piscofins/vPis"), tf("piscofins/vCofins"), v("vAjusteBC/vAjusteBCIBSCBSComExt"))
        ajustes_ibs = str(abs(Decimal(ajustes_ibs))) if ajustes_ibs else ""
    iv, tot_ibs = ibn.sub("valores"), ibn.sub("totCIBS")
    pg.linha_celulas([
        ("Ajustes da Base de Cálculo", _money(ajustes_ibs), 1),
        ("Base de Cálculo Após Ajustes", _money(iv("vBC")), 1),
        ("Red. Alíquota IBS / Red. Alíquota CBS",
         " / ".join(_pct(iv(c)) for c in ("uf/pRedAliqUF", "mun/pRedAliqMun", "fed/pRedAliqCBS")), 1),
        ("Alíquota - IBS UF / IBS Mun", f"{_pct(iv('uf/pIBSUF'))} / {_pct(iv('mun/pIBSMun'))}", 1),
    ])
    pg.linha_celulas([
        ("Alíq. Efetiva Municipal - IBS", _pct(iv("mun/pAliqEfetMun")), 1),
        ("Valor Apurado Municipal - IBS", _money(tot_ibs("gIBS/gIBSMunTot/vIBSMun")), 1),
        ("Alíq. Efetiva Estadual - IBS", _pct(iv("uf/pAliqEfetUF")), 1),
        ("Valor Apurado Estadual - IBS", _money(tot_ibs("gIBS/gIBSUFTot/vIBSUF")), 1),
    ])
    pg.linha_celulas([
        ("Valor Total Apurado - IBS", _money(tot_ibs("gIBS/vIBSTot")), 1),
        ("Alíquota - CBS", _pct(iv("fed/pCBS")), 1),
        ("Alíquota Efetiva - CBS", _pct(iv("fed/pAliqEfetCBS")), 1),
        ("Valor Total Apurado - CBS", _money(tot_ibs("gCBS/vCBS")), 1),
    ])

    # --- Simples Nacional (R-DAN-5; NT 008, item 2.1.11): só pode sair do PDF para Não Optante (nota 5) ---
    if op_simp_nac != "1":
        sn = tot_ibs.sub("gTribSN")  # campos da release 4: até lá, "-"
        pg.titulo_bloco("SIMPLES NACIONAL", [
            ("Receita Bruta no Simples Nacional", _money(iv("vReceitaBrutaSN")), 1),
        ])
        pg.linha_celulas([
            ("Alíq. Total do IBS no Simples Nacional", _pct(sn("pIBSSN")), 1),
            ("Valor Apurado do IBS no Simples Nacional", _money(sn("vIBSSN")), 1),
            ("Alíq. da CBS no Simples Nacional", _pct(sn("pCBSSN")), 1),
            ("Valor Apurado da CBS no Simples Nacional", _money(sn("vCBSSN")), 1),
        ])

    # --- valor total ------------------------------------------------------------------------
    total_ret = vn("vTotalRet")
    pg.titulo_bloco("VALOR TOTAL DA NFS-e", [
        ("VALOR DA OPERAÇÃO / SERVIÇO", _money(v("vServPrest/vServ")), 1, {"tam_rotulo": 7}),
        ("Desconto Incondicionado", _money(v("vDescCondIncond/vDescIncond")), 1),
        ("Desconto Condicionado", _money(v("vDescCondIncond/vDescCond")), 1),
    ])
    # R-DAN-4: total do IBS/CBS = vIBSTot + vCBS; líquido + IBS/CBS = vTotNF, ou vLiq sem o grupo na DPS
    liquido_ibs = (tot_ibs("vTotNF") if ib.el is not None else "") or vn("vLiq")
    pg.linha_celulas([
        ("Total das Retenções (ISSQN / Federais)", _money(total_ret), 1),
        ("VALOR LÍQUIDO DA NFS-e", _money(vn("vLiq")), 1, {"tam_rotulo": 7, "fonte_valor": NEGRITO}),
        ("Total do IBS/CBS", _money(_soma(tot_ibs("gIBS/vIBSTot"), tot_ibs("gCBS/vCBS"))), 1),
        ("VALOR LÍQUIDO DA NFS-e + IBS/CBS", _money(liquido_ibs), 1, {"tam_rotulo": 7, "fonte_valor": NEGRITO}),
    ], sombra={3})

    # --- informações complementares (R-DAN-7; NT 008, item 2.1.13 e notas 8 a 12) --------------
    texto_info = _informacoes(d, n, s, v)
    pg.linha()
    c.setFont(NEGRITO, 7)
    c.drawString(L + 0.12 * cm, pg.y - 9, "INFORMAÇÕES COMPLEMENTARES")
    pg.y -= 12
    pg.texto_largo("", texto_info)

    # --- borda da página ----------------------------------------------------------------------
    c.setLineWidth(1)
    c.rect(L, 0.30 * cm, R - L, A4[1] - 0.60 * cm, stroke=1, fill=0)
    if situacao in MARCAS:
        _marca_dagua(c, MARCAS[situacao])
    c.showPage()
    c.save()
    return buf.getvalue()
