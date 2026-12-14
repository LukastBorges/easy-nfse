"""Cliente da API da Sefin Nacional (Emissor Público Nacional da NFS-e)."""

from __future__ import annotations

import base64
import gzip
import re
from dataclasses import dataclass, field

import httpx

from .certificado import Certificado

BASE_URL = {
    "1": "https://sefin.nfse.gov.br/SefinNacional",  # Produção, leiaute 1.01 ("Ambiente 1")
    "2": "https://sefin.producaorestrita.nfse.gov.br/SefinNacional",  # Produção restrita: base única, só 1.02
}
BASE_PRODUCAO_V2 = "https://sefin.nfse.gov.br/v2"  # Produção, leiaute 1.02 ("Ambiente 2", desde 08/12/2026)
ID_DPS_TESTE = "0" * 7 + "2" + "0" * 34  # 42 caracteres; o tpInsc (posição 8) tem de ser 1 ou 2 no TSIdDPS 1.02


def base_sefin(ambiente: str, versao: str) -> str:
    """Base da Sefin para (ambiente, versão do leiaute).

    Produção tem um endpoint por versão; a Produção restrita tem um só (que aceita apenas o 1.02).
    """
    if ambiente == "1" and versao == "1.02":
        return BASE_PRODUCAO_V2
    if ambiente in BASE_URL and versao in ("1.01", "1.02"):
        return BASE_URL[ambiente]
    raise ValueError(f"ambiente {ambiente!r} ou leiaute {versao!r} desconhecido")
CONSULTA_PUBLICA = "https://www.nfse.gov.br/ConsultaPublica/?tpc=1&chave={chave}"


class SefinError(Exception):
    def __init__(self, mensagens: list[str], status: int | None = None, resposta: dict | None = None):
        super().__init__("; ".join(mensagens))
        self.mensagens = mensagens
        self.status = status
        self.resposta = resposta or {}

    @property
    def codigos(self) -> set[str]:
        return {m.split(" ", 1)[0] for m in self.mensagens}


@dataclass
class ResultadoEmissao:
    chave_acesso: str
    id_dps: str
    nfse_xml: bytes | None
    alertas: list[str] = field(default_factory=list)
    resposta: dict = field(default_factory=dict)


def gzip_b64(data: bytes) -> str:
    return base64.b64encode(gzip.compress(data)).decode()


def ungzip_b64(data: str) -> bytes:
    return gzip.decompress(base64.b64decode(data))


def _get(d: dict, *keys: str):
    """Busca chave ignorando maiúsculas/minúsculas (a API varia entre versões)."""
    lower = {k.lower(): v for k, v in d.items()}
    for k in keys:
        if k.lower() in lower:
            return lower[k.lower()]
    return None


def _mensagens(payload: dict, chave: str = "erros") -> list[str]:
    itens = _get(payload, chave, chave[:-1]) or []
    if isinstance(itens, dict):
        itens = [itens]
    msgs = []
    for e in itens:
        if not isinstance(e, dict):
            msgs.append(str(e))
            continue
        cod = _get(e, "codigo", "code") or ""
        desc = _get(e, "descricao", "mensagem", "message") or ""
        comp = _get(e, "complemento") or ""
        msgs.append(" ".join(x for x in (str(cod), desc, f"({comp})" if comp else "") if x).strip())
    return msgs


class SefinClient:
    """Cliente da Sefin para um ambiente e uma versão do leiaute.

    `versao` é obrigatório e só por nome: esquecê-lo não pode mandar a chamada calada para outro endpoint.
    `transport` serve aos testes (httpx.MockTransport).
    """

    def __init__(self, cert: Certificado, ambiente: str, *, versao: str, verificar_tls: bool = True,
                 timeout: float = 60, transport: httpx.BaseTransport | None = None):
        self.base = base_sefin(ambiente, versao)
        self.versao = versao
        self._client = httpx.Client(
            verify=cert.ssl_context(verificar_tls),
            timeout=timeout,
            headers={"Accept": "application/json"},
            transport=transport,
        )

    def __enter__(self) -> "SefinClient":
        return self

    def __exit__(self, *exc) -> None:
        self._client.close()

    def _json(self, resp: httpx.Response) -> dict:
        try:
            data = resp.json()
            return data if isinstance(data, dict) else {"dados": data}
        except ValueError:
            titulo = re.search(r"<title>(.*?)</title>", resp.text, re.S | re.I)
            texto = titulo.group(1).strip() if titulo else resp.text[:300].strip()
            if resp.status_code in (401, 403):
                texto += " O certificado não foi aceito: use o A1 ICP-Brasil válido do emitente."
            return {"texto": texto}

    def emitir(self, dps_assinada: bytes) -> ResultadoEmissao:
        resp = self._client.post(f"{self.base}/nfse", json={"dpsXmlGZipB64": gzip_b64(dps_assinada)})
        data = self._json(resp)
        if resp.status_code >= 400 or not _get(data, "chaveAcesso"):
            msgs = _mensagens(data) or [f"HTTP {resp.status_code}: {data.get('texto') or data}"]
            raise SefinError(msgs, resp.status_code, data)
        xml_b64 = _get(data, "nfseXmlGZipB64")
        return ResultadoEmissao(
            chave_acesso=_get(data, "chaveAcesso"),
            id_dps=_get(data, "idDps") or "",
            nfse_xml=ungzip_b64(xml_b64) if xml_b64 else None,
            alertas=_mensagens(data, "alertas"),
            resposta={k: v for k, v in data.items() if k.lower() != "nfsexmlgzipb64"},
        )

    def consultar_nfse(self, chave: str) -> bytes:
        resp = self._client.get(f"{self.base}/nfse/{chave}")
        data = self._json(resp)
        xml_b64 = _get(data, "nfseXmlGZipB64")
        if resp.status_code >= 400 or not xml_b64:
            raise SefinError(_mensagens(data) or [f"HTTP {resp.status_code}"], resp.status_code, data)
        return ungzip_b64(xml_b64)

    def _get_dps(self, id_dps: str) -> tuple[httpx.Response, dict]:
        """GET /dps/{id}: a Sefin nova aceita só os 42 caracteres, sem o prefixo "DPS" (400/E2400 com ele);
        a antiga aceita o Id completo. Tenta os 42 e, se vier 400, o Id completo."""
        curto = id_dps.removeprefix("DPS")
        resp = self._client.get(f"{self.base}/dps/{curto}")
        if resp.status_code == 400 and curto != id_dps:
            resp = self._client.get(f"{self.base}/dps/{id_dps}")
        return resp, ({} if resp.status_code == 404 else self._json(resp))

    def consultar_dps(self, id_dps: str) -> str | None:
        """Chave de acesso da NFS-e gerada a partir da DPS, ou None se não existir."""
        resp, data = self._get_dps(id_dps)
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise SefinError(_mensagens(data) or [f"HTTP {resp.status_code}"], resp.status_code, data)
        return _get(data, "chaveAcesso")

    def testar(self) -> tuple[bool, int]:
        """GET /dps/{id fictício}: qualquer certificado válido pode consultar.

        Conexão mTLS OK = 200, 404 ou 400 com E2400 (a Sefin aceitou o certificado e só recusou o Id).
        Devolve (ok, status HTTP).
        """
        resp = self._client.get(f"{self.base}/dps/{ID_DPS_TESTE}")
        if resp.status_code in (200, 404):
            return True, resp.status_code
        if resp.status_code == 400:
            data = self._json(resp)
            return any(m.startswith("E2400") for m in _mensagens(data)), 400
        return False, resp.status_code
