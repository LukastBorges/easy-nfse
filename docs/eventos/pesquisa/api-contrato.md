# Contrato das APIs da NFS-e Nacional: eventos, distribuição (ADN) e parâmetros municipais

Pesquisa feita em 13/12/2026, só com leitura de documentação pública e código aberto. Nenhum certificado foi
usado e nenhum dado do usuário saiu da máquina. A pasta `data/` do repositório não foi lida.

**Escala de confiança**
- **Alta**: Swagger/OpenAPI oficial (exportado dos servidores e versionado em repositórios públicos, com cópias
  independentes que coincidem) ou manual oficial.
- **Média**: duas ou mais implementações independentes concordam, ou uma observação real documentada mais uma
  fonte secundária.
- **Baixa**: uma fonte só, ou inferência.

**Downloads (dados não confiáveis, nunca executados)**: `<rascunho>/api/`
(`nfsephp/`, `bitize/`, `yago/`, `ownerpro/`, `opennfse/`, `impl/`, `xsd/`, `probe/`).

---

## 0. Resumo e alertas que afetam o app hoje

1. **Produção restrita aceitaria só o leiaute 1.02 (NT 009) desde 07/12/2026.** O open-nfse testou em 09/12/2026 com
   certificado real e registrou: "a Sefin de lá (SefinNacional_1.8.0) só aceita `versao="1.02"`: DPS `nt004`
   rejeitada com E1235". A nota de release da nfe.io diz que "a homologação já usa a DPS 1.02". O easy-nfse monta
   DPS 1.01 e usa a Produção restrita como padrão, então **emissão e eventos em Produção restrita provavelmente
   falham hoje com E1235**. Isso também vale para o `pedRegEvento`: o `TVerNFSe` do XSD 1.02 aceita só `1.02`.
   Confiança **média**. Fontes: `opennfse/standards-watch.md` (linha de 2026-12-09) e `opennfse/ambientes.md`;
   https://nfe.io/docs/release-notes/2026-12-nfse-nt-009-producao-sefin-adiada/
2. **Em Produção agora há duas Sefin.** A `https://sefin.nfse.gov.br/SefinNacional` ("Ambiente 1 · v1.01") aceita só
   a 1.01. A `https://sefin.nfse.gov.br/v2` ("Ambiente 2 · v1.02") aceita só a 1.02. As rotas e o contrato são os
   mesmos. O Ambiente 1 continua no ar "durante a transição", e o desligamento sairá "em Nota Técnica específica".
   Confiança **alta**: página oficial de APIs (`docs/apis.html`), notícia
   https://www.gov.br/nfse/pt-br/noticias/releases-1-2-e-3-em-producao e o Swagger v2 com
   `host: sefin.nfse.gov.br` e `basePath: /v2/`.
3. **`GET`/`HEAD /dps/{id}` na Sefin 1.8.0 pode exigir só os 42 dígitos, sem o prefixo `DPS`.** Com o Id completo, a
   resposta foi `400 E2400 "O ID da DPS deve conter 42 números"`. Isso afeta `SefinClient.consultar_dps` e
   `SefinClient.testar`, que mandam `"DPS" + 42 dígitos`. Confiança **baixa** (uma fonte: open-nfse, CHANGELOG,
   issue #4, conferido em Produção restrita em 09/12/2026). A lib deles manda os 42 dígitos e, se vier 400/404,
   confirma com o Id completo.
4. **O Swagger da Sefin documenta errado o erro de evento.** O Swagger diz que `ResponseErro.erro` é um objeto. Na
   prática vem `erro` como **array** de `{codigo, descricao}`. Outras rotas usam `erros` (array). O `_mensagens()`
   atual lê `erros`/`erro`, mas trata `erro` em forma de dict como item único, o que funciona nos dois casos.
   Confiança **média**: bitize observou em produção e em Produção restrita; o OpenAC e o EficazFramework tratam
   `erro` e `erros`.
5. **Nenhuma API pública traz o prazo de cancelamento, o valor máximo de cancelamento ou os bloqueios.** Essas
   regras existem e são parametrizadas pelo município, mas só aparecem como rejeição do evento:
   - E0822: prazo expirado;
   - E0823: valor acima do permitido;
   - E0824: nota sem tomador;
   - E0820, E0844 e E0846: bloqueios.

   Confiança **alta** (Swagger da parametrização mais o Anexo II).

---

## A. Sefin Nacional

### A.0 Base das chamadas

| Ambiente | Base de chamada | Swagger (UI) |
|---|---|---|
| Produção restrita | `https://sefin.producaorestrita.nfse.gov.br/SefinNacional` | `https://sefin.producaorestrita.nfse.gov.br/API/SefinNacional/docs/index` (mesmo serviço) |
| Produção, v1.01 (Ambiente 1) | `https://sefin.nfse.gov.br/SefinNacional` | `…/SefinNacional/docs/index` |
| Produção, v1.02 (Ambiente 2) | `https://sefin.nfse.gov.br/v2` | `https://sefin.nfse.gov.br/v2/docs/index` (spec em `…/v2//swagger/docs/v1`, segundo o open-nfse) |

- **Base certa para chamadas**: o Swagger de Produção restrita declara `host: sefin.producaorestrita.nfse.gov.br` e
  `basePath: /SefinNacional`. O `/API/SefinNacional/…` serve só a documentação. O open-nfse diz que
  `/API/SefinNacional` e `/SefinNacional` são o mesmo serviço, com o mesmo Swagger. Confiança **alta**.
- Sem certificado, todas as URLs `…/docs/index` e `swagger.json` da Sefin respondem **403** (HTML do IIS: "Access is
  denied"). Testei restrita, produção e v2.
- Swagger 2.0, camelCase, `tipoAmbiente` inteiro (1 = Produção, 2 = Homologação). TLS com autenticação mútua.
- Operações no Swagger (idênticas em restrita, produção v1 e v2; só mudam o `basePath` e as datas de exemplo):
  - `POST /nfse`
  - `GET /nfse/{chaveAcesso}`
  - `GET`/`HEAD /dps/{id}`
  - `POST /nfse/{chaveAcesso}/eventos`
  - `GET /nfse/{chaveAcesso}/eventos/{tipoEvento}/{numSeqEvento}`
  - `POST /decisao-judicial/nfse`
  - `GET /DANFSe` e `GET /ParametrosMunicipais`: as duas respondem **501** com o resumo "Este serviço foi movido
    para https://adn.producaorestrita.nfse.gov.br/parametrizacao/docs/index.html" (ou `/danfse`).
- Fontes (todas Swagger da Sefin, iguais entre si salvo exemplos de data e o enum de `tipoEvento`):
  - `nfsephp/prod-API-NFS-e-Sefin-Nacional-(v1).json` (`host sefin.nfse.gov.br`, `basePath /SefinNacional/`);
  - `nfsephp/hom-…` (`sefin.producaorestrita.nfse.gov.br`, `/SefinNacional`);
  - `bitize/swagger-sefin-nacional-v1-20261015.json`;
  - `yago/sefin-texto-proprietario.json` (24/11/2026);
  - `ownerpro/SefinNacional-swagger.json`;
  - `opennfse/sefin-nacional-v2.openapi.json` (09/12/2026, `basePath /v2/`).

### A.1 `POST /nfse/{chaveAcesso}/eventos` (registro de evento, ex.: cancelamento)

**Requisição** (confiança **alta**; Swagger `EventosPostRequest` mais 6 implementações: nfse-php, OCA l10n-brazil,
EficazFramework, nfewizard, open-nfse, bitize):

```http
POST {base}/nfse/{chaveAcesso}/eventos
Content-Type: application/json
Accept: application/json

{ "pedidoRegistroEventoXmlGZipB64": "<pedRegEvento assinado, gzip, base64>" }
```

- O nome do campo é exatamente `pedidoRegistroEventoXmlGZipB64` (obrigatório). A suspeita estava certa.
- `chaveAcesso` no path tem 50 posições. Na 1.02 a chave passa a ter partes alfanuméricas:
  `[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]`.
- O XML precisa da declaração `<?xml version="1.0" encoding="UTF-8"?>`; sem ela a resposta é **E1229** (bitize,
  observado em 16/10/2026).
- O XML precisa de assinatura: sem `Signature` vem **E0717** e com assinatura inválida vem **E0714** (bitize,
  observado).

**Resposta de sucesso**: **HTTP 201**, schema `EventosPostResponseSucesso` (confiança **alta**; Swagger mais
observação da bitize em produção):

```json
{
  "tipoAmbiente": 1,
  "versaoAplicativo": "SefinNacional_1.6.0",
  "dataHoraProcessamento": "2026-10-16T10:00:01.123-03:00",
  "eventoXmlGZipB64": "H4sI..."
}
```

- Todos os quatro campos são `required` no Swagger.
- `eventoXmlGZipB64` usa uma camada de base64 sobre o gzip. Descompactado, é o `<evento versao="…"><infEvento
  Id="EVT{chave 50}{tipo 6}{nSeq 3}">…` com o `pedRegEvento` enviado dentro, assinado pela Sefin (RSA-SHA256).

**Resposta de erro**:
- No Swagger: **400** (regra de negócio) e **401** ("Usuário não tem permissão"), schema `ResponseErro`:
  `{tipoAmbiente, versaoAplicativo, dataHoraProcessamento, erro: MensagemProcessamento}`.
- `MensagemProcessamento` tem os campos `mensagem`, `codigo`, `descricao` e `complemento` (todos string).
- **Na prática** (bitize, produção e restrita, `SefinNacional_1.6.0`), o corpo do 400 vem assim:

  ```json
  { "tipoAmbiente": 2, "versaoAplicativo": "SefinNacional_1.6.0",
    "dataHoraProcessamento": "...",
    "erro": [ { "codigo": "E1831", "descricao": "O evento não pode ser recepcionado pois a NFS-e indicada não existe no ADN." } ] }
  ```

  Ou seja, `erro` vem como **array** e sem `complemento`. O OpenAC (`RespostaEnvioEvento.cs`, l.51–61:
  "quando a API retorna "erro" ao invés de "erros"") e o EficazFramework (`Eventos.cs` l.26: "a API usa ora `erro`,
  ora `erros`") aceitam as duas formas. Confiança **média**.
- Recomendação: aceitar `erro` e `erros`, como lista ou como objeto. O `_mensagens(data)` atual procura `erros` e
  depois `erro`, então já cobre.
- 403 e 5xx não aparecem no Swagger desta rota (aparecem no `POST /nfse`). Trate como falha de certificado e falha
  transitória, respectivamente. Isso é **inferência**.

**Ordem de validação observada** (bitize): codificação (E1229), assinatura (E0717/E0714), existência da nota no ADN
(E1831), autor (E0812). Confiança baixa a média.

**Rejeições específicas de cancelamento** (Anexo II, aba "RN EVENTO_PED.REG.EVENTO" em `docs/anexo2.xlsx.txt`;
confiança **alta**):

| Código | Regra |
|---|---|
| E0840 | O cancelamento conflita com um evento já vinculado (matriz "RN EVENTOSxEVENTOS"; inclui confirmação do tomador já registrada) |
| E0822 | "O prazo para o cancelamento da NFS-e expirou, conforme parametrização do município emissor." |
| E0823 | Valor acima do permitido pelo município |
| E0824 | NFS-e sem tomador, emitida pelo prestador, não pode ser cancelada (se o município parametrizar) |
| E0820, E0844 | Bloqueio parametrizado ou ativo do evento de cancelamento |
| E0827 | A nota tem evento de "Tributos recolhidos" |
| E0831 | O pedido deve ir para o ambiente que gerou a NFS-e |
| E1831 | A NFS-e não existe no ADN |
| E1845 | O `tpAmb` diverge do ambiente |
| E0812, E0815 | O CNPJ/CPF do autor não corresponde ao do certificado (só o CNPJ base) |
| E1827 | O `Id` do pedido está errado |

Quando vem E0822, o caminho previsto é o evento **101103** (Solicitação de Análise Fiscal para Cancelamento).

**Leiaute do pedido de cancelamento**: XSD `tiposEventos_v1.01.xsd`, `TE101101`, que já está em
`src/easy_nfse/xsd/`.
- `xDesc` = "Cancelamento de NFS-e".
- `cMotivo`: 1 = Erro na emissão, 2 = Serviço não prestado, 9 = Outros.
- `xMotivo`.
- `Id` = `"PRE" + chave(50) + "101101"` na 1.01 (`PRE[0-9]{56}`). Na 1.02 a chave é alfanumérica. Confiança alta.

### A.2 `GET /nfse/{chaveAcesso}/eventos[/{tipoEvento}[/{numSeqEvento}]]`

| Rota | No manual? | No Swagger? | Comportamento real |
|---|---|---|---|
| `GET /nfse/{chave}/eventos` | sim (§1.5.2 b) | **não** | nfse-php: "o endpoint `eventos` só aceita POST" (CHANGELOG). Use o ADN (B.2). |
| `GET /nfse/{chave}/eventos/{tipoEvento}` | sim (§1.5.2 c) | **não** | nfse-php: "`eventos/{tipo}` responde 404" |
| `GET /nfse/{chave}/eventos/{tipoEvento}/{numSeqEvento}` | sim (§1.5.2 d) | **sim** (`Eventos_Get`) | ver abaixo |

Para as duas primeiras: confiança **média** de que não existem (Swagger mais a nfse-php; o bitize e o open-nfse também
notam a ausência no Swagger).

**A rota completa** (`GET /nfse/{chave}/eventos/{tipoEvento}/{numSeqEvento}`):
- `tipoEvento` é um int32 do enum `101101, 101103, 105102, 105104, 105105, 202201, 202205, 203202, 203206, 204203,
  204207, 205204, 205208, 305101, 305102, 305103, 907201` mais `907209` (Produção de março de 2026) ou `467201`
  (versões de outubro a dezembro de 2026).
- `numSeqEvento` é int32. É 1 quando o tipo de evento é único, como o cancelamento.
- Códigos de resposta (Swagger): **200** com schema `EventosPostResponseSucesso`; **401**; **404** "Nenhum evento
  encontrado para a NFS-e"; **422** "A requisição violou alguma regra de negócio". Os erros usam `ResponseErro`.
- **Formato real do 200: há divergência.**
  - Swagger e Unimake com leiaute 1.02 (`ConsultarEvento.cs` l.131–133, `NormalizarRetornoNacional102`): o corpo traz
    `eventoXmlGZipB64` (uma camada de base64).
  - nfse-php (CHANGELOG mais `EventoDto.php`) e Unimake com 1.01 (`DescomprimirBase64Duplo`): o corpo traz uma lista
    `eventos` com `chaveAcesso`, `tipoEvento`, `numeroPedidoRegistroEvento`, `dataHoraRecebimento` e
    `arquivoXml`, e o `arquivoXml` vem com **duas camadas de base64** sobre o gzip.
  - Confiança **média** de que as duas formas existem (a 1.01 lista, a 1.02 traz o campo único). O cliente deve
    aceitar as duas e descobrir o número de camadas de base64 testando o cabeçalho gzip `1f 8b`.
- Para saber se uma nota está cancelada: `GET …/eventos/101101/1` (404 = não cancelada) e `…/105102/1` (cancelada por
  substituição). Ou use o ADN (B.2), que lista tudo numa chamada.

**Mapa entre o código do evento (Sefin) e o nome (ADN `TipoEvento`)**: os códigos vêm do Anexo II, aba "TIPO EVENTOS";
o pareamento com os nomes é inferência pela ordem e pelo nome.

| Código | Nome no ADN |
|---|---|
| 101101 | CANCELAMENTO |
| 101103 | SOLICITACAO_CANCELAMENTO_ANALISE_FISCAL |
| 105102 | CANCELAMENTO_POR_SUBSTITUICAO |
| 105104 | CANCELAMENTO_DEFERIDO_ANALISE_FISCAL |
| 105105 | CANCELAMENTO_INDEFERIDO_ANALISE_FISCAL |
| 202201 | CONFIRMACAO_PRESTADOR |
| 202205 | REJEICAO_PRESTADOR |
| 203202 | CONFIRMACAO_TOMADOR |
| 203206 | REJEICAO_TOMADOR |
| 204203 | CONFIRMACAO_INTERMEDIARIO |
| 204207 | REJEICAO_INTERMEDIARIO |
| 205204 | CONFIRMACAO_TACITA |
| 205208 | ANULACAO_REJEICAO |
| 305101 | CANCELAMENTO_POR_OFICIO |
| 305102 | BLOQUEIO_POR_OFICIO |
| 305103 | DESBLOQUEIO_POR_OFICIO |
| 907201, 907209 ou 467201 | TRIBUTOS_NFSE_RECOLHIDOS / INCLUSAO_NFSE_DAN (pareamento **baixa** confiança) |

Na resposta XML do ADN, o `TipoEvento` aparece como `e101101`.

### A.3 Parâmetros municipais **não ficam mais na Sefin**

`GET /ParametrosMunicipais` na Sefin responde **501**, "Este serviço foi movido para
…/parametrizacao/docs/index.html". As rotas `/parametros_municipais/...` do manual de 03/2025 estão obsoletas. Veja a
seção C. Confiança **alta**.

---

## B. ADN Contribuintes (distribuição)

### B.0 Base, formato e acesso

| Ambiente | Base de chamada | Swagger |
|---|---|---|
| Produção restrita | `https://adn.producaorestrita.nfse.gov.br/contribuintes` | `/contribuintes/docs/index.html` (Redoc); spec em `/contribuintes/swagger/v1/swagger.json` |
| Produção | `https://adn.nfse.gov.br/contribuintes` | idem |

- Sem certificado, o handshake TLS falha (`sslv3 alert handshake failure`) até no `docs/index.html`. Testei
  `adn.producaorestrita` e `adn.nfse.gov.br`. O caminho no singular, `/contribuinte/`, dá 404 (bitize).
- OpenAPI 3.0.1. **PascalCase**. `TipoAmbiente` é **string** (`"PRODUCAO"` ou `"HOMOLOGACAO"`; a Produção restrita
  se identifica como `HOMOLOGACAO`). Exige TLS 1.2 ou superior com autenticação mútua.
- O `Accept` negocia o formato: `application/json`, `text/json`, `application/xml`, `text/xml` ou `text/plain`.
  **Envie `Accept: application/json`.**
- Fontes:
  - `yago/adn-swagger-original.json` (exportado de Produção restrita em 24/11/2026);
  - `opennfse/adn-contribuinte.openapi.json` (Produção, 09/12/2026, com `PrimeiroNSU`);
  - `bitize/swagger-adn-contribuintes-v1-20261015.json`;
  - `nfsephp/*ADN-Contribuinte*` (versões antigas);
  - manual `docs/adn.pdf.txt` (v1.1, 03/11/2026).
- O bitize diz que o Swagger de produção é idêntico byte a byte ao de restrita.

### B.1 `GET /DFe/{NSU}`

**Parâmetros** (Swagger mais manual v1.1; confiança **alta**):

| Nome | Onde | Tipo | Observação |
|---|---|---|---|
| `NSU` | path | int64 | "NSU a partir do qual os documentos serão retornados **(exclusive)**" |
| `lote` | query | boolean, **padrão `true`** | `true`: "retorna até o tamanho máximo do lote"; `false`: "retorna apenas um documento" |
| `cnpjConsulta` | query | string, 14 dígitos | Opcional. Mesmo CNPJ base do certificado (sem procuração) ou outro CNPJ com procuração |
| `cpfConsulta` | query | string, 11 dígitos | Opcional. Desde a v1.1 do manual (03/11/2026). Não pode vir junto com `cnpjConsulta` (E2244) |

**Requisição**:

```http
GET {base}/DFe/0?lote=true
Accept: application/json
```

**Resposta 200**, `LoteDistribuicaoNSUResponseConsulta`. Os nomes de campo são exatamente estes (confiança **alta**):

```json
{
  "TipoConsulta": "InscricaoCertificado",
  "StatusProcessamento": "DOCUMENTOS_LOCALIZADOS",
  "LoteDFe": [
    { "NSU": 1, "ChaveAcesso": "…50…", "TipoDocumento": "NFSE",
      "ArquivoXml": "H4sI…", "DataHoraGeracao": "2026-11-24T15:38:04.8156178-03:00" },
    { "NSU": 2, "ChaveAcesso": "…50…", "TipoDocumento": "EVENTO", "TipoEvento": "CANCELAMENTO",
      "ArquivoXml": "H4sI…", "DataHoraGeracao": "2026-11-24T15:38:04.8156272-03:00" }
  ],
  "Alertas": [],
  "Erros": [],
  "TipoAmbiente": "HOMOLOGACAO",
  "VersaoAplicativo": "1.0.0.0",
  "DataHoraProcessamento": "2026-11-24T15:38:04.8155562-03:00"
}
```

**Enums**:
- `StatusProcessamento`: `REJEICAO`, `NENHUM_DOCUMENTO_LOCALIZADO`, `DOCUMENTOS_LOCALIZADOS`.
- `TipoConsulta`: `InscricaoCertificado`, `CnpjBase`, `Procuracao`. Nas rejeições o padrão é
  `InscricaoCertificado`.
- `TipoDocumento`: `NENHUM`, `DPS`, `PEDIDO_REGISTRO_EVENTO`, `NFSE`, `EVENTO`, `CNC`.
- `TipoEvento` (18 valores): `CANCELAMENTO`, `SOLICITACAO_CANCELAMENTO_ANALISE_FISCAL`,
  `CANCELAMENTO_POR_SUBSTITUICAO`, `CANCELAMENTO_DEFERIDO_ANALISE_FISCAL`, `CANCELAMENTO_INDEFERIDO_ANALISE_FISCAL`,
  `CONFIRMACAO_PRESTADOR`, `REJEICAO_PRESTADOR`, `CONFIRMACAO_TOMADOR`, `REJEICAO_TOMADOR`,
  `CONFIRMACAO_INTERMEDIARIO`, `REJEICAO_INTERMEDIARIO`, `CONFIRMACAO_TACITA`, `ANULACAO_REJEICAO`,
  `CANCELAMENTO_POR_OFICIO`, `BLOQUEIO_POR_OFICIO`, `DESBLOQUEIO_POR_OFICIO`, `TRIBUTOS_NFSE_RECOLHIDOS`,
  `INCLUSAO_NFSE_DAN`.

**Campos de `MensagemProcessamento`**: `Codigo`, `Descricao`, `Complemento`. Os Swaggers antigos tinham também
`Mensagem` e `Parametros`; na prática `Mensagem` vem `{}` (bitize).

**`ArquivoXml`** é gzip mais base64, com uma camada (o exemplo `H4sI…` do Swagger e a observação da bitize). A raiz é
`NFSe` ou `evento`. Em item `NFSE`, o campo `TipoEvento` vem **ausente**, não `null`. Confiança **alta/média**.

**Quantos documentos por chamada**: o Swagger só diz "até o tamanho máximo do lote".
- A bitize observou **lotes de até 50** em produção, com NSUs consecutivos. Confiança **média/baixa**: uma
  observação, coerente com o limite de 100 da API dos municípios (`nfsephp2/municipio.json`: "até 100 (cem)").
- Com `lote=false` vem um documento: **o seguinte** ao NSU informado (observado), apesar de o texto antigo dizer "o
  NSU informado".

**Último NSU**: não existe `ultNSU`/`maxNSU` na resposta (confiança **alta**, ausente em todos os Swaggers).
- O cliente guarda o **maior `NSU` recebido** e chama `GET /DFe/{esse NSU}` (sem somar 1, porque é "exclusive").
- Quando chega `404 NENHUM_DOCUMENTO_LOCALIZADO`/`E2220`, a fila acabou.
- O histórico vem desde o primeiro documento do CNPJ (em produção, a bitize recebeu notas de outubro de 2023 a
  partir do NSU 1).
- A fila **mistura papéis**: notas emitidas, notas recebidas como tomador e eventos de terceiros. É preciso filtrar
  pelo XML.

**Auxiliar novo**: `GET /DFe/PrimeiroNSU/{data}`, com `data` date-time. Ele "retorna o primeiro NSU gerado para o
contribuinte na data informada" (data de **geração** do NSU, não de emissão).
- 200: `{StatusProcessamento: "DOCUMENTOS_LOCALIZADOS", PrimeiroNSU: 123456, Alertas, Erros, TipoAmbiente,
  VersaoAplicativo, DataHoraProcessamento}`.
- 404: `NENHUM_DOCUMENTO_LOCALIZADO`.
- 400: `REJEICAO`.
- Confiança **média/alta**: está no Swagger de Produção capturado pelo open-nfse em 09/12/2026, mas não no de
  restrita de 24/11. Serve para não baixar o histórico inteiro na primeira sincronização.

**Erros**: a resposta sempre traz o corpo completo, mesmo com 4xx (Swagger mais manual v1.1 §1.1.2). Confiança
**alta**.

| Código | HTTP | `StatusProcessamento` | Descrição |
|---|---|---|---|
| E2210 a E2214 | 400 | REJEICAO | Certificado de transmissão inválido, revogado, com erro na cadeia, expirado ou com erro de LCR |
| E2220 | **404** | NENHUM_DOCUMENTO_LOCALIZADO | Não há documentos a partir do NSU (`lote=true`): **fim da fila, não é erro** |
| E2230 | 404 | NENHUM_DOCUMENTO_LOCALIZADO | Não há documento com o NSU (`lote=false`) |
| E2243 | 400 | (já veio `DOCUMENTOS_LOCALIZADOS`!) | CNPJ base diferente |
| E2244 | 400 | REJEICAO | `cnpjConsulta` e `cpfConsulta` juntos |
| E2245 | 400 | REJEICAO | Sem procuração |
| E2246, E2247 | 400 | REJEICAO | CNPJ ou CPF com dígito verificador inválido |
| E999 | 400 | REJEICAO | Falha não tratada (o texto traz um id para o suporte) |

Observações reais (bitize e open-nfse):
- Um NSU que não é int64 (`/DFe/abc`) recebe 400 `application/problem+json`, sem `StatusProcessamento`.
- O open-nfse viu `GET /DFe/0?lote=false` sem `cnpjConsulta` voltar `REJEICAO` com `Erros` vazio em Produção
  restrita (09/12). Com `cnpjConsulta` = o próprio CNPJ funcionou (`TipoConsulta: CnpjBase`). Confiança baixa:
  pode ser específico de restrita ou de um certificado. Decida pelo **HTTP mais `Erros` mais
  `StatusProcessamento`**, nunca por um só.

**Limites e consumo indevido**: **não há limite documentado.** Nem o Swagger, nem o manual v1.1, nem os anexos falam
em 429, `Retry-After` ou bloqueio (confiança **alta** quanto à ausência).
- A bitize fez cerca de 120 chamadas seguidas sem bloqueio e conseguiu voltar a NSUs antigos sem penalidade.
- A nfe.io (fonte secundária) trata um possível HTTP 429 com `Retry-After` (1 h se não vier o cabeçalho) e, por
  política própria, espera 1 h quando recebe `NENHUM_DOCUMENTO_LOCALIZADO`.
- Recomendação conservadora: para um app de um usuário, sincronizar sob demanda ou poucas vezes por dia; tratar
  429/503 com espera; não repetir em laço depois de E2220.

### B.2 `GET /NFSe/{ChaveAcesso}/Eventos` (ADN)

- O path usa `ChaveAcesso` com maiúsculas: `/NFSe/{ChaveAcesso}/Eventos`.
- **200**: a mesma estrutura `LoteDistribuicaoNSUResponse` (sem `TipoConsulta`):
  `{StatusProcessamento: "DOCUMENTOS_LOCALIZADOS", LoteDFe: [DistribuicaoNSU…], Alertas, Erros, TipoAmbiente,
  VersaoAplicativo, DataHoraProcessamento}`.
- **404**: `NENHUM_DOCUMENTO_LOCALIZADO` com **E2240** (não há documentos para a chave) ou **E2241** (a chave não
  referencia o solicitante).
- **400**: `REJEICAO`, com E2210 a E2214 ou E999.
- Confiança **alta** (Swagger mais manual).
- Observado (bitize, produção): o `LoteDFe` traz, além dos eventos, **a própria NFS-e**, cada item com o seu NSU
  original. Confiança média/baixa. Esta é a forma prática de listar os eventos de uma nota: a Sefin não lista
  (A.2).
- O ADN só tem o que foi compartilhado com ele. O evento recém-registrado na Sefin deve aparecer depois de alguma
  latência, que não está documentada.

### B.3 Existe `GET /NFSe/{chave}` no ADN para contribuinte?

**Não.** A API de contribuintes só tem `/DFe/{NSU}`, `/DFe/PrimeiroNSU/{data}` e `/NFSe/{ChaveAcesso}/Eventos`.
Confiança **alta** (todos os Swaggers de contribuintes, de 03/2026 a 12/2026).
- A API de **municípios** tem só `/DFe/{NSU}` (lote de até 100, NSU "inclusive") e `/NFSe/{ChaveAcesso}/Eventos`.
- Para obter a NFS-e por chave, use a Sefin `GET /nfse/{chaveAcesso}` (nota da Sefin) ou pegue a nota no `LoteDFe`
  de `/NFSe/{chave}/Eventos` (observado pela bitize).

---

## C. Parâmetros municipais (ADN, `/parametrizacao`)

| Ambiente | Base |
|---|---|
| Produção restrita | `https://adn.producaorestrita.nfse.gov.br/parametrizacao` |
| Produção | `https://adn.nfse.gov.br/parametrizacao` |

- O OpenAPI declara `servers: [{url: "/parametrizacao"}]`. Ele exige mTLS (o handshake caiu sem certificado).
- Fontes:
  - `nfsephp/prod-API-NFS-e-ADN-Parametros-Municipais-(v1).json` e `nfsephp/hom-…` (iguais);
  - `opennfse/adn-parametrizacao.openapi.json` (igual ao de produção da nfse-php);
  - página oficial de APIs.
- Confiança **alta** quanto às rotas e aos schemas.
- **Os nomes de campo aqui são camelCase**, exceto em `Aliquota` (que usa PascalCase). Os enums são inteiros.

| Método e rota (relativa à base) | O que retorna | Schema da resposta (200/400/404 usam o mesmo) |
|---|---|---|
| `GET /{codigoMunicipio}/convenio` | parâmetros do convênio | `ResultadoConsultaConfiguracoesConvenio` |
| `GET /{codigoMunicipio}/{codigoServico}/{competencia}/aliquota` | alíquota do ISSQN | `ResultadoConsultaAliquotas` |
| `GET /{codigoMunicipio}/{codigoServico}/historicoaliquotas` | histórico de alíquotas | `ResultadoConsultaAliquotas` |
| `GET /{codigoMunicipio}/{codigoServico}/{competencia}/regimes_especiais` | regimes especiais | `ResultadoConsultaRegimesEspeciais` |
| `GET /{codigoMunicipio}/{competencia}/retencoes` | retenções do município (**não** é por CPF/CNPJ) | `ResultadoConsultaRetencoes` |
| `GET /{codigoMunicipio}/{numeroBeneficio}/{competencia}/beneficio` | um benefício pelo número (**não** é por CPF/CNPJ) | `ResultadoConsultaBeneficio` |
| `POST /{codigoMunicipio}/retencoes/{idManut}`, `/regimes_especiais/{idManut}`, `/beneficiomunicipal/{idManut}` | manutenção pelo município (corpo `ParamPostRequest {tipoAmbiente, paramXmlGZipB64}`) | não é para contribuinte |

**Tipos dos parâmetros de rota**:
- `codigoMunicipio`: int32 (IBGE de 7 dígitos).
- `codigoServico`: string. **O formato não está especificado.** Exemplos de bibliotecas usam o `cTribNac` de
  **6 dígitos** (ex.: `010101`); o `RetencaoMunicipalPorCodigoServico.codigoCompleto` sugere que pode haver
  `cTribNac` mais `cTribMun` (9 dígitos). Confiança **baixa**: teste os dois em restrita.
- `competencia`: está **no path**, não é query string. É `string(date-time)`; formato provável
  `2026-12-01T00:00:00` ou `2026-12-01`, com dois-pontos codificados. Confiança baixa quanto ao formato aceito.

**Campos das respostas**:

```text
ResultadoConsultaConfiguracoesConvenio { mensagem, parametrosConvenio: {
    tipoConvenioDeserializationSetter: 1|2,
    aderenteAmbienteNacional: 0|1|-1,
    aderenteEmissorNacional: 0|1|-1,
    situacaoEmissaoPadraoContribuintesRFB: 0|1|-1,
    aderenteMAN: 0|1|-1,
    permiteAproveitametoDeCreditos: bool } }
ResultadoConsultaAliquotas { mensagem, aliquotas: { "<chave>": [ { Incidencia, Aliq, DtIni, DtFim } ] } }
ResultadoConsultaRegimesEspeciais { mensagem, regimesEspeciais: { "<k1>": { "<k2>": [ { situacao: 1|2|3, dataInicio, dataFim, observacoes } ] } } }
ResultadoConsultaRetencoes { mensagem, retencoes: {
    artigoSexto: { habilitado, historico: [ { dataInicioVigencia, dataFimVigencia } ] },
    retencoesMunicipais: [ { descricao, dataInicioVigencia, dataFimVigencia, tiposRetencao: [0..3],
        servicos: [ { codigoCompleto, historico: [ { dataInicioVigencia, dataFimVigencia } ] } ] } ] } }
ResultadoConsultaBeneficio { mensagem, beneficio: { codigoBeneficio, descricao, dataInicioVigencia, dataFimVigencia,
    tipoBeneficio: 1..4, tipoReducaoBC: 1|2, reducaoPercentualBC, aliquotaDiferenciada, restritoAoMunicipio,
    servicos: [ { codigoServico, dataInicioVigencia, dataFimVigencia } ],
    contribuintes: [ { tipoInscricao: 0..4, inscricao, dataInicioVigencia, dataFimVigencia } ] } }
```

- O typo `permiteAproveitametoDeCreditos` e o nome `tipoConvenioDeserializationSetter` são exatamente assim no
  Swagger.
- As chaves dos dicionários `aliquotas` e `regimesEspeciais` não são documentadas. Provavelmente o código do serviço
  e depois o código do regime (**inferência**).
- Não há exemplos no Swagger. Os erros vêm só em `mensagem` (string); não existe `erros[]`.

**Prazo de cancelamento, prazo de substituição, valor máximo de cancelamento e bloqueios: nenhum aparece em
nenhum schema da parametrização.** Confiança **alta** quanto à ausência na API pública.
- Essas regras existem (Anexo II: E0822 prazo, E0823 valor, E0824 sem tomador, E0820/E0844/E0846 bloqueio, E0827
  tributos recolhidos). São parametrizadas no Painel Municipal e só chegam ao contribuinte como **rejeição** do
  `POST …/eventos`.
- Não encontrei prazo de substituição parametrizado nos anexos lidos.
- Para o app: não dá para mostrar o prazo antes. Dá para traduzir o E0822 numa mensagem que ofereça o evento 101103
  (análise fiscal).

---

## D. APIs "v2" (Ambiente 2 · v1.02)

| URL | O que é | Confiança |
|---|---|---|
| `https://sefin.nfse.gov.br/v2/docs/index` | Sefin Nacional de **Produção** para o leiaute **1.02** (NT 009, releases 1 a 3). Base `https://sefin.nfse.gov.br/v2`. **Mesmas rotas e mesmo contrato JSON** da v1 (o diff dos Swaggers só muda `basePath` e exemplos de data; o Swagger continua com `version: v1`). Aceita só documentos 1.02. | alta (Swagger v2 mais notícia oficial) |
| `https://adn.nfse.gov.br/v2/docs/index.html` | **ADN Recepção** v2 (`POST /DFe`, "Recepciona um lote de Documentos", `servers: /v2`), usada pelos **municípios** para compartilhar documentos. **Não** é a distribuição de contribuintes. | alta/média (spec `opennfse/adn-recepcao-v2.openapi.json`) |

- `adn.nfse.gov.br/v2/contribuintes/…` responde 404 (open-nfse). A distribuição de contribuintes continua só em
  `/contribuintes`, para as duas versões de leiaute.
- **Datas**:
  - a 1.02 entrou em Produção em 08/12/2026 (por volta das 20h; o plano era 07/12);
  - em Produção restrita: release 1 em 20/10, release 2 em 24/11 e release 3 em 07/12;
  - release 4 (Simples Nacional) prevista para 24/12/2026, sem XSD publicado;
  - o Ambiente 1 (v1.01) não tem data de desligamento ("Nota Técnica específica");
  - adequação recomendada até 01/01/2027 (notícia de 04/12, citada pelo open-nfse).
- **Produção restrita não tem `/v2`.** Continua um ambiente só, e ele estaria aceitando **só a 1.02** (alerta 1).
- O XSD 1.02 (`esquemas-xsd-…-20261208`) muda o `TVerNFSe` para `1.02`, a chave de acesso e o `Id` do
  `pedRegEvento`/evento passam a ter partes alfanuméricas, e entram `TCEmitRepres` e outros (resumo do open-nfse).
  Cópia em `api/xsd/20261208_tiposEventos_v1.02.xsd`.
- Também não verificado: se a Sefin v2 devolve, em `GET /nfse/{chave}` ou `/dps/{id}`, notas emitidas na v1, e
  vice-versa. Para eventos de uma nota 1.01, use a Sefin onde a nota foi gerada: a regra E0831 diz "o pedido deve ir
  para o ambiente que gerou a NFS-e".

---

## E. O que continua sem confirmação e como conferir em Produção restrita

Use o certificado do dono, mTLS, `Accept: application/json` e só leitura onde for possível. **Nada em Produção.**

1. **Leiaute aceito em restrita.** Envie uma DPS 1.01 válida a `POST /nfse` e veja se vem E1235. Se vier, o app
   precisa de DPS e `pedRegEvento` 1.02 para qualquer teste em restrita, e da base `/v2` para 1.02 em Produção.
2. **Swaggers com mTLS** (baixe e guarde as versões):
   - `https://sefin.producaorestrita.nfse.gov.br/SefinNacional/swagger/docs/v1`. É inferência pelo caminho que o
     open-nfse usou na v2 (`…/v2//swagger/docs/v1`); se falhar, abra `…/API/SefinNacional/docs/index` e pegue a
     URL do spec no HTML.
   - `https://adn.producaorestrita.nfse.gov.br/contribuintes/swagger/v1/swagger.json` (confirmado pelo yago e pela
     bitize).
   - `https://adn.producaorestrita.nfse.gov.br/parametrizacao/swagger/v1/swagger.json` (inferência pelo padrão do
     ADN).
3. **`/dps/{id}` com 42 ou 45 caracteres**:
   - `HEAD …/dps/{42 zeros}` e `HEAD …/dps/DPS{42 zeros}`: compare 404 com 400/E2400;
   - depois `GET` com o Id de uma DPS real emitida em restrita.
4. **Cancelamento ponta a ponta** (emitir em restrita, depois `POST …/eventos` com e101101):
   - conferir 201 e `eventoXmlGZipB64`;
   - na rejeição, conferir o formato real de `erro` (array ou objeto) e o status (400, 401 ou 422);
   - testar o reenvio do mesmo cancelamento: deve vir E0840 ou E0802; confirmar o código e o HTTP.
5. **`GET …/eventos/101101/1`**: o corpo traz `eventoXmlGZipB64` ou `eventos[].arquivoXml` (duas camadas de
   base64)? E `GET …/eventos` e `…/eventos/101101`: confirmar 404/405.
6. **ADN**:
   - `GET /DFe/0?lote=true`, com e sem `cnpjConsulta` = o CNPJ do certificado: há `REJEICAO` com `Erros` vazio sem o
     parâmetro? Qual o tamanho máximo do lote?
   - `GET /DFe/PrimeiroNSU/2026-12-01T00:00:00` existe em restrita?
   - `GET /NFSe/{chave}/Eventos` da nota cancelada: traz a NFS-e e o evento? Quanto tempo depois do POST?
7. **Parametrização**:
   - `GET /3106200/convenio` (Belo Horizonte);
   - `GET /3106200/010101/2026-12-01T00:00:00/aliquota` e a variante de 9 dígitos;
   - `GET /3106200/2026-12-01/retencoes`;
   - registrar o formato aceito de `codigoServico` e `competencia`, e as chaves dos dicionários.
8. **Limites**: observar se aparece `429`/`Retry-After` ou algum código de consumo indevido. Até aqui não há nada
   oficial.

---

## F. Fontes

**Oficiais**
- Manual dos Contribuintes, APIs do Emissor Público, v1.0 (17/03/2025): `docs/emissor.pdf.txt`.
- Manual dos Contribuintes, APIs do ADN, v1.1 (03/11/2026): `docs/adn.pdf.txt`.
- Anexo II (eventos): `docs/anexo2.xlsx.txt`.
- Página de APIs (atualizada em 08/12/2026 às 22h44): `docs/apis.html`.
- Notícia de 08/12/2026: https://www.gov.br/nfse/pt-br/noticias/releases-1-2-e-3-em-producao

**Swaggers oficiais versionados em repositórios públicos**
- github.com/nfse-nacional/nfse-php, `references/api-specs/{homologation,production}/*.json`:
  - Sefin (Swagger 2.0, prod `basePath /SefinNacional/`, hom `host sefin.producaorestrita…`);
  - ADN Contribuinte;
  - ADN Parâmetros Municipais;
  - ADN Município.
- github.com/bitize/bitmde, `.docs/conhecimento/fontes/nfse-nacional/swagger-*-20261015.json`.
- github.com/yagoS0/api-app-contabilidade, `docs/leiaute-nfse/contratos-eventos-20261124/adn-swagger-original.json`
  (exportado de `https://adn.producaorestrita.nfse.gov.br/contribuintes/swagger/v1/swagger.json`) e
  `sefin-texto-proprietario.json`.
- github.com/OwnerPro-Software/nfsen-php-sdk, `storage/schemes/SefinNacional-swagger.json`.
- github.com/Fm-s/open-nfse, `specs/sefin-nacional-v2.openapi.json`, `specs/adn-contribuinte.openapi.json`
  (Produção, 09/12/2026), `specs/adn-recepcao-v2.openapi.json`, `specs/adn-parametrizacao.openapi.json`.

**Implementações e observações reais**
- bitize/bitmde:
  - `.docs/conhecimento/nfse-nacional-sefin-eventos.md` (POST de eventos observado em produção; `erro` como array;
    201);
  - `.docs/conhecimento/nfse-nacional-adn-distribuicao.md` (lote de 50, NSU exclusive, 404 no fim da fila, sem
    limite em cerca de 120 chamadas, sondagens de 15/10 e 01/11/2026).
- Fm-s/open-nfse:
  - `docs/guide/ambientes.md` (hosts, v2, Produção restrita só com 1.02);
  - `specs/standards-watch.md` (linha 2026-12-09: teste com certificado em restrita, E1235, E2400 em `/dps`,
    `REJEICAO` sem erros);
  - `CHANGELOG.md` (issue #4);
  - `specs/ruleset/transporte.md`;
  - `src/dfe/fetch-by-nsu.ts` (`acceptedStatuses [400, 404]`).
- nfse-nacional/nfse-php:
  - `src/Http/Client/SefinClient.php` l.167–238 (POST e GET de eventos; listagem inexistente);
  - `src/Dto/Http/EventoDto.php` (`arquivoXml` com duas camadas de base64);
  - `CHANGELOG.md` l.74–81.
- Unimake/DFe, `Servicos/NFSe/ConsultarEvento.cs` l.118–215 (1.01: `arquivoXml` com duas camadas de base64;
  1.02: `eventoXmlGZipB64`).
- OpenAC-Net/OpenAC.Net.NFSe.Nacional, `Common/Model/RespostaEnvioEvento.cs` l.46–61 (`eventoXmlGZipB64`;
  `erro` ou `erros`) e `RespostaConsultaDFe.cs` (`LoteDFe`).
- Eficaz-Sistemas/EficazFramework.SPED, `Services/NFSe/Nacional/Eventos.cs` l.11–28, l.227 (campo do pedido; `erro`
  como objeto e `erros` como lista).
- OCA/l10n-brazil, `l10n_br_nfse_nacional/transport/adn_rest.py` l.74–86 (POST do evento e GET com 4 parâmetros).
- nfewizard-org/nfewizard-io, `packages/nfse/src/services/NFSeEventos/NFSeEventosService.ts` (campo do pedido).

**Secundárias (baixa confiança)**
- https://nfe.io/docs/release-notes/2026-12-nfse-nt-009-producao-sefin-adiada/ (homologação já em 1.02).
- https://nfe.io/docs/distribuicao-processamento-e-periodicidade/index.md (tratamento de 429 e espera de 1 h, por
  política própria da nfe.io).
