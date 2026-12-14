"""F2 do plano de eventos: cancelamento (e101101) e cancelamento por análise fiscal (e101103) pela Sefin.

Sem rede: a Sefin e o ADN são transportes falsos; o certificado é gerado no teste. Regras em docs/eventos/plano.md.
"""

import base64
import datetime as dt
import gzip
import json

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, pkcs12
from cryptography.x509.oid import NameOID
from fakes import b64, evento_xml, resposta_adn
from fastapi.testclient import TestClient
from lxml import etree

from easy_nfse import adn, dps, eventos, sefin, storage
from easy_nfse import app as webapp
from easy_nfse.certificado import Certificado
from easy_nfse.models import Emissao

CNPJ = "51925143000145"
CHAVE = "3106200" + "2" + "2" + CNPJ + "0" * 26 + "7"
MOTIVO = "Valor digitado errado na emissão"


@pytest.fixture(scope="module")
def cert() -> Certificado:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"EMPRESA TESTE LTDA:{CNPJ}")])
    now = dt.datetime.now(dt.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
         .serial_number(1).not_valid_before(now).not_valid_after(now + dt.timedelta(days=30))
         .sign(key, hashes.SHA256()))
    pfx = pkcs12.serialize_key_and_certificates(b"t", key, c, None, BestAvailableEncryption(b"senha"))
    return Certificado.load(pfx, "senha")


def _info(doc=CNPJ):
    return {"id": "c1", "ok": True, "vencido": False, "documento": doc,
            "validade": dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=300)}


def _emissao(**over) -> Emissao:
    base = dict(chave_acesso=CHAVE, id_dps="DPS" + "1" * 42, serie="1", n_dps=1, ambiente="2", template_id="x",
                template_nome="t", valor="100.00", competencia="2026-12-01", versao_leiaute="1.02",
                numero_nfse="12", emitida_em=dt.datetime.now() - dt.timedelta(days=1))
    base.update(over)
    return Emissao(**base)


def _aceito(tipo="101101", **grupo) -> httpx.Response:
    xml = evento_xml(CHAVE, tipo, cMotivo="1", xMotivo=MOTIVO, **grupo)
    return httpx.Response(201, json={"tipoAmbiente": 2, "versaoAplicativo": "SefinNacional_1.8.0",
                                     "dataHoraProcessamento": "2026-12-14T10:00:00-03:00",
                                     "eventoXmlGZipB64": b64(xml)})


def _recusa(codigo: str, descricao: str = "Rejeição") -> httpx.Response:
    return httpx.Response(400, json={"erro": [{"codigo": codigo, "descricao": descricao}]})


@pytest.fixture
def sefin_falsa(monkeypatch, dados, cert):
    """Certificado e clientes falsos. `rotas["post"]`/`rotas["get"]` dizem o que a Sefin responde; `pedidos`
    guarda o que foi enviado (método, base, caminho, corpo) e se havia emissão em andamento (D6)."""
    pedidos = []
    rotas = {"post": lambda req: _aceito(), "get": lambda req: httpx.Response(404),
             "adn": lambda req: resposta_adn([])}
    monkeypatch.setattr(webapp, "info_certificados", lambda cfg: [_info()])
    monkeypatch.setattr(webapp, "abrir_certificado", lambda cfg, cid: cert)

    def criar_sefin(c, ambiente, *, versao, **kw):
        def h(req):
            pedidos.append({"metodo": req.method, "ambiente": ambiente, "versao": versao, "caminho": req.url.path,
                            "corpo": req.content, "emitindo": webapp._emitindo})
            return rotas["post" if req.method == "POST" else "get"](req)
        return sefin.SefinClient(c, ambiente, versao=versao, transport=httpx.MockTransport(h))

    def criar_adn(c, ambiente, **kw):
        def h(req):
            pedidos.append({"metodo": "ADN", "caminho": req.url.path})
            return rotas["adn"](req)
        return adn.AdnClient(c, ambiente, transport=httpx.MockTransport(h))

    monkeypatch.setattr(webapp, "criar_sefin", criar_sefin)
    monkeypatch.setattr(webapp, "criar_adn", criar_adn)
    return rotas, pedidos


def _postar(c_motivo="1", x_motivo=MOTIVO, tipo="101101", chave=CHAVE):
    return TestClient(webapp.app).post(f"/emissoes/{chave}/cancelar",
                                       data={"tipo": tipo, "c_motivo": c_motivo, "x_motivo": x_motivo})


def _pedido_enviado(pedidos) -> etree._Element:
    post = next(p for p in pedidos if p["metodo"] == "POST")
    corpo = json.loads(post["corpo"])
    return etree.fromstring(gzip.decompress(base64.b64decode(corpo["pedidoRegistroEventoXmlGZipB64"])))


# --- pedido e transporte ----------------------------------------------------------------

def test_pedido_enviado(sefin_falsa, cert):  # R-PED-1..8, R-PED-10, R-API-1, D3, D4
    rotas, pedidos = sefin_falsa
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    assert _postar().status_code == 200
    post = next(p for p in pedidos if p["metodo"] == "POST")
    assert (post["ambiente"], post["versao"]) == ("2", "1.02")  # ambiente da nota; a restrita só aceita 1.02
    assert post["caminho"] == f"/SefinNacional/nfse/{CHAVE}/eventos"
    raiz = _pedido_enviado(pedidos)
    dps.validar_xsd(raiz, "1.02", "pedRegEvento")
    inf = raiz.find(f"{{{dps.NS}}}infPedReg")
    assert inf.get("Id") == f"PRE{CHAVE}101101"
    assert inf.findtext(f"{{{dps.NS}}}tpAmb") == "2"
    assert inf.findtext(f"{{{dps.NS}}}CNPJAutor") == CNPJ  # documento da chave
    assert inf.findtext(f".//{{{dps.NS}}}xDesc") == "Cancelamento de NFS-e"
    assert inf.findtext(f".//{{{dps.NS}}}xMotivo") == MOTIVO
    assert etree.QName(raiz[-1]).localname == "Signature"
    try:
        import xmlsec
    except Exception:  # noqa: BLE001
        return
    xmlsec.tree.add_ids(raiz, ["Id"])
    ctx = xmlsec.SignatureContext()
    pub = cert.cert.public_key().public_bytes(serialization.Encoding.PEM,
                                              serialization.PublicFormat.SubjectPublicKeyInfo)
    ctx.key = xmlsec.Key.from_memory(pub, xmlsec.constants.KeyDataFormatPem)
    ctx.verify(raiz[-1])


def test_envio_dentro_de_emissao_em_andamento(sefin_falsa):  # D6
    rotas, pedidos = sefin_falsa
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    _postar()
    assert next(p for p in pedidos if p["metodo"] == "POST")["emitindo"] > 0


def test_sucesso_grava_evento_apaga_danfse_e_muda_situacao(sefin_falsa):  # R-CAN-7
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    e = storage.find_emissao(CHAVE)
    (storage.DATA_DIR / e.pasta / "danfse.pdf").write_bytes(b"%PDF")
    r = _postar()
    assert "Nota cancelada." in r.text
    assert "nota-atualizada" in r.headers["HX-Trigger"]
    assert not (storage.DATA_DIR / e.pasta / "danfse.pdf").exists()
    [ev] = storage.eventos_de(CHAVE)
    assert ev.tipo == "101101" and not ev.provisorio
    assert (storage.DATA_DIR / ev.arquivo).exists()
    assert (storage.DATA_DIR / e.pasta / "eventos" / f"PRE{CHAVE}101101.xml").exists()  # pedido guardado
    assert webapp.situacoes()[CHAVE].estado == "cancelada"


def test_aceito_sem_xml_registra_provisorio(sefin_falsa):  # R-SIT-5
    rotas, _ = sefin_falsa
    rotas["post"] = lambda req: httpx.Response(201, json={"tipoAmbiente": 2})
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    r = _postar()
    assert "próxima atualização" in r.text
    [ev] = storage.eventos_de(CHAVE)
    assert ev.provisorio and ev.tipo == "101101" and ev.x_motivo == MOTIVO
    assert webapp.situacoes()[CHAVE].estado == "cancelada"


def test_analise_fiscal(sefin_falsa):  # R-ANA-1, R-PED-10
    rotas, pedidos = sefin_falsa
    rotas["post"] = lambda req: _aceito("101103")
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    r = _postar(tipo="101103")
    assert "análise fiscal enviado" in r.text
    xdesc = _pedido_enviado(pedidos).findtext(f".//{{{dps.NS}}}xDesc")
    assert xdesc == "Solicitação de Análise Fiscal para Cancelamento de NFS-e"
    assert webapp.situacoes()[CHAVE].estado == "analise_pendente"


# --- rejeições (seção 3.9) ----------------------------------------------------------------

@pytest.mark.parametrize("codigo,trecho,analise", [
    ("E0822", "O prazo de cancelamento definido pela prefeitura acabou", True),
    ("E0823", "passa do limite de cancelamento direto", True),
    ("E0824", "sem tomador identificado", True),
    ("E0820", "A prefeitura bloqueou este evento", False),
    ("E0827", "tributos recolhidos", False),
    ("E0812", "Use o certificado do documento 51.925.143/0001-45", False),
    ("E1831", "ainda não chegou ao Ambiente Nacional", False),
    ("E0714", "recusou a assinatura", False),
])
def test_rejeicao_mostra_o_que_fazer(sefin_falsa, codigo, trecho, analise):  # R-CAN-5, seção 3.9
    rotas, _ = sefin_falsa
    rotas["post"] = lambda req: _recusa(codigo, "Texto da Sefin")
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    html = _postar().text
    assert "A Sefin recusou o pedido" in html
    assert trecho in html and "Texto da Sefin" in html
    assert ("cancelar?tipo=101103" in html) is analise
    assert storage.eventos_de(CHAVE) == []
    assert MOTIVO in html  # o que foi digitado continua no formulário


# --- R-CAN-6: idempotência e falhas de rede ----------------------------------------------

def _timeout(req):
    raise httpx.ReadTimeout("sem resposta", request=req)


def test_timeout_com_evento_existente_e_sucesso(sefin_falsa):  # R-CAN-6
    rotas, pedidos = sefin_falsa
    rotas["post"] = _timeout
    rotas["get"] = lambda req: httpx.Response(200, json={"eventoXmlGZipB64": b64(
        evento_xml(CHAVE, "101101", cMotivo="1", xMotivo=MOTIVO))})
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    assert "Nota cancelada." in _postar().text
    assert any(p["metodo"] == "GET" and p["caminho"].endswith("/eventos/101101/1") for p in pedidos)
    assert webapp.situacoes()[CHAVE].estado == "cancelada"


def test_timeout_sem_evento_oferece_tentar_de_novo(sefin_falsa):  # R-CAN-6
    rotas, pedidos = sefin_falsa
    rotas["post"] = _timeout
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    html = _postar().text
    assert "Não sei se a Sefin recebeu o pedido" in html and "Tentar de novo" in html
    assert [p["metodo"] for p in pedidos].count("POST") == 1  # não reenviou às cegas
    assert storage.eventos_de(CHAVE) == []


@pytest.mark.parametrize("codigo", ["E0840", "E0802"])
def test_evento_ja_existente_do_mesmo_tipo_e_sucesso(sefin_falsa, codigo):  # R-CAN-6
    rotas, _ = sefin_falsa
    rotas["post"] = lambda req: _recusa(codigo, "Já existe evento de CANCELAMENTO")
    rotas["get"] = lambda req: httpx.Response(200, json={"eventoXmlGZipB64": b64(
        evento_xml(CHAVE, "101101", cMotivo="1", xMotivo=MOTIVO))})
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    assert "Nota cancelada." in _postar().text


def test_e0840_de_outro_evento_atualiza_e_explica(sefin_falsa):  # R-CAN-6, R-CAN-4
    rotas, pedidos = sefin_falsa
    rotas["post"] = lambda req: _recusa("E0840", "Evento vinculado: CANCELAMENTO")  # o texto engana: não decida por ele
    confirmacao = evento_xml(CHAVE, "203202")
    rotas["adn"] = lambda req: resposta_adn([{"NSU": 1, "ChaveAcesso": CHAVE, "TipoDocumento": "EVENTO",
                                              "ArquivoXml": b64(confirmacao)}])
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    html = _postar().text
    assert "a nota já tem outro evento que impede" in html
    assert "já foi confirmada (pelo tomador)" in html
    assert any(p["metodo"] == "ADN" for p in pedidos)
    assert webapp.situacoes()[CHAVE].estado == "autorizada"


# --- o que é permitido (R-CAN-2/4, R-ANA-1/2, D8) ----------------------------------------

@pytest.mark.parametrize("tipo", ["101101", "105102", "101103", "105104", "105105", "305101", "202201", "203202",
                                  "204203", "205204", "205208"])
def test_cancelamento_bloqueado_pelos_eventos(dados, monkeypatch, tipo):  # R-CAN-2
    monkeypatch.setattr(webapp, "info_certificados", lambda cfg: [_info()])
    e = _emissao()
    s = eventos.situacao([eventos.EventoLido(id=f"EVT{tipo}", tipo=tipo, ch_substituta="8" * 50)])
    acoes = webapp.acoes_da_nota(webapp.Config(), e, s)
    assert acoes["cancelar"][0] is False


@pytest.mark.parametrize("tipo", ["202205", "203206", "204207", "305103"])
def test_rejeicoes_e_desbloqueio_nao_bloqueiam(dados, monkeypatch, tipo):  # R-CAN-2
    monkeypatch.setattr(webapp, "info_certificados", lambda cfg: [_info()])
    s = eventos.situacao([eventos.EventoLido(id="EVT1", tipo=tipo)])
    assert webapp.acoes_da_nota(webapp.Config(), _emissao(), s)["cancelar"] == (True, "")


def test_confirmacao_expressa_bloqueia_cancelamento_e_analise(dados, monkeypatch):  # R-CAN-4
    monkeypatch.setattr(webapp, "info_certificados", lambda cfg: [_info()])
    s = eventos.situacao([eventos.EventoLido(id="EVT1", tipo="203202")])
    acoes = webapp.acoes_da_nota(webapp.Config(), _emissao(), s)
    assert acoes["cancelar"] == (False, "Esta nota já foi confirmada (pelo tomador). Para cancelar, procure a prefeitura.")
    assert acoes["analise"] is False


def test_confirmacao_tacita_sugere_analise(dados, monkeypatch, sefin_falsa):  # R-ANA-2
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    storage.salvar_evento(CHAVE, evento_xml(CHAVE, "205204"))
    html = TestClient(webapp.app).get(f"/emissoes/{CHAVE}/detalhes").text
    assert "cancelar?tipo=101103" in html
    assert "confirmada tacitamente" in html


def test_producao_bloqueada_ate_a_liberacao(sefin_falsa, monkeypatch):  # D8
    rotas, pedidos = sefin_falsa
    monkeypatch.setattr(eventos, "LIBERADOS_EM_PRODUCAO", frozenset())
    storage.save_emissao(_emissao(ambiente="1"), b"<DPS/>", b"<NFSe/>", {})
    detalhes = TestClient(webapp.app).get(f"/emissoes/{CHAVE}/detalhes").text
    assert "O cancelamento em Produção será liberado depois de testado em Produção restrita." in detalhes
    for tipo in eventos.PEDIDOS:
        html = _postar(tipo=tipo).text  # a rota recusa, não só o botão
        assert eventos.bloqueio_producao(tipo) in html
    assert not any(p["metodo"] == "POST" for p in pedidos)


def test_liberacao_por_operacao():  # D8: cancelamento e substituição liberados pelo dono em 14/12/2026
    assert eventos.liberado_em_producao("101101")
    assert eventos.liberado_em_producao("substituicao")
    assert not eventos.liberado_em_producao("101103")
    assert eventos.bloqueio_producao("substituicao") == (
        "A substituição em Produção será liberada depois de testada em Produção restrita.")


def test_analise_travada_nao_e_oferecida_em_producao(sefin_falsa):  # D8, R-CAN-5
    rotas, pedidos = sefin_falsa
    chave = "3106200" + "1" + "2" + CNPJ + "0" * 26 + "7"
    rotas["post"] = lambda req: _recusa("E0822")
    storage.save_emissao(_emissao(ambiente="1", versao_leiaute="1.01", chave_acesso=chave), b"<DPS/>", b"<NFSe/>", {})
    html = _postar(chave=chave).text
    assert "O prazo de cancelamento definido pela prefeitura acabou" in html
    assert "O pedido de análise fiscal em Produção será liberado" in html and "peça na prefeitura" in html
    assert "cancelar?tipo=101103" not in html


def test_producao_liberada_usa_a_versao_da_nota(sefin_falsa, monkeypatch):  # D3, R-PED-1
    rotas, pedidos = sefin_falsa
    chave = "3106200" + "1" + "2" + CNPJ + "0" * 26 + "7"
    rotas["post"] = lambda req: httpx.Response(201, json={})
    storage.save_emissao(_emissao(ambiente="1", versao_leiaute="1.01", chave_acesso=chave), b"<DPS/>", b"<NFSe/>", {})
    _postar(chave=chave)
    post = next(p for p in pedidos if p["metodo"] == "POST")
    assert (post["ambiente"], post["versao"]) == ("1", "1.01")
    assert post["caminho"] == f"/SefinNacional/nfse/{chave}/eventos"
    assert _pedido_enviado(pedidos).get("versao") == "1.01"


def test_sem_certificado_desabilita_e_recusa(dados, monkeypatch):  # D4
    monkeypatch.setattr(webapp, "info_certificados", lambda cfg: [_info("99999999000191")])
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    html = TestClient(webapp.app).get(f"/emissoes/{CHAVE}/detalhes").text
    assert "Adicione o certificado de 51.925.143/0001-45" in html
    assert "Adicione o certificado" in _postar().text


# --- descrição do motivo (R-PED-11) --------------------------------------------------------

@pytest.mark.parametrize("texto,trecho", [
    ("Erro de valor.", "pelo menos 15 caracteres (agora são 14)"),
    ("Cliente desistiu 😕 do serviço", "😕"),
])
def test_motivo_recusado_antes_de_enviar(sefin_falsa, texto, trecho):  # R-PED-11
    rotas, pedidos = sefin_falsa
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    html = _postar(x_motivo=texto).text
    assert "Confira o pedido" in html and trecho in html
    assert not any(p["metodo"] == "POST" for p in pedidos)


def test_motivo_normalizado_no_pedido(sefin_falsa):  # R-PED-11
    rotas, pedidos = sefin_falsa
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    _postar(x_motivo="  Valor errado –\nemitida   de novo  ")
    assert _pedido_enviado(pedidos).findtext(f".//{{{dps.NS}}}xMotivo") == "Valor errado - emitida de novo"


def test_motivo_obrigatorio(sefin_falsa):  # R-PED-10
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    assert "Escolha o motivo" in _postar(c_motivo="").text


# --- formulário (R-CAN-3) ------------------------------------------------------------------

def test_formulario_atualiza_a_situacao_antiga(sefin_falsa):  # R-CAN-3
    rotas, pedidos = sefin_falsa
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    r = TestClient(webapp.app).get(f"/emissoes/{CHAVE}/cancelar?tipo=101101")
    assert r.status_code == 200 and 'name="x_motivo"' in r.text
    assert any(p["metodo"] == "ADN" for p in pedidos)
    pedidos.clear()
    TestClient(webapp.app).get(f"/emissoes/{CHAVE}/cancelar?tipo=101101")  # acabou de atualizar
    assert pedidos == []


def test_formulario_mostra_o_bloqueio(sefin_falsa):  # R-CAN-2
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    storage.salvar_evento(CHAVE, evento_xml(CHAVE, "101101"))
    storage.marcar_atualizado(CHAVE)
    html = TestClient(webapp.app).get(f"/emissoes/{CHAVE}/cancelar?tipo=101101").text
    assert "A nota já está cancelada." in html and 'name="x_motivo"' not in html


def test_formulario_de_producao_pede_confirmacao_de_perigo(sefin_falsa, monkeypatch):
    storage.save_emissao(_emissao(ambiente="1", versao_leiaute="1.01"), b"<DPS/>", b"<NFSe/>", {})
    storage.marcar_atualizado(CHAVE)
    html = TestClient(webapp.app).get(f"/emissoes/{CHAVE}/cancelar").text
    assert "Cancelar NFS-e em PRODUÇÃO" in html and "data-confirm-perigo" in html


def test_tipo_desconhecido(dados):
    storage.save_emissao(_emissao(), b"<DPS/>", b"<NFSe/>", {})
    assert TestClient(webapp.app).get(f"/emissoes/{CHAVE}/cancelar?tipo=105102").status_code == 404
