"""F4 do plano de eventos: sincronização pelo ADN (distribuição por NSU). Regras R-ADN-* e R-API-5..10 em
docs/eventos/plano.md. Sem rede: o ADN é um transporte falso."""

import datetime as dt
import threading
from decimal import Decimal

import httpx
import pytest
from fakes import CertFalso, evento_xml, fim_da_fila, item_adn, resposta_adn
from fastapi.testclient import TestClient
from test_leiaute import CHAVE_102, CNPJ, emissao, exportacao, nfse_102

from easy_nfse import adn, dps, sincronizacao, storage
from easy_nfse import app as webapp
from easy_nfse.importers import nfse_xml
from easy_nfse.models import Config, Emissao, Prestador

CHAVE_SUBST = "310620021" + CNPJ + "0" * 22 + "CD3Q" + "1"


def _nfse(chave=CHAVE_102, emitente=CNPJ, **dados) -> bytes:
    root, _ = dps.montar(exportacao(), emissao(**dados))
    xml = nfse_102(root, chave=chave, v_fatura="5000.00")
    return xml.replace(CNPJ.encode(), emitente.encode()) if emitente != CNPJ else xml


class Adn:
    """ADN falso: `rotas[caminho]` → resposta (ou função); guarda os pedidos (caminho e query)."""

    def __init__(self, rotas: dict):
        self.rotas, self.pedidos = rotas, []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        caminho = req.url.path.removeprefix("/contribuintes")
        self.pedidos.append((caminho, dict(req.url.params)))
        r = self.rotas.get(caminho, fim_da_fila())
        return r(req) if callable(r) else r

    def cliente(self, documento=CNPJ) -> adn.AdnClient:
        return adn.AdnClient(CertFalso(documento), "2", transport=httpx.MockTransport(self))

    def caminhos(self):
        return [c for c, _ in self.pedidos]


def _sync(falso: Adn, inicio=None, **kw) -> sincronizacao.ResumoSync:
    return sincronizacao.sincronizar(falso.cliente(), "2", CNPJ, inicio, pausa=0, **kw)


def _nsu():
    return storage.load_config().adn_nsu.get(f"2|{CNPJ}")


# --- laço (R-ADN-2, R-API-5/6) --------------------------------------------------------------

def test_pagina_ate_o_fim_e_grava_o_maior_nsu(dados):  # R-ADN-2, R-API-5, R-API-6
    falso = Adn({
        "/DFe/0": resposta_adn([item_adn(1, CHAVE_102, _nfse(), "NFSE"),
                                item_adn(2, "x", b"<DPS/>", "DPS")]),
        "/DFe/2": resposta_adn([item_adn(5, CHAVE_102, evento_xml(CHAVE_102, "101101", cMotivo="1",
                                                                   xMotivo="Erro na emissão da nota"))]),
    })
    r = _sync(falso)
    assert falso.caminhos() == ["/DFe/0", "/DFe/2", "/DFe/5"]  # NSU exclusive: o maior recebido, sem +1
    assert (r.lotes, r.notas_novas, r.eventos_novos, r.nsu, r.erro) == (2, 1, 1, 5, "")
    assert _nsu() == 5
    assert storage.load_config().adn_sincronizado_em[f"2|{CNPJ}"]
    assert webapp.situacoes()[CHAVE_102].estado == "cancelada"


def test_nsu_gravado_so_depois_de_processar(dados, monkeypatch):  # R-ADN-2
    falso = Adn({"/DFe/0": resposta_adn([item_adn(3, "x", b"<x/>", "CNC")]),
                 "/DFe/3": resposta_adn([item_adn(4, "y", b"<x/>", "CNC")])})
    original = sincronizacao._processar

    def processar(item, documento, r):
        if item.nsu == 4:
            raise RuntimeError("falhou no meio do lote")
        original(item, documento, r)

    monkeypatch.setattr(sincronizacao, "_processar", processar)
    with pytest.raises(RuntimeError):
        _sync(falso)
    assert _nsu() == 3  # o lote que falhou não avançou o NSU


def test_continua_do_nsu_salvo(dados):
    storage.atualizar_config(lambda c: c.adn_nsu.update({f"2|{CNPJ}": 40}))
    falso = Adn({})
    _sync(falso, inicio=dt.date(2026, 1, 1))  # o início só vale na primeira vez
    assert falso.caminhos() == ["/DFe/40"]


def test_itens_sem_relacao_sao_ignorados_e_o_nsu_avanca(dados):  # R-ADN-5a
    itens = [item_adn(i, "x", b"<x/>", tipo) for i, tipo in
             enumerate(["DPS", "PEDIDO_REGISTRO_EVENTO", "CNC", "NENHUM", "OUTRO"], start=1)]
    r = _sync(Adn({"/DFe/0": resposta_adn(itens)}))
    assert r.ignorados == 5 and _nsu() == 5


def test_rejeicao_sem_erros_repete_com_cnpj_consulta(dados):  # R-API-10
    def dfe(req):
        if "cnpjConsulta" in req.url.params:
            return fim_da_fila()
        return resposta_adn(status="REJEICAO", http=400)

    falso = Adn({"/DFe/0": dfe})
    r = _sync(falso)
    assert r.erro == "" and falso.pedidos[1] == ("/DFe/0", {"lote": "true", "cnpjConsulta": CNPJ})


def test_429_para_e_guarda_o_que_ja_veio(dados):  # R-API-9
    falso = Adn({"/DFe/0": resposta_adn([item_adn(2, "x", b"<x/>", "CNC")]),
                 "/DFe/2": httpx.Response(429, json={})})
    r = _sync(falso)
    assert r.tentar_mais_tarde and "esperar" in r.erro
    assert _nsu() == 2


def test_limite_de_lotes(dados):  # R-API-9
    falso = Adn({f"/DFe/{i}": resposta_adn([item_adn(i + 1, "x", b"<x/>", "CNC")]) for i in range(5)})
    r = _sync(falso, max_lotes=3)
    assert r.lotes == 3 and _nsu() == 3 and "Sincronize de novo" in r.aviso


# --- primeira sincronização (R-ADN-3, R-API-8) ------------------------------------------------

def test_primeiro_nsu_da_data(dados):  # R-ADN-3
    hoje = dt.date.today()
    inicio = hoje - dt.timedelta(days=3)
    falso = Adn({
        f"/DFe/PrimeiroNSU/{inicio.isoformat()}T00:00:00": resposta_adn(status="NENHUM_DOCUMENTO_LOCALIZADO"),
        f"/DFe/PrimeiroNSU/{(inicio + dt.timedelta(days=1)).isoformat()}T00:00:00":
            httpx.Response(200, json={"StatusProcessamento": "DOCUMENTOS_LOCALIZADOS", "PrimeiroNSU": 120}),
    })
    _sync(falso, inicio=inicio)
    assert falso.caminhos()[-1] == "/DFe/119"  # o NSU do caminho é exclusive: primeiro - 1


def test_primeiro_nsu_indisponivel_comeca_do_zero(dados):  # R-API-8
    falso = Adn({f"/DFe/PrimeiroNSU/{dt.date.today().isoformat()}T00:00:00": httpx.Response(405)})
    _sync(falso, inicio=dt.date.today())
    assert falso.caminhos()[-1] == "/DFe/0"


def test_31_dias_sem_documento_nao_sincroniza(dados):  # R-API-8
    vazio = resposta_adn(status="NENHUM_DOCUMENTO_LOCALIZADO")
    falso = Adn({f"/DFe/PrimeiroNSU/{(dt.date.today() - dt.timedelta(days=40 - i)).isoformat()}T00:00:00": vazio
                 for i in range(41)})
    r = _sync(falso, inicio=dt.date.today() - dt.timedelta(days=40))
    assert "31 dias" in r.aviso
    assert not any(c.startswith("/DFe/") and "PrimeiroNSU" not in c for c in falso.caminhos())
    assert len(falso.caminhos()) == 31 and _nsu() is None  # não cai para 0 (baixaria o histórico inteiro)


# --- itens (R-ADN-4/5) -------------------------------------------------------------------------

def test_nota_do_app_que_volta_nao_duplica(dados):  # R-ADN-4, R-CHV-3
    e = storage.save_emissao(Emissao(chave_acesso=CHAVE_102, id_dps="DPS" + "1" * 42, serie="1", n_dps=42,
                                     ambiente="2", template_id="x", template_nome="t", valor="27500.00",
                                     competencia="2026-12-01", versao_leiaute="1.02"), b"<DPS/>", None, {})
    r = _sync(Adn({"/DFe/0": resposta_adn([item_adn(1, CHAVE_102, _nfse(), "NFSE")])}))
    assert r.notas_novas == 0
    assert len(storage.list_emissoes()) == 1
    assert (storage.DATA_DIR / e.pasta / "nfse.xml").exists()  # o XML que faltava foi guardado


def test_nota_em_que_o_documento_e_tomador_e_ignorada(dados):  # R-ADN-4, R-ADN-6
    r = _sync(Adn({"/DFe/0": resposta_adn([item_adn(1, CHAVE_102, _nfse(emitente="11222333000181"), "NFSE")])}))
    assert (r.notas_novas, r.ignorados) == (0, 1) and storage.list_emissoes() == []


def test_evento_de_nota_desconhecida_e_ignorado(dados):  # R-ADN-5
    r = _sync(Adn({"/DFe/0": resposta_adn([item_adn(1, CHAVE_102, evento_xml(CHAVE_102, "101101"))])}))
    assert (r.eventos_novos, r.ignorados) == (0, 1)


def test_evento_real_substitui_o_provisorio(dados):  # R-ADN-5, R-SIT-5
    storage.save_emissao(nfse_xml.emissao_de_nfse(_nfse()), None, _nfse(), {})
    storage.registrar_provisorio(CHAVE_102, "105102", ch_substituta=CHAVE_SUBST)
    real = evento_xml(CHAVE_102, "105102", chSubstituta=CHAVE_SUBST, cMotivo="99", xMotivo="Descrição corrigida")
    r = _sync(Adn({"/DFe/0": resposta_adn([item_adn(1, CHAVE_102, real)])}))
    [ev] = storage.eventos_de(CHAVE_102)
    assert r.eventos_novos == 1 and not ev.provisorio


# --- emissão a partir do XML (T4.2) ------------------------------------------------------------

def test_emissao_de_nfse_de_exportacao_com_chave_alfanumerica(dados):  # T4.2
    storage.save_prestador(Prestador(id="aaaa0001", documento=CNPJ, cod_municipio="3106200"))
    e = nfse_xml.emissao_de_nfse(_nfse())
    assert (e.chave_acesso, e.numero_nfse, e.origem, e.versao_leiaute) == (CHAVE_102, "7", "adn", "1.02")
    assert (e.serie, e.n_dps, e.ambiente, e.competencia) == ("1", 42, "2", emissao().competencia.isoformat())
    assert Decimal(e.valor) == Decimal("27500") and (e.valor_moeda, e.moeda) == ("5000.00", "USD")
    assert e.tomador == "ACME Inc." and e.tomador_id == ""  # cNaoNIF; não cria cadastro
    assert e.prestador_id == "aaaa0001"  # liga ao cadastro existente
    assert e.emitida_em == dt.datetime(2026, 12, 14, 10, 0) and e.template_id == ""


def test_emissao_de_nfse_substituta(dados):  # T4.2
    xml = _nfse(chave=CHAVE_SUBST, subst=dps.Substituicao(CHAVE_102, "99", "Descrição corrigida"))
    assert nfse_xml.emissao_de_nfse(xml).chave_substituida == CHAVE_102


# --- trava (D7) ----------------------------------------------------------------------------------

def test_nsu_e_numeracao_gravados_ao_mesmo_tempo(dados):  # D7
    def nsu():
        for i in range(50):
            sincronizacao._gravar_nsu(f"2|{CNPJ}", i)

    def numeracao():
        for i in range(50):
            storage.atualizar_config(lambda c, i=i: c.numeracao.update({"2|X|1": i}))

    threads = [threading.Thread(target=nsu), threading.Thread(target=numeracao)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    cfg = storage.load_config()
    assert cfg.adn_nsu[f"2|{CNPJ}"] == 49 and cfg.numeracao["2|X|1"] == 49


# --- tela -----------------------------------------------------------------------------------------

@pytest.fixture
def tela(dados, monkeypatch):
    falso = Adn({"/DFe/0": resposta_adn([item_adn(1, CHAVE_102, _nfse(), "NFSE")])})
    info = {"id": "c1", "ok": True, "vencido": False, "documento": CNPJ, "titular": "EMPRESA TESTE LTDA",
            "validade": dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=300), "dias": 300,
            "vence_em_breve": False, "arquivo": "c1.pfx", "erro": ""}
    storage.save_config(Config(ambiente="2"))
    monkeypatch.setattr(webapp, "info_certificados", lambda cfg: [info])
    monkeypatch.setattr(webapp, "abrir_certificado", lambda cfg, cid: CertFalso(CNPJ))
    monkeypatch.setattr(webapp, "criar_adn", lambda cert, amb, **kw: falso.cliente())
    monkeypatch.setattr(webapp, "_em_segundo_plano", lambda fn: fn())  # roda na hora
    monkeypatch.setattr(sincronizacao, "PAUSA", 0)
    return falso


def test_configuracoes_mostra_a_secao(tela):
    html = TestClient(webapp.app).get("/configuracoes").text
    assert "Ambiente Nacional" in html and "Ainda não sincronizado neste ambiente." in html
    assert 'name="inicio" value="inicio"' in html and f'value="{dt.date.today().year}-01-01"' in html


def test_sincronizar_pela_tela(tela):
    cli = TestClient(webapp.app)
    r = cli.post("/adn/sincronizar", data={"certificado_id": "c1", "inicio": "inicio"})
    assert "concluída: 1 nota nova, 0 eventos novos" in r.text
    assert r.headers.get("HX-Trigger") == "nota-atualizada"
    assert tela.caminhos()[0] == "/DFe/0"
    assert "Último NSU 1" in cli.get("/adn/estado").text
    historico = cli.get("/historico").text
    assert "Emitida fora do app" in historico


def test_sincronizar_com_certificado_desconhecido(tela):
    r = TestClient(webapp.app).post("/adn/sincronizar", data={"certificado_id": "outro"})
    assert "Certificado não encontrado" in r.text and tela.pedidos == []


def test_uma_sincronizacao_por_vez(dados):
    executou = []
    assert sincronizacao.iniciar(lambda r: None, "2", CNPJ, lambda fn: executou.append(fn))
    assert sincronizacao.estado().rodando
    assert not sincronizacao.iniciar(lambda r: None, "2", CNPJ, lambda fn: fn())  # a primeira ainda roda
    executou[0]()
    assert not sincronizacao.estado().rodando
    assert sincronizacao.iniciar(lambda r: None, "2", CNPJ, lambda fn: fn())


def test_falha_na_thread_vira_erro(dados):
    def tarefa(r):
        raise ValueError("certificado ilegível")

    assert sincronizacao.iniciar(tarefa, "2", CNPJ, lambda fn: fn())
    assert "certificado ilegível" in sincronizacao.estado().erro and not sincronizacao.estado().rodando
