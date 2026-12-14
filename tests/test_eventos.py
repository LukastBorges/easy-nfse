"""Eventos da NFS-e: transporte, pedido de registro, situação e ADN.

As regras citadas (R-…, D…) estão em docs/eventos/plano.md.
"""

import base64
import datetime as dt
import gzip
import threading
from pathlib import Path

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, pkcs12
from cryptography.x509.oid import NameOID
from lxml import etree
from fakes import CertFalso, evento_xml, fim_da_fila, item_adn, resposta_adn

from easy_nfse import adn, dps, eventos, sefin, storage
from easy_nfse.certificado import Certificado
from easy_nfse.models import Emissao


def _sefin(handler, ambiente="2", versao="1.02"):
    return sefin.SefinClient(CertFalso(), ambiente, versao=versao, transport=httpx.MockTransport(handler))


def _b64(xml: bytes, camadas: int = 1) -> str:
    dados = gzip.compress(xml)
    for _ in range(camadas):
        dados = base64.b64encode(dados)
    return dados.decode()


EVENTO = b"<evento xmlns='http://www.sped.fazenda.gov.br/nfse'><infEvento Id='EVT1'/></evento>"


# --- T0.1: transporte de eventos (R-API-1/2/3) ------------------------------------------

@pytest.mark.parametrize("valor", [
    _b64(EVENTO, 1),
    _b64(EVENTO, 2),
    base64.b64encode(EVENTO).decode(),  # sem gzip
    base64.b64encode(b"\xef\xbb\xbf" + EVENTO).decode(),  # com BOM
])
def test_decodificar_xml_uma_ou_duas_camadas(valor):  # R-API-3
    assert sefin.decodificar_xml_b64(valor).lstrip(b"\xef\xbb\xbf") == EVENTO


def test_decodificar_recusa_lixo():
    with pytest.raises(ValueError):
        sefin.decodificar_xml_b64(base64.b64encode(base64.b64encode(b"nada")).decode())


def test_registrar_evento_sucesso():  # R-API-1
    pedidos = []

    def handler(req):
        pedidos.append(req)
        return httpx.Response(201, json={"tipoAmbiente": 2, "versaoAplicativo": "SefinNacional_1.8.0",
                                         "dataHoraProcessamento": "2026-12-14T10:00:00-03:00",
                                         "eventoXmlGZipB64": _b64(EVENTO)})

    with _sefin(handler) as cli:
        res = cli.registrar_evento("C" * 50, b"<pedRegEvento/>")
    assert res.evento_xml == EVENTO
    assert "eventoXmlGZipB64" not in res.resposta
    req = pedidos[0]
    assert req.method == "POST" and req.url.path.endswith("/nfse/" + "C" * 50 + "/eventos")
    import json
    corpo = json.loads(req.content)
    assert list(corpo) == ["pedidoRegistroEventoXmlGZipB64"]
    assert gzip.decompress(base64.b64decode(corpo["pedidoRegistroEventoXmlGZipB64"])) == b"<pedRegEvento/>"


def test_registrar_evento_aceito_sem_xml():  # R-SIT-5: vira provisório
    with _sefin(lambda req: httpx.Response(201, json={"tipoAmbiente": 2})) as cli:
        assert cli.registrar_evento("C" * 50, b"<x/>").evento_xml is None


@pytest.mark.parametrize("corpo", [
    {"erro": [{"codigo": "E0840", "descricao": "já cancelada"}]},  # lista (observado na prática)
    {"erro": {"codigo": "E0840", "descricao": "já cancelada"}},  # objeto (Swagger)
    {"erros": [{"codigo": "E0840", "descricao": "já cancelada"}]},
    {"erros": [], "erro": [{"codigo": "E0840", "descricao": "já cancelada"}]},  # caso de borda da R-API-2
    {"erros": None, "erro": {"codigo": "E0840", "descricao": "já cancelada"}},
])
def test_registrar_evento_rejeitado(corpo):  # R-API-2
    with _sefin(lambda req: httpx.Response(400, json=corpo)) as cli:
        with pytest.raises(sefin.SefinError) as exc:
            cli.registrar_evento("C" * 50, b"<x/>")
    assert exc.value.codigos == {"E0840"}


@pytest.mark.parametrize("corpo", [
    {"eventoXmlGZipB64": _b64(EVENTO, 1)},  # leiaute 1.02
    {"eventos": [{"chaveAcesso": "C" * 50, "tipoEvento": 101101, "arquivoXml": _b64(EVENTO, 2)}]},  # 1.01
])
def test_consultar_evento_nas_duas_formas(corpo):  # R-API-3
    def handler(req):
        assert req.url.path.endswith("/nfse/" + "C" * 50 + "/eventos/101101/1")
        return httpx.Response(200, json=corpo)

    with _sefin(handler) as cli:
        assert cli.consultar_evento("C" * 50, "101101") == EVENTO


def test_consultar_evento_inexistente():
    with _sefin(lambda req: httpx.Response(404, text="")) as cli:
        assert cli.consultar_evento("C" * 50, "101101") is None


def test_consultar_evento_regra_de_negocio():  # 422 = erro
    with _sefin(lambda req: httpx.Response(422, json={"erro": [{"codigo": "E1831", "descricao": "x"}]})) as cli:
        with pytest.raises(sefin.SefinError):
            cli.consultar_evento("C" * 50, "101101")


# --- T0.2: armazenamento de eventos e trava da configuração (D1, D2, D7, R-SIT-5) -------


CHAVE = "3106200" + "2" + "2" + "51925143000145" + "0" * 26 + "7"


def _emissao(chave=CHAVE, **over) -> Emissao:
    base = dict(chave_acesso=chave, id_dps="DPS" + "1" * 42, serie="1", n_dps=1, ambiente="2",
                template_id="aaaa0001", template_nome="t", valor="100.00", competencia="2026-12-01",
                versao_leiaute="1.02")
    base.update(over)
    return Emissao(**base)


def test_linha_antiga_do_jsonl_carrega(dados):  # D2: campos novos com valor padrão
    storage.EMISSOES_LOG.parent.mkdir(parents=True, exist_ok=True)
    storage.EMISSOES_LOG.write_text(
        '{"chave_acesso": "1", "id_dps": "DPS1", "serie": "1", "n_dps": 1, "ambiente": "1", "template_id": "x", '
        '"template_nome": "x", "valor": "1", "competencia": "2026-11-01"}\n', encoding="utf-8")
    e = storage.list_emissoes()[0]
    assert (e.origem, e.versao_leiaute, e.chave_substituida) == ("app", "1.01", "")


def test_emissao_sem_template_e_sem_dps(dados):  # nota vinda do ADN
    e = storage.save_emissao(_emissao(template_id="", template_nome="", origem="adn"), None, b"<NFSe/>", {})
    pasta = storage.DATA_DIR / e.pasta
    assert not (pasta / "dps.xml").exists() and (pasta / "nfse.xml").read_bytes() == b"<NFSe/>"
    assert storage.find_emissao(CHAVE).origem == "adn"


def test_salvar_evento_e_indice(dados):  # D1
    e = storage.save_emissao(_emissao(), b"<DPS/>", None, {})
    xml = evento_xml(CHAVE, "101101", cMotivo="1", xMotivo="Erro na emissão da nota")
    ev = storage.salvar_evento(CHAVE, xml)
    assert ev.tipo == "101101" and ev.c_motivo == "1"
    assert (storage.DATA_DIR / ev.arquivo).read_bytes() == xml
    assert Path(ev.arquivo).parent == Path(e.pasta) / "eventos"
    assert "\\" not in ev.arquivo  # o índice guarda o caminho com "/" também no Windows
    storage.salvar_evento(CHAVE, xml)  # repetido (mesmo Id): não duplica
    assert [x.tipo for x in storage.eventos_de(CHAVE)] == ["101101"]
    assert storage.indice_eventos()[CHAVE]["eventos"][0]["id"] == ev.id


def test_evento_de_outra_nota_recusado(dados):
    with pytest.raises(ValueError):
        storage.salvar_evento(CHAVE, evento_xml("9" * 50, "101101"))


def test_provisorio_trocado_pelo_real(dados):  # R-SIT-5
    storage.save_emissao(_emissao(), b"<DPS/>", None, {})
    storage.registrar_provisorio(CHAVE, "105102", ch_substituta="8" * 50)
    assert [(x.tipo, x.provisorio) for x in storage.eventos_de(CHAVE)] == [("105102", True)]
    storage.salvar_evento(CHAVE, evento_xml(CHAVE, "105102", chSubstituta="8" * 50, cMotivo="99"))
    assert [(x.tipo, x.provisorio) for x in storage.eventos_de(CHAVE)] == [("105102", False)]
    storage.registrar_provisorio(CHAVE, "105102")  # já há o real: o provisório não entra
    assert len(storage.eventos_de(CHAVE)) == 1


def test_marcar_atualizado_e_invalidar_danfse(dados):
    e = storage.save_emissao(_emissao(), b"<DPS/>", None, {})
    (storage.DATA_DIR / e.pasta / "danfse.pdf").write_bytes(b"%PDF")
    storage.invalidar_danfse(e)
    assert not (storage.DATA_DIR / e.pasta / "danfse.pdf").exists()
    storage.marcar_atualizado(CHAVE)
    assert storage.indice_eventos()[CHAVE]["atualizado_em"]


def test_atualizar_config_nao_perde_gravacao_de_outra_thread(dados):  # D7
    antigo = storage.load_config()  # uma rota carregou o config antes de uma operação demorada...
    storage.atualizar_config(lambda c: c.adn_nsu.__setitem__("2|51925143000145", 42))  # ...a thread gravou o NSU
    storage.atualizar_config(lambda c: c.numeracao.__setitem__("2|51925143000145|1", 7))  # a rota grava o dela
    cfg = storage.load_config()
    assert cfg.adn_nsu == {"2|51925143000145": 42} and cfg.numeracao == {"2|51925143000145|1": 7}
    assert antigo.adn_nsu == {}


def test_atualizar_config_em_paralelo(dados):
    def incrementa(_):
        for _ in range(20):
            storage.atualizar_config(lambda c: c.numeracao.__setitem__("k", c.numeracao.get("k", 0) + 1))

    threads = [threading.Thread(target=incrementa, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert storage.load_config().numeracao["k"] == 80


# --- T0.3: pedido de registro de evento (R-PED-*) ---------------------------------------


N = {"n": dps.NS}
CHAVE_102 = "310620022" + "12ABC34501DE35" + "0" * 22 + "AB9Z" + "7"


@pytest.mark.parametrize("versao,chave", [("1.01", CHAVE), ("1.02", CHAVE), ("1.02", CHAVE_102)])
@pytest.mark.parametrize("tipo", ["101101", "101103"])
def test_pedido_valida_no_xsd(versao, chave, tipo):  # R-PED-1/2/3/10/12
    root, ident = eventos.montar_pedido(chave, tipo, chave[9:23], "2", "9", "Nota emitida com o valor errado",
                                        versao=versao)
    assert ident == f"PRE{chave}{tipo}" and len(ident) == 59
    assert root.get("versao") == versao
    inf = root.find("n:infPedReg", N)
    assert inf.get("Id") == ident
    assert [etree.QName(c).localname for c in inf] == ["tpAmb", "verAplic", "dhEvento", "CNPJAutor", "chNFSe",
                                                      f"e{tipo}"]
    assert inf.findtext(f"n:e{tipo}/n:xDesc", namespaces=N) == eventos.TIPOS[tipo].nome


def test_xdesc_literal():  # R-PED-10 (o XSD exige o texto exato)
    assert eventos.TIPOS["101101"].nome == "Cancelamento de NFS-e"
    assert eventos.TIPOS["101103"].nome == "Solicitação de Análise Fiscal para Cancelamento de NFS-e"


def test_pedido_com_cpf():  # R-PED-7
    chave = "3106200" + "2" + "1" + "00052998224725" + "0" * 26 + "7"
    root, _ = eventos.montar_pedido(chave, "101101", "52998224725", "2", "1", "Serviço cobrado em duplicidade",
                                    versao="1.02")
    assert root.findtext("n:infPedReg/n:CPFAutor", namespaces=N) == "52998224725"


def test_dh_evento_com_margem_e_formato():  # R-PED-6
    agora = dt.datetime(2026, 12, 14, 10, 30, 15, 123456, tzinfo=dps.TZ)
    root, _ = eventos.montar_pedido(CHAVE, "101101", "51925143000145", "2", "1", "Nota emitida por engano",
                                    versao="1.02", agora=agora)
    assert root.findtext("n:infPedReg/n:dhEvento", namespaces=N) == "2026-12-14T10:29:15-03:00"


def test_chave_alfanumerica_no_pedido_101_recusada():
    with pytest.raises(eventos.EventoError):
        eventos.montar_pedido(CHAVE_102, "101101", "12ABC34501DE35", "2", "1", "Nota emitida por engano",
                              versao="1.01")


def test_tipo_que_o_app_nao_envia():
    with pytest.raises(ValueError):
        eventos.montar_pedido(CHAVE, "105102", "51925143000145", "2", "1", "x" * 20, versao="1.02")


@pytest.mark.parametrize("texto,esperado", [
    ("  Nota   emitida\ncom erro  ", "Nota emitida com erro"),
    ("Serviço “não” prestado – cliente…", 'Serviço "não" prestado - cliente...'),
    ("Serviço não prestado ao cliente", "Serviço não prestado ao cliente"),  # NFD (colado no macOS)
])
def test_normalizar_motivo(texto, esperado):  # R-PED-11
    assert eventos.normalizar_motivo(texto) == esperado


@pytest.mark.parametrize("texto,trecho", [
    ("curto demais", "pelo menos 15"),
    ("x" * 256, "no máximo 255"),
    ("Cliente desistiu 😕 do serviço", "😕"),
    ("Preço em € errado na nota", "€"),
])
def test_normalizar_motivo_recusa(texto, trecho):  # R-PED-11
    with pytest.raises(eventos.EventoError) as exc:
        eventos.normalizar_motivo(texto)
    assert trecho in exc.value.erros[0]


# --- T0.6: assinatura do pedido (R-PED-8) -----------------------------------------------


@pytest.fixture(scope="module")
def cert() -> Certificado:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "EMPRESA TESTE LTDA:51925143000145")])
    now = dt.datetime.now(dt.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
         .serial_number(1).not_valid_before(now).not_valid_after(now + dt.timedelta(days=30))
         .sign(key, hashes.SHA256()))
    pfx = pkcs12.serialize_key_and_certificates(b"t", key, c, None, BestAvailableEncryption(b"senha"))
    return Certificado.load(pfx, "senha")


@pytest.mark.parametrize("versao", ["1.01", "1.02"])
def test_assinatura_do_pedido_com_xmlsec(cert, versao):  # R-PED-8
    try:
        import xmlsec
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"xmlsec indisponível: {exc}")
    root, ident = eventos.montar_pedido(CHAVE, "101101", "51925143000145", "2", "1", "Nota emitida por engano",
                                        versao=versao)
    assinado = etree.fromstring(dps.serializar(cert.assinar(root, ident)))
    dps.validar_xsd(assinado, versao, "pedRegEvento")
    filhos = list(assinado)
    sig = filhos[-1]
    assert etree.QName(sig).localname == "Signature" and sig.prefix is None  # irmã de infPedReg, sem prefixo
    assert etree.QName(filhos[0]).localname == "infPedReg"
    ref = sig.find(".//{http://www.w3.org/2000/09/xmldsig#}Reference")
    assert ref.get("URI") == "#" + ident
    xmlsec.tree.add_ids(assinado, ["Id"])
    ctx = xmlsec.SignatureContext()
    pub = cert.cert.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    ctx.key = xmlsec.Key.from_memory(pub, xmlsec.constants.KeyDataFormatPem)
    ctx.verify(sig)
    assinado.find(f".//{{{dps.NS}}}cMotivo").text = "2"
    with pytest.raises(xmlsec.Error):
        ctx.verify(sig)


# --- T0.3: leitura e situação (R-SIT-1/2/3) e o que é permitido (matriz do Anexo II) ---

def test_ler_evento():  # R-SIT-3
    ev = eventos.ler_evento(evento_xml(CHAVE, "105102", chSubstituta="8" * 50, cMotivo="99", xMotivo="Correção"))
    assert (ev.tipo, ev.chave, ev.ch_substituta, ev.c_motivo, ev.n_seq) == ("105102", CHAVE, "8" * 50, "99", 1)
    assert ev.id == f"EVT{CHAVE}105102001"
    assert ev.dh_proc == "2026-12-14T10:00:00-03:00"


def test_ler_evento_tolerante_a_grupos_novos():  # D9: emitRepres (1.02) não está no XSD 1.01
    xml = evento_xml(CHAVE, "101101", cMotivo="1").replace(
        b"<nDFSe>1</nDFSe>", b"<nDFSe>1</nDFSe><emitRepres><indReprentacao>2</indReprentacao></emitRepres>")
    assert eventos.ler_evento(xml).tipo == "101101"


def test_ler_xml_que_nao_e_evento():
    with pytest.raises(eventos.EventoError):
        eventos.ler_evento(b"<NFSe/>")


def _ev(tipo, **campos):
    return eventos.EventoLido(id=campos.pop("id", f"EVT{tipo}"), tipo=tipo, **campos)


@pytest.mark.parametrize("tipos,estado", [
    ([], "autorizada"),
    (["101101"], "cancelada"),
    (["105102"], "substituida"),
    (["101103"], "analise_pendente"),
    (["101103", "105104"], "cancelada"),
    (["101103", "105105"], "autorizada"),
    (["305101"], "cancelada"),
    (["202201"], "autorizada"), (["205204"], "autorizada"), (["203206"], "autorizada"),
    (["101101", "105102"], "substituida"),  # R-SIT-2: substituída vence
])
def test_situacao(tipos, estado):  # R-SIT-1/2
    s = eventos.situacao([_ev(t, ch_substituta="8" * 50 if t == "105102" else "") for t in tipos])
    assert s.estado == estado
    if "105102" in tipos:
        assert s.ch_substituta == "8" * 50


def test_situacao_marcas():
    s = eventos.situacao([_ev("203202"), _ev("204203"), _ev("205204"), _ev("202205"), _ev("205208"), _ev("105105")])
    assert s.confirmada == ["tomador", "intermediário"] and s.confirmada_tacita and s.rejeitada
    assert s.anulacao_rejeicao and s.indeferida


def test_bloqueio_e_desbloqueio():  # R-SIT-1: desbloqueio aponta o Id do bloqueio sem "EVT"
    bloq = _ev("305102", id="EVT" + "1" * 59, cod_evento_bloqueado="e101101")
    assert eventos.situacao([bloq]).bloqueios == {"e101101"}
    desbloq = _ev("305103", id="EVT" + "2" * 59, id_bloqueio="1" * 59)
    assert eventos.situacao([bloq, desbloq]).bloqueios == set()


def _linha(*itens):
    """Eventos pré-existentes de uma linha da matriz."""
    out = []
    for item in itens:
        if item == "bloq101101":
            out.append(_ev("305102", id="EVT" + "1" * 59, cod_evento_bloqueado="e101101"))
        elif item == "bloq105102":
            out.append(_ev("305102", id="EVT" + "3" * 59, cod_evento_bloqueado="e105102"))
        elif item == "desbloq":
            out += [_ev("305102", id="EVT" + "1" * 59, cod_evento_bloqueado="e101101"),
                    _ev("305103", id="EVT" + "2" * 59, id_bloqueio="1" * 59)]
        else:
            out.append(_ev(item))
    return out


# Matriz "RN EVENTOSxEVENTOS" (docs/eventos/pesquisa/eventos-regras.md §4.1), colunas E (cancelar), F (substituir,
# com E0070/E0072 do Anexo I e a linha do indeferimento = X) e G (análise fiscal). V = permitido.
MATRIZ = [
    ((), "V", "V", "V"),
    (("101101",), "X", "X", "X"),
    (("105102",), "X", "X", "X"),
    (("101103",), "X", "X", "X"),
    (("101103", "105104"), "X", "X", "X"),
    (("101103", "105105"), "X", "X", "X"),
    (("202201",), "X", "X", "X"),
    (("203202",), "X", "X", "X"),
    (("204203",), "X", "X", "X"),
    (("205204",), "X", "X", "V"),
    (("202205",), "V", "V", "V"),
    (("203206",), "V", "V", "V"),
    (("204207",), "V", "V", "V"),
    (("203206", "205208"), "X", "V", "V"),
    (("305101",), "X", "X", "X"),
    (("bloq101101",), "X", "V", "V"),
    (("bloq105102",), "V", "X", "V"),
    (("desbloq",), "V", "V", "V"),
]


@pytest.mark.parametrize("linha,cancelar,substituir,analise", MATRIZ)
def test_matriz_de_eventos(linha, cancelar, substituir, analise):  # R-CAN-2/4, R-SUB-4, R-ANA-1
    s = eventos.situacao(_linha(*linha))
    assert eventos.pode_cancelar(s)[0] is (cancelar == "V")
    assert eventos.pode_substituir(s)[0] is (substituir == "V")
    assert eventos.pode_pedir_analise(s)[0] is (analise == "V")
    if not eventos.pode_cancelar(s)[0]:
        assert eventos.pode_cancelar(s)[1]  # sempre com motivo para a tela


@pytest.mark.parametrize("linha,sugere", [
    (("205204",), True), (("203206", "205208"), True), (("bloq101101",), True),  # R-ANA-2
    (("203202",), False), (("101101",), False), ((), False),
])
def test_sugerir_analise(linha, sugere):
    assert eventos.sugerir_analise(eventos.situacao(_linha(*linha))) is sugere


def test_mensagem_de_confirmacao_cita_quem_confirmou():  # R-CAN-4
    assert "pelo tomador" in eventos.pode_cancelar(eventos.situacao([_ev("203202")]))[1]
    assert "pelo prestador" in eventos.pode_cancelar(eventos.situacao([_ev("202201")]))[1]


def test_explicar_rejeicoes():  # seção 3.9
    textos = eventos.explicar({"E0822", "E0812", "E9999"}, "51925143000145")
    assert any("análise fiscal" in t for t in textos)
    assert any("51.925.143/0001-45" in t for t in textos)
    assert len(textos) == 2


# --- T0.4: cliente do ADN (R-API-4 a R-API-10) ------------------------------------------

def _adn(handler, doc_cert="51925143000145"):
    return adn.AdnClient(CertFalso(doc_cert), "2", transport=httpx.MockTransport(handler))


def test_dfe_lote_e_nsu_exclusive():  # R-API-5
    pedidos = []
    ev = evento_xml(CHAVE, "101101", cMotivo="1")

    def handler(req):
        pedidos.append(req.url)
        return resposta_adn([item_adn(11, CHAVE, b"<NFSe/>", "NFSE"), item_adn(12, CHAVE, ev, "EVENTO", "CANCELAMENTO")])

    with _adn(handler) as cli:
        lote = cli.dfe(10)
    assert pedidos[0].path.endswith("/contribuintes/DFe/10") and pedidos[0].params["lote"] == "true"
    assert [(d.nsu, d.tipo_documento) for d in lote.itens] == [(11, "NFSE"), (12, "EVENTO")]
    assert lote.itens[1].xml == ev and lote.itens[1].tipo_evento == "CANCELAMENTO"
    assert not lote.fim


def test_dfe_fim_da_fila_nao_e_erro():  # R-API-6
    with _adn(lambda req: fim_da_fila("E2220")) as cli:
        lote = cli.dfe(99)
    assert lote.fim and lote.http == 404


def test_dfe_rejeicao_sem_erros_repete_com_cnpj():  # R-API-10
    pedidos = []

    def handler(req):
        pedidos.append(dict(req.url.params))
        if "cnpjConsulta" not in req.url.params:
            return resposta_adn(status="REJEICAO", http=400)
        return resposta_adn([], status="NENHUM_DOCUMENTO_LOCALIZADO",
                            erros=[{"Codigo": "E2220", "Descricao": "x"}], tipo_consulta="CnpjBase")

    with _adn(handler) as cli:
        assert cli.dfe(0).fim
    assert pedidos == [{"lote": "true"}, {"lote": "true", "cnpjConsulta": "51925143000145"}]


@pytest.mark.parametrize("resposta,mais_tarde", [
    (lambda: resposta_adn(status="REJEICAO", erros=[{"Codigo": "E2213", "Descricao": "expirado"}]), False),
    (lambda: httpx.Response(429, json={}), True),
    (lambda: httpx.Response(503, text="indisponível"), True),
])
def test_dfe_erros(resposta, mais_tarde):
    with _adn(lambda req: resposta()) as cli:
        with pytest.raises(adn.AdnError) as exc:
            cli.dfe(0)
    assert exc.value.tentar_mais_tarde is mais_tarde


def test_eventos_da_nota_filtra_a_propria_nota():  # R-API-7
    ev = evento_xml(CHAVE, "101101", cMotivo="1")
    with _adn(lambda req: resposta_adn([item_adn(5, CHAVE, b"<NFSe/>", "NFSE"), item_adn(6, CHAVE, ev)])) as cli:
        docs = cli.eventos_da_nota(CHAVE)
    assert [d.nsu for d in docs] == [6]


def test_eventos_da_nota_e2240_e_nada_mas_e2241_e_recusa():  # R-API-7
    with _adn(lambda req: fim_da_fila("E2240")) as cli:
        assert cli.eventos_da_nota(CHAVE) == []
    with _adn(lambda req: fim_da_fila("E2241")) as cli:
        with pytest.raises(adn.AdnError):
            cli.eventos_da_nota(CHAVE)


@pytest.mark.parametrize("resposta,esperado", [
    (lambda: httpx.Response(200, json={"StatusProcessamento": "DOCUMENTOS_LOCALIZADOS", "PrimeiroNSU": 123}), 123),
    (lambda: resposta_adn(status="NENHUM_DOCUMENTO_LOCALIZADO"), None),
])
def test_primeiro_nsu(resposta, esperado):  # R-API-8
    with _adn(lambda req: resposta()) as cli:
        assert cli.primeiro_nsu(dt.date(2026, 1, 1)) == esperado


@pytest.mark.parametrize("resposta", [lambda: httpx.Response(405), lambda: httpx.Response(404, text="")])
def test_primeiro_nsu_rota_indisponivel(resposta):  # R-API-8: cai para NSU 0 em quem chama
    with _adn(lambda req: resposta()) as cli:
        with pytest.raises(adn.RotaIndisponivel):
            cli.primeiro_nsu(dt.date(2026, 1, 1))
