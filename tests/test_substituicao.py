"""F3 do plano de eventos: substituição (DPS nova com o grupo subst). Regras R-SUB-* em docs/eventos/plano.md.

Sem rede: a Sefin é um transporte falso que devolve uma NFS-e sintética em volta da DPS recebida.
"""

import base64
import datetime as dt
import gzip
import json
from decimal import Decimal

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, pkcs12
from cryptography.x509.oid import NameOID
from fakes import b64, evento_xml
from fastapi.testclient import TestClient
from lxml import etree

from easy_nfse import dps, eventos, sefin, storage
from easy_nfse import app as webapp
from easy_nfse.certificado import Certificado
from easy_nfse.models import Config, Emissao, Prestador, Servico, Template, Tomador, Tributacao

CNPJ = "51925143000145"
CNPJ_TOMADOR = "11222333000181"
CHAVE = "3106200" + "2" + "2" + CNPJ + "0" * 26 + "7"
NOVA = "3106200" + "2" + "2" + CNPJ + "0" * 25 + "18"
MOTIVO = "Descrição do serviço corrigida"
N = dps.NS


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


def _info():
    return {"id": "c1", "ok": True, "vencido": False, "documento": CNPJ, "titular": "EMPRESA TESTE LTDA",
            "validade": dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=300), "dias": 300,
            "vence_em_breve": False, "erro": ""}


def nfse(dps_root: etree._Element, chave: str, numero: str = "12") -> bytes:
    """NFS-e sintética (sem assinatura) em volta de uma DPS."""
    raiz = etree.Element(f"{{{N}}}NFSe", nsmap={None: N}, versao=dps_root.get("versao"))
    inf = etree.SubElement(raiz, f"{{{N}}}infNFSe", Id="NFS" + chave)
    for tag, val in [("xLocEmi", "Belo Horizonte"), ("nNFSe", numero), ("cStat", "100")]:
        etree.SubElement(inf, f"{{{N}}}{tag}").text = val
    inf.append(dps_root)
    return etree.tostring(raiz)


def _prestador(op="3") -> Prestador:
    return Prestador(id="aaaa0001", nome="EMPRESA TESTE LTDA", documento=CNPJ, cod_municipio="3106200",
                     municipio="Belo Horizonte", op_simp_nac=op, reg_ap_trib_sn="1" if op == "3" else "")


def _tomador(doc=CNPJ_TOMADOR, nome="CLIENTE LTDA", id_="cccc0001") -> Tomador:
    from easy_nfse.models import Endereco
    return Tomador(id=id_, tipo_doc="CNPJ", documento=doc, nome=nome,
                   endereco=Endereco(cep="30130000", cod_municipio="3106200", municipio="Belo Horizonte",
                                     logradouro="Rua A", numero="1", bairro="Centro"))


def _template(**over) -> Template:
    base = dict(id="bbbb0001", nome="Serviço", prestador_id="aaaa0001", tomador_id="cccc0001",
                servico=Servico(c_trib_nac="010101", cod_municipio_prestacao="3106200", descricao="Desenvolvimento"),
                tributacao=Tributacao(p_tot_trib_sn="6.00"))
    base.update(over)
    return Template(**base)


def _dados(**over) -> dps.DadosEmissao:
    base = dict(competencia=dt.date(2026, 12, 1), valor=Decimal("1000.00"), descricao="Desenvolvimento",
                serie="1", n_dps=5, ambiente="2", versao="1.02")
    base.update(over)
    return dps.DadosEmissao(**base)


def _original_xml(t: Template, **over) -> bytes:
    root, _ = dps.montar(t, _dados(**over))
    return nfse(root, CHAVE)


@pytest.fixture
def cenario(dados, monkeypatch, cert):
    """Prestador ME/EPP, tomador com CNPJ, template e a nota original (restrita) com o nfse.xml na pasta."""
    storage.save_config(Config(ambiente="2", serie="1"))
    storage.save_prestador(_prestador())
    storage.save_tomador(_tomador())
    storage.save_template(_template())
    t = storage.get_template("bbbb0001")
    e = storage.save_emissao(Emissao(
        chave_acesso=CHAVE, numero_nfse="12", id_dps="DPS" + "1" * 42, serie="1", n_dps=4, ambiente="2",
        template_id=t.id, template_nome=t.nome, prestador_id="aaaa0001", tomador_id="cccc0001",
        tomador="CLIENTE LTDA", valor="1000.00", competencia="2026-12-01", versao_leiaute="1.02"),
        b"<DPS/>", _original_xml(t), {})
    (storage.DATA_DIR / e.pasta / "danfse.pdf").write_bytes(b"%PDF")
    monkeypatch.setattr(webapp, "info_certificados", lambda cfg: [_info()])
    monkeypatch.setattr(webapp, "abrir_certificado", lambda cfg, cid: cert)
    segundo_plano = []
    monkeypatch.setattr(webapp, "_em_segundo_plano", segundo_plano.append)
    return {"t": t, "e": e, "segundo_plano": segundo_plano}


@pytest.fixture
def sefin_falsa(cenario, monkeypatch):
    """POST /nfse devolve a substituta; `rotas` permite trocar as respostas; `enviadas` guarda as DPS."""
    enviadas = []

    def emitir(req):
        corpo = json.loads(req.content)
        dps_xml = gzip.decompress(base64.b64decode(corpo["dpsXmlGZipB64"]))
        enviadas.append(etree.fromstring(dps_xml))
        dps_root = etree.fromstring(dps_xml)
        return httpx.Response(201, json={"chaveAcesso": NOVA, "idDps": "x",
                                         "nfseXmlGZipB64": b64(nfse(dps_root, NOVA, "13"))})

    rotas = {"POST": emitir, "GET": lambda req: httpx.Response(404)}

    def criar_sefin(c, ambiente, *, versao, **kw):
        return sefin.SefinClient(c, ambiente, versao=versao,
                                 transport=httpx.MockTransport(lambda req: rotas[req.method](req)))

    monkeypatch.setattr(webapp, "criar_sefin", criar_sefin)
    return {**cenario, "rotas": rotas, "enviadas": enviadas}


def _form(**over) -> dict:
    base = {"competencia": "2026-12-01", "valor": "1.000,00", "descricao": "Desenvolvimento corrigido",
            "prestador_id": "aaaa0001", "tomador_id": "cccc0001", "substituir": CHAVE, "subst_c_motivo": "99",
            "subst_x_motivo": MOTIVO}
    base.update(over)
    return base


def _emitir(**over):
    dados = {"n_dps": "5", "ambiente": "2", "versao": "1.02", **_form(**over)}
    return TestClient(webapp.app).post("/templates/bbbb0001/emitir", data=dados)


# --- DPS com subst (R-SUB-1/2) -------------------------------------------------------------

def test_dps_com_subst_valida_no_xsd():  # R-SUB-1
    t = _template(prestador=_prestador(), tomador=_tomador())
    root, _ = dps.montar(t, _dados(subst=dps.Substituicao(CHAVE, "99", "  Descrição –\ncorrigida na nota  ")))
    inf = root.find(f"{{{N}}}infDPS")
    nomes = [etree.QName(c).localname for c in inf]
    assert nomes.index("subst") == nomes.index("cLocEmi") + 1 and nomes[nomes.index("subst") + 1] == "prest"
    sub = inf.find(f"{{{N}}}subst")
    assert [etree.QName(c).localname for c in sub] == ["chSubstda", "cMotivo", "xMotivo"]
    assert sub.findtext(f"{{{N}}}chSubstda") == CHAVE
    assert sub.findtext(f"{{{N}}}cMotivo") == "99"  # 2 dígitos
    assert sub.findtext(f"{{{N}}}xMotivo") == "Descrição - corrigida na nota"  # R-PED-11


def test_motivo_outros_exige_descricao():  # R-SUB-1, E0078
    t = _template(prestador=_prestador(), tomador=_tomador())
    with pytest.raises(dps.DPSError) as exc:
        dps.montar(t, _dados(subst=dps.Substituicao(CHAVE, "99", "")))
    assert any("E0078" in m for m in exc.value.erros)
    root, _ = dps.montar(t, _dados(subst=dps.Substituicao(CHAVE, "01", "")))  # sem descrição: só com 99
    assert root.find(f".//{{{N}}}xMotivo") is None


def test_motivos_da_substituicao():  # R-SUB-2
    assert list(dps.MOTIVOS_SUBST) == ["01", "02", "03", "04", "05", "99"]
    t = _template(prestador=_prestador(), tomador=_tomador())
    with pytest.raises(dps.DPSError):
        dps.montar(t, _dados(subst=dps.Substituicao(CHAVE, "9", MOTIVO)))


# --- campos travados (R-SUB-3/5/6) -----------------------------------------------------------

def _original(op="3", **over) -> dps.NotaOriginal:
    t = _template(prestador=_prestador(op), tomador=_tomador())
    return dps.ler_original(_original_xml(t, **over))


def _validar(o, op="3", tomador=None, servico=None, **dados):
    t = _template(prestador=_prestador(op), tomador=tomador if tomador is not None else _tomador())
    if servico:
        t = t.model_copy(update={"servico": servico})
    dps.validar_substituicao(o, t, _dados(**dados), confirmou_simples=True)


def test_ler_original():
    o = _original()
    assert (o.chave, o.numero, o.op_simp_nac, o.competencia, o.valor) == (
        CHAVE, "12", "3", dt.date(2026, 12, 1), Decimal("1000.00"))
    assert (o.c_trib_nac, o.local, o.tomador_id, o.versao) == ("010101", "mun:3106200", f"CNPJ:{CNPJ_TOMADOR}", "1.02")


def test_outro_emitente_e_recusado():  # R-SUB-3
    o = _original()
    o.chave = "3106200" + "2" + "2" + "11222333000181" + "0" * 26 + "7"
    with pytest.raises(dps.DPSError, match="E0042"):
        _validar(o)
    o.chave = "3550308" + CHAVE[7:]  # outro município
    with pytest.raises(dps.DPSError, match="E0042"):
        _validar(o)


@pytest.mark.parametrize("op_original,op_nova,codigo", [
    ("1", "1", "E0059"), ("1", "3", "E0060"), ("2", "1", "E0062"), ("2", "2", "E0061"), ("3", "1", "E0064"),
    ("3", "3", "E0063"), ("3", "2", "E0063"), ("1", "2", "E0060"), ("2", "3", "E0061"),
])
def test_matriz_dos_campos_travados(op_original, op_nova, codigo):  # R-SUB-5: uma linha por combinação
    o = _original()
    o.op_simp_nac = op_original
    assert dps.travas_substituicao(o, op_nova)[0] == codigo
    with pytest.raises(dps.DPSError, match=codigo):  # competência trava em todas as combinações
        _validar(o, op_nova, competencia=dt.date(2026, 11, 30))
    if op_nova == "1":  # Não Optante: códigos e local travam; valor e tomador podem mudar
        _validar(o, op_nova, valor=Decimal("900.00"), tomador=_tomador(doc="06990590000123"))
        with pytest.raises(dps.DPSError, match="código de tributação nacional"):
            _validar(o, op_nova, servico=Servico(c_trib_nac="010201", cod_municipio_prestacao="3106200"))
        with pytest.raises(dps.DPSError, match="local da prestação"):
            _validar(o, op_nova, servico=Servico(c_trib_nac="010101", cod_municipio_prestacao="3550308"))
    else:  # Simples: valor e tomador travam; os códigos podem mudar
        _validar(o, op_nova, servico=Servico(c_trib_nac="010201", cod_municipio_prestacao="3550308"))
        with pytest.raises(dps.DPSError, match="valor do serviço"):
            _validar(o, op_nova, valor=Decimal("900.00"))
        with pytest.raises(dps.DPSError, match="tomador"):
            _validar(o, op_nova, tomador=_tomador(doc="06990590000123"))


def test_tomador_nome_pode_mudar_documento_nao():  # R-SUB-5
    o = _original()
    _validar(o, tomador=_tomador(nome="CLIENTE NOVO NOME LTDA"))
    with pytest.raises(dps.DPSError, match="E0063"):
        _validar(o, tomador=_tomador(doc="06990590000123"))


def test_tomador_sem_nif_nao_conta_como_identificado():  # R-SUB-5: cNaoNIF não trava o tomador
    from easy_nfse.models import Endereco
    exterior = Tomador(tipo_doc="NIF", c_nao_nif="1", nome="ACME Inc.",
                       endereco=Endereco(pais="US", cod_postal="94105", cidade="SF", estado_prov="CA",
                                         logradouro="Market", numero="1"))
    t = _template(prestador=_prestador(), tomador=exterior,
                  servico=Servico(c_trib_nac="010101", c_nbs="115022000", cod_municipio_prestacao="3106200",
                                  descricao="x"),
                  tributacao=Tributacao(trib_issqn="3", pais_resultado="US", p_tot_trib_sn="6.00"))
    o = dps.ler_original(_original_xml(t, valor_moeda=Decimal("200")))
    assert o.tomador_id == "" and "tomador" not in dps.travas_substituicao(o, "3")[1]
    _validar(o, tomador=exterior.model_copy(update={"nome": "Outra Inc."}))


def test_opcao_do_simples_mudou_exige_confirmacao():  # R-SUB-5
    o = _original(op="3")
    t = _template(prestador=_prestador("1"), tomador=_tomador())
    with pytest.raises(dps.DPSError, match="opção do Simples do prestador mudou"):
        dps.validar_substituicao(o, t, _dados())
    dps.validar_substituicao(o, t, _dados(), confirmou_simples=True)


# --- o que é permitido (R-SUB-4, R-SUB-10, D8) -------------------------------------------------

@pytest.mark.parametrize("tipo,trecho", [
    ("101101", "já está cancelada"), ("105102", "já foi substituída"), ("101103", "análise fiscal em andamento"),
    ("105105", "indeferiu"), ("203202", "E0070"), ("205204", "E0072"),
])
def test_eventos_bloqueiam_a_substituicao(cenario, tipo, trecho):  # R-SUB-4
    storage.salvar_evento(CHAVE, evento_xml(CHAVE, tipo, chSubstituta=NOVA))
    if tipo not in ("101101", "105102"):  # cancelada/substituída: o diálogo nem mostra as ações
        assert trecho in TestClient(webapp.app).get(f"/emissoes/{CHAVE}/detalhes").text
    assert trecho in _emitir().text  # a rota recusa, não só o botão


def test_bloqueio_de_oficio_da_substituicao(cenario):  # R-SUB-4, E0076
    storage.salvar_evento(CHAVE, evento_xml(CHAVE, "305102", codEvento="e105102"))
    ok, motivo = webapp.permissao_substituir(Config(ambiente="2"), cenario["e"],
                                             eventos.situacao(storage.eventos_de(CHAVE)))
    assert not ok and "E0076" in motivo


def test_producao_travada(cenario, monkeypatch):  # D8
    monkeypatch.setattr(eventos, "LIBERADOS_EM_PRODUCAO", frozenset({"101101"}))
    e = cenario["e"].model_copy(update={"ambiente": "1"})
    ok, motivo = webapp.permissao_substituir(Config(ambiente="1"), e, eventos.Situacao())
    assert not ok and motivo == "A substituição em Produção será liberada depois de testada em Produção restrita."


def test_producao_liberada(cenario):  # D8: liberada pelo dono em 14/12/2026
    e = cenario["e"].model_copy(update={"ambiente": "1"})
    assert webapp.permissao_substituir(Config(ambiente="1"), e, eventos.Situacao()) == (True, "")


def test_modo_de_emergencia_desabilita(cenario, monkeypatch):  # R-SUB-10
    monkeypatch.setenv(webapp.LEIAUTE_EMERGENCIA, "1.01")
    monkeypatch.setattr(eventos, "LIBERADOS_EM_PRODUCAO", frozenset({"substituicao"}))
    e = cenario["e"].model_copy(update={"ambiente": "1"})
    ok, motivo = webapp.permissao_substituir(Config(ambiente="1"), e, eventos.Situacao())
    assert not ok and "modo de emergência" in motivo


def test_outro_ambiente(cenario):
    ok, motivo = webapp.permissao_substituir(Config(ambiente="1"), cenario["e"], eventos.Situacao())
    assert not ok and "mude o ambiente em Configurações" in motivo


# --- fluxo na tela -------------------------------------------------------------------------------

def test_botao_leva_para_a_emissao_em_modo_substituicao(cenario):
    r = TestClient(webapp.app).get(f"/emissoes/{CHAVE}/substituir")
    assert r.status_code == 204 and r.headers["HX-Redirect"] == f"/templates/bbbb0001?substituir={CHAVE}"


def test_pagina_em_modo_substituicao(cenario):  # R-SUB-6
    storage.save_tomador(_tomador(doc="06990590000123", nome="OUTRO", id_="cccc0002"))
    storage.save_template(_template(tomador_id="cccc0002"))  # o template aponta outro tomador
    html = TestClient(webapp.app).get(f"/templates/bbbb0001?substituir={CHAVE}").text
    assert "Substituir NFS-e 12" in html and "E0063" in html
    assert 'name="substituir" value="' + CHAVE in html
    assert 'name="competencia" value="2026-12-01" max=' in html and "readonly" in html
    assert 'value="1.000,00"' in html  # valor da original, travado
    assert 'name="tomador_id" value="cccc0001"' in html  # tomador da original, não o do template
    assert "data-ptax" not in html
    assert '<option value="99" selected>Outros</option>' in html


def test_sem_template_oferece_criar(cenario):
    storage.delete_template("bbbb0001")
    html = TestClient(webapp.app).get(f"/emissoes/{CHAVE}/substituir").text
    assert "Criar template e substituir" in html
    r = TestClient(webapp.app).post(f"/emissoes/{CHAVE}/substituir/template")
    assert r.headers["HX-Redirect"].endswith(f"?substituir={CHAVE}")
    novo = r.headers["HX-Redirect"].split("/templates/")[1].split("?")[0]
    assert storage.get_template(novo).tomador_id == "cccc0001"  # ligado ao cadastro existente


def test_revisao_mostra_a_substituicao(cenario):
    html = TestClient(webapp.app).post("/templates/bbbb0001/revisar", data=_form()).text
    assert "Substituição da NFS-e nº 12" in html and "Assinar e emitir substituta" in html
    assert 'name="subst_c_motivo" value="99"' in html


def test_formulario_adulterado_e_recusado(sefin_falsa):  # R-SUB-6: o servidor valida de novo
    html = _emitir(valor="1.500,00").text
    assert "O valor do serviço não pode mudar na substituição (E0063)" in html
    assert sefin_falsa["enviadas"] == []


# --- emissão da substituta (R-SUB-8) ------------------------------------------------------------

def test_sucesso_registra_a_substituicao(sefin_falsa):  # R-SUB-8
    e = sefin_falsa["e"]
    html = _emitir().text
    assert "NFS-e emitida" in html and "Substitui a NFS-e nº 12" in html
    [enviada] = sefin_falsa["enviadas"]
    assert enviada.findtext(f".//{{{N}}}chSubstda") == CHAVE
    nova = storage.find_emissao(NOVA)
    assert nova.chave_substituida == CHAVE
    [ev] = storage.eventos_de(CHAVE)
    assert ev.tipo == "105102" and ev.provisorio and ev.ch_substituta == NOVA
    assert webapp.situacoes()[CHAVE].estado == "substituida"
    assert not (storage.DATA_DIR / e.pasta / "danfse.pdf").exists()
    assert len(sefin_falsa["segundo_plano"]) == 1  # busca do 105102 real


def test_evento_real_troca_o_provisorio(sefin_falsa, monkeypatch):  # R-SUB-8, R-SIT-5
    _emitir()
    real = evento_xml(CHAVE, "105102", chSubstituta=NOVA, cMotivo="99", xMotivo=MOTIVO)
    sefin_falsa["rotas"]["GET"] = lambda req: httpx.Response(200, json={"eventoXmlGZipB64": b64(real)})
    monkeypatch.setattr(webapp, "ESPERAS_EVENTO_SUBST", (0,))
    sefin_falsa["segundo_plano"][0]()
    [ev] = storage.eventos_de(CHAVE)
    assert ev.tipo == "105102" and not ev.provisorio


def test_e0014_recupera_a_substituta(sefin_falsa):  # F3, passo 6
    t = sefin_falsa["t"]
    root, _ = dps.montar(t, _dados(subst=dps.Substituicao(CHAVE, "99", MOTIVO)))
    ja_emitida = nfse(root, NOVA, "13")

    def get(req):
        if "/dps/" in req.url.path:
            return httpx.Response(200, json={"chaveAcesso": NOVA})
        return httpx.Response(200, json={"nfseXmlGZipB64": b64(ja_emitida)})

    sefin_falsa["rotas"]["POST"] = lambda req: httpx.Response(400, json={"erros": [
        {"codigo": "E0014", "descricao": "DPS já utilizada"}]})
    sefin_falsa["rotas"]["GET"] = get
    html = _emitir().text
    assert "NFS-e emitida" in html and "tentativa anterior (E0014)" in html
    assert storage.find_emissao(NOVA).chave_substituida == CHAVE
    assert webapp.situacoes()[CHAVE].estado == "substituida"
    _emitir()  # de novo: não duplica a emissão (R-CHV-3)
    assert [x.chave_acesso for x in storage.list_emissoes()].count(NOVA) == 1


def test_e0014_de_outra_nota_continua_como_dps_usada(sefin_falsa):
    t = sefin_falsa["t"]
    root, _ = dps.montar(t, _dados())  # a DPS gerou uma nota que não substitui a original
    sefin_falsa["rotas"]["POST"] = lambda req: httpx.Response(400, json={"erros": [{"codigo": "E0014",
                                                                                    "descricao": "DPS já usada"}]})
    sefin_falsa["rotas"]["GET"] = (lambda req: httpx.Response(200, json={"chaveAcesso": NOVA})
                                   if "/dps/" in req.url.path else
                                   httpx.Response(200, json={"nfseXmlGZipB64": b64(nfse(root, NOVA))}))
    assert "já foi usada" in _emitir().text
    assert storage.find_emissao(NOVA) is None


@pytest.mark.parametrize("codigo,versao,trecho", [
    ("E0044", "1.01", "leiaute antigo"), ("E0065", "1.01", "leiaute antigo"),
    ("E0044", "1.02", "não encontrou a nota a substituir"), ("E0056", "1.02", "sem tomador identificado"),
    ("E0063", "1.02", "Para mudá-los, cancele esta nota e emita outra"),
])
def test_rejeicoes_da_substituta(sefin_falsa, codigo, versao, trecho):  # R-SUB-7, R-SUB-10, seção 3.9
    if versao == "1.01":  # original emitida no leiaute antigo
        xml = (storage.DATA_DIR / sefin_falsa["e"].pasta / "nfse.xml")
        xml.write_bytes(xml.read_bytes().replace(b'versao="1.02"', b'versao="1.01"'))
    sefin_falsa["rotas"]["POST"] = lambda req: httpx.Response(400, json={"erros": [
        {"codigo": codigo, "descricao": "Descrição da Sefin"}]})
    html = _emitir().text
    assert trecho in html and "Descrição da Sefin" in html
    assert storage.eventos_de(CHAVE) == []


def test_mensagens_da_substituicao():  # seção 3.9
    assert eventos.explicar_substituicao({"E0044"}, "1.01") == [eventos.LEIAUTE_ANTIGO + " (E0044)"]
    assert "E0070" in eventos.explicar_substituicao({"E0070"}, "1.02")[0]
    assert eventos.explicar_substituicao({"E9999"}, "1.02") == []
