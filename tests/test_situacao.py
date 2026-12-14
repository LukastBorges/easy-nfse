"""F1 do plano de eventos: situação da nota (atualização pelo ADN com plano B na Sefin), telas, estatísticas e
DANFSe com marca d'água. Regras em docs/eventos/plano.md."""

import datetime as dt
from decimal import Decimal

import httpx
import pytest
from fakes import CertFalso, evento_xml, fim_da_fila, item_adn, resposta_adn
from fastapi.testclient import TestClient

from easy_nfse import adn, danfse, estatisticas, sefin, storage
from easy_nfse import app as webapp
from easy_nfse.certificado import CertificadoError
from easy_nfse.models import Config, Emissao

CNPJ = "51925143000145"
CHAVE = "3106200" + "2" + "2" + CNPJ + "0" * 26 + "7"


def _emissao(chave=CHAVE, dias=1, **over) -> Emissao:
    base = dict(chave_acesso=chave, id_dps="DPS" + "1" * 42, serie="1", n_dps=1, ambiente="2", template_id="x",
                template_nome="t", valor="100.00", competencia="2026-12-01", versao_leiaute="1.02",
                emitida_em=dt.datetime.now() - dt.timedelta(days=dias))
    base.update(over)
    return Emissao(**base)


def _cert(doc=CNPJ, id_="c1", vencido=False, dias=300):
    return {"id": id_, "ok": True, "vencido": vencido, "documento": doc,
            "validade": dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=dias)}


# --- D4: certificado do evento ------------------------------------------------------------

def test_certificado_exato_primeiro():
    certs = [_cert("51925143000226", "raiz"), _cert(CNPJ, "exato", dias=10), _cert(CNPJ, "vencido", vencido=True)]
    assert webapp.certificado_para_evento(certs, CNPJ)["id"] == "exato"


def test_certificado_da_mesma_raiz_so_na_falta_do_exato():
    assert webapp.certificado_para_evento([_cert("51925143000226", "raiz")], CNPJ)["id"] == "raiz"
    assert webapp.certificado_para_evento([_cert("99999999000191")], CNPJ) is None
    assert webapp.certificado_para_evento([_cert("52998224725")], "52998224726") is None  # CPF: sem raiz


# --- T1.1: atualizar a situação -----------------------------------------------------------

@pytest.fixture
def clientes(monkeypatch, dados):
    """Troca certificado e clientes por falsos; `rotas` diz o que o ADN e a Sefin respondem."""
    chamadas = {"adn": [], "sefin": []}
    rotas = {"adn": lambda req: resposta_adn([]), "sefin": lambda req: httpx.Response(404)}
    monkeypatch.setattr(webapp, "info_certificados", lambda cfg: [_cert()])
    monkeypatch.setattr(webapp, "abrir_certificado", lambda cfg, cid: CertFalso(CNPJ))

    def criar_adn(cert, ambiente, **kw):
        def h(req):
            chamadas["adn"].append((ambiente, req.url.path))
            return rotas["adn"](req)
        return adn.AdnClient(cert, ambiente, transport=httpx.MockTransport(h))

    def criar_sefin(cert, ambiente, *, versao, **kw):
        def h(req):
            chamadas["sefin"].append((ambiente, versao, req.url.path.rsplit("/eventos/", 1)[-1]))
            return rotas["sefin"](req)
        return sefin.SefinClient(cert, ambiente, versao=versao, transport=httpx.MockTransport(h))

    monkeypatch.setattr(webapp, "criar_adn", criar_adn)
    monkeypatch.setattr(webapp, "criar_sefin", criar_sefin)
    return rotas, chamadas


def test_atualiza_pelo_adn(clientes):
    rotas, chamadas = clientes
    e = storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    ev = evento_xml(CHAVE, "101101", cMotivo="1", xMotivo="Erro na emissão")
    rotas["adn"] = lambda req: resposta_adn([item_adn(1, CHAVE, b"<NFSe/>", "NFSE"), item_adn(2, CHAVE, ev)])
    (storage.DATA_DIR / e.pasta / "danfse.pdf").write_bytes(b"%PDF")
    evs = webapp.atualizar_eventos(Config(ambiente="1"), e)  # config em Produção, nota da restrita (D3)
    assert [x.tipo for x in evs] == ["101101"]
    assert chamadas["adn"] == [("2", "/contribuintes/NFSe/" + CHAVE + "/Eventos")]
    assert chamadas["sefin"] == []
    assert not (storage.DATA_DIR / e.pasta / "danfse.pdf").exists()  # situação mudou: PDF refeito
    assert storage.indice_eventos()[CHAVE]["atualizado_em"]


@pytest.mark.parametrize("resposta", [
    lambda req: resposta_adn(status="REJEICAO", erros=[{"Codigo": "E2213", "Descricao": "expirado"}]),
    lambda req: fim_da_fila("E2241"),  # o ADN não reconhece o certificado como parte da nota
    lambda req: httpx.Response(503),
])
def test_plano_b_na_sefin_quando_o_adn_falha(clientes, resposta):
    rotas, chamadas = clientes
    e = storage.save_emissao(_emissao(ambiente="1", versao_leiaute="1.01"), b"<DPS/>", None, {})
    rotas["adn"] = resposta
    ev = evento_xml(CHAVE, "105102", chSubstituta="8" * 50, cMotivo="99")
    rotas["sefin"] = lambda req: (httpx.Response(200, json={"eventoXmlGZipB64": __import__("fakes").b64(ev)})
                                  if req.url.path.endswith("/105102/1") else httpx.Response(404))
    evs = webapp.atualizar_eventos(Config(), e)
    assert [x.tipo for x in evs] == ["105102"]
    assert [c[2] for c in chamadas["sefin"]] == [f"{t}/1" for t in webapp.PLANO_B]
    assert {(c[0], c[1]) for c in chamadas["sefin"]} == {("1", "1.01")}  # ambiente e versão da nota (D3)


def test_adn_vazio_em_nota_recente_confere_na_sefin(clientes):  # dúvida 11.6
    rotas, chamadas = clientes
    e = storage.save_emissao(_emissao(dias=2), b"<DPS/>", None, {})
    rotas["adn"] = lambda req: fim_da_fila("E2240")
    webapp.atualizar_eventos(Config(), e)
    assert [c[2] for c in chamadas["sefin"]] == ["101101/1", "105102/1"]


def test_adn_vazio_em_nota_antiga_nao_consulta_a_sefin(clientes):
    rotas, chamadas = clientes
    e = storage.save_emissao(_emissao(dias=90), b"<DPS/>", None, {})
    rotas["adn"] = lambda req: fim_da_fila("E2240")
    assert webapp.atualizar_eventos(Config(), e) == []
    assert chamadas["sefin"] == []


def test_sem_certificado(dados, monkeypatch):
    monkeypatch.setattr(webapp, "info_certificados", lambda cfg: [])
    e = storage.save_emissao(_emissao(), b"<DPS/>", None, {})
    with pytest.raises(CertificadoError, match="51.925.143/0001-45"):
        webapp.atualizar_eventos(Config(), e)


# --- rotas ----------------------------------------------------------------------------------

def test_rotas_da_nota(clientes):
    rotas, _ = clientes
    storage.save_emissao(_emissao(), b"<DPS/>", None, {})
    ev = evento_xml(CHAVE, "101101", cMotivo="1", xMotivo="Erro na emissão da nota")
    rotas["adn"] = lambda req: resposta_adn([item_adn(2, CHAVE, ev)])
    cli = TestClient(webapp.app)
    r = cli.get(f"/emissoes/{CHAVE}/detalhes")  # declarada antes de /emissoes/{chave}/{arquivo}
    assert r.status_code == 200 and "Nenhum evento conhecido" in r.text
    r = cli.post(f"/emissoes/{CHAVE}/eventos/atualizar")
    assert r.status_code == 200 and "Cancelamento de NFS-e" in r.text and "Situação atualizada" in r.text
    assert "nota-atualizada" in r.headers["HX-Trigger"]
    nome = storage.eventos_de(CHAVE)[0].arquivo.rsplit("/", 1)[-1]
    assert cli.get(f"/emissoes/{CHAVE}/eventos/{nome}").content == ev
    assert cli.get(f"/emissoes/{CHAVE}/eventos/nada.xml").status_code == 404
    assert cli.get("/emissoes/" + "9" * 50 + "/detalhes").status_code == 404


def test_rota_atualizar_mostra_o_erro(dados, monkeypatch):
    monkeypatch.setattr(webapp, "info_certificados", lambda cfg: [])
    storage.save_emissao(_emissao(), b"<DPS/>", None, {})
    r = TestClient(webapp.app).post(f"/emissoes/{CHAVE}/eventos/atualizar")
    assert "Não consegui atualizar" in r.text and "HX-Trigger" not in r.headers


def test_evento_provisorio_nao_e_baixado(dados):
    storage.save_emissao(_emissao(), b"<DPS/>", None, {})
    storage.registrar_provisorio(CHAVE, "105102", ch_substituta="8" * 50)
    assert TestClient(webapp.app).get(f"/emissoes/{CHAVE}/eventos/PROVISORIO105102.xml").status_code == 404


# --- T1.3/T1.4: telas -----------------------------------------------------------------------

def test_historico_mostra_a_situacao(dados):
    for i, tipo in enumerate(["101101", "105102", "101103", None]):
        chave = CHAVE[:-2] + f"{i}7"
        storage.save_emissao(_emissao(chave=chave, ambiente="1", numero_nfse=str(100 + i)), b"<DPS/>", None, {})
        if tipo:
            storage.salvar_evento(chave, evento_xml(chave, tipo, chSubstituta="8" * 50, cMotivo="1"))
    html = TestClient(webapp.app).get("/historico").text
    for est in ("cancelada", "substituida", "analise_pendente", "autorizada"):
        assert f'data-situacao="{est}"' in html
    assert "cancelada</span>" in html and "substituída</span>" in html and "em análise</span>" in html
    assert 'value="cancelada" data-filtro-por="situacao"' in html  # chip do filtro
    assert "line-through" in html
    assert 'id="lista-emissoes"' in html and "data-abrir-nota" in html


def test_home_mostra_a_situacao(dados):
    from easy_nfse.models import Prestador, Servico, Template
    storage.save_prestador(Prestador(id="aaaa0003", documento=CNPJ, cod_municipio="3106200", nome="P"))
    storage.save_template(Template(id="bbbb0003", nome="t", prestador_id="aaaa0003",
                                   servico=Servico(c_trib_nac="010101", cod_municipio_prestacao="3106200")))
    storage.save_emissao(_emissao(ambiente="1", template_id="bbbb0003"), b"<DPS/>", None, {})
    storage.salvar_evento(CHAVE, evento_xml(CHAVE, "101101", cMotivo="1"))
    assert "cancelada</span>" in TestClient(webapp.app).get("/").text


# --- T1.5: estatísticas sem canceladas e substituídas (R-SIT-6) ----------------------------

def test_estatisticas_excluem_canceladas_nos_dois_periodos():
    def e(chave, comp, valor):
        return _emissao(chave=chave, ambiente="1", competencia=comp, valor=valor)
    emissoes = [e("A", "2026-11-10", "100"), e("B", "2026-11-12", "50"), e("C", "2025-11-10", "70"),
                e("D", "2025-11-11", "30"), e("E", "2026-11-13", "40")]
    sits = {"B": "cancelada", "D": "substituida", "E": "autorizada"}
    r = estatisticas.resumir(emissoes, "ano", hoje=dt.date(2026, 12, 14), situacoes=sits)
    assert r.total == Decimal("140") and r.notas == 2 and r.canceladas == 1
    assert r.anterior == Decimal("70")


# --- T1.6: DANFSe (R-DAN-1 a R-DAN-4) --------------------------------------------------------

from test_leiaute import emissao as dados_emissao, exportacao, nfse_102  # noqa: E402

from easy_nfse import dps  # noqa: E402


def _nfse(**over_template):
    root, _ = dps.montar(exportacao(**over_template), dados_emissao())
    return nfse_102(root)


def _caracteres(pdf: bytes) -> str:
    """Todos os caracteres da página, na ordem do conteúdo (o texto girado não sai inteiro no extract_text)."""
    import io

    import pdfplumber
    with pdfplumber.open(io.BytesIO(pdf)) as p:
        return "".join(c["text"] for pg in p.pages for c in pg.chars)


@pytest.mark.parametrize("situacao,marca", [("cancelada", "CANCELADA"), ("substituida", "SUBSTITUÍDA"), (None, None)])
def test_marca_dagua(situacao, marca):  # R-DAN-1
    texto = _caracteres(danfse.gerar(_nfse(), situacao=situacao))
    for m in ("CANCELADA", "SUBSTITUÍDA"):
        assert (m in texto) is (m == marca)


def test_rota_do_pdf_usa_a_situacao(dados):  # R-DAN-4
    e = storage.save_emissao(_emissao(), b"<DPS/>", _nfse(), {})
    storage.salvar_evento(CHAVE, evento_xml(CHAVE, "101101", cMotivo="1"))
    assert "CANCELADA" in _caracteres(TestClient(webapp.app).get(f"/emissoes/{CHAVE}/danfse.pdf").content)
    assert (storage.DATA_DIR / e.pasta / "danfse.pdf").exists()


def _texto(pdf: bytes) -> str:
    import io

    import pdfplumber
    with pdfplumber.open(io.BytesIO(pdf)) as p:
        return " ".join(pg.extract_text() or "" for pg in p.pages)


def test_substituta_mostra_a_chave_substituida():  # R-DAN-2
    root, _ = dps.montar(exportacao(), dados_emissao())
    inf = root.find(f"{{{dps.NS}}}infDPS")
    subst = inf.makeelement(f"{{{dps.NS}}}subst")
    for tag, val in (("chSubstda", "8" * 50), ("cMotivo", "99"), ("xMotivo", "Correção da descrição")):
        el = subst.makeelement(f"{{{dps.NS}}}{tag}")
        el.text = val
        subst.append(el)
    inf.find(f"{{{dps.NS}}}cLocEmi").addnext(subst)
    texto = _texto(danfse.gerar(nfse_102(root)))
    assert "NFS-e Subst.:" in texto and "8" * 50 in texto.replace(" ", "")


@pytest.mark.parametrize("cstat,texto", [
    ("100", "NFS-e Gerada"), ("107", "NFS-e MEI"), ("102", "NFS-e de Decisão Judicial ou Administ..."),
    ("101", "101"),  # não existe no leiaute
])
def test_situacao_do_cstat(cstat, texto):  # R-DAN-3
    assert danfse._situacao_cstat(cstat) == texto
