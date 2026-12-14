# Leiaute 1.02 (NT 009) na operação do easy-nfse e fechamento da issue #26

Pesquisa feita em 13/12/2026 (domingo). Fontes: documentação pública, código aberto e a execução do monitor em modo
só leitura. Não li a pasta `data/`, não usei certificado e não alterei nenhum arquivo do repositório. Também não
comentei nem fechei a issue.

**Escala de confiança**
- **Alta**: texto oficial (gov.br/nfse, XSD, Anexos), ou várias fontes independentes que concordam.
- **Média**: duas ou mais implementações ou observações de terceiros que concordam.
- **Baixa**: uma fonte só, ou inferência.

**Arquivos de apoio**, todos em `<rascunho>/pesquisa102/`:

| Caminho | Conteúdo |
|---|---|
| `monitor.md` | relatório do monitor rodado agora (assinatura `58a9cc95aee5da89`) |
| `web/*.html`, `web/noticias.txt` | páginas e notícias oficiais baixadas hoje |
| `pares/<doc>/{novo,wayback}.*` | versões nova e antiga dos documentos renomeados |
| `libs/` | arquivos das bibliotecas citadas |

---

## Resumo para decisão

1. **A Produção restrita não serve mais ao app.** Ela tem um endpoint só e, desde 07/12/2026, aceita só
   `versao="1.02"`. Na prática, a DPS do app (NT 004) já falhava ali antes disso:
   - desde 20/10 (release 1): `finNFSe` passou a ser obrigatório no `infDPS`;
   - desde 24/11 (release 2): `indDest` passou a ser obrigatório.

   O ambiente padrão do app é a restrita (`tpAmb=2`), então **emitir em teste está quebrado hoje**. O botão
   "Testar conexão" também deve mostrar um falso erro ali (E2400, ver A.1). Confiança alta.
2. **A Produção continua emitindo 1.01** em `https://sefin.nfse.gov.br/SefinNacional`, sem data de desligamento.
   A 1.02 fica em `https://sefin.nfse.gov.br/v2`. O governo recomenda adequação até **01/01/2027**, e o
   desligamento da 1.01 virá "em Nota Técnica específica". Confiança alta (notícias oficiais de 04/12 e 08/12).
3. **A release 4 (Simples Nacional) entra em 24/12/2026** nos dois ambientes, ainda sem XSD publicado. Ela afeta
   diretamente o dono (ME/EPP) e o DANFSe v2.1 (bloco "Simples Nacional").
4. **Notas 1.02 de terceiros já quebram a importação por chave.** Isso inclui o Emissor Web, que foi atualizado em
   08/12. O motivo: `importers.de_chave` usa `digits()` e exige 50 dígitos, mas a chave 1.02 tem letras.
5. **A issue #26 trata, em quase tudo, de renomeações sem mudança de conteúdo.** Anexos A, B, I, II, III, IV e V,
   o XSD 1.01 e dois manuais são **byte a byte idênticos** aos antigos. Mudaram de fato:
   - o manual do ADN para contribuintes (v1.1: `cpfConsulta` e procurações);
   - o manual do ADN para municípios;
   - os guias web;
   - a NT 009 v1.02 e o Anexo VI;
   - a NT 008 v1.03, ainda fora do corpo da issue.

   Nenhum código de erro antigo é citado em `src/`.
6. **O monitor tem defeitos que geram ruído:**
   - renomeação aparece como "novo + removido";
   - anúncios são partidos em cada data do texto;
   - mudança de marcadores (`- `) gera falso "alterado";
   - o par texto/href da página de APIs é montado errado;
   - a seleção do zip XSD é frágil.

   Além disso, o corpo da issue está desatualizado: ainda não mostra Anexo I v1.02, Anexo II v1.02, XSD 1.02,
   NT 008 v1.3, cronograma nem a página de APIs.

---

# Tarefa A: operação da 1.02

## A.1 Endpoints por ambiente e versão

| Ambiente | Base | Leiaute aceito | Desde | Fonte | Confiança |
|---|---|---|---|---|---|
| Produção, "Ambiente 1 · v1.01" | `https://sefin.nfse.gov.br/SefinNacional` | só 1.01 (NT 004 + NT 007) | sempre; "permanecerão disponíveis durante o período de transição" | Notícia oficial de 08/12/2026, lida hoje: https://www.gov.br/nfse/pt-br/noticias/releases-1-2-e-3-em-producao ; página de APIs: https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/apis-prod-restrita-e-producao | alta |
| Produção, "Ambiente 2 · v1.02 (Releases 1, 2 e 3)" | `https://sefin.nfse.gov.br/v2` (Swagger em `/v2/docs/index`) | só 1.02 | 08/12/2026, por volta das 20h | Mesma notícia ("suportarão exclusivamente documentos na versão 1.02"); Swagger v2 com `basePath /v2/`, mesmas rotas e contrato (open-nfse, `specs/sefin-nacional-v2.openapi.json`, 09/12) | alta |
| **Produção restrita** | `https://sefin.producaorestrita.nfse.gov.br/SefinNacional` (= `/API/SefinNacional`, mesmo serviço) | **só 1.02** | 07/12/2026 (release 3) | ver abaixo | **alta** (5 fontes independentes, nenhuma oficial) |
| ADN contribuintes (distribuição), os dois ambientes | `adn[.producaorestrita].nfse.gov.br/contribuintes` | 1.01 e 1.02 | — | página de APIs: na Produção só há "Ambiente 1"; open-nfse: `adn.nfse.gov.br/v2/contribuintes` dá 404 | média/alta |
| ADN "v2" | `https://adn.nfse.gov.br/v2` | 1.02 | 08/12 | É a **recepção dos municípios** (`POST /DFe`), não a distribuição. Fonte: open-nfse `adn-recepcao-v2.openapi.json` | média |

A página de APIs, lida hoje (13/12), lista para a Produção restrita só
`https://sefin.producaorestrita.nfse.gov.br/API/SefinNacional/docs/index` e nenhum "Ambiente 2" (a coluna mostra "—").

### Evidências de que a Produção restrita só aceita 1.02 (por data de observação)

- **24/11 a 28/11/2026** (fórum ACBr, tópico 96235). Com a release 2 em homologação, uma DPS sem `indDest` dá E1235
  ("has invalid child element 'serv' … expected indDest").
  https://www.projetoacbr.com.br/forum/topic/96235-nfse-padrao-nacional-26112026-e1235-falha-no-esquema-xml-do-df-e/
- **20/10 e 29/10/2026**. A release 1 passou a exigir `finNFSe` e `cMotivoEmisTI` (opcional) antes de `cLocEmi`, e a
  DPS no formato NT 004 dá E1235.
  - OpenAC issue #69, observada em 29/10: https://github.com/OpenAC-Net/OpenAC.Net.NFSe.Nacional/issues/69
  - t3wv/nfse PR #76: https://github.com/t3wv/nfse/pull/76
- **07/12/2026** (PyNFSeNacional, CHANGELOG 1.11.0). "a produção restrita começou a recusar **toda** DPS e **todo**
  pedido de evento com `versao="1.01"` (E1235: *The 'versao' attribute is invalid … 'TVerNFSe'*)". Arquivo:
  `libs/Gomes343_PyNFSeNacional__CHANGELOG.md`.
- **08/12/2026, terça** (fórum ACBr, tópico 96488). "Homologação: E1235 … The value '1.01' is invalid"; segundo o
  post, a Sefin passou a aceitar só 1.02 em produção restrita.
  https://www.projetoacbr.com.br/forum/topic/96488-padr%C3%A3o-nacional-apresentando-problemas-na-emiss%C3%A3o-de-nfs-e/
- **09/12/2026** (open-nfse, `standards-watch.md` e `docs/guide/ambientes.md`). Teste com certificado real: a
  "SefinNacional_1.8.0" só aceita 1.02; a DPS `nt004` dá E1235. O mesmo teste mostrou que `GET`/`HEAD /dps/{id}`
  aceita só os 42 dígitos, **sem** o prefixo `DPS` (E2400 com prefixo).
- **Bibliotecas que codificam essa regra:**
  - nfse-php `README.md` ("Em produção restrita, o endpoint atual já recusa a 1.01");
  - Unimake `GerarNfseRoteamentoNacionalTest.cs`: os cenários de integração rodam só "homologação 1.02" e "produção
    1.01";
  - EficazFramework `Service.cs` l.41 ("A Produção Restrita opera somente o leiaute 1.02 (sem prefixo /v2/)").
- **Secundária**: nfe.io diz que a "homologação já usa a DPS 1.02".
  https://nfe.io/docs/release-notes/2026-12-nfse-nt-009-producao-sefin-adiada/
  A nota é anterior à virada e fala do produto deles (a "virada adiada" é da nfe.io, não da Sefin).

### Efeitos no app hoje (1.01)

- `sefin.BASE_URL["2"]` aponta para a restrita: **toda emissão em teste falha com E1235**. As mensagens passam cruas
  da Sefin; o app não traduz E1235.
- `SefinClient.testar()` faz `HEAD /dps/DPS+42 zeros`. Na restrita deve vir 400/E2400. O app aceita só 200/404 e
  mostra "Verifique se o certificado é ICP-Brasil válido", um diagnóstico errado. Confiança média: duas fontes, o
  open-nfse e o PyNFSeNacional ("a produção aceita as duas formas").
- Para a 1.02, use os 42 dígitos sem `DPS` nos dois ambientes (`consultar_dps`, `testar`).
- **Produção não é afetada**: `/SefinNacional` continua aceitando a DPS 1.01 que o app monta.

## A.2 Nota 1.01 na `/v2` e vice-versa; `ambGer` e a chave

- **Não há resposta oficial.** As regras existentes não resolvem a questão:
  - **E0831** (Anexo II v1.01 e v1.02, igual nos dois): "O pedido de registro deste evento de NFS-e deve ser enviado
    para o ambiente que gerou a NFS-e". "Ambiente gerador" (`ambGer`) quer dizer **1 = sistema próprio do município,
    2 = Sefin Nacional** (Anexo I v1.02, linha 555; Anexo II, E1274). Não distingue `/SefinNacional` de `/v2`: as
    duas são `ambGer=2`.
  - O **XSD** resolve o envio, não a aceitação: o `pedRegEvento` 1.02 (`TVerNFSe` = `1\.02`) só pode ir à `/v2`, e o
    1.01 só à `/SefinNacional`. O `TSChaveNFSe` 1.02 (`[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]`) aceita
    também uma chave numérica antiga. Assim, um evento 1.02 de uma nota 1.01 passa no esquema; **não se sabe** se a
    `/v2` encontra a nota.
- **Como as bibliotecas tratam:**
  - **open-nfse** (`ambientes.md`, 09–11/12): "Não há informação oficial sobre a Sefin 1.02 devolver … notas emitidas
    na Sefin 1.01 (e vice-versa)… a consulta de uma nota deve ser feita com um cliente do layout em que ela foi
    emitida". Um 404 da outra Sefin "não prova que a nota não existe".
  - **PyNFSeNacional 1.12.0** (09/12): `Emissor.cancelar(..., versao=)` leva "o pedido de uma nota da outra versão ao
    endpoint dela". Validado em produção: emissão na `/v2` e cancelamento na **mesma** `/v2`.
  - **t3wv/nfse** (`WSSefinNFSe.java` l.36–45): manda tudo para a `/v2`, inclusive eventos de notas 1.01, e documenta
    isso como limitação: "Se o ambiente 2 recusar uma dessas notas, o evento precisa ser enviado ao ambiente 1 por
    fora".
  - **PBH** (FAQ municipal): cancelar, substituir e consultar "no mesmo ambiente em que o documento foi gerado".
    https://fazenda.pbh.gov.br/nfse/FAQ/
- **Recomendação** (confiança média): guarde no histórico **a base usada na emissão**. A `Emissao` grava o ambiente,
  mas não a versão. Consulte, cancele e substitua sempre pela mesma base, com o `pedRegEvento` na mesma versão. Na
  consulta por chave de nota de terceiros, tente as duas bases.
- **Chave 1.02** (NT 009 v1.02, item 2.17; texto em `docs/nt009/nt009-v102.pdf.txt` l.1191–1215):
  `NFS + cMun(7) + ambGer(1) + tpInsc(1) + inscrição(14, alfanumérica) + nNFSe(13) + AAMM(4) + série da DPS(5) +
  código aleatório(4, alfanumérico) + DV(1)`.
  - Antes eram 9 dígitos aleatórios no lugar de série + código.
  - Letra nas posições 46–49 (1-based) prova que a nota é 1.02. Só dígitos não prova nada, porque o código aleatório
    pode sair só com números e a série cai onde antes havia aleatório.
  - **Não use a chave para escolher a base.**
- **No app hoje:**
  - `importers/__init__.py:389` (`de_chave`): `digits(chave)` remove as letras e recusa a chave.
  - `importers/__init__.py:130` (PDF): `\d{50}`.
  - `doc = chave[9:23]`: precisa aceitar `[0-9A-Z]` quando vier CNPJ alfanumérico.
  - `app.baixar_xml` tenta só `/SefinNacional`, primeiro na Produção, depois na restrita.

## A.3 O ADN entrega 1.01 e 1.02 do mesmo jeito?

- **Sim, pelo mesmo endpoint e no mesmo envelope** (confiança média). A distribuição de contribuintes não tem versão
  (`/contribuintes/DFe/{NSU}`, `LoteDFe[].ArquivoXml` em gzip+base64). O XML de dentro traz `versao="1.01"` ou
  `"1.02"`, e o NSU é um só por contribuinte.
- Fontes:
  - página de APIs (sem "Ambiente 2" para contribuintes);
  - open-nfse (`/v2/contribuintes` dá 404; "A distribuição por NSU é uma só"; `fetchByNsu` testado com `nt009` na
    restrita em 09/12);
  - t3wv PR #76 ("as notas 1.01 continuam em produção (ambiente 1) e chegam pela distribuição do ADN").
- **Diferenças no conteúdo:**
  - a chave/Id alfanumérica;
  - `emitRepres` em NFS-e e eventos 1.02;
  - `indDest`/`dest` na raiz do `infDPS`;
  - `comExt` refatorado (o `vServMoeda` **não existe** no XSD 1.02);
  - `vAjusteBC` no lugar de `vDedRed`;
  - `verCalcIBSCBS`.
- **Leitura tolerante** é obrigatória (por `local-name()`, sem validar contra o XSD 1.01). O
  `docs/eventos/plano.md` do repositório já prevê isso (D9 e D10).
- O manual do ADN v1.1 (03/11/2026) traz `cpfConsulta`, `TipoConsulta` e os erros E2244/E2245. Diff na seção B.1.

## A.4 Datas

| Data | Evento | Fonte |
|---|---|---|
| 20/10/2026 | Release 1 na Produção restrita | cronograma oficial |
| 24/11/2026 | Release 2 na Produção restrita | cronograma oficial |
| 04/12/2026 | Notícia: releases 1–3 em Produção "em 07/12" (atualizada em 07/12: adiado para 08/12); endpoints novos 1.02; desligamento da 1.01 em "nova Nota Técnica"; **adequação recomendada até 01/01/2027** | https://www.gov.br/nfse/pt-br/noticias/releases-1-2-e-3-da-nota-tecnica-009-entram-em-producao-em-07-de-dezembro |
| 07/12/2026 | Release 3 na Produção restrita | cronograma oficial |
| 08/12/2026, por volta das 20h | Releases 1, 2 e 3 em Produção, em `/v2`; `/SefinNacional` segue com a 1.01 | https://www.gov.br/nfse/pt-br/noticias/releases-1-2-e-3-em-producao |
| 11/12/2026 | Previsão do Emissor Web para 99.02–99.05 | notícia de 08/12 e cronograma |
| **24/12/2026** | **Release 4** (NT 009 v1.01, item 2.4: Simples Nacional, "Reflexos nos Emissores, DANFSe, layout e regras"), Produção restrita **e** Produção no mesmo dia. Sem XSD publicado até 13/12. Não está claro se gera uma versão 1.03 ou altera a 1.02. | https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/atualizacoes-e-implantacoes/cronograma-das-releases-da-nota-tecnica-009 |
| 01/01/2027 | Prazo recomendado de adequação. É também o início da obrigatoriedade de IBS/CBS na NFS-e para o Simples Nacional nas alíneas "d" a "h" | Ato Conjunto RFB/CGIBS nº 7/2026: https://www.gov.br/nfse/pt-br/noticias/cgnfs-e-informa-ato-conjunto-rfb-cgibs-no-7-2026-atualiza-o-cronograma-de-obrigatoriedade-de-emissao-da-nfs-e-para-ibs-e-cbs |
| 01/03/2027 | IBS/CBS para os subitens 1.03, 1.05 e 1.09 (TI e streaming), plataformas e 16.01, inclusive no Simples Nacional | mesma notícia |
| sem data | Desligamento de `/SefinNacional` (1.01): "será divulgada oportunamente em Nota Técnica específica" | notícia de 08/12 |

Desde 29/10, o grupo IBS/CBS é **aceito sem ser exigido** ("Flexibilidade de Recepção": ausente, não rejeita), mas
se for informado tem de vir completo. Fonte:
https://www.gov.br/nfse/pt-br/noticias/nfs-e-nacional-confira-oas-rientacoes-sobre-leiaute-em-producao-regras-de-preenchimento-de-ibs-cbs-e-status-da-nota-tecnica-009

Para o dono: o subitem do serviço de TI define se o IBS/CBS vale em 01/01 ou 01/03/2027. Exportação tende a ser
imune/não incidente, mas o grupo pode ser exigido. É preciso conferir.

## A.5 Como outras bibliotecas fazem a convivência 1.01/1.02

Os arquivos estão em `libs/` e em `../api/opennfse/`.

| Biblioteca | Estratégia | Arquivo |
|---|---|---|
| **open-nfse** (TS) | `layout: 'nt004' \| 'nt009'` obrigatório e **independente** do `ambiente`. A base da Sefin sai de `LAYOUT_ENDPOINTS[layout][ambiente]`: `nt009` + Produção vai à `/v2`; a restrita fica sem entrada (endpoint de sempre). A versão do `pedRegEvento` segue o layout. A leitura aceita os dois formatos. `RetryStore` com pendências de cada layout. Guard da chave: `nt004` recusa chave com letra ("cancelar uma NFS-e com essa chave exige um cliente nt009"). | `src/ambiente.ts`, `docs/guide/ambientes.md`, `layouts.md`, `migracao-0.12.md` |
| **PyNFSeNacional** (Python) | Config `leiaute` (pacote por data: `20260209` = 1.01, `20261208` = 1.02). `resolver_endpoint(ambiente, mun, versao)`: Produção 1.02 vai à `/v2`; homologação usa sempre a base de sempre. Padrão: produção 1.01, homologação 1.02. `SefinClient(versao=)` e `Emissor.cancelar(versao=)`. "Virada" automática ao reconhecer o E1235 do `TVerNFSe`. Na URL de `/dps/{id}`, sempre os 42 dígitos. | `src/pynfsenacional/sefin.py` l.18–68 e l.208–222; `tests/test_endpoint_v102.py`; `CHANGELOG.md` 1.10–1.12 |
| **nfse-php** (nfse-nacional) | Pacote de esquemas escolhido **por data e ambiente** (`SchemaDps.php`): produção fica no `20260209` até a transição, e 1.02 só quando informada na chamada; homologação usa `20261208` desde 08/12. | `src/Xml/SchemaDps.php` l.15–36; `README.md` l.134–155 |
| **Unimake DFe** (.NET) | Configuração por serviço **e versão** (`GerarNfse versao="1.01"` / `"1.02"`, cada uma com URL de produção e homologação), escolhida pelo atributo `versao` da DPS ou pelo `SchemaVersao`. 1.02 em produção vai à `/v2`. A homologação tem a mesma URL nas duas versões. | `Servicos/Config/NFSe/NACIONAL.xml` l.4–197; `GerarNfseRoteamentoNacionalTest.cs` |
| **t3wv/nfse** (Java) | Só gera 1.02. Produção vai à `/v2`, inclusive consulta e eventos de notas 1.01 (limitação documentada). Constante `URL_BASE_PRODUCAO_LEIAUTE_101` sem uso. Restrita em endpoint único. | `WSSefinNFSe.java` l.30–52; PR #76 |
| **EficazFramework.SPED** | Emite e registra eventos sempre em 1.02. As bases 1.01 servem "apenas para consulta de documentos antigos". Atenção: aponta `AdnProducao` para `adn.nfse.gov.br/v2/`, que, segundo o open-nfse, é a recepção municipal. | `Services/NFSe/Nacional/Service.cs` l.32–53 |
| **brasil-fiscal/nfse** (TS) | `LeiauteNFSe = '1.01' \| '1.02'`; `getAdnBaseUrl(env, leiaute)`: produção 1.02 vai à `/v2`; homologação usa a mesma base nas duas. | `src/shared/constants/adn-urls.ts` |
| **OpenAC.Net.NFSe.Nacional** | Até 30/11 (últimos commits) só tem `/SefinNacional`. Adaptou o leiaute da homologação à release 2 (#81). Não há `/v2` no repositório. | `Resources/Municipios.nfse` |
| **nfewizard-io** | Só `/SefinNacional` (produção e restrita); nenhum suporte a 1.02 encontrado (commits até 12/12). | `packages/shared/src/config/NFSeServicosUrl.json` |
| **ACBr** (SVN, fora do GitHub) | Pelo fórum: em 08/12 corrigiu a homologação (1.02) e diz buscar "a melhor maneira de modificar o componente" sem afetar a produção. Sem detalhe de propriedade ou URL. | tópicos 96488 e 96235 do fórum ACBr |

**Padrão mais comum:** a versão do leiaute é escolhida em configuração, separada do ambiente. A base sai de
(ambiente, versão), com a restrita sempre na base única. O pedido de evento segue a versão da nota ou do cliente. A
leitura aceita os dois formatos.

## A.6 DANFSe (NT 008 v1.03) para notas 1.02 emitidas pelo app

A NT 008 v1.03 (02/12/2026, publicada em 11/12) cria o "DANFSe v2.1" e o "DANFSe Especial" (só para 99.02–99.05,
que não se aplica ao dono). Ela não traz prazo de adequação. Texto em `docs/nt008/nt008-v103.pdf.txt`.

O que o `src/easy_nfse/danfse.py` **não faz** e seria exigido numa nota 1.02 do caso do dono (ME/EPP, exportação de
TI, tomador nos EUA):

1. **Cabeçalho "DANFSe v2.1"** (item 2.4.3). Hoje: `"DANFSe v2.0"` (l.263).
2. **Finalidade**: ler `infDPS/finNFSe` (obrigatório na 1.02) e usar a descrição do leiaute ("NFS-e regular").
   Hoje: `"NFS-e regular" if IBSCBS else "-"` (l.295). Numa nota 1.02 sem IBSCBS sairia "-".
3. **Prestador**: nova célula "Reg. Apur. Tributária pelo SN para IBS/CBS" (`regTrib/regApIBSCBSSN`). Esse campo é
   da release 4 e ainda não existe no XSD; até lá, "-". O app hoje divide a linha em
   `opSimpNac` (1) + `regApTribSN` (3).
4. **Destinatário** (2.1.5 e notas 2 e 3, item 2.3.2):
   - `indDest=0`: imprimir "O DESTINATÁRIO É O PRÓPRIO TOMADOR/ADQUIRENTE DA OPERAÇÃO". Esse será o caso do dono: o
     `indDest` é obrigatório na 1.02, e o tomador dos EUA é o destinatário.
   - `indDest=1`: imprimir o bloco com os dados de `infDPS/dest` (CNPJ/CPF/NIF, telefone, nome, município/UF ou
     `xCidade`, código IBGE/CEP, endereço, e-mail).
   - Hoje o app **sempre** imprime "DESTINATÁRIO DA OPERAÇÃO NÃO IDENTIFICADO NA NFS-e" (l.346), o que fica errado
     para a 1.02.
5. **Serviço**: linha "Descrição do Código da Atividade do Simples Nacional" (`cAtvSN`, release 4, nota 6: pode ser
   suprimida sem dados).
6. **ISSQN**: rótulo "Total de Ajustes (Deduções/Reduções)" no lugar de "Total Deduções/Reduções" (l.396). Os
   caminhos da 1.02 (`vAjusteBC`/`vCalcAjusteBCISSQN`) já são lidos.
7. **Bloco IBS/CBS** (2.1.10): hoje é fixo em "- / -" (l.420–423). Ainda falta isto:
   - Todos os campos, quando a nota trouxer `IBSCBS`:
     - CST/cClassTrib;
     - cIndOp;
     - município de incidência;
     - "Ajustes da Base de Cálculo" (inclui `vAjusteBCIBSCBSComExt`, novo na 1.02 para comércio exterior);
     - BC após ajustes;
     - reduções;
     - alíquotas e alíquotas efetivas;
     - valores de IBS UF, IBS Mun e CBS.
   - É obrigatório imprimir se o app passar a enviar o grupo (obrigação do SN a partir de 01/01 ou 01/03/2027).
     Sem o grupo, "-" continua aceito (nota 14).
8. **Bloco "Simples Nacional"** (2.1.11, novo):
   - campos: receita bruta, alíquota e valor do IBS no SN, alíquota e valor da CBS no SN;
   - só pode ser suprimido se `opSimpNac=1` (nota 5);
   - o dono é optante (3), então **o bloco é obrigatório**, com "-" até a release 4 trazer os campos.
9. **Valor total**: "Total do IBS/CBS" e "Valor líquido da NFS-e + IBS/CBS" = `vTotNF` do grupo IBSCBS da NFS-e,
   quando existir. Hoje são fixos em "-" e `vLiq` (l.435–436).
10. **Informações complementares** (2.1.13 e nota do campo):
    - Ordem fixa: "Inf. Cont.:; NFS-e Subst.: (chSubstda); Doc. Ref.:; Inf. Obra:; Inf. Imóvel:; Insc. Imob.:;
      Cod. Evt.:; Doc. Tec.:; Núm. Ped.:; Item Ped.:; Inf. A. T. Mun.:"; depois os "Totais Aproximados" (nota 12,
      obrigatória).
    - O app não imprime "NFS-e Subst.:" (relevante quando houver substituição) nem os prefixos.
    - A linha "Comércio exterior… vServMoeda" (l.447–451) **não funciona na 1.02**: o `vServMoeda` foi removido do
      `comExt` (confirmado no XSD 1.02, zero ocorrências). Não é exigida pela NT, então dá para remover ou ler
      outro campo.
11. **Chave de acesso**: 50 posições, agora alfanuméricas. O `danfse.py` só repassa a string (OK). O QR usa
    `CONSULTA_PUBLICA` com a chave (OK).

Também de interesse: "Total de Ajustes", o bloco "Tributação Federal" com a nota 7 (a linha de PIS/COFINS é impressa
para competência até o fim de 2026) e o canhoto, que é opcional.

---

# Tarefa B: itens da issue #26 que não são a 1.02

## B.1 Documentos renomeados

Todas as URLs antigas dão **404** hoje (gov.br responde `application/json` com 26 bytes). As versões antigas vieram
do Wayback Machine (`id_` = bytes originais); os arquivos estão em `pares/<doc>/`.

| Documento | URL antiga → nova | Conteúdo |
|---|---|---|
| **Anexo A** (municípios IBGE + países ISO2) v1.00 | `anexo_a-…-v1-00-snnfse-20251210.xlsx` → `anexo-a-…-v1.00-20251210.xlsx` | **idêntico** (SHA-256 `238b715a…`, snapshot de 24/02/2026) |
| **Anexo B** (NBS + lista de serviços) v1.01 | `anexo_b-…-v1-01-20260122` → `anexo-b-…-v1.01-20260122` | **idêntico** (`e74b0be8…`) |
| **Anexo C** (cIndOp) v1.01 | `anexo-c-…-v1-01.xlsx` → `anexo-c-…-v1.01.xlsx` | **não verificável**: a antiga dá 404 e não está no Wayback. Mesmo rótulo v1.01. O app não usa |
| **Anexo I** v1.01 | `anexo_i-…-v1-01-20260209` → `anexo-i-…-v1.01-20260209` | **idêntico** (`de5bc492…`, também igual à cópia de `docs/v101/`) |
| **Anexo II** v1.01 | `anexo_ii-…-20260122` → `anexo-ii-…-v1.01-20260122` | **idêntico** (`5abe83d7…`) |
| Anexo III (CNC) | renomeado | **idêntico** (`dce1b5b4…`) |
| Anexo IV (ADN) | renomeado | **idêntico** (`fa778d0b…`) |
| Anexo V (Painel) | renomeado | **idêntico** (`74da67e2…`) |
| **XSD v1.01** | `nfse-esquemas_xsd-v1-01-20260209.zip` → `esquemas-xsd-v1.01-20260209.zip` | **zip idêntico** (`e7935cbd…`, snapshot de 11/04/2026) |
| Manual API Emissor Público (contribuintes) | `…v1-2-out2025.pdf` → `…v1.0-20250317.pdf` | **idêntico** (`ac2f36e3…`): só o nome mudou, e para uma versão "menor" |
| Manual Decisão Administrativa/Judicial | renomeado | **idêntico** (`f6d39849…`) |
| Manual CNC (municípios) | renomeado | **idêntico** (`37862495…`) |
| Manual Emissor Público (municípios) | renomeado | **idêntico** (`3b5e982b…`) |
| **Manual ADN contribuintes** | `manual-contribuintes-apis-adn-…nfse.pdf` → `…-v1-1-20261103.pdf` | **mudou** (v1.0 → v1.1, 03/11/2026). `GET /DFe/{NSU}` ganhou `cnpjConsulta` com regra de CNPJ base, `cpfConsulta`, procuração (E2245), proibição de mandar os dois juntos (E2244), `TipoConsulta` na resposta e o item 1.1.2 com a lista de erros (E2210…). O app não usa o ADN hoje; relevante para a sincronização planejada em `docs/eventos/` |
| Manual ADN municípios | v1.2 (out/2025) → v2.0 (25/11/2025) | **mudou** (`1e1463e6…` → `58961f61…`); só para municípios, sem impacto |
| Guia Emissor Web | v1.2 → v1.3 (31/10/2026, na issue) → **v1.4 (08/12/2026, hoje)** | mudou: versões novas (procurações, NT 009); sem impacto no app. Não baixei o antigo (14 MB) |
| Guia Painel Municipal | v1.2 → v1.2 (20251001) → **v1.4 (08/12/2026, hoje)** | mudou; sem impacto |

### Anexo A e `paises.json`

- A aba `TAB.PAÍS_ISO2` do Anexo A atual tem **250** códigos; o `src/easy_nfse/paises.json` tem **249**.
- A única diferença é `ZZ` ("Município não possui a informação no sistema próprio;"), ausente no app de propósito:
  não é país e não serve ao emitente.
- Os **nomes são idênticos** nos 249 (0 diferenças).
- O `paises.json` **não tem script gerador** no repositório (`scripts/` só tem `dados_demo`, `fontes`, `icone`,
  `icones_tabler` e `monitor_nfse`). Ele entrou no commit `9c153e8` ("feat(dps): montar e validar a DPS no leiaute
  v1.01") e é lido por `dominios.paises()` ("conforme a tabela oficial (ANEXO_A-…-PAISES_ISO2)").
- Nada a fazer. Se quiser reprodutibilidade, dá para criar um `scripts/paises.py` (openpyxl, aba `TAB.PAÍS_ISO2`,
  excluindo `ZZ`). Script de comparação: `scripts102/anexoa.py`.

### XSD 1.01 e `src/easy_nfse/xsd/`

- Os 10 arquivos da pasta `Schemas/1.01/` do zip novo, depois do patch `sed -E
  's/pattern value="\^([^"]*)\$"/pattern value="\1"/'`, têm **o mesmo SHA-256** da cópia local e do retrato
  `xsd-v1.01` do `estado.json`.
- Só o `tiposSimples_v1.01.xsd` difere em bytes brutos, e é exatamente o patch.
- O zip também traz `Schemas/1.00/`, que o app não usa.

### Anexo B e Anexo C no app

- **Anexo B**: o app **não usa** a tabela. O NBS é só validado como 9 dígitos (`dps.py:98,121`, E0318) e lido dos
  importadores. O `cTribNac` também não é conferido contra a lista.
- **Anexo C** (cIndOp): o app não usa (só aparece no XSD local).

### RTC (página RTC)

- A NT 009 v1.01 virou **v1.02** (23/10/2026) e o Anexo VI v1.04.01 virou **v1.04.02**: é conteúdo novo, assunto da
  migração 1.02.
- A NT 008 v1.02 virou **v1.03** (02/12/2026): aparece no monitor de hoje, mas não no corpo da issue (seção A.6).

## B.2 Itens de "atualizacoes-e-implantacoes"

Texto completo da página em `web/atualizacoes-e-implantacoes.html`. Os itens do monitor estão truncados e
fragmentados (seção B.3).

| Data, ambiente | O que é | Afeta o app hoje (1.01)? |
|---|---|---|
| **13/03/2026**, Produção | Desliga E1543, E1547 e E1552 (conflitos IBS/CBS). Desliga **E0675** (passa a permitir tributos federais para prestador PF/CPF). Calculadora com mensagem real. ADN e o subitem 14.14. Emissor Web: série 80000–89999 na transcrição manual. Falhas de esquema deixam de retornar 999 (ex.: sem `xmlns`). Consulta de NFS-e da Sefin passa a responder em UTF-8. | **Não.** O app não cita esses códigos e não envia IBS/CBS. O E0675 só importaria para prestador CPF com `tribFed`. A consulta em UTF-8 é compatível (o app trata bytes). A faixa de série do app (1–49999) não muda. |
| **24/04/2026**, Produção | Renumeração: RNG6110 → **E1235** (falha de schema); E6151 → E1634; E6152 → E1200; E6154 → **E1229** (não UTF-8); E6155 → **E1228** (prefixo de namespace); E6157 → **E1225** (zip/base64). Criação da E1000 (erros da Calculadora RTC). | **Não**: `grep` em `src/`, `tests/`, `AGENTS.md` e `README.md` não acha nenhum código antigo nem novo. As mensagens da Sefin passam cruas. Melhoria opcional: traduzir E1235 ("leiaute recusado; na Produção restrita exige 1.02") e E1225/E1228/E1229 (defeitos do app). |
| **01/07/2026**, Produção | Ajuste de E1577, E1549 e E1554 (municípios que compartilham IBSCBS com o ADN; `pAliqEfet*` = alíquotas sem redutor). | **Não**: o app não envia IBSCBS. Vale como regra futura: `pAliqEfetUF`, `pAliqEfetMun` e `pAliqEfetCBS` são obrigatórios e iguais a `pIBSUF`, `pIBSMun` e `pCBS` quando não há redução. |
| **03/08/2026**, Produção | Consulta Pública e DANFSe pela NT 008. **API do DANFSe do ADN desativada**. Sefin: endereço no exterior do prestador. | **Já coberto**: o app gera o DANFSe localmente (AGENTS.md). Prestador no exterior não se aplica ao dono. |
| **10/08/2026**, Produção | **CNPJ alfanumérico**; Emissor Web IBS/CBS (NT 004); decisões judiciais; enquadramento e desenquadramento no SN em substituição; controle de acesso. | Já rastreado no AGENTS.md. Na 1.01 o XSD continua `[0-9]{14}` e a chave `[0-9]{50}`. Na **1.02**, `TSCNPJ = [0-9A-Z]{14}` e a chave é alfanumérica: `util.digits`, `cnpj_valido`, `de_chave` e `chave[9:23]` precisam de revisão na migração. |
| 28/09/2026 | Painel Municipal: antecipar o Emissor Nacional para o SN. | Não. (Não aparece na issue; já estava no retrato.) |
| **20/10/2026**, **só Produção restrita** | Release 1: CST/cClassTrib reposicionados; 99.02–99.04 na API; `vAjusteBC` (junção de `vDedRed` e `gReeRepRes`). | **Sim, na restrita**: desde então a DPS do app recebe E1235 lá (`finNFSe` passou para o `infDPS`). Em Produção, chegou só na `/v2` em 08/12. A leitura de `vAjusteBC`/`vCalcAjusteBCISSQN` já existe (AGENTS.md, `danfse.py` l.390). |
| **31/10/2026**, Produção | Procurações e alternância de perfis (Emissor Web e **APIs**). | Não quebra nada. Na 1.02, o **E0718** passou a aceitar representação: CNPJ base, MEI, procuração, representante legal (Anexo I v1.02, linha 689). Na 1.01, o E0718 diz "certificado do emitente". O bloqueio de `app.problema_certificado` (l.172) continua correto para a 1.01 e pode ser relaxado na 1.02. Para eventos, o Anexo II v1.02 aceita CNPJ base (E0812/E0815), como previsto em `docs/eventos/plano.md` (D4). |
| **25/11/2026**, **só Produção restrita** | Release 2: `verCalcIBSCBS`; validação de endereços de tomador e destinatário (17.05); **reorganização do destinatário** (`indDest`/`dest` na raiz); **`comExt` refatorado**; `vAjusteBCIBSCBSComExt`; município do evento; nota do tomador na importação; novas APIs de parâmetros municipais; retenção do ISSQN. | **Sim, na restrita** (E1235 por falta de `indDest`). Em Produção, só na `/v2`. **Impacto direto na exportação do dono**: o `comExt` 1.02 não tem `vServMoeda` (o app hoje exige esse valor a cada emissão, regra E0330 do AGENTS.md). |
| **27/11/2026**, só Produção restrita | Calculadora: tabela cIndOp v1.03.00 (vigente desde 01/11); alíquota da CBS de 2027 antecipada. | Não (o app não envia IBS/CBS). |
| **07/12/2026**, Produção restrita | Release 3 (1.02). | Sim: restrita só com 1.02 (A.1). |
| **08/12/2026**, Produção | Releases 1–3 em Produção, nos endpoints novos. | `/SefinNacional` (1.01) segue igual: **nenhum impacto imediato na emissão em Produção**. |

Também presentes no monitor, como **fragmentos sem significado próprio**: "01/01/2027, com data de vigência de",
"01/11/2026." e "01/11/2026; Antecipação da alíquota da CBS…". São pedaços do item de 27/11 (ver B.3).

## B.3 Monitor: como atualizar o retrato, fechar a issue e defeitos encontrados

### Execução de hoje (só leitura)

```
uv run python scripts/monitor_nfse.py --relatorio <rascunho>/pesquisa102/monitor.md
```

- Saiu com código 0 (todas as fontes lidas) e assinatura **`58a9cc95aee5da89`**; a issue está com `055704083c232dfe`.
- O `git status` antes e depois é o mesmo (só `?? docs/eventos/`). O `uv run` apenas reconstruiu o pacote no `.venv`.
- O relatório de hoje tem a mais que o corpo da issue (última edição em 08/12 01:24 UTC):
  - **documentacao-atual**:
    - `ANEXO_I-…-v1.02` (`anexo_i-…-v1-02-20261210.xlsx`);
    - `ANEXO_II-…-v1.02` (`anexo-ii-…-v1.02-20261208.xlsx`);
    - `NFSe-ESQUEMAS_XSD-v1.02` (`esquemas-xsd-v1.02-20261208.zip`);
    - Guia Emissor Web **v1.4** e Guia Painel **v1.4** (20261208) no lugar dos v1.3/v1.2;
    - links soltos para `sefin…/v2/docs`, `sefin…/SefinNacional/docs`, `adn…/docs` e `adn…/v2/docs`.
  - **reforma-tributaria-rtc**: NT 008 v1.3 (02/12/2026) no lugar da NT 008 v1.02.
  - **atualizacoes-e-implantacoes**: "07/12/2026 — Release 3 da NT009 v1.02" e "08/12/2026 Releases 1, 2 e 3 da
    NT009".
  - **apis** (fonte nova no relatório):
    - novos: `adn…/v2` e `sefin…/v2`;
    - "removidos": `adn…/danfse/docs` (produção e restrita) e dois pares texto/href defeituosos (ver bug 4).
- Confirmado: **Anexo I v1.02 (10/12) e Anexo II v1.02 (08/12) ainda não estão na issue**. Entram na próxima
  execução agendada, segunda-feira, 14/12, às 12:00 UTC, porque a assinatura mudou.
- O XSD 1.01 **não** aparece como alterado: os hashes coincidem com o retrato.

### Como atualizar o retrato e fechar a issue

1. Decida antes o que o retrato vai "cobrir". Pelo AGENTS.md: "Não atualize o retrato sem revisar: ele é o registro
   do que o código já cobre". Atualizar agora grava os links da 1.02 como conhecidos, e o monitor para de apontá-los.
   Há dois caminhos:
   - **(a)** Abrir uma issue de rastreamento só para a migração 1.02 e a release 4 (com os achados deste relatório),
     atualizar o retrato e fechar a #26. Recomendado, porque a #26 é quase toda ruído de renomeação.
   - **(b)** Manter a #26 aberta até a 1.02 ser implementada.
2. Atualize o **AGENTS.md** no mesmo commit ou num `docs(agents): …`. Hoje ele diz "NT 009 … em Produção restrita
   desde 20/10/2026, ainda não em Produção", o que está desatualizado. Registre:
   - a Produção restrita só aceita 1.02;
   - os endpoints `/SefinNacional` (1.01) e `/v2` (1.02);
   - a chave alfanumérica.
3. Rode, com rede: `uv run python scripts/monitor_nfse.py --atualizar`.
   - Se alguma fonte falhar, ele **não grava** e sai com código 2; basta repetir.
   - Se aparecer "Aviso: os XSDs oficiais diferem…", pare: a cópia local precisaria de atualização. Hoje não deve
     aparecer.
4. Confira o diff: só `.github/nfse-monitor/estado.json`, com as 5 fontes mais `xsd-v1.01` (hashes iguais aos de
   hoje).
5. Faça o commit **só desse arquivo** (com o AGENTS.md, se for o caso), em Conventional Commits, por exemplo:
   ```
   chore(monitor): atualizar retrato da documentação da NFS-e

   Renomeações sem mudança de conteúdo (Anexos A–V, XSD 1.01, manuais);
   manual do ADN v1.1 e NT 008 v1.03 revisados; leiaute 1.02 (NT 009)
   segue na issue #NN.

   Closes #26
   ```
   O `Closes #26` fecha a issue quando o commit chegar à `main` (por PR ou push). O AGENTS.md pede commit e push só
   quando o dono pedir.
6. Se o workflow rodar antes do commit (segunda, 14/12), ele só **edita** a #26 com o relatório novo e comenta. Ele
   não cria outra issue enquanto houver uma aberta com o rótulo `nfse-monitor`.

### Defeitos do monitor (`scripts/monitor_nfse.py`) que a issue mostra

1. **Renomeação vira "novo + removido"** (17 pares na #26). `comparar()` trabalha com strings
   `"texto — href"`; quando só o href muda, o item aparece nas duas listas. Correção sugerida: chavear pelo
   **título** (texto do link) e, por documento, guardar o **SHA-256 do conteúdo** (download leve). Assim:
   - renomeação com mesmo hash vira "sem mudança";
   - novo hash vira "conteúdo alterado";
   - isso também pegaria um documento trocado sem mudar de nome, que hoje passa despercebido.
2. **Links antigos dão 404 e o monitor não sabe.** Todas as URLs "removidas" respondem 404 (JSON de 26 bytes) e não
   há registro do conteúdo antigo para comparar (precisei do Wayback). Guardar o hash no retrato resolveria.
3. **`_anuncios` parte o texto em cada `dd/mm/aaaa`.** Com isso:
   - gera fragmentos ("01/01/2027, com data de vigência de", "01/11/2026.") a partir de datas citadas *dentro* de um
     anúncio (o de 27/11);
   - qualquer mudança de formatação (o site trocou "- " por itens de lista sem hífen) faz o mesmo anúncio aparecer
     como novo e removido (13/03, 24/04, 20/10, 01/07, 03/08, 10/08);
   - o relatório ainda corta em 400 caracteres.

   Correção: ler a **tabela** (`<tr>`: data, Produção, Produção restrita), normalizar espaços e marcadores e chavear
   pela data mais a coluna.
4. **Par texto/href errado** (página de APIs). `_links` remove a query do href (`split("?")`) mas não do texto. Um
   link cujo texto é a URL com `?ReturnUrl=…` vira `"texto — href"`. No retrato antigo, a página tinha um `<a>` com
   texto do Painel e href da Sefin restrita; ao corrigirem o HTML, isso apareceu como "removido" (a Sefin restrita
   **continua** na página). Correção: normalizar o texto como o href, ou comparar só o href.
5. **Seleção do zip XSD frágil** (`_hash_xsd_oficial`):
   - a regex `esquemas_xsd.*\.zip$` só casa por causa do **texto** "NFSe-ESQUEMAS_XSD", porque o href novo usa
     `esquemas-xsd`;
   - com dois zips na página, pega `urls[0]` (hoje o 1.01, pela ordenação);
   - quando o 1.01 sair da página, pega o 1.02, cai em "pacote XSD sem a pasta 1.01" e o monitor passa a sair com
     código 2 toda semana;
   - também não monitora o conteúdo do XSD 1.02.

   Correção: escolher o zip pela versão no href (`v1\.01`) e monitorar cada versão (`xsd-v1.01` e `xsd-v1.02`).
6. **Fontes que faltam:**
   - página "Produção restrita"
     (https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/producao-restrita): o pacote 1.02 saiu lá
     primeiro, em 08/12 às 15h43, segundo o open-nfse;
   - o **cronograma das releases**
     (https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/atualizacoes-e-implantacoes/cronograma-das-releases-da-nota-tecnica-009),
     onde está a release 4;
   - as **notícias** (https://www.gov.br/nfse/pt-br/noticias), onde saíram a restrita só com 1.02, o adiamento e o
     prazo de 01/01/2027.
7. **Workflow**: se o monitor sair com 2 (fonte fora do ar), o passo falha e o "Abrir ou atualizar a issue" não roda,
   mesmo que as fontes lidas tenham mudado. É uma escolha aceitável, mas vale registrar no AGENTS.md ou usar
   `continue-on-error` mais o teste de `mudou`.
8. Menor: no texto da issue, "O que revisar" de `documentacao-atual` ainda fala só em XSD/Anexo I/Anexo A. Valeria
   citar "versões novas de leiaute (1.02) → endpoints `/v2` em `sefin.py`".

---

## Fontes consultadas (com data de leitura 13/12/2026, salvo indicação)

**Oficiais**
- https://www.gov.br/nfse/pt-br/noticias/releases-1-2-e-3-em-producao (08/12/2026)
- https://www.gov.br/nfse/pt-br/noticias/releases-1-2-e-3-da-nota-tecnica-009-entram-em-producao-em-07-de-dezembro
  (04/12, atualizada em 07/12)
- https://www.gov.br/nfse/pt-br/noticias/cgnfs-e-informa-disponibilizado-no-ambiente-de-testes-o-release-2-das-evolucoes-da-nota-tecnica-009
  (25/11)
- https://www.gov.br/nfse/pt-br/noticias/cgnfs-e-informa-ato-conjunto-rfb-cgibs-no-7-2026-atualiza-o-cronograma-de-obrigatoriedade-de-emissao-da-nfs-e-para-ibs-e-cbs
  (13/11)
- https://www.gov.br/nfse/pt-br/noticias/nfs-e-nacional-confira-oas-rientacoes-sobre-leiaute-em-producao-regras-de-preenchimento-de-ibs-cbs-e-status-da-nota-tecnica-009
  (29/10)
- https://www.gov.br/nfse/pt-br/noticias/nova-funcionalidade-possibilita-representacao-e-alternancia-de-perfis-na-nfs-e
  (31/10)
- https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/atualizacoes-e-implantacoes e o cronograma das
  releases
- https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/apis-prod-restrita-e-producao
- NT 009 v1.02 (item 2.17), NT 008 v1.03, XSD 1.01 (20260209) e 1.02 (20261208), Anexos I e II v1.01 e v1.02
  (cópias em `scratchpad/docs/`)

**Terceiros**
- open-nfse: `ambientes.md`, `layouts.md`, `migracao-0.12.md`, `standards-watch.md`, `src/ambiente.ts`
- PyNFSeNacional: `sefin.py`, `test_endpoint_v102.py`, `CHANGELOG.md`
- Unimake DFe: `NACIONAL.xml`, `GerarNfseRoteamentoNacionalTest.cs`
- t3wv/nfse: `WSSefinNFSe.java`, PR #76
- nfse-php: `README.md`, `SchemaDps.php`
- EficazFramework: `Service.cs`
- brasil-fiscal: `adn-urls.ts`
- OpenAC: issue #69, `Municipios.nfse`
- nfewizard: `NFSeServicosUrl.json`
- Fórum ACBr: tópicos 96235 e 96488
- nfe.io: release notes de dez/2026
- FAQ da PBH
- Wayback Machine (versões antigas dos anexos e manuais)
