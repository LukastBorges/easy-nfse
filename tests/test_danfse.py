"""Fase E do plano do leiaute 1.02: DANFSe v2.1 (NT 008 v1.03). Regras R-DAN-* em docs/leiaute-102/plano.md, seção 3.6.

NFS-e sintéticas 1.01 e 1.02 em volta de DPS montadas pelo app; o grupo IBSCBS calculado pela Sefin é acrescentado à
mão (valores fictícios).
"""

import datetime as dt
import io
from decimal import Decimal

import pdfplumber
from lxml import etree
from test_core import _nfse, dados, template
from test_leiaute import CHAVE_102, emissao, exportacao, nfse_102

from easy_nfse import danfse, dps, importers
from easy_nfse.importers import danfse_pdf

N = dps.NS


def _sub(pai, caminho: str, texto: str | None = None):
    el = pai
    for nome in caminho.split("/"):
        achado = el.find(f"{{{N}}}{nome}")
        el = achado if achado is not None else etree.SubElement(el, f"{{{N}}}{nome}")
    if texto is not None:
        el.text = texto
    return el


def _com_ibscbs_calculado(xml: bytes) -> bytes:
    """Acrescenta o grupo IBSCBS que a Sefin calcula na NFS-e (NFSe/infNFSe/IBSCBS), com valores fictícios."""
    raiz = etree.fromstring(xml)
    inf = raiz.find(f"{{{N}}}infNFSe")
    dps_el = inf.find(f"{{{N}}}DPS")
    ib = etree.Element(f"{{{N}}}IBSCBS")
    dps_el.addprevious(ib)
    for caminho, valor in [
        ("cLocalidadeIncid", "3106200"), ("xLocalidadeIncid", "Belo Horizonte"), ("valores/vBC", "27500.00"),
        ("valores/vCalcAjusteBCIBSCBS", "100.00"),
        ("valores/uf/pIBSUF", "0.10"), ("valores/uf/pRedAliqUF", "0.00"), ("valores/uf/pAliqEfetUF", "0.10"),
        ("valores/mun/pIBSMun", "0.00"), ("valores/mun/pRedAliqMun", "0.00"), ("valores/mun/pAliqEfetMun", "0.00"),
        ("valores/fed/pCBS", "0.90"), ("valores/fed/pRedAliqCBS", "0.00"), ("valores/fed/pAliqEfetCBS", "0.90"),
        ("totCIBS/vTotNF", "27775.00"), ("totCIBS/gIBS/vIBSTot", "27.50"),
        ("totCIBS/gIBS/gIBSUFTot/vIBSUF", "27.50"), ("totCIBS/gIBS/gIBSMunTot/vIBSMun", "0.00"),
        ("totCIBS/gCBS/vCBS", "247.50"),
    ]:
        _sub(ib, caminho, valor)
    return etree.tostring(raiz)


def _texto(pdf: bytes) -> str:
    with pdfplumber.open(io.BytesIO(pdf)) as p:
        assert len(p.pages) == 1  # NT 008: página única
        return p.pages[0].extract_text()


def _pdf_102(**over) -> bytes:
    root, _ = dps.montar(exportacao(), emissao(**over))
    return danfse.gerar(_com_ibscbs_calculado(nfse_102(root)))


def test_cabecalho_v21_nos_dois_leiautes():  # R-DAN-1
    root, _ = dps.montar(template(), dados())  # 1.01
    assert "DANFSe v2.1" in _texto(danfse.gerar(_nfse(root)))
    assert "DANFSe v2.1" in _texto(_pdf_102())


def test_chave_alfanumerica():  # R-DAN-1, L9
    assert CHAVE_102 in _texto(_pdf_102())


def test_prestador_com_regime_do_sn_para_ibs_cbs():  # R-DAN-3a
    texto = _texto(_pdf_102())
    assert "Reg. Apur. Tributária pelo SN para IBS/CBS" in texto
    assert "Optante - Microempresa ou Empresa de ..." in texto  # descrição cortada em 37 caracteres
    assert "Código da Atividade do Simples Nacional" not in texto  # sem cAtvSN: a linha sai (nota 6)


def test_bloco_ibs_cbs_com_os_dados_da_nota():  # R-DAN-4
    texto = _texto(_pdf_102())
    assert "410 / 410004" in texto
    assert "- / 3106200 / Belo Horizonte / MG" in texto  # sem cIndOp na exportação
    assert "R$ 27.500,00" in texto  # base após ajustes
    assert "0,10% / 0,00%" in texto  # alíquotas IBS UF / Mun
    assert "R$ 27,50" in texto and "R$ 247,50" in texto  # IBS e CBS apurados
    assert "R$ 275,00" in texto  # total do IBS/CBS = vIBSTot + vCBS
    assert "R$ 27.775,00" in texto  # líquido + IBS/CBS = vTotNF


def test_sem_grupo_ibs_cbs():  # R-DAN-4
    root, _ = dps.montar(template(), dados())
    texto = _texto(danfse.gerar(_nfse(root)))
    assert "- / -" in texto and "- / - / - / -" in texto
    assert "Total do IBS/CBS" in texto


def test_bloco_simples_nacional_so_para_optante():  # R-DAN-5
    assert "SIMPLES NACIONAL" in _texto(_pdf_102())  # ME/EPP: obrigatório
    assert "Receita Bruta no Simples Nacional" in _texto(_pdf_102())
    from easy_nfse.models import Prestador
    t = template(prestador=Prestador(documento="51925143000145", cod_municipio="4314902", op_simp_nac="1"),
                 tributacao=template().tributacao.model_copy(update={"p_tot_trib_sn": ""}))
    root, _ = dps.montar(t, dados())
    assert "Receita Bruta no Simples Nacional" not in _texto(danfse.gerar(_nfse(root)))


def test_rotulo_total_de_ajustes():  # R-DAN-6
    texto = _texto(_pdf_102())
    assert "Total de Ajustes (Deduções/Reduções)" in texto and "Total Deduções/Reduções" not in texto
    assert "R$ 100,00" in texto  # vCalcAjusteBCIBSCBS


def test_informacoes_complementares_na_ordem_da_nt():  # R-DAN-7
    root, _ = dps.montar(exportacao(), emissao(subst=dps.Substituicao(CHAVE_102, "99", "Descrição corrigida")))
    inf = root.find(f"{{{N}}}infDPS")
    serv = inf.find(f"{{{N}}}serv")
    compl = _sub(serv, "infoCompl")
    _sub(compl, "docRef", "Contrato 42")
    _sub(compl, "xPed", "PO-7")
    _sub(compl, "xInfComp", "Pagamento em 30 dias")
    nfse = etree.fromstring(nfse_102(root))
    etree.SubElement(nfse.find(f"{{{N}}}infNFSe"), f"{{{N}}}xOutInf").text = "Lei 1234"
    texto = danfse._informacoes(*_partes(etree.tostring(nfse)))
    ordem = ["Inf. Cont.: Pagamento", "NFS-e Subst.: " + CHAVE_102, "Doc. Ref.: Contrato 42", "Núm. Ped.: PO-7",
             "Inf. A. T. Mun.: Lei 1234", "Totais Aproximados dos Tributos cfe. Lei nº 12.741/2012: Alíquota no "
             "Simples Nacional: 6,00%"]
    posicoes = [texto.index(t) for t in ordem]
    assert posicoes == sorted(posicoes) and " | " in texto
    assert "moeda estrangeira" not in texto  # o 1.02 não tem vServMoeda


def test_comercio_exterior_so_no_101():  # R-DAN-7
    root, _ = dps.montar(exportacao(), emissao(versao="1.01"))
    assert "Comércio exterior: valor do serviço em moeda estrangeira USD 5.000,00" in danfse._informacoes(
        *_partes(_nfse(root)))


def test_inf_cont_longo_e_abreviado_sem_perder_os_totais():  # R-DAN-7
    root, _ = dps.montar(exportacao(), emissao())
    _sub(root.find(f"{{{N}}}infDPS/{{{N}}}serv"), "infoCompl/xInfComp", "x" * 1999)
    texto = danfse._informacoes(*_partes(nfse_102(root)))
    assert len(texto) <= danfse.LIMITE_INFO and texto.endswith("Alíquota no Simples Nacional: 6,00%")
    assert "x..." in texto


def test_pis_cofins_so_ate_2026():  # NT 008, nota 7
    root, _ = dps.montar(template(), dados())
    assert "PIS - Débito Apuração Própria" in _texto(danfse.gerar(_nfse(root)))
    xml = _nfse(root).replace(f"<dCompet>{dados().competencia.isoformat()}".encode(), b"<dCompet>2027-01-04")
    assert "PIS - Débito Apuração Própria" not in _texto(danfse.gerar(xml))


def test_leitor_de_pdf_com_danfse_v21():  # Fase E: blocos novos não confundem os rótulos
    campos, texto = danfse_pdf.extrair(_pdf_102())
    k = importers._de_campos(campos, texto)
    p, s = k["prestador"], k["servico"]
    assert (p.documento, p.op_simp_nac, p.reg_ap_trib_sn) == ("51925143000145", "3", "1")
    assert s.c_trib_nac == "010101" and s.c_nbs == "115022000"
    assert k["origem"].chave_acesso == CHAVE_102
    assert Decimal(k["ultimo_valor"]) == Decimal("27500")
    assert k["tomador"].nome == "ACME Inc."


def _partes(xml: bytes):
    """(d, n, s, v) como em danfse.gerar, para testar as informações complementares sem gerar o PDF."""
    raiz = etree.fromstring(xml)
    n = danfse._X(raiz.xpath("//*[local-name()='infNFSe']")[0])
    d = n.sub("DPS/infDPS")
    return d, n, d.sub("serv"), d.sub("valores")


def test_data_de_hoje_na_competencia_do_ajudante():
    assert emissao().competencia <= dt.date.today()
