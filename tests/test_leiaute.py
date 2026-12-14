"""Leiaute 1.02 (NT 009): esquemas por versão, montagem, transporte e documentos alfanuméricos.

As regras citadas (R-…, L…) estão em docs/leiaute-102/plano.md.
"""

import httpx
import pytest

from easy_nfse import dominios, dps, sefin


@pytest.mark.parametrize("versao", ["1.01", "1.02"])
@pytest.mark.parametrize("nome", ["DPS", "NFSe", "pedRegEvento", "evento"])
def test_esquemas_das_duas_versoes_compilam(versao, nome):  # L6
    assert dps._schema(versao, nome) is not None


def test_enums_da_tela_vem_do_leiaute_102():  # R-DPS-4: mdPrestacao 5 só existe no 1.02
    assert "5" in dominios._enum_xsd("TSModoPrestacao", "1.02")
    assert "5" not in dominios._enum_xsd("TSModoPrestacao", "1.01")
    assert "5" in dominios.opcoes("TSModoPrestacao")


# --- transporte (R-VER-2, R-VER-3, L1) -------------------------------------------------


class _CertFalso:
    def ssl_context(self, verificar_tls):  # o transporte falso não usa TLS
        return True


def _cliente(handler, ambiente="2", versao="1.02"):
    return sefin.SefinClient(_CertFalso(), ambiente, versao=versao, transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("ambiente,versao,base", [
    ("1", "1.01", "https://sefin.nfse.gov.br/SefinNacional"),
    ("1", "1.02", "https://sefin.nfse.gov.br/v2"),
    ("2", "1.01", "https://sefin.producaorestrita.nfse.gov.br/SefinNacional"),
    ("2", "1.02", "https://sefin.producaorestrita.nfse.gov.br/SefinNacional"),
])
def test_base_por_ambiente_e_versao(ambiente, versao, base):  # L1
    assert sefin.base_sefin(ambiente, versao) == base


def test_versao_obrigatoria_no_cliente():  # L1: sem padrão, nada vai calado para a /v2
    with pytest.raises(TypeError):
        sefin.SefinClient(_CertFalso(), "1")


def test_consultar_dps_tenta_42_caracteres_e_depois_o_id_completo():  # R-VER-3
    pedidos = []

    def handler(req):
        pedidos.append(req.url.path)
        if req.url.path.endswith("/DPS" + "1" * 42):
            return httpx.Response(200, json={"chaveAcesso": "C" * 50})
        return httpx.Response(400, json={"erro": [{"codigo": "E2400", "descricao": "Id inválido"}]})

    with _cliente(handler) as cli:
        assert cli.consultar_dps("DPS" + "1" * 42) == "C" * 50
    assert [p.rsplit("/", 1)[-1] for p in pedidos] == ["1" * 42, "DPS" + "1" * 42]


def test_consultar_dps_inexistente():
    with _cliente(lambda req: httpx.Response(404)) as cli:
        assert cli.consultar_dps("DPS" + "1" * 42) is None


@pytest.mark.parametrize("resposta,ok", [
    (httpx.Response(404), True),
    (httpx.Response(200, json={}), True),
    (httpx.Response(400, json={"erro": [{"codigo": "E2400", "descricao": "O ID da DPS deve conter 42 números"}]}), True),
    (httpx.Response(400, json={"erro": [{"codigo": "E9999", "descricao": "outra coisa"}]}), False),
    (httpx.Response(403, text="<title>Access is denied</title>"), False),
])
def test_testar_conexao(resposta, ok):  # R-VER-3: GET, 400/E2400 também é conexão aceita
    def handler(req):
        assert req.method == "GET"
        assert req.url.path.endswith("/dps/" + sefin.ID_DPS_TESTE)
        return resposta

    with _cliente(handler) as cli:
        assert cli.testar()[0] is ok


# --- CNPJ alfanumérico e chave (R-CNPJ-1/2/4, L8, L9) ---------------------------------

from easy_nfse import util  # noqa: E402
from easy_nfse.models import Prestador  # noqa: E402
from easy_nfse import storage  # noqa: E402


def test_dv_do_cnpj_alfanumerico_exemplo_oficial():  # R-CNPJ-1 (exemplo da Receita/Serpro)
    assert util.cnpj_valido("12.ABC.345/01DE-35")
    assert util.cnpj_valido("12abc34501de35")  # minúsculas e sem máscara
    assert not util.cnpj_valido("12ABC34501DE36")
    assert not util.cnpj_valido("12ABC34501DE3A")  # DV é sempre numérico


def test_dv_numerico_continua_igual():
    assert util.cnpj_valido("51.925.143/0001-45")
    assert not util.cnpj_valido("51.925.143/0001-46")
    assert not util.cnpj_valido("00000000000000")


def test_fmt_doc_nao_confunde_cnpj_alfanumerico_com_cpf():  # R-CNPJ-2
    assert util.fmt_doc("12ABC34501DE35") == "12.ABC.345/01DE-35"
    assert util.fmt_doc("51925143000145") == "51.925.143/0001-45"
    assert util.fmt_doc("52998224725") == "529.982.247-25"
    assert util.fmt_doc("ABC") == "ABC"


def test_doc_preserva_letras():  # L8
    assert util.doc(" 12.abc.345/01de-35 ") == "12ABC34501DE35"
    assert storage.chave_prestador(Prestador(documento="12.abc.345/01de-35")) == "CNPJ:12ABC34501DE35"
    assert storage.chave_prestador(Prestador(documento="12ABC34501DE35")) != storage.chave_prestador(
        Prestador(documento="1234501DE35"))


def test_chave_de_acesso_101_e_102():  # L9
    assert util.chave_valida("3" * 50)
    assert util.chave_valida("310620021" + "12ABC34501DE35" + "0" * 22 + "AB9Z" + "7")
    assert not util.chave_valida("3" * 49)
    assert not util.chave_valida("31062002A" + "1" * 41)  # letra fora das posições permitidas


def test_documento_da_chave():  # R-CHV-2 do plano de eventos
    assert util.documento_da_chave("3106200" + "2" + "2" + "12ABC34501DE35" + "0" * 27) == "12ABC34501DE35"
    assert util.documento_da_chave("3106200" + "2" + "1" + "00052998224725" + "0" * 27) == "52998224725"
