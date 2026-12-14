"""Cliente do ADN Contribuintes (Ambiente de Dados Nacional): distribuição por NSU e eventos de uma nota.

Contrato em docs/eventos/pesquisa/api-contrato.md (seção B) e regras R-API-4 a R-API-10 do plano de eventos. Os
campos vêm em PascalCase; `sefin._get` ignora maiúsculas. Sem limite de consultas documentado: quem chama controla o
ritmo (R-API-9).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import httpx

from .sefin import SefinError, _get, _mensagens, decodificar_xml_b64

BASE_ADN = {
    "1": "https://adn.nfse.gov.br/contribuintes",
    "2": "https://adn.producaorestrita.nfse.gov.br/contribuintes",
}
NADA = "NENHUM_DOCUMENTO_LOCALIZADO"


class AdnError(SefinError):
    def __init__(self, mensagens: list[str], status: int | None = None, resposta: dict | None = None,
                 tentar_mais_tarde: bool = False):
        super().__init__(mensagens, status, resposta)
        self.tentar_mais_tarde = tentar_mais_tarde  # 429/503: parar e tentar de novo mais tarde


class RotaIndisponivel(AdnError):
    """A rota não existe neste ambiente (405, ou 404 sem StatusProcessamento): ex.: PrimeiroNSU na restrita."""


@dataclass
class DocAdn:
    nsu: int
    chave: str
    tipo_documento: str  # NFSE, EVENTO, DPS, PEDIDO_REGISTRO_EVENTO, CNC, NENHUM
    tipo_evento: str | None  # só em EVENTO (nome do ADN, informativo: o tipo vem do XML)
    xml: bytes
    gerado_em: str


@dataclass
class LoteAdn:
    status: str
    itens: list[DocAdn] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)
    alertas: list[str] = field(default_factory=list)
    http: int = 200
    tipo_consulta: str = ""

    @property
    def fim(self) -> bool:
        """Fim da fila (R-API-6): nenhum documento depois do NSU pedido. Não é erro."""
        return self.status == NADA and not self.itens


class AdnClient:
    """Cliente mTLS do ADN Contribuintes. `transport` serve aos testes (httpx.MockTransport)."""

    def __init__(self, cert, ambiente: str, verificar_tls: bool = True, timeout: float = 60,
                 transport: httpx.BaseTransport | None = None):
        self.base = BASE_ADN[ambiente]
        self._doc_cert = getattr(cert, "documento", "") or ""
        self._client = httpx.Client(
            verify=cert.ssl_context(verificar_tls),
            timeout=timeout,
            headers={"Accept": "application/json"},
            transport=transport,
        )

    def __enter__(self) -> "AdnClient":
        return self

    def __exit__(self, *exc) -> None:
        self._client.close()

    def _pedir(self, caminho: str, params: dict | None = None) -> tuple[httpx.Response, dict]:
        resp = self._client.get(f"{self.base}{caminho}", params=params)
        try:
            data = resp.json()
        except ValueError:
            data = {}
        return resp, data if isinstance(data, dict) else {}

    def _lote(self, resp: httpx.Response, data: dict, nada: tuple[str, ...]) -> LoteAdn:
        """Decide pelo trio HTTP + StatusProcessamento + Erros, nunca por um só (R-API-6)."""
        status = _get(data, "StatusProcessamento") or ""
        erros, alertas = _mensagens(data, "erros"), _mensagens(data, "alertas")
        codigos = {m.split(" ", 1)[0] for m in erros}
        if resp.status_code in (429, 503):
            raise AdnError(erros or [f"O Ambiente Nacional pediu para esperar (HTTP {resp.status_code}). "
                                     "Tente mais tarde."], resp.status_code, data, tentar_mais_tarde=True)
        if resp.status_code == 404 and status == NADA and codigos <= set(nada):
            return LoteAdn(status=status, erros=erros, alertas=alertas, http=404,
                           tipo_consulta=_get(data, "TipoConsulta") or "")
        if resp.status_code >= 400 or status == "REJEICAO" or not status:
            raise AdnError(erros or [f"O Ambiente Nacional recusou a consulta (HTTP {resp.status_code}, "
                                     f"{status or 'sem status'})."], resp.status_code, data)
        itens = []
        for item in _get(data, "LoteDFe") or []:
            arquivo = _get(item, "ArquivoXml")
            itens.append(DocAdn(
                nsu=int(_get(item, "NSU") or 0), chave=str(_get(item, "ChaveAcesso") or ""),
                tipo_documento=str(_get(item, "TipoDocumento") or ""), tipo_evento=_get(item, "TipoEvento"),
                xml=decodificar_xml_b64(arquivo) if arquivo else b"",
                gerado_em=str(_get(item, "DataHoraGeracao") or ""),
            ))
        return LoteAdn(status=status, itens=itens, erros=erros, alertas=alertas, http=resp.status_code,
                       tipo_consulta=_get(data, "TipoConsulta") or "")

    def dfe(self, nsu: int, cnpj_consulta: str | None = None) -> LoteAdn:
        """GET /DFe/{NSU}?lote=true: documentos **depois** do NSU (exclusive, R-API-5).

        R-API-10: REJEICAO com Erros vazio sem cnpjConsulta (observado na restrita) → repete uma vez com o CNPJ do
        certificado.
        """
        params = {"lote": "true"}
        if cnpj_consulta:
            params["cnpjConsulta"] = cnpj_consulta
        resp, data = self._pedir(f"/DFe/{int(nsu)}", params)
        if (not cnpj_consulta and len(self._doc_cert) == 14 and _get(data, "StatusProcessamento") == "REJEICAO"
                and not _mensagens(data, "erros")):
            return self.dfe(nsu, cnpj_consulta=self._doc_cert)
        return self._lote(resp, data, nada=("E2220", "E2230"))

    def eventos_da_nota(self, chave: str) -> list[DocAdn]:
        """GET /NFSe/{chave}/Eventos (R-API-7). Só E2240 é "nenhum evento"; E2241 (o certificado não é parte da
        nota) é recusa. O lote pode trazer a própria NFS-e: só os eventos voltam."""
        resp, data = self._pedir(f"/NFSe/{chave}/Eventos")
        lote = self._lote(resp, data, nada=("E2240",))
        return [d for d in lote.itens if d.tipo_documento.upper() == "EVENTO"]

    def primeiro_nsu(self, dia: date) -> int | None:
        """GET /DFe/PrimeiroNSU/{data}: o primeiro NSU gerado naquele dia, ou None se o dia não teve documento.

        Rota inexistente (405, ou 404 sem StatusProcessamento) → RotaIndisponivel (R-API-8).
        """
        resp, data = self._pedir(f"/DFe/PrimeiroNSU/{dia.isoformat()}T00:00:00")
        status = _get(data, "StatusProcessamento")
        if resp.status_code == 405 or (resp.status_code == 404 and not status):
            raise RotaIndisponivel([f"PrimeiroNSU indisponível (HTTP {resp.status_code})."], resp.status_code, data)
        if resp.status_code == 404 and status == NADA:
            return None
        if resp.status_code in (429, 503):
            raise AdnError([f"O Ambiente Nacional pediu para esperar (HTTP {resp.status_code})."], resp.status_code,
                           data, tentar_mais_tarde=True)
        if resp.status_code >= 400 or status == "REJEICAO":
            raise AdnError(_mensagens(data, "erros") or [f"HTTP {resp.status_code}"], resp.status_code, data)
        valor = _get(data, "PrimeiroNSU")
        return int(valor) if valor is not None else None
