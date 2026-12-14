"""Falsos para testes de eventos e ADN: XML sintético e respostas nos formatos de docs/eventos/plano.md (3.3).

Nada aqui usa rede nem dados reais.
"""

from __future__ import annotations

import base64
import gzip

import httpx
from lxml import etree

NS = "http://www.sped.fazenda.gov.br/nfse"


class CertFalso:
    """Basta para os clientes HTTP (transporte falso, sem TLS)."""

    def __init__(self, documento: str = ""):
        self.documento = documento

    def ssl_context(self, verificar_tls):
        return True


def b64(xml: bytes, camadas: int = 1) -> str:
    dados = gzip.compress(xml)
    for _ in range(camadas):
        dados = base64.b64encode(dados)
    return dados.decode()


def _sub(parent, tag, text=None):
    el = etree.SubElement(parent, f"{{{NS}}}{tag}")
    if text is not None:
        el.text = text
    return el


def evento_xml(chave: str, tipo: str, n_seq: int = 1, *, versao: str = "1.02", dh_proc: str = "2026-12-14T10:00:00-03:00",
               autor: str = "51925143000145", **grupo: str) -> bytes:
    """`<evento>` como a Sefin/ADN devolvem (sem a assinatura do ambiente gerador). `grupo` são os campos do
    grupo eXXXXXX (ex.: cMotivo="1", xMotivo="...", chSubstituta=..., codEvento="e101101", idBloqOfic=...)."""
    id_ped = f"PRE{chave}{tipo}"
    ev = etree.Element(f"{{{NS}}}evento", nsmap={None: NS}, versao=versao)
    inf = _sub(ev, "infEvento")
    inf.set("Id", f"EVT{id_ped[3:]}{n_seq:03d}")
    _sub(inf, "verAplic", "SefinNacional_1.8.0")
    _sub(inf, "ambGer", "2")
    _sub(inf, "nSeqEvento", str(n_seq))
    _sub(inf, "dhProc", dh_proc)
    _sub(inf, "nDFSe", "1")
    ped = _sub(inf, "pedRegEvento")
    ped.set("versao", versao)
    ipr = _sub(ped, "infPedReg")
    ipr.set("Id", id_ped)
    _sub(ipr, "tpAmb", "2")
    _sub(ipr, "verAplic", "easy-nfse-teste")
    _sub(ipr, "dhEvento", dh_proc)
    _sub(ipr, "CNPJAutor" if len(autor) == 14 else "CPFAutor", autor)
    _sub(ipr, "chNFSe", chave)
    g = _sub(ipr, f"e{tipo}")
    _sub(g, "xDesc", "x")
    for campo, valor in grupo.items():
        _sub(g, campo, valor)
    return etree.tostring(ev, xml_declaration=True, encoding="UTF-8")


def item_adn(nsu: int, chave: str, xml: bytes, tipo_documento: str = "EVENTO", tipo_evento: str | None = None) -> dict:
    item = {"NSU": nsu, "ChaveAcesso": chave, "TipoDocumento": tipo_documento, "ArquivoXml": b64(xml),
            "DataHoraGeracao": "2026-12-14T10:00:00-03:00"}
    if tipo_evento:
        item["TipoEvento"] = tipo_evento
    return item


def resposta_adn(itens: list[dict] | None = None, *, status: str = "DOCUMENTOS_LOCALIZADOS", erros: list | None = None,
                 http: int | None = None, tipo_consulta: str = "InscricaoCertificado") -> httpx.Response:
    corpo = {"StatusProcessamento": status, "LoteDFe": itens or [], "Alertas": [], "Erros": erros or [],
             "TipoAmbiente": "HOMOLOGACAO", "VersaoAplicativo": "1.0.0.0", "TipoConsulta": tipo_consulta,
             "DataHoraProcessamento": "2026-12-14T10:00:00-03:00"}
    if http is None:
        http = 200 if status == "DOCUMENTOS_LOCALIZADOS" else (404 if status == "NENHUM_DOCUMENTO_LOCALIZADO" else 400)
    return httpx.Response(http, json=corpo)


def fim_da_fila(codigo: str = "E2220") -> httpx.Response:
    return resposta_adn(status="NENHUM_DOCUMENTO_LOCALIZADO",
                        erros=[{"Codigo": codigo, "Descricao": "Nenhum documento localizado"}])
