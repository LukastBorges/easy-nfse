"""Monitora a documentação técnica oficial da NFS-e e aponta mudanças que podem exigir revisão do código.

Compara o estado atual das páginas de gov.br/nfse com o retrato salvo em `.github/nfse-monitor/estado.json`:
- documentos (PDF, planilhas, zips) chaveados pelo título, com o SHA-256 do conteúdo: renomear o arquivo sem mudar o
  conteúdo não é mudança; trocar o conteúdo sem mudar o nome é;
- tabelas de anúncios (atualizações e implantações, cronograma da NT 009), linha a linha;
- links (APIs, notícias);
- o conteúdo dos esquemas XSD 1.01 e 1.02, comparado com as cópias em `src/easy_nfse/xsd/<versão>/`.

    uv run python scripts/monitor_nfse.py                       # verifica e mostra o relatório
    uv run python scripts/monitor_nfse.py --relatorio r.md      # grava o relatório em Markdown
    uv run python scripts/monitor_nfse.py --atualizar           # depois de revisar: atualiza o retrato

Saídas para o GitHub Actions (em $GITHUB_OUTPUT): `mudou` (true/false) e `assinatura` (hash das mudanças).
Código de saída 2 quando alguma fonte não pôde ser lida (para não confundir falha de rede com "sem mudanças").
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath

import httpx
from lxml import html

RAIZ = Path(__file__).resolve().parents[1]
ESTADO = RAIZ / ".github" / "nfse-monitor" / "estado.json"
XSD_LOCAL = RAIZ / "src" / "easy_nfse" / "xsd"  # uma pasta por versão do leiaute: 1.01/ e 1.02/
VERSOES_XSD = ("1.01", "1.02")
BASE = "https://www.gov.br/nfse/pt-br"
EXTENSOES_DOC = (".pdf", ".xlsx", ".xls", ".zip", ".docx", ".csv")
MAX_DOC = 40 * 1024 * 1024  # documento maior que isto não é baixado (só o link é acompanhado)

# fonte -> (url, tipo, o que revisar se mudar). Tipos: documentos, tabela, links, noticias.
FONTES = {
    "documentacao-atual": (
        f"{BASE}/biblioteca/documentacao-tecnica/documentacao-atual", "documentos",
        "XSD e Anexo I → `src/easy_nfse/xsd/<versão>/`, regras em `dps.py`, importadores; Anexo II → `eventos.py`; "
        "Anexo A → `paises.json`; manuais da API → `sefin.py` e `adn.py`.",
    ),
    "reforma-tributaria-rtc": (
        f"{BASE}/biblioteca/documentacao-tecnica/rtc", "documentos",
        "Notas técnicas e leiautes IBS/CBS: grupo IBSCBS em `dps.py` (docs/leiaute-102/plano.md, seção 3.3); "
        "DANFSe (NT 008) em `danfse.py`.",
    ),
    "producao-restrita": (
        f"{BASE}/biblioteca/documentacao-tecnica/producao-restrita", "documentos",
        "Versões que chegam primeiro à Produção restrita (ex.: XSD de uma release nova): prepare o código antes de "
        "irem à Produção.",
    ),
    "notas-tecnicas": (
        f"{BASE}/nfs-e-via/documentacao-tecnica/notas-tecnicas", "documentos",
        "Leia a NT nova: DANFSe → `danfse.py`; leiaute/regras → `dps.py`.",
    ),
    "atualizacoes-e-implantacoes": (
        f"{BASE}/biblioteca/documentacao-tecnica/atualizacoes-e-implantacoes", "tabela",
        "Mudanças anunciadas em Produção/Produção restrita: avalie impacto em `dps.py`, `sefin.py` e validações.",
    ),
    "cronograma-nt009": (
        f"{BASE}/biblioteca/documentacao-tecnica/atualizacoes-e-implantacoes/"
        "cronograma-das-releases-da-nota-tecnica-009", "tabela",
        "Datas das releases da NT 009 (ex.: release 4 do Simples Nacional): veja docs/leiaute-102/plano.md (Fase C).",
    ),
    "noticias": (
        f"{BASE}/noticias", "noticias",
        "Notícias oficiais (ex.: mudanças de ambiente, prazos): leia as novas e veja se afetam os planos em `docs/`.",
    ),
    "apis": (
        f"{BASE}/biblioteca/documentacao-tecnica/apis-prod-restrita-e-producao", "links",
        "Endereços das APIs → `sefin.py` (`base_sefin`, CONSULTA_PUBLICA) e `adn.py` (BASE_ADN).",
    ),
}
REVISAO_XSD = ("Conteúdo dos esquemas oficiais mudou → atualize `src/easy_nfse/xsd/<versão>/` (no 1.01, reaplique o "
               "patch de `^`/`$`, ver AGENTS.md), rode os testes e revise `dps.montar` e os importadores.")


class FonteIndisponivel(Exception):
    pass


def _cliente() -> httpx.Client:
    return httpx.Client(timeout=60, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (easy-nfse monitor)"})


def _conteudo(cli: httpx.Client, url: str):
    resp = cli.get(url)
    if resp.status_code != 200:
        raise FonteIndisponivel(f"{url}: HTTP {resp.status_code}")
    # codificação do cabeçalho HTTP (UTF-8 se não vier): sem isso o lxml lê página sem <meta charset> como latin-1
    doc = html.fromstring(resp.content, parser=html.HTMLParser(encoding=resp.encoding or "utf-8"))
    nucleo = doc.xpath("//*[@id='content-core']")
    if not nucleo:
        raise FonteIndisponivel(f"{url}: conteúdo principal (#content-core) não encontrado")
    return nucleo[0]


def _espacos(texto: str) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def _href(valor: str) -> str:
    """Endereço sem query, sem /view e sem /@@download/file (o mesmo documento aparece com essas variações)."""
    return (valor or "").strip().split("?")[0].split("#")[0].removesuffix("/view").removesuffix("/@@download/file")


def _links(nucleo) -> dict[str, str]:
    """título -> href. O título passa pela mesma limpeza do href quando é um endereço (antes, um link cujo texto era
    a URL com ?ReturnUrl=… virava um par texto/href errado). Títulos repetidos ganham " [2]", " [3]"…"""
    itens: dict[str, str] = {}
    for a in nucleo.xpath(".//a[@href]"):
        href = _href(a.get("href"))
        if not href.startswith(("http", "/")) or href.startswith("mailto:"):
            continue
        texto = _espacos(a.text_content())
        if not texto or texto.startswith(("http://", "https://")) or texto in href:
            texto = href
        chave, n = texto, 2
        while chave in itens and itens[chave] != href:
            chave, n = f"{texto} [{n}]", n + 1
        itens[chave] = href
    return dict(sorted(itens.items()))


def _absoluto(href: str) -> str:
    return href if href.startswith("http") else f"https://www.gov.br{href}"


def _e_documento(href: str) -> bool:
    return PurePosixPath(href.lower()).suffix in EXTENSOES_DOC


class _Baixados:
    """Baixa cada documento uma vez por execução (o zip do XSD também é usado para os hashes dos esquemas)."""

    def __init__(self, cli: httpx.Client):
        self.cli, self.cache = cli, {}

    def __call__(self, href: str) -> bytes | None:
        url = _absoluto(href)
        if url not in self.cache:
            resp = self.cli.get(url)
            if resp.status_code != 200:
                resp = self.cli.get(url + "/@@download/file")
            if resp.status_code != 200:
                raise FonteIndisponivel(f"{url}: HTTP {resp.status_code}")
            self.cache[url] = resp.content if len(resp.content) <= MAX_DOC else None
        return self.cache[url]


def _documentos(nucleo, baixar: _Baixados) -> dict[str, dict]:
    """título -> {"href", "sha256"} para documentos; links comuns só com "href"."""
    out = {}
    for titulo, href in _links(nucleo).items():
        item = {"href": href}
        if _e_documento(href):
            conteudo = baixar(href)
            if conteudo is not None:
                item["sha256"] = hashlib.sha256(conteudo).hexdigest()
        out[titulo] = item
    return out


def _tabela(nucleo) -> dict[str, str]:
    """Linhas das tabelas: primeira coluna (data, release) -> "Coluna: texto | Coluna: texto".

    Antes o texto da página era partido em cada data citada, e um anúncio que cita outra data virava dois.
    """
    linhas: dict[str, str] = {}
    for tabela in nucleo.xpath(".//table"):
        cabecalho: list[str] = []
        for tr in tabela.xpath(".//tr"):
            celulas = [re.sub(r"^[-–•]\s*", "", _espacos(c.text_content())) for c in tr.xpath("./th|./td")]
            if not any(celulas):
                continue
            if tr.xpath("./th") and not tr.xpath("./td"):
                cabecalho = celulas
                continue
            if not cabecalho and not re.search(r"\d", " ".join(celulas)):  # cabeçalho feito com <td>
                cabecalho = celulas
                continue
            chave, resto = celulas[0], celulas[1:]
            nomes = cabecalho[1:] if len(cabecalho) == len(celulas) else [""] * len(resto)
            texto = " | ".join(f"{n.capitalize()}: {v}" if n else v for n, v in zip(nomes, resto) if v not in ("", "—"))
            k, n = chave, 2
            while k in linhas:
                k, n = f"{chave} [{n}]", n + 1
            linhas[k] = texto
    return linhas


def _noticias(nucleo) -> dict[str, str]:
    """Só as notícias da listagem (links para /noticias/<título>), sem filtros nem paginação."""
    return {t: h for t, h in _links(nucleo).items() if re.search(r"/nfse/pt-br/noticias/[^/]+$", h)}


def _hash_xsd(conteudo: bytes, versao: str) -> dict[str, str]:
    hashes = {}
    with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
        for nome in z.namelist():
            if nome.endswith(".xsd") and versao in PurePosixPath(nome).parts:
                dados = z.read(nome)
                if versao == "1.01":  # mesmo patch aplicado à cópia local (patterns com ^ e $ literais)
                    dados = re.sub(rb'pattern value="\^([^"]*)\$"', rb'pattern value="\1"', dados)
                hashes[PurePosixPath(nome).name] = hashlib.sha256(dados).hexdigest()
    return dict(sorted(hashes.items()))


def _zip_da_versao(documentos: dict[str, dict], versao: str) -> str | None:
    """O pacote de esquemas de uma versão, pela versão no endereço (antes pegava o primeiro zip da página)."""
    padrao = re.compile(r"esquemas?[-_]xsd.*v?" + re.escape(versao).replace(r"\.", r"[.\-_]") + r"\D", re.I)
    return next((d["href"] for d in documentos.values() if d["href"].lower().endswith(".zip")
                 and padrao.search(d["href"])), None)


def _hash_xsd_local(versao: str) -> dict[str, str]:
    pasta = XSD_LOCAL / versao
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pasta.glob("*.xsd"))}


def coletar(cli: httpx.Client | None = None) -> tuple[dict, list[str]]:
    estado: dict = {}
    falhas: list[str] = []
    proprio = cli is None
    cli = cli or _cliente()
    baixar = _Baixados(cli)
    try:
        for nome, (url, tipo, _) in FONTES.items():
            try:
                nucleo = _conteudo(cli, url)
                if tipo == "documentos":
                    estado[nome] = _documentos(nucleo, baixar)
                elif tipo == "tabela":
                    estado[nome] = _tabela(nucleo)
                elif tipo == "noticias":
                    estado[nome] = _noticias(nucleo)
                else:
                    estado[nome] = _links(nucleo)
            except (httpx.HTTPError, FonteIndisponivel) as exc:
                falhas.append(f"{nome}: {exc}")
        docs = {**estado.get("documentacao-atual", {}), **estado.get("producao-restrita", {})}
        for versao in VERSOES_XSD:
            chave = f"xsd-v{versao}"
            href = _zip_da_versao(docs, versao)
            if not href:
                if "documentacao-atual" in estado:
                    falhas.append(f"{chave}: pacote de esquemas da versão {versao} não encontrado na documentação")
                continue
            try:
                conteudo = baixar(href)
                estado[chave] = _hash_xsd(conteudo, versao) if conteudo else {}
                if not estado[chave]:
                    falhas.append(f"{chave}: pacote sem a pasta {versao}")
                    del estado[chave]
            except (httpx.HTTPError, FonteIndisponivel, zipfile.BadZipFile) as exc:
                falhas.append(f"{chave}: {exc}")
    finally:
        if proprio:
            cli.close()
    return estado, falhas


def _migrar(valor):
    """Retrato no formato antigo (listas de "texto — href" ou de anúncios "dd/mm/aaaa texto") para o atual."""
    if not isinstance(valor, list):
        return valor
    out = {}
    for item in valor:
        if " — " in item:
            texto, href = item.rsplit(" — ", 1)
            out[texto] = {"href": href}
        elif item.startswith(("http", "/")):
            out[item] = {"href": item}
        else:
            m = re.match(r"(\d{2}/\d{2}/\d{4})\s*(.*)", item)
            if m:
                out[m.group(1)] = m.group(2)
    return out


def _como_href(v) -> dict:
    return v if isinstance(v, dict) else {"href": v}


def comparar(antigo: dict, novo: dict) -> list[dict]:
    """Por fonte: novos, removidos, alterados (contam como mudança) e renomeados (só informativo)."""
    mudancas = []
    for nome, valor in novo.items():
        anterior = _migrar(antigo.get(nome)) or {}
        if anterior == valor:
            continue
        docs = nome not in ("atualizacoes-e-implantacoes", "cronograma-nt009") and not nome.startswith("xsd-")
        novos = [k for k in valor if k not in anterior]
        removidos = [k for k in anterior if k not in valor]
        alterados, renomeados = [], []
        if docs:
            atual = {k: _como_href(v) for k, v in valor.items()}
            velho = {k: _como_href(v) for k, v in anterior.items()}
            for k in [k for k in atual if k in velho]:
                a, b = velho[k], atual[k]
                if a.get("sha256") and b.get("sha256"):
                    if a["sha256"] != b["sha256"]:
                        alterados.append(f"{k} — conteúdo mudou ({b['href']})")
                    elif a["href"] != b["href"]:
                        renomeados.append(f"{k}: {a['href']} → {b['href']}")
                elif a["href"] != b["href"]:
                    alterados.append(f"{k} — link mudou: {a['href']} → {b['href']}")
            # título mudou, conteúdo igual: renomeação, não mudança
            por_hash = {velho[k]["sha256"]: k for k in removidos if velho[k].get("sha256")}
            for k in list(novos):
                h = atual[k].get("sha256")
                if h and h in por_hash:
                    antigo_k = por_hash.pop(h)
                    removidos.remove(antigo_k)
                    novos.remove(k)
                    renomeados.append(f"{antigo_k} → {k} (mesmo conteúdo)")
            novos = [f"{k} — {atual[k]['href']}" for k in novos]
            removidos = [f"{k} — {velho[k]['href']}" for k in removidos]
        else:
            alterados = [f"{k}: {valor[k]}" for k in valor if k in anterior and anterior[k] != valor[k]]
            novos = [f"{k}: {valor[k]}" if isinstance(valor[k], str) else k for k in novos]
            removidos = [f"{k}: {anterior[k]}" if isinstance(anterior[k], str) else k for k in removidos]
        if novos or removidos or alterados or renomeados:
            mudancas.append({"fonte": nome, "novos": novos, "removidos": removidos, "alterados": alterados,
                             "renomeados": renomeados})
    return mudancas


def relevantes(mudancas: list[dict]) -> list[dict]:
    """Só renomeação não pede revisão."""
    return [m for m in mudancas if m["novos"] or m["removidos"] or m["alterados"]]


def relatorio(mudancas: list[dict], assinatura: str, falhas: list[str] | None = None) -> str:
    linhas = [
        "A documentação técnica oficial da NFS-e mudou desde o último retrato salvo. "
        "Revise se o easy-nfse precisa de ajustes.",
        "",
    ]
    if falhas:  # fora da assinatura: uma fonte fora do ar não deve reabrir a issue
        linhas += ["**Fontes não lidas nesta execução** (o relatório pode estar incompleto):", ""]
        linhas += [f"- {f}" for f in falhas] + [""]
    for m in mudancas:
        fonte = m["fonte"]
        url, _, revisar = FONTES.get(fonte, ("", "", REVISAO_XSD))
        linhas.append(f"### {fonte}" + (f" ([página]({url}))" if url else ""))
        linhas.append(f"**O que revisar:** {revisar}")
        for titulo, chave in (("Novos", "novos"), ("Removidos", "removidos"), ("Alterados", "alterados"),
                              ("Renomeados, sem mudança de conteúdo", "renomeados")):
            if m[chave]:
                linhas.append(f"\n**{titulo}:**")
                linhas.extend(f"- {x[:400]}" for x in m[chave][:40])
                if len(m[chave]) > 40:
                    linhas.append(f"- … e mais {len(m[chave]) - 40}")
        linhas.append("")
    linhas += [
        "### Depois de revisar",
        "",
        "1. Ajuste o código (e o `AGENTS.md`, se for uma regra ou armadilha nova).",
        "2. Atualize o retrato: `uv run python scripts/monitor_nfse.py --atualizar`.",
        "3. Faça commit (ex.: `chore(monitor): atualizar retrato da documentação da NFS-e`) e feche esta issue.",
        "",
        f"<!-- nfse-monitor:{assinatura} -->",
    ]
    return "\n".join(linhas)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--atualizar", action="store_true", help="grava o estado atual como novo retrato")
    ap.add_argument("--relatorio", type=Path, help="arquivo Markdown para o relatório de mudanças")
    args = ap.parse_args()

    novo, falhas = coletar()
    for f in falhas:
        print(f"::warning::Fonte indisponível — {f}", file=sys.stderr)

    if args.atualizar:
        if falhas:
            print("Retrato NÃO atualizado: há fontes indisponíveis.", file=sys.stderr)
            return 2
        for versao in VERSOES_XSD:
            oficial, local = novo.get(f"xsd-v{versao}"), _hash_xsd_local(versao)
            if oficial and oficial != local:
                print(f"Aviso: os XSDs oficiais {versao} diferem da cópia em src/easy_nfse/xsd/{versao}/ — "
                      "atualize-a.", file=sys.stderr)
        ESTADO.parent.mkdir(parents=True, exist_ok=True)
        ESTADO.write_text(json.dumps(novo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Retrato atualizado em {ESTADO.relative_to(RAIZ)}.")
        return 0

    antigo = json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() else {}
    # compara só as fontes lidas agora (fonte fora do ar não vira "mudança")
    mudancas = relevantes(comparar({k: v for k, v in antigo.items() if k in novo}, novo))
    assinatura = hashlib.sha256(json.dumps(mudancas, sort_keys=True).encode()).hexdigest()[:16]
    texto = relatorio(mudancas, assinatura, falhas) if mudancas else "Nenhuma mudança na documentação oficial."
    if args.relatorio:
        args.relatorio.write_text(texto, encoding="utf-8")
    print(texto)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            out.write(f"mudou={'true' if mudancas else 'false'}\nassinatura={assinatura}\n")
    return 2 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
