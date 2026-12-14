"""Eventos da NFS-e: transporte, pedido de registro, situação e ADN.

As regras citadas (R-…, D…) estão em docs/eventos/plano.md.
"""

import base64
import gzip

import httpx
import pytest

from easy_nfse import sefin


class _CertFalso:
    def ssl_context(self, verificar_tls):  # o transporte falso não usa TLS
        return True


def _sefin(handler, ambiente="2", versao="1.02"):
    return sefin.SefinClient(_CertFalso(), ambiente, versao=versao, transport=httpx.MockTransport(handler))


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
