"""Leiaute 1.02 (NT 009): esquemas por versão, montagem, transporte e documentos alfanuméricos.

As regras citadas (R-…, L…) estão em docs/leiaute-102/plano.md.
"""

import datetime as dt
from decimal import Decimal

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, pkcs12
from cryptography.x509.oid import NameOID
from lxml import etree

from easy_nfse import app as webapp
from easy_nfse import dominios, dps, sefin, storage, util
from easy_nfse.certificado import Certificado
from easy_nfse.models import (ComercioExterior, Config, Emissao, Endereco, Prestador, Servico, Template, Tomador,
                              Tributacao)

NS = {"n": dps.NS}
CNPJ = "51925143000145"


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



# --- montagem 1.02 (R-VER-1, R-DPS-*, R-IBS-1/2) ----------------------------------------

def exportacao(**over) -> Template:
    """O caso do dono: ME/EPP de BH exportando TI para tomador nos EUA sem NIF, cobrado em USD."""
    base = dict(
        id="exp12345", nome="exportação",
        prestador=Prestador(id="p1", documento=CNPJ, cod_municipio="3106200", op_simp_nac="3", reg_ap_trib_sn="1"),
        tomador=Tomador(id="t1", tipo_doc="NIF", c_nao_nif="1", nome="ACME Inc.",
                        endereco=Endereco(pais="US", cod_postal="94105", cidade="San Francisco", estado_prov="CA",
                                          logradouro="Market Street", numero="100")),
        servico=Servico(c_trib_nac="010101", c_nbs="115022000", cod_municipio_prestacao="3106200", descricao="x"),
        tributacao=Tributacao(trib_issqn="3", pais_resultado="US", p_tot_trib_sn="6.00"),
    )
    base.update(over)
    return Template(**base)


def emissao(**over) -> dps.DadosEmissao:
    hoje = (dt.datetime.now(dps.TZ) - dt.timedelta(minutes=5)).date()
    base = dict(competencia=hoje, valor=Decimal("27500"), descricao="Software development", serie="1",
                n_dps=42, ambiente="2", versao="1.02", valor_moeda=Decimal("5000"))
    base.update(over)
    return dps.DadosEmissao(**base)


def _filhos(el) -> list[str]:
    return [etree.QName(c).localname for c in el]


@pytest.mark.parametrize("versao", ["1.01", "1.02"])
def test_dps_de_exportacao_valida_no_xsd_da_versao(versao):  # R-VER-1 + modo de emergência
    root, _ = dps.montar(exportacao(), emissao(versao=versao))
    assert root.get("versao") == versao
    dps.validar_xsd(root, versao)


def test_ordem_dos_elementos_no_102():  # R-DPS-1/2/3/4
    root, _ = dps.montar(exportacao(), emissao())
    inf = root.find("n:infDPS", NS)
    nomes = _filhos(inf)
    assert nomes.index("finNFSe") == nomes.index("tpEmit") + 1
    assert nomes.index("cLocEmi") == nomes.index("finNFSe") + 1
    assert nomes.index("indDest") == nomes.index("toma") + 1
    assert inf.findtext("n:finNFSe", namespaces=NS) == "0" and inf.findtext("n:indDest", namespaces=NS) == "0"
    assert _filhos(inf.find("n:serv/n:cServ", NS)) == ["cTribNac", "cNBS", "xDescServ"]
    com = inf.find("n:serv/n:comExt", NS)
    assert "vServMoeda" not in _filhos(com)
    assert _filhos(com) == ["mdPrestacao", "vincPrest", "tpMoeda", "mecAFComexP", "mecAFComexT", "movTempBens", "mdic"]


def test_ind_dest_sem_tomador():  # R-DPS-2: depois de prest quando não há tomador
    t = exportacao(tomador=None, tributacao=Tributacao(trib_issqn="1", p_tot_trib_sn="6.00"),
                   servico=Servico(c_trib_nac="010101", cod_municipio_prestacao="3106200", descricao="x"))
    root, _ = dps.montar(t, emissao(valor_moeda=None))
    nomes = _filhos(root.find("n:infDPS", NS))
    assert nomes.index("indDest") == nomes.index("prest") + 1


def test_101_mantem_vservmoeda_e_ordem_antiga():  # modo de emergência: o código de hoje
    root, _ = dps.montar(exportacao(), emissao(versao="1.01"))
    inf = root.find("n:infDPS", NS)
    assert inf.find("n:finNFSe", NS) is None and inf.find("n:indDest", NS) is None
    assert inf.findtext("n:serv/n:comExt/n:vServMoeda", namespaces=NS) == "5000.00"
    assert _filhos(inf.find("n:serv/n:cServ", NS)) == ["cTribNac", "xDescServ", "cNBS"]
    assert inf.find("n:IBSCBS", NS) is None


def test_ibscbs_da_exportacao():  # R-IBS-2: CST 410 / 410004, sem cIndOp e sem gIBSCBS
    root, _ = dps.montar(exportacao(), emissao())
    inf = root.find("n:infDPS", NS)
    assert _filhos(inf)[-1] == "IBSCBS"
    ibs = inf.find("n:IBSCBS", NS)
    assert _filhos(ibs) == ["valores"]
    assert _filhos(ibs.find("n:valores/n:trib", NS)) == ["CST", "cClassTrib"]
    assert ibs.findtext("n:valores/n:trib/n:CST", namespaces=NS) == "410"
    assert ibs.findtext("n:valores/n:trib/n:cClassTrib", namespaces=NS) == "410004"


def test_sem_ibscbs_antes_de_2026():  # R-IBS-1 / E0850
    root, _ = dps.montar(exportacao(), emissao(competencia=dt.date(2025, 12, 31)))
    assert root.find("n:infDPS/n:IBSCBS", NS) is None


def test_operacao_interna_ainda_sem_ibscbs():  # R-IBS-1: só a exportação envia na Fase A
    t = exportacao(tomador=None, tributacao=Tributacao(trib_issqn="1", p_tot_trib_sn="6.00"),
                   servico=Servico(c_trib_nac="010101", cod_municipio_prestacao="3106200", descricao="x"))
    root, _ = dps.montar(t, emissao(valor_moeda=None))
    assert root.find("n:infDPS/n:IBSCBS", NS) is None


@pytest.mark.parametrize("mov,duimp,due,erro", [
    ("1", "", "", None),
    ("1", "A" * 15, "", "E0354"),
    ("2", "", "", "E0352"),
    ("2", "A" * 15, "", None),
    ("2", "A" * 12, "", "15 caracteres"),
    ("3", "", "", "E0356"),
    ("3", "", "B" * 14, None),
    ("3", "", "B" * 13, "14 caracteres"),
])
def test_regras_de_duimp_e_due(mov, duimp, due, erro):  # R-DPS-4: E0352, E0354, E0356 e tamanhos
    t = exportacao(com_ext=ComercioExterior(mov_temp_bens=mov, n_duimp=duimp, n_due=due))
    erros = dps.validar_template(t, "1.02")
    if erro is None:
        assert not any("DUIMP" in e or "DU-E" in e for e in erros), erros
        root, _ = dps.montar(t, emissao())
        com = root.find("n:infDPS/n:serv/n:comExt", NS)
        assert com.findtext("n:nDUIMP", default="", namespaces=NS) == duimp
        assert com.findtext("n:nDUE", default="", namespaces=NS) == due
    else:
        assert any(erro in e for e in erros), erros


def test_mei_sem_codigo_municipal_no_102():  # R-DPS-7 / E0313
    t = exportacao(prestador=Prestador(id="p1", documento=CNPJ, cod_municipio="3106200", op_simp_nac="2"),
                   servico=Servico(c_trib_nac="010101", c_trib_mun="001", c_nbs="115022000",
                                   cod_municipio_prestacao="3106200"))
    assert any("E0313" in e for e in dps.validar_template(t, "1.02"))
    assert not any("E0313" in e for e in dps.validar_template(t, "1.01"))


def test_pais_fora_da_lista():  # R-DPS-7 / E0246
    t = exportacao()
    t.tomador.endereco.pais = "ZZ"
    assert any("E0246" in e for e in dps.validar_template(t, "1.02"))


def test_cnpj_alfanumerico_valida_no_102():  # R-CNPJ-4
    t = exportacao(prestador=Prestador(id="p1", documento="12.abc.345/01de-35", cod_municipio="3106200",
                                       op_simp_nac="3", reg_ap_trib_sn="1"))
    root, ident = dps.montar(t, emissao())
    assert ident == "DPS3106200212ABC34501DE3500001000000000000042"
    assert root.findtext("n:infDPS/n:prest/n:CNPJ", namespaces=NS) == "12ABC34501DE35"


@pytest.fixture(scope="module")
def cert() -> Certificado:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"EMPRESA TESTE LTDA:{CNPJ}")])
    san = x509.SubjectAlternativeName(
        [x509.OtherName(x509.ObjectIdentifier("2.16.76.1.3.3"), b"\x04\x0e" + CNPJ.encode())])
    now = dt.datetime.now(dt.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
         .serial_number(1).not_valid_before(now).not_valid_after(now + dt.timedelta(days=30))
         .add_extension(san, False).sign(key, hashes.SHA256()))
    pfx = pkcs12.serialize_key_and_certificates(b"t", key, c, None, BestAvailableEncryption(b"senha"))
    return Certificado.load(pfx, "senha")


def test_assinatura_102_valida_com_xmlsec(cert):  # a assinatura não muda no 1.02
    try:
        import xmlsec
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"xmlsec indisponível: {exc}")
    root, ident = dps.montar(exportacao(), emissao())
    assinado = etree.fromstring(dps.serializar(cert.assinar(root, ident)))
    dps.validar_xsd(assinado, "1.02")
    sig = assinado.find("{http://www.w3.org/2000/09/xmldsig#}Signature")
    xmlsec.tree.add_ids(assinado, ["Id"])
    ctx = xmlsec.SignatureContext()
    pub = cert.cert.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    ctx.key = xmlsec.Key.from_memory(pub, xmlsec.constants.KeyDataFormatPem)
    ctx.verify(sig)
    assinado.find(f".//{{{dps.NS}}}vServ").text = "1.00"
    with pytest.raises(xmlsec.Error):
        ctx.verify(sig)


# --- versão de emissão, compatibilidade e mensagens (L2, L3, L7, R-VER-4) ---------------

@pytest.mark.parametrize("ambiente,env,esperado", [
    ("2", "", "1.02"), ("1", "", "1.02"), ("1", "1.01", "1.01"), ("2", "1.01", "1.02"), ("1", "1.03", "1.02"),
])
def test_versao_de_emissao(monkeypatch, ambiente, env, esperado):  # L2
    monkeypatch.setenv(webapp.LEIAUTE_EMERGENCIA, env)
    assert webapp.versao_emissao(Config(ambiente=ambiente)) == esperado


def test_template_antigo_com_nomes_n_di_e_n_re():  # TA.5: JSON salvo até a 1.01
    c = ComercioExterior.model_validate({"n_di": "123", "n_re": "456", "mov_temp_bens": "2"})
    assert (c.n_duimp, c.n_due) == ("123", "456")
    assert "n_di" not in c.model_dump()


def test_emissao_antiga_e_101():  # L3
    e = Emissao.model_validate({"chave_acesso": "1" * 50, "id_dps": "DPS" + "1" * 42, "serie": "1", "n_dps": 1,
                                "ambiente": "1", "template_id": "x", "template_nome": "x", "valor": "1",
                                "competencia": "2026-11-01"})
    assert e.versao_leiaute == "1.01"


@pytest.mark.parametrize("ambiente,versao,trecho", [
    ("2", "1.02", "Produção restrita só aceita"),
    ("1", "1.01", "EASY_NFSE_LEIAUTE_PRODUCAO"),
    ("1", "1.02", "defeito do app"),
])
def test_explica_e1235_por_ambiente_e_versao(ambiente, versao, trecho):  # R-VER-4
    dicas = dps.explicar_rejeicao({"E1235"}, ambiente, versao)
    assert len(dicas) == 1 and trecho in dicas[0]


def test_explica_grupos_de_codigos():  # seção 3.7
    dicas = dps.explicar_rejeicao({"E0244", "E0859", "E9999"}, "1", "1.02")
    assert any("E0244" in d for d in dicas) and any("E0859" in d for d in dicas)
    assert not any("E9999" in d for d in dicas)


def test_dps_em_outra_versao(monkeypatch, dados):  # L7(b)
    cfg = Config(ambiente="1", serie="1")
    ident = "DPS3106200251925143000145" + "00001" + "0" * 14 + "9"
    storage.save_emissao(Emissao(chave_acesso="9" * 50, id_dps=ident[:-1] + "8", serie="1", n_dps=8, ambiente="1",
                                 template_id="x", template_nome="x", valor="1", competencia="2026-12-01",
                                 versao_leiaute="1.01"), b"<DPS/>", None, {})
    consultas = []

    class Cliente:
        def __init__(self, cert, ambiente, *, versao, verificar_tls=True, timeout=60):
            consultas.append(versao)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def consultar_dps(self, id_dps):
            return "C" * 50

    monkeypatch.setattr(webapp, "SefinClient", Cliente)
    assert webapp._dps_em_outra_versao(cfg, None, ident, "1.02") == "C" * 50
    assert consultas == ["1.01"]  # consultou na base da versão anterior
    assert webapp._dps_em_outra_versao(cfg, None, ident, "1.01") is None  # mesma versão: o E0014 cobre
    cfg_restrita = Config(ambiente="2", serie="1")
    assert webapp._dps_em_outra_versao(cfg_restrita, None, ident, "1.02") is None  # outro ambiente


def test_emitir_recusa_se_o_leiaute_mudou(monkeypatch, dados):  # L7(a)
    from fastapi.testclient import TestClient
    p = Prestador(id="aaaa0001", documento=CNPJ, cod_municipio="3106200", op_simp_nac="3", reg_ap_trib_sn="1",
                  nome="P")
    storage.save_prestador(p)
    t = Template(id="bbbb0001", nome="t", prestador_id=p.id, tributacao=Tributacao(p_tot_trib_sn="6.00"),
                 servico=Servico(c_trib_nac="010101", cod_municipio_prestacao="3106200"))
    storage.save_template(t)
    r = TestClient(webapp.app).post(f"/templates/{t.id}/emitir", data={
        "competencia": "2026-12-01", "valor": "10", "descricao": "x", "n_dps": "1", "ambiente": "2",
        "versao": "1.01", "tomador_id": "sem"})
    assert "O leiaute mudou desde a revisão" in r.text


# --- leitura de notas 1.02 (TA.6, L9, L10) ----------------------------------------------

CHAVE_102 = "310620021" + CNPJ + "0" * 22 + "AB9Z" + "7"  # código aleatório com letras


def nfse_102(dps_root, chave=CHAVE_102, v_fatura: str | None = None, ind_dest: str | None = None) -> bytes:
    """NFS-e 1.02 sintética em volta de uma DPS 1.02 (sem assinatura)."""
    n = dps.NS
    inf_dps = dps_root.find(f"{{{n}}}infDPS")
    if v_fatura:  # vFatura fica logo depois de tpMoeda
        moeda = inf_dps.find(f"{{{n}}}serv/{{{n}}}comExt/{{{n}}}tpMoeda")
        el = etree.Element(f"{{{n}}}vFatura")
        el.text = v_fatura
        moeda.addnext(el)
    if ind_dest:
        inf_dps.find(f"{{{n}}}indDest").text = ind_dest
    nfse = etree.Element(f"{{{n}}}NFSe", nsmap={None: n}, versao="1.02")
    inf = etree.SubElement(nfse, f"{{{n}}}infNFSe", Id="NFS" + chave)
    for tag, val in [("xLocEmi", "Belo Horizonte"), ("xLocPrestacao", "Belo Horizonte"), ("nNFSe", "7"),
                     ("xTribNac", "Análise e desenvolvimento de sistemas"), ("verAplic", "x"), ("ambGer", "2"),
                     ("tpEmis", "1"), ("cStat", "100"), ("dhProc", "2026-12-14T10:00:00-03:00"), ("nDFSe", "1")]:
        etree.SubElement(inf, f"{{{n}}}{tag}").text = val
    emit = etree.SubElement(inf, f"{{{n}}}emit")
    etree.SubElement(emit, f"{{{n}}}CNPJ").text = CNPJ
    etree.SubElement(emit, f"{{{n}}}xNome").text = "EMPRESA TESTE LTDA"
    etree.SubElement(etree.SubElement(inf, f"{{{n}}}valores"), f"{{{n}}}vLiq").text = "27500.00"
    inf.append(dps_root)
    return etree.tostring(nfse)


def test_importa_xml_102():  # L10: vFatura no lugar de vServMoeda, chave com letras
    from easy_nfse.importers import nfse_xml
    root, _ = dps.montar(exportacao(com_ext=ComercioExterior(mov_temp_bens="2", n_duimp="A" * 15)), emissao())
    kw = nfse_xml.parse(nfse_102(root, v_fatura="5000.00"))
    assert kw["origem"].chave_acesso == CHAVE_102
    assert kw["origem"].valor_moeda == "5000.00"
    assert kw["com_ext"].n_duimp == "A" * 15
    assert kw["tomador"].c_nao_nif == "1"
    assert not any("destinatário" in a for a in kw["avisos"])


def test_importa_xml_102_com_destinatario_avisa():  # L10
    from easy_nfse.importers import nfse_xml
    root, _ = dps.montar(exportacao(), emissao())
    kw = nfse_xml.parse(nfse_102(root, ind_dest="1"))
    assert any("destinatário" in a for a in kw["avisos"])


def test_importa_pela_chave_102(dados):  # TA.6: a chave com letras chega inteira à Sefin
    from easy_nfse import importers
    root, _ = dps.montar(exportacao(), emissao())
    pedidas = []

    def baixar(chave):
        pedidas.append(chave)
        return nfse_102(root)

    t = importers.de_chave(" " + CHAVE_102.lower() + " ", baixar)
    assert pedidas == [CHAVE_102]
    assert t.origem.chave_acesso == CHAVE_102


def test_chave_invalida_recusada():
    from easy_nfse import importers
    with pytest.raises(importers.ImportacaoError, match="50 caracteres"):
        importers.de_chave("123", lambda c: b"")


# --- DANFSe mínimo para nota 1.02 (TA.10) -----------------------------------------------

def _texto_pdf(pdf: bytes) -> str:
    import io

    import pdfplumber
    with pdfplumber.open(io.BytesIO(pdf)) as doc_pdf:
        return " ".join((pg.extract_text() or "") for pg in doc_pdf.pages)


def test_danfse_de_nota_102():
    from easy_nfse import danfse
    root, _ = dps.montar(exportacao(), emissao())
    texto = _texto_pdf(danfse.gerar(nfse_102(root, v_fatura="5000.00")))
    assert CHAVE_102 in texto.replace(" ", "")
    assert "NFS-e regular" in texto
    assert "PRÓPRIO TOMADOR" in texto
    assert "valor da fatura" in texto and "5.000,00" in texto


def test_danfse_de_nota_101_continua_igual():
    from easy_nfse import danfse
    root, _ = dps.montar(exportacao(), emissao(versao="1.01"))
    texto = _texto_pdf(danfse.gerar(nfse_102(root, chave="3" * 50).replace(b'versao="1.02"', b'versao="1.01"')))
    assert "NÃO IDENTIFICADO" in texto  # destinatário: nota 1.01 sem indDest
    assert "valor do serviço em moeda estrangeira" in texto


# --- Fase D: CNPJ alfanumérico no resto do app (R-CNPJ-5, tabela da seção 7) ----------

def _cert_com(othernames: list[tuple[str, bytes]], cn: str = "EMPRESA TESTE LTDA") -> Certificado:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    now = dt.datetime.now(dt.timezone.utc)
    b = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
         .serial_number(1).not_valid_before(now).not_valid_after(now + dt.timedelta(days=30)))
    if othernames:
        b = b.add_extension(x509.SubjectAlternativeName(
            [x509.OtherName(x509.ObjectIdentifier(oid), valor) for oid, valor in othernames]), False)
    return Certificado(key=key, cert=b.sign(key, hashes.SHA256()), chain=[])


CNPJ_ALFA = "12ABC34501DE35"


@pytest.mark.parametrize("valor", [
    b"\x04\x0e" + CNPJ_ALFA.encode(),  # OCTET STRING
    b"\x13\x0e" + CNPJ_ALFA.encode(),  # PrintableString
    b"\x0c\x0e" + CNPJ_ALFA.encode(),  # UTF8String
    b"\xa0\x10\x04\x0e" + CNPJ_ALFA.encode(),  # [0] EXPLICIT em volta
])
def test_certificado_com_cnpj_alfanumerico(valor):  # R-CNPJ-5: decodifica a string DER, não apaga letras
    assert _cert_com([("2.16.76.1.3.3", valor)]).documento == CNPJ_ALFA


def test_certificado_com_cnpj_numerico_continua_igual():
    assert _cert_com([("2.16.76.1.3.3", b"\x04\x0e" + CNPJ.encode())]).documento == CNPJ


def test_certificado_e_cpf():  # nascimento (8) + CPF (11) + NIS (11) + RG...
    valor = b"01011990" + b"52998224725" + b"0" * 11 + b"123456789012345" + b"SSPMG"
    cert = _cert_com([("2.16.76.1.3.1", b"\x04" + bytes([len(valor)]) + valor)])
    assert cert.documento == "52998224725"


def test_certificado_sem_othername_usa_o_cn():
    assert _cert_com([], cn=f"EMPRESA X:{CNPJ_ALFA.lower()}").documento == CNPJ_ALFA
    assert _cert_com([], cn="PESSOA:52998224725").documento == "52998224725"


def test_cadastro_preserva_cnpj_alfanumerico():  # tabela da Fase D: _normalizar_* usava digits()
    p = Prestador(documento="12.abc.345/01de-35", cod_municipio="3106200", municipio="Belo Horizonte/MG")
    webapp._normalizar_prestador(p)
    assert p.documento == CNPJ_ALFA
    to = Tomador(tipo_doc="CNPJ", documento="12.abc.345/01de-35", nome="Cliente")
    webapp._normalizar_tomador(to)
    assert to.documento == CNPJ_ALFA


def test_tomador_com_cnpj_alfanumerico_na_dps_102():
    t = exportacao(
        tomador=Tomador(id="t2", tipo_doc="CNPJ", documento=CNPJ_ALFA, nome="Cliente Novo",
                        endereco=Endereco(cep="30130010", cod_municipio="3106200", logradouro="Av. Afonso Pena",
                                          numero="1", bairro="Centro")),
        tributacao=Tributacao(trib_issqn="1", p_tot_trib_sn="6.00"),
        servico=Servico(c_trib_nac="010101", cod_municipio_prestacao="3106200", descricao="x"))
    assert not dps.validar_tomador(t.tomador)
    root, _ = dps.montar(t, emissao(valor_moeda=None))
    assert root.findtext("n:infDPS/n:toma/n:CNPJ", namespaces=NS) == CNPJ_ALFA


# --- Fase B: IBS/CBS no template (R-IBS-1 a R-IBS-6) ------------------------------------

from easy_nfse.models import IbsCbs  # noqa: E402

TOMADOR_BR = Tomador(id="t3", tipo_doc="CNPJ", documento=CNPJ, nome="Cliente BR",
                     endereco=Endereco(cep="30130010", cod_municipio="3106200", logradouro="Av. Afonso Pena",
                                       numero="1", bairro="Centro"))


def interno(**over) -> Template:
    """Serviço tributável no Brasil, ME/EPP, tomador nacional."""
    base = dict(tomador=TOMADOR_BR, tributacao=Tributacao(trib_issqn="1", p_tot_trib_sn="6.00"),
                servico=Servico(c_trib_nac="010101", cod_municipio_prestacao="3106200", descricao="x"))
    base.update(over)
    return exportacao(**base)


def em(data: dt.date, **over) -> dps.DadosEmissao:
    """Dados de emissão com dhEmi no mês da competência (para testar competências futuras)."""
    dh = dt.datetime(data.year, data.month, 28, 12, 0, tzinfo=dps.TZ)
    return emissao(competencia=data, dh_emi=dh, valor_moeda=None, **over)


@pytest.mark.parametrize("trib,tomador,esperado", [
    ("3", "exterior", "exportacao"),
    ("1", "brasil", "integral"),
    ("1", None, "integral"),
    ("1", "exterior", "manual"),
    ("2", "brasil", "manual"),
    ("4", "brasil", "manual"),
])
def test_perfil_automatico(trib, tomador, esperado):  # R-IBS-6
    to = {"exterior": exportacao().tomador, "brasil": TOMADOR_BR, None: None}[tomador]
    t = exportacao(tomador=to, tributacao=Tributacao(trib_issqn=trib))
    assert dps.perfil_ibscbs(t) == esperado
    assert dps.perfil_ibscbs(exportacao(tomador=to, tributacao=Tributacao(trib_issqn=trib),
                                        ibscbs=IbsCbs(perfil="manual"))) == "manual"  # escolhido vence


@pytest.mark.parametrize("op,c_trib,data", [
    ("3", "010101", dt.date(2027, 1, 1)), ("2", "010101", dt.date(2027, 1, 1)),
    ("3", "010301", dt.date(2027, 3, 1)), ("3", "010501", dt.date(2027, 3, 1)), ("3", "010901", dt.date(2027, 3, 1)),
    ("1", "010101", dt.date(2026, 10, 1)), ("1", "010501", dt.date(2027, 3, 1)),
])
def test_data_de_obrigacao(op, c_trib, data):  # Ato Conjunto RFB/CGIBS 4 e 7/2026
    t = interno(prestador=Prestador(id="p1", documento=CNPJ, cod_municipio="3106200", op_simp_nac=op,
                                    reg_ap_trib_sn="1" if op == "3" else ""),
                servico=Servico(c_trib_nac=c_trib, cod_municipio_prestacao="3106200"))
    assert dps.obrigacao_ibscbs(t) == data


@pytest.mark.parametrize("modelo,op,data,versao,envia", [
    ("exportacao", "3", dt.date(2026, 12, 1), "1.02", True),
    ("exportacao", "3", dt.date(2025, 12, 1), "1.02", False),  # E0850
    ("exportacao", "3", dt.date(2026, 12, 1), "1.01", False),
    ("exportacao", "2", dt.date(2026, 12, 1), "1.02", False),  # MEI só a partir da obrigação
    ("exportacao", "2", dt.date(2027, 1, 1), "1.02", True),
    ("interno", "3", dt.date(2026, 12, 1), "1.02", False),  # E0855 não aplicada (G1, 14/12/2026)
    ("interno", "3", dt.date(2027, 1, 1), "1.02", True),
    ("interno", "1", dt.date(2026, 10, 1), "1.02", True),
    ("interno", "1", dt.date(2026, 9, 1), "1.02", False),
])
def test_quando_envia_ibscbs(modelo, op, data, versao, envia):  # R-IBS-1
    base = exportacao if modelo == "exportacao" else interno
    t = base(prestador=Prestador(id="p1", documento=CNPJ, cod_municipio="3106200", op_simp_nac=op,
                                 reg_ap_trib_sn="1" if op == "3" else ""))
    assert dps.envia_ibscbs(t, data, versao) is envia


def test_integral_vai_com_cindop_sugerido():  # R-IBS-3
    root, _ = dps.montar(interno(), em(dt.date(2027, 1, 1)))
    ibs = root.find("n:infDPS/n:IBSCBS", NS)
    assert _filhos(ibs) == ["cIndOp", "valores"]
    assert ibs.findtext("n:cIndOp", namespaces=NS) == "100301"
    assert ibs.findtext("n:valores/n:trib/n:CST", namespaces=NS) == "000"
    assert ibs.findtext("n:valores/n:trib/n:cClassTrib", namespaces=NS) == "000001"
    dps.validar_xsd(root, "1.02")


def test_cindop_sugerido_para_licenciamento():
    assert dps.c_ind_op_sugerido("010501") == "100501"
    assert dps.c_ind_op_sugerido("010101") == "100301"


def test_integral_sem_tomador_recusado_localmente():  # E0239
    with pytest.raises(dps.DPSError) as exc:
        dps.montar(interno(tomador=None), em(dt.date(2027, 1, 1)))
    assert any("E0239" in e for e in exc.value.erros)


def test_manual_vazio_so_bloqueia_quando_obrigatorio():  # R-IBS-6
    t = interno(ibscbs=IbsCbs(perfil="manual"))
    root, _ = dps.montar(t, em(dt.date(2026, 12, 1)))  # ainda não obrigatório: emite sem o grupo
    assert root.find("n:infDPS/n:IBSCBS", NS) is None
    with pytest.raises(dps.DPSError) as exc:
        dps.montar(t, em(dt.date(2027, 1, 1)))
    assert any("Escolha a classificação de IBS/CBS" in e for e in exc.value.erros)


def test_manual_preenchido():  # R-IBS-4
    t = interno(ibscbs=IbsCbs(perfil="manual", cst="200", c_class_trib="200043", c_ind_op="100301"))
    root, _ = dps.montar(t, em(dt.date(2027, 1, 1)))
    trib = root.find("n:infDPS/n:IBSCBS/n:valores/n:trib", NS)
    assert (trib.findtext("n:CST", namespaces=NS), trib.findtext("n:cClassTrib", namespaces=NS)) == ("200", "200043")
    dps.validar_xsd(root, "1.02")


@pytest.mark.parametrize("ib,trib,trecho", [
    (IbsCbs(perfil="manual", cst="200", c_class_trib="410004"), "1", "E0959"),
    (IbsCbs(perfil="manual", cst="20", c_class_trib="200043"), "1", "3 dígitos"),
    (IbsCbs(perfil="exportacao"), "1", "só para exportação"),
    (IbsCbs(perfil="integral"), "3", "perfil de exportação"),
    (IbsCbs(perfil="integral", c_ind_op="1003"), "1", "6 dígitos"),
])
def test_regras_da_classificacao(ib, trib, trecho):
    t = interno(ibscbs=ib, tributacao=Tributacao(trib_issqn=trib, p_tot_trib_sn="6.00", pais_resultado="US"))
    assert any(trecho in e for e in dps.validar_template(t, "1.02")), dps.validar_template(t, "1.02")


def test_resumo_na_revisao():
    assert "imune" in webapp.resumo_ibscbs(exportacao(), emissao())
    assert "01/2027" in webapp.resumo_ibscbs(interno(), em(dt.date(2026, 12, 1)))
    assert "CST 000" in webapp.resumo_ibscbs(interno(), em(dt.date(2027, 1, 1)))


def test_importa_a_classificacao():  # TB.4
    from easy_nfse.importers import nfse_xml
    root, _ = dps.montar(exportacao(), emissao())
    assert nfse_xml.parse(nfse_102(root))["ibscbs"].perfil == "exportacao"
    t = interno(ibscbs=IbsCbs(perfil="manual", cst="200", c_class_trib="200043", c_ind_op="100301"))
    root, _ = dps.montar(t, em(dt.date(2027, 1, 1)))
    kw = nfse_xml.parse(nfse_102(root))
    assert (kw["ibscbs"].perfil, kw["ibscbs"].cst, kw["ibscbs"].c_class_trib) == ("manual", "200", "200043")
    assert any("IBS/CBS" in a for a in kw["avisos"])


def test_salvar_template_com_ibscbs(dados):  # TB.1: a seção ibscbs é gravada pelo formulário
    from fastapi.testclient import TestClient
    p = Prestador(id="aaaa0002", documento=CNPJ, cod_municipio="3106200", op_simp_nac="3", reg_ap_trib_sn="1")
    storage.save_prestador(p)
    storage.save_template(Template(id="bbbb0002", nome="t", prestador_id=p.id,
                                   servico=Servico(c_trib_nac="010101", cod_municipio_prestacao="3106200"),
                                   tributacao=Tributacao(p_tot_trib_sn="6.00")))
    TestClient(webapp.app).post("/templates/bbbb0002", data={
        "prestador_id": p.id, "ibscbs.perfil": "manual", "ibscbs.cst": "200", "ibscbs.c_class_trib": "200043"})
    ib = storage.get_template("bbbb0002").ibscbs
    assert (ib.perfil, ib.cst, ib.c_class_trib) == ("manual", "200", "200043")
