"""Monitor da documentação oficial (scripts/monitor_nfse.py), sem rede: páginas e pacotes sintéticos."""

import hashlib
import importlib.util
import io
import zipfile
from pathlib import Path

import httpx
import pytest
from lxml import html

RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("monitor_nfse", RAIZ / "scripts" / "monitor_nfse.py")
monitor = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(monitor)

GOV = "https://www.gov.br/nfse/pt-br"


def nucleo(corpo: str):
    return html.fromstring(f"<html><body><div id='content-core'>{corpo}</div></body></html>").xpath(
        "//*[@id='content-core']")[0]


def pagina(corpo: str) -> bytes:
    return f"<html><body><div id='content-core'>{corpo}</div></body></html>".encode()


def pacote(arquivos: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for nome, dados in arquivos.items():
            z.writestr(nome, dados)
    return buf.getvalue()


def sha(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


# --- leitura das páginas -------------------------------------------------------------------------------------------

def test_links_limpa_href_e_titulo_que_e_endereco():
    n = nucleo(
        '<a href="https://www.nfse.gov.br/PainelMunicipal/Login?ReturnUrl=%2fPainelMunicipal">'
        "https://www.nfse.gov.br/PainelMunicipal/Login?ReturnUrl=%2fPainelMunicipal</a>"
        '<a href="/nfse/doc.pdf/view">Anexo I</a>'
        '<a href="/nfse/outro.pdf/@@download/file">Anexo I</a>'
        '<a href="mailto:x@y">contato</a><a href="#topo">topo</a>'
    )
    assert monitor._links(n) == {
        "Anexo I": "/nfse/doc.pdf",
        "Anexo I [2]": "/nfse/outro.pdf",
        "https://www.nfse.gov.br/PainelMunicipal/Login": "https://www.nfse.gov.br/PainelMunicipal/Login",
    }


def test_tabela_com_cabecalho_em_td_e_celula_vazia():
    n = nucleo(
        "<table><tr><td>DATA</td><td>PRODUÇÃO</td><td>PRODUÇÃO RESTRITA</td></tr>"
        "<tr><td>13/03/2026</td><td>- Desligamento da regra E0675; vale a partir de 20/03/2026</td><td>—</td></tr>"
        "<tr><td>13/03/2026</td><td>Outro anúncio</td><td>Também</td></tr></table>"
    )
    assert monitor._tabela(n) == {
        # a data citada no meio do texto não parte o anúncio em dois
        "13/03/2026": "Produção: Desligamento da regra E0675; vale a partir de 20/03/2026",
        "13/03/2026 [2]": "Produção: Outro anúncio | Produção restrita: Também",
    }


def test_tabela_com_cabecalho_em_th():
    n = nucleo(
        "<table><thead><tr><th>Release</th><th>Entrada em Produção Restrita</th><th>Entrada em Produção</th></tr>"
        "</thead><tbody><tr><td>Release 4</td><td>24/12/2026</td><td>24/12/2026</td></tr></tbody></table>"
    )
    assert monitor._tabela(n) == {
        "Release 4": "Entrada em produção restrita: 24/12/2026 | Entrada em produção: 24/12/2026"}


def test_noticias_so_os_itens_da_listagem():
    n = nucleo(
        '<a href="/nfse/pt-br/noticias/releases-em-producao">Releases em produção</a>'
        '<a href="/nfse/pt-br/noticias?b_start:int=20">Próximas</a>'
        '<a href="/nfse/pt-br/noticias/releases-em-producao/view">Releases em produção</a>'
        '<a href="/nfse/pt-br/assuntos/outra">Outra página</a>'
    )
    assert monitor._noticias(n) == {"Releases em produção": "/nfse/pt-br/noticias/releases-em-producao"}


# --- esquemas XSD --------------------------------------------------------------------------------------------------

def test_zip_da_versao_pela_versao_no_endereco():
    base = f"{GOV}/biblioteca/documentacao-tecnica"
    docs = {
        "Restrita": {"href": f"{base}/producao-restrita/esquemas-xsd-producao-restrita-20261208.zip"},
        "Antigo": {"href": f"{base}/documentacao-atual/nfse-esquemas_xsd-v1-01-20260209.zip"},
        "v1.02": {"href": f"{base}/documentacao-atual/esquemas-xsd-v1.02-20261208.zip"},
        "Anexo": {"href": f"{base}/documentacao-atual/anexo-i-v1.02.pdf"},
    }
    assert monitor._zip_da_versao(docs, "1.02").endswith("esquemas-xsd-v1.02-20261208.zip")
    assert monitor._zip_da_versao(docs, "1.01").endswith("nfse-esquemas_xsd-v1-01-20260209.zip")
    assert monitor._zip_da_versao(docs, "1.03") is None


def test_hash_xsd_aplica_o_patch_so_no_101():
    original = b'<xs:pattern value="^[0-9]{14}$"/>'
    corrigido = b'<xs:pattern value="[0-9]{14}"/>'
    z = pacote({"1.01/tiposSimples_v1.01.xsd": original, "1.02/tiposSimples_v1.02.xsd": original,
                "1.02/leiame.txt": b"x"})
    assert monitor._hash_xsd(z, "1.01") == {"tiposSimples_v1.01.xsd": sha(corrigido)}
    assert monitor._hash_xsd(z, "1.02") == {"tiposSimples_v1.02.xsd": sha(original)}


@pytest.mark.parametrize("versao", monitor.VERSOES_XSD)
def test_copia_local_dos_xsd_existe(versao):
    assert "xmldsig-core-schema.xsd" in monitor._hash_xsd_local(versao)


# --- comparação com o retrato --------------------------------------------------------------------------------------

def test_renomear_sem_mudar_conteudo_nao_e_mudanca():
    antigo = {"documentacao-atual": {"Anexo I v1": {"href": "/a-v1.pdf", "sha256": "aa"},
                                     "Manual": {"href": "/m.pdf", "sha256": "bb"}}}
    novo = {"documentacao-atual": {"Anexo I": {"href": "/a.pdf", "sha256": "aa"},
                                   "Manual": {"href": "/manual.pdf", "sha256": "bb"}}}
    mudancas = monitor.comparar(antigo, novo)
    assert mudancas[0]["renomeados"] == ["Manual: /m.pdf → /manual.pdf", "Anexo I v1 → Anexo I (mesmo conteúdo)"]
    assert monitor.relevantes(mudancas) == []


def test_conteudo_novo_com_o_mesmo_nome_e_mudanca():
    antigo = {"documentacao-atual": {"Anexo I": {"href": "/a.pdf", "sha256": "aa"}}}
    novo = {"documentacao-atual": {"Anexo I": {"href": "/a.pdf", "sha256": "cc"},
                                   "NT 010": {"href": "/nt.pdf", "sha256": "dd"}}}
    [m] = monitor.relevantes(monitor.comparar(antigo, novo))
    assert m["alterados"] == ["Anexo I — conteúdo mudou (/a.pdf)"]
    assert m["novos"] == ["NT 010 — /nt.pdf"]


def test_tabela_e_xsd_comparados_linha_a_linha():
    antigo = {"cronograma-nt009": {"Release 4": "Produção: 24/12/2026"}, "xsd-v1.02": {"DPS.xsd": "aa"}}
    novo = {"cronograma-nt009": {"Release 4": "Produção: 05/01/2027", "Release 5": "Produção: 01/03/2027"},
            "xsd-v1.02": {"DPS.xsd": "bb"}}
    cron, xsd = monitor.comparar(antigo, novo)
    assert cron["alterados"] == ["Release 4: Produção: 05/01/2027"]
    assert cron["novos"] == ["Release 5: Produção: 01/03/2027"]
    assert xsd["alterados"] == ["DPS.xsd: bb"]


def test_retrato_no_formato_antigo_e_migrado():
    antigo = {
        "notas-tecnicas": ["NT 008 — /nt8.pdf"],
        "atualizacoes-e-implantacoes": ["13/03/2026 Produção: desligamento"],
    }
    novo = {"notas-tecnicas": {"NT 008": {"href": "/nt8.pdf", "sha256": "aa"}},
            "atualizacoes-e-implantacoes": {"13/03/2026": "Produção: desligamento"}}
    # sem hash no retrato antigo e mesmo endereço: nada mudou
    assert monitor.comparar(antigo, novo) == []


def test_relatorio_lista_fontes_nao_lidas_fora_da_assinatura():
    mudancas = [{"fonte": "apis", "novos": ["x"], "removidos": [], "alterados": [], "renomeados": []}]
    texto = monitor.relatorio(mudancas, "abc", ["noticias: HTTP 503"])
    assert "noticias: HTTP 503" in texto
    assert texto.endswith("<!-- nfse-monitor:abc -->")


# --- coleta completa -----------------------------------------------------------------------------------------------

def test_coletar_com_cliente_falso():
    xsd_101 = b'<xs:pattern value="^[0-9]$"/>'
    xsd_102 = b"<xs:schema/>"
    zip_101 = pacote({"1.01/DPS_v1.01.xsd": xsd_101})
    zip_102 = pacote({"1.02/DPS_v1.02.xsd": xsd_102})
    anexo = b"%PDF-1.7 anexo"
    pastas = {
        "/biblioteca/documentacao-tecnica/documentacao-atual": (
            '<a href="/nfse/pt-br/x/esquemas-xsd-v1.01-20260209.zip">XSD v1.01</a>'
            '<a href="/nfse/pt-br/x/esquemas-xsd-v1.02-20261208.zip">XSD v1.02</a>'
            '<a href="/nfse/pt-br/x/anexo-i.pdf/view">Anexo I</a>'),
        "/biblioteca/documentacao-tecnica/atualizacoes-e-implantacoes": (
            "<table><tr><th>Data</th><th>Produção</th></tr><tr><td>08/12/2026</td><td>NT 009</td></tr></table>"),
        "/noticias": '<a href="/nfse/pt-br/noticias/nt-009">NT 009 em produção</a>',
    }
    arquivos = {"/nfse/pt-br/x/esquemas-xsd-v1.01-20260209.zip": zip_101,
                "/nfse/pt-br/x/esquemas-xsd-v1.02-20261208.zip": zip_102}
    pedidos = []

    def responder(req: httpx.Request) -> httpx.Response:
        caminho = req.url.path
        pedidos.append(caminho)
        if caminho.endswith("/anexo-i.pdf"):
            return httpx.Response(404)  # o arquivo só sai pelo /@@download/file
        if caminho.endswith("/anexo-i.pdf/@@download/file"):
            return httpx.Response(200, content=anexo)
        if caminho in arquivos:
            return httpx.Response(200, content=arquivos[caminho])
        pasta = caminho.removeprefix("/nfse/pt-br")
        if pasta in pastas:
            return httpx.Response(200, content=pagina(pastas[pasta]))
        if pasta.startswith("/biblioteca") or pasta.startswith("/nfs-e-via"):
            return httpx.Response(200, content=pagina(""))
        return httpx.Response(503)

    with httpx.Client(transport=httpx.MockTransport(responder)) as cli:
        estado, falhas = monitor.coletar(cli)

    assert falhas == []
    assert estado["documentacao-atual"]["Anexo I"] == {"href": "/nfse/pt-br/x/anexo-i.pdf", "sha256": sha(anexo)}
    assert estado["atualizacoes-e-implantacoes"] == {"08/12/2026": "Produção: NT 009"}
    assert estado["noticias"] == {"NT 009 em produção": "/nfse/pt-br/noticias/nt-009"}
    assert estado["xsd-v1.01"] == {"DPS_v1.01.xsd": sha(b'<xs:pattern value="[0-9]"/>')}
    assert estado["xsd-v1.02"] == {"DPS_v1.02.xsd": sha(xsd_102)}
    # o zip é baixado uma vez só (documento e hashes dos esquemas)
    assert pedidos.count("/nfse/pt-br/x/esquemas-xsd-v1.02-20261208.zip") == 1


def test_coletar_registra_fonte_fora_do_ar():
    def responder(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/noticias"):
            return httpx.Response(503)
        return httpx.Response(200, content=pagina(""))

    with httpx.Client(transport=httpx.MockTransport(responder)) as cli:
        estado, falhas = monitor.coletar(cli)

    assert "noticias" not in estado
    assert any(f.startswith("noticias:") and "503" in f for f in falhas)
    # a documentação foi lida, mas sem os pacotes de esquemas: isso também é falha
    assert any(f.startswith("xsd-v1.02:") for f in falhas)
