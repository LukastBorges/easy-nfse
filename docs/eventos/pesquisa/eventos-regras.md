# Eventos da NFS-e: regras oficiais para cancelamento, análise fiscal, substituição e situação da nota

Pesquisa para o easy-nfse (emitente ME/EPP de BH, `tpEmit=1`, certificado A1 do próprio prestador, Sefin Nacional).

**Fontes lidas** (as células foram lidas com openpyxl, com coordenadas, comentários e células mescladas, e não só pelo `.txt`, que descarta células repetidas e vazias):

- **[A2-1.02]** Anexo II v1.02 (08/12/2026): `<rascunho>/docs/anexo2.xlsx`. Planilhas: `TIPO EVENTOS DE NFSe`, `RN EVENTOSxEVENTOS`, `LEIAUTE EVENTO_PED.REG.EVENTO`, `RN_RECEP_PED.REG.EVENTO` (nova na 1.02) e `RN EVENTO_PED.REG.EVENTO`.
- **[A2-1.01]** Anexo II v1.01 (22/01/2026), baixado em `<rascunho>/docs/anexo2v101/anexo2-v101.xlsx`. A diferença estrutural completa está em `<rascunho>/pesquisa/anexo2-diff-v101-v102.txt`.
- **[XSD]** `src/easy_nfse/xsd/{pedRegEvento,evento,tiposEventos,tiposSimples,tiposComplexos,NFSe}_v1.01.xsd`.
- **[EMI]** Manual da API do Emissor Público Nacional, v1.0 de 17/03/2025 (`emissor.pdf.txt`).
- **[ADN]** Manual da API do ADN, v1.1 de 03/11/2026 (`adn.pdf.txt`). Usado só de passagem.
- **[A1]** Anexo I (`anexo1.xlsx`, planilha `RN DPS_NFS-e 1.02`). Usado só para as regras da DPS com `subst`, porque a substituição é feita pela DPS.

**Convenção:**
- Texto entre aspas ou em bloco `>` é **literal**. Erros de digitação da fonte foram mantidos, por exemplo "recepecionar", "indentificação", "assintura" e "paraa".
- **(Interpretação)** marca uma conclusão minha.
- "Linha #N" é o número da coluna `#` da planilha. "rNN" é a linha física do Excel.

---

## 1. Leiaute do pedido de registro de evento (`pedRegEvento`)

### 1.1 Estrutura genérica (XSD `TCPedRegEvt` / `TCInfPedReg`, na ordem)

Namespace: `http://www.sped.fazenda.gov.br/nfse`, `elementFormDefault="qualified"`. A raiz é `pedRegEvento` (pedRegEvento_v1.01.xsd).

| Ordem | Elemento | Ocorr. | Tipo XSD | Restrição exata (XSD) | Anexo II (layout, linha #) |
|---|---|---|---|---|---|
| attr | `pedRegEvento/@versao` | obrig. | `TVerNFSe` | maxLength 4, pattern `1\.00\|1\.01` | #15 "Versão do leiaute do pedido de registro do evento", tam. "1-4V2" |
| 1 | `infPedReg` | 1-1 | `TCInfPedReg` | (grupo) | #16 |
| attr | `infPedReg/@Id` | obrig. | `TSIdPedRegEvt` | maxLength 59, pattern `PRE[0-9]{56}` | #17 (o Anexo escreve `id` minúsculo; o XSD usa **`Id`**) |
| 1.1 | `tpAmb` | 1-1 | `TSTipoAmbiente` | enumeração `1`, `2` ("1 - Produção; 2 - Homologação;") | #18 |
| 1.2 | `verAplic` | 1-1 | `TSVerAplic` | TSString, 1 a 20 caracteres | #19 |
| 1.3 | `dhEvento` | 1-1 | `TSDateTimeUTC` | ver 1.4 | #20 |
| 1.4 | **choice:** `CNPJAutor` \| `CPFAutor` | 1-1 | `TSCNPJ` / `TSCPF` | `[0-9]{14}` / `[0-9]{11}` | #21 e #22 |
| 1.5 | `chNFSe` | 1-1 | `TSChaveNFSe` | `[0-9]{50}` | #23 "Identificador da NFS-e a qual o evento será vinculada." |
| 1.6 | **choice** com um dos grupos `e101101`, `e105102`, `e101103`, `e105104`, `e105105`, `e202201`, `e203202`, `e204203`, `e205204`, `e202205`, `e203206`, `e204207`, `e205208`, `e305101`, `e305102`, `e305103` | 1-1 | `TE…` | (ordem do choice no XSD) | #24 em diante |
| 2 | `ds:Signature` | **0-1 no XSD** | xmldsig | — | #88 "Assinatura do pedido de registro de evento segundo o Padrão XML Digital Signature." (0-1) |

**`CNPJAutor` e `CPFAutor`, texto literal** (Anexo #21/#22 e XSD):

- `CNPJAutor`: "CNPJ do autor do evento (parte interessada ou pessoa que figure na NFS-e. O autor do evento não é o procurador)". Observação: "Em eventos onde o autor é o fisco, o campo deverá ser preenchido com o CNPJ da prefeitura."
- `CPFAutor`: "CPF do autor do evento (parte interessada ou pessoa que figure na NFS-e como prestador, tomador, intermediário. O autor do evento poderá ser o procurador)". Observação: "Em eventos onde o autor é o fisco, este campo não poderá ser preenchido."
- **(Interpretação)** No caso do app (prestador PJ e emitente, `tpEmit=1`), envie `CNPJAutor` com o CNPJ do prestador, que é o mesmo do certificado.

**A assinatura é obrigatória na prática**, apesar de `minOccurs=0` no XSD:
- A regra E0717 diz (literal): "É obrigatória a existência da assinatura do Pedido de Registro de Evento quando for enviado para Web Service."
- Na planilha TIPO EVENTOS, a coluna "ASSINATURA DIGITAL OBRIGATÓRIA NO PEDREGEVT" vale "Sim" para e101101 e e101103.
- **(Interpretação)** Faça como na DPS: assinatura enveloped, `Signature` sem prefixo como irmã de `infPedReg`, e `Reference URI="#PRE..."` apontando para o atributo `Id` de `infPedReg`. Nenhuma fonte descreve o `Reference` explicitamente. A regra E1228 proíbe prefixo de namespace (ver seção 3.1).

### 1.2 Formação do Id do pedido: `"PRE"` + 56 dígitos

- **Anexo II v1.02, layout #17 (literal):** "A formação deste identificador considera o literal "PRE" associado a outras 56 posições numéricas, conforme descrito abaixo: "PRE" + Chave de acesso da NFS-e (50) + Código do evento (6)".
- **RN #19 (E1827), literal:** "Campo identificador do Pedido de Registro de Evento (PRE) inválido. Identificador do PRE difere da concatenação dos campos correspondentes existente no leiaute do PRE. A formação deste identificador considera o literal "PRE" associado a outras 56 posições numéricas, conforme descrito abaixo: "PRE" + Chave de acesso da NFS-e (50) + Código do evento (6)". Mensagem: "Conteúdo do identificador informado no identificador do Pedido de Registro de Evento difere da concatenação dos campos correspondentes."
- **XSD `TSIdPedRegEvt`:** a documentação diz "PRE" + Chave de Acesso NFS-e + Tipo do evento + Número do Pedido de Registro do Evento (nPedRegEvento), mas o **pattern é `PRE[0-9]{56}`** e o maxLength é 59. Logo **não sobra espaço para nPedRegEvento**: 50 + 6 = 56.
- **`nPedRegEvento` não existe** nem no layout v1.01 nem no v1.02 do Anexo II, nem como elemento no XSD. Aparece só na documentação textual de `TSIdPedRegEvt`/`TSIdEvento`, que está desatualizada. **(Interpretação)** É resto de uma versão anterior. Ignore.
- O código do evento entra **sem o "e"** e só com dígitos, porque o pattern é numérico. Exemplo para cancelamento: `PRE` + `<chave 50>` + `101101`.

### 1.3 Grupos específicos (XSD `tiposEventos_v1.01.xsd` e Anexo II)

Todos os `xDesc` são `xs:string` com `whiteSpace preserve` e **enumeração de um único valor**. Conferi os code points: todos em NFC, acentos pré-compostos, arquivo UTF-8 com BOM.

#### `e101101`: Cancelamento de NFS-e (Anexo #24 a #27)

| Ordem | Campo | Ocorr. | Tipo | Valor ou restrição |
|---|---|---|---|---|
| 1 | `xDesc` | 1-1 | enum | **`Cancelamento de NFS-e`** (21 caracteres, **sem acento**) |
| 2 | `cMotivo` | 1-1 | `TSCodJustCanc` | enumeração `1`, `2`, `9`: "1 - Erro na Emissão; 2 - Serviço não Prestado; 9 - Outros;" |
| 3 | `xMotivo` | **1-1 (obrigatório)** | `TSMotivo` | 15 a 255 caracteres (TSString). "Descrição para explicitar o motivo indicado neste evento." |

#### `e101103`: Solicitação de Análise Fiscal para Cancelamento de NFS-e (Anexo #33 a #36)

| Ordem | Campo | Ocorr. | Tipo | Valor ou restrição |
|---|---|---|---|---|
| 1 | `xDesc` | 1-1 | enum | **`Solicitação de Análise Fiscal para Cancelamento de NFS-e`** (56 caracteres; **com acentos**: ç U+00E7, ã U+00E3, á U+00E1) |
| 2 | `cMotivo` | 1-1 | `TSCodJustAnaliseFiscalCanc` | enumeração `1`, `2`, `9`. Anexo: "1 - Erro na Emissão; 2 - Serviço não Prestado; 9 - Outros;". **Contradição:** a documentação do XSD diz "3 - Outros.", mas a enumeração é `9` (vale o `9`). |
| 3 | `xMotivo` | **1-1** | `TSMotivo` | 15 a 255 caracteres |

#### `e105102`: Cancelamento de NFS-e por Substituição (gerado pela Sefin; Anexo #28 a #32)

| Ordem | Campo | Ocorr. | Tipo | Valor ou restrição |
|---|---|---|---|---|
| 1 | `xDesc` | 1-1 | enum | **`Cancelamento de NFS-e por Substituição`** (38 caracteres; ç, ã) |
| 2 | `cMotivo` | 1-1 | `TSCodJustSubst` | **2 dígitos**: `01`, `02`, `03`, `04`, `05`, `99` (literal: "01 - Desenquadramento de NFS-e do Simples Nacional; 02 - Enquadramento de NFS-e no Simples Nacional; 03 - Inclusão Retroativa de Imunidade/Isenção para NFS-e; 04 - Exclusão Retroativa de Imunidade/Isenção para NFS-e; 05 - Rejeição de NFS-e pelo tomador ou pelo intermediário se responsável pelo recolhimento do tributo; 99 - Outros;"). "Obtido do campo da DPS "DPS/infDPS/subst/cMotivo"." |
| 3 | `xMotivo` | 0-1 | `TSMotivo` | 15 a 255 caracteres. "Obtido do campo da DPS "DPS/infDPS/subst/xMotivo"." |
| 4 | `chSubstituta` | 1-1 | `TSChaveNFSe` | "Chave de Acesso da NFS-e substituta." |

O grupo correspondente na DPS (`TCSubstituicao`, tiposComplexos linha 849) tem, em ordem: `chSubstda` (TSChaveNFSe, 1-1), `cMotivo` (TSCodJustSubst, 1-1) e `xMotivo` (TSMotivo, 0-1).

#### Grupos que o app só vai ler

Estes grupos aparecem nos eventos recebidos; o app não os emite:

- `e105104`, Cancelamento Deferido: `xDesc` "Cancelamento de NFS-e Deferido por Análise Fiscal", `CPFAgTrib` (11), `nProcAdm` (0-1, 1 a 30), `cMotivo` (enumeração só `1`: Anexo "1 - Cancelamento de NFS-e Deferido"; XSD "1 - Cancelamento Extemporâneo Deferido") e `xMotivo` (15 a 255).
- `e105105`, Indeferido: os mesmos campos de `e105104`. `cMotivo` aceita `1` ("Cancelamento de NFS-e Indeferido") e `2` ("Cancelamento de NFS-e Indeferido Sem Análise de Mérito").
- `e305101`, Cancelamento por Ofício: `xDesc` "Cancelamento de NFS-e por Ofício", `CPFAgTrib`, `nProcAdm` (1-1; o Anexo diz tamanho 30) e `xProcAdm`.
- `e305102`, Bloqueio: `xDesc` "Bloqueio de NFS-e por Ofício", `CPFAgTrib`, `codEvento` (enumeração `e101101`, `e105102`, `e105104`, `e105105`, `e305101`; aqui **com** o "e") e `xMotivo`.
- `e305103`, Desbloqueio: `xDesc` "Desbloqueio de NFS-e por Ofício", `CPFAgTrib` e `idBloqOfic` (`[0-9]{59}`).
- Manifestações: `e202201`, `e203202`, `e204203` e `e205204` têm só `xDesc`. As rejeições `e202205`, `e203206` e `e204207` têm `cMotivo` (`TSCodMotivoRejeicao`: 1 a 5 e 9) e `xMotivo` (0-1). `e205208` tem `CPFAgTrib`, `idEvManifRej` (59 dígitos) e `xMotivo`.

### 1.4 `dhEvento` e `dhProc` (`TSDateTimeUTC`)

- **XSD (literal):** "Data e Hora, formato UTC (AAAA-MM-DDThh:mm:ssTZD, onde TZD = +hh:mm ou -hh:mm)". O pattern exige:
  - **segundos obrigatórios** e **sem fração**;
  - **sem `Z`**;
  - deslocamento `[-,+]` de `00` a `11` com `:00`, ou `+12:00`. Só horas cheias. O pattern também aceita uma vírgula como sinal, o que é defeito do XSD.
- **Anexo #20 (literal):** "Data e hora do evento no formato AAAA-MM-DDThh:mm:ssTZD (UTC - Universal Coordinated Time, onde TZD pode ser -02:00 (Fernando de Noronha), -03:00 (Brasília) ou -04:00 (Manaus), no horário de verão serão -01:00, -02:00 e -03:00. Ex.: 2010-08-19T13:00:15-03:00."
- **(Interpretação)** Use o mesmo formato do `dhEmi` da DPS (`2026-12-13T10:15:00-03:00`). Pela regra E1843 (seção 3) a data não pode ser futura; a mesma margem de 1 min usada no `dhEmi` é prudente.

### 1.5 Restrições de texto (`TSString`, base de `xMotivo` e `verAplic`)

- Pattern: `[!-ÿ]{1}[ -ÿ]{0,}[!-ÿ]{1}|[!-ÿ]{1}`.
- **(Interpretação, importante para a UI)**
  - Só caracteres de U+0020 a U+00FF (Latin-1).
  - Nada de quebra de linha nem tab.
  - Sem espaço no início ou no fim.
  - Caracteres como "–" (U+2013), aspas curvas “ ” ‘ ’, "€" e emojis **reprovam no XSD**.
  - `xMotivo` aceita de **15 a 255 caracteres** (`TSMotivo`: minLength 15, maxLength 255).

---

## 2. Leiaute do evento devolvido (`evento`/`infEvento`)

XSD `TCEvento` e `TCInfEvento`, na ordem:

| Ordem | Elemento | Ocorr. | Tipo | Observação literal |
|---|---|---|---|---|
| attr | `evento/@versao` | obrig. | `TVerNFSe` (`1.00`\|`1.01`) | Anexo #2 |
| 1 | `infEvento` | 1-1 | | |
| attr | `infEvento/@Id` | obrig. | `TSIdEvento`: maxLength 62, `EVT[0-9]{59}` | Anexo #4: "**"EVT" + id do Pedido de Registo de Evento (56) + Número sequencial do evento (nSeqEvento) (3)**". Observação: "Para a formação do id do Evento, considerar o id do Pedido de Registro de Evento sem o literal "PRE"." |
| 1.1 | `verAplic` | 1-1 | TSVerAplic | v1.02: "Versão do aplicativo que gerou o pedido do evento." (v1.01: "…que gerou o evento.") |
| 1.2 | `ambGer` | 1-1 | `TSAmbGeradorEvt` (1, 2, 3) | "1 - Sistema próprio do município; 2 - Sefin Nacional NFS-e; 3 - ADN NFS-e;" |
| 1.3 | `nSeqEvento` | 1-1 | `TSNum3Dig`: `[0-9]{1}[0-9]{0,2}` | "Para os eventos que ocorrem somente uma vez, como é o caso do cancelamento, o nSeqEvento = 001. Para os eventos que possam existir mais de um evento do mesmo tipo o ambiente gerador deverá numerar de forma sequencial." |
| 1.4 | `dhProc` | 1-1 | TSDateTimeUTC | "Data/Hora do registro do evento." |
| 1.5 | `nDFSe` | 1-1 | `TSNumDFe`: `[0-9]{1,13}` | "Número sequencial do documento gerado por ambiente gerador de DFSe do município." |
| (1.6) | `emitRepres` | 0-1 | — | **Só no Anexo II v1.02** (#10 a #13), **ausente do XSD v1.01**. Contém `indReprentacao` (grafia da fonte; 1 = Representante Legal, 2 = CNPJ Raiz, 3 = Procurador) e o choice `CNPJ`/`CPF` do representante. |
| 1.7 | `pedRegEvento` | 1-1 | `TCPedRegEvt` | **O pedido inteiro vem embutido**, com `@versao`, `infPedReg/@Id`, o grupo `eXXXXXX` e a assinatura do autor, se houver. |
| 2 | `ds:Signature` | **1-1** | | Assinatura do evento pelo ambiente gerador. RN E1630 a E1638: "A assinatura deve ser feita com o certificado digital do município emissor do Evento." Essas RNs **não** são executadas na coluna "Sefin/recepção" (K = X). |

**(Interpretação)** Para descobrir a situação de uma nota:
1. Para cada `evento`, pegue o tipo pelo nome do único filho de `infPedReg` que começa com `e` (ou pelos 6 dígitos em `Id[53:59]`, ou seja, `PRE` + 50 dígitos + código).
2. Pegue a data em `infEvento/dhProc`. No cancelamento por substituição, a substituta está em `e105102/chSubstituta`.
3. O leitor não deve validar estritamente contra o XSD v1.01, porque o `emitRepres` da 1.02 pode aparecer.

**Endpoints (EMI 1.5.2, literal):**
- `POST /nfse/{chaveAcesso}/eventos`
- `GET /nfse/{chaveAcesso}/eventos`
- `GET /nfse/{chaveAcesso}/eventos/{tipoEvento}`
- `GET /nfse/{chaveAcesso}/eventos/{tipoEvento}/{numSeqEvento}`: "caso contrário o número sequencial deve ser igual a 1"

O ADN também expõe `GET /NFSe/{ChaveAcesso}/Eventos` e `GET /DFe/{NSU}`, este último com os erros E2210 a E2247.

---

## 3. Regras de validação

**Colunas da planilha `RN EVENTO_PED.REG.EVENTO`** (cabeçalho literal):
- **K** = "EMISSORES PÚBLICOS NACIONAIS NFS-e (SEFIN, WEB, APP): RNs EXECUTADAS NA RECEPÇÃO DE PEDREGEVT EVIADOS PELOS EMITENTES (V), RNs EXECUTADAS NA GERAÇÃO DAS INFORMAÇÕES DE EVENTOS PELOS EMISSORES PÚBLICOS NACIONAIS (V) E RNs NÃO EXECUTADAS (X)". **Esta é a coluna que vale para o app.**
- **L** = a mesma coisa para cStat = 102 (decisão judicial).
- **M** = ADN, eventos compartilhados pelos municípios.
- **N** = ADN com cStat 102.

**Nível** (literal): "Nível 1 - Regras de negócio para consistência do Leiaute NFS-e Nível 2 - Regras de Negócio gerais para todos os municípios aderentes ao SN NFS-e Nível 3 - Regras de Negócio específicas conforme legislação municipal do município parametrizada no SN NFS-e". **Nível 3 = depende de parametrização municipal.**

Todas as regras abaixo têm "APLIC. = Obrig." e "EFEITO = Rej.".

### 3.1 Recepção (planilha `RN_RECEP_PED.REG.EVENTO`, nova na v1.02)

As mensagens são literais. Estas regras valem para todo pedido.

| # | Regra | Código | Mensagem |
|---|---|---|---|
| 2 | "Certificado de Transmissor Inválido: - Certificado de Transmissor inexistente na mensagem - Versão difere "3" - Se informado o Basic Constraint deve ser true (não pode ser Certificado de AC) - KeyUsage não define "Autenticação Cliente"" | E1200 | "Certificado de Transmissão Inválido" |
| 3 | Validade do certificado | E1203 | "Certificado de Transmissão expirado" |
| 4 | Cadeia de certificação | E1205 | "Certificado de Transmissão - Erro Cadeira de Certificação" |
| 5 | LCR | E1206 | "Certificado de Transmissão - Erro de acesso a LCR" |
| 6 | Revogado | E1207 | "Certificado de Transmissão revogado" |
| 7 | Raiz difere da ICP-Brasil | E1208 | "Certificado de Transmissão difere da ICP - Brasil" |
| 8 | "Falta a extensão de CNPJ ou CPF no Certificado (OtherName - OID=2.16.76.1.3.3)" | E1209 | "Certificado de Transmissão sem CNPJ ou CPF." |
| 10 | "Falha na descompactado da base 64." | E1225 | "Falha na decodificação da base 64 da área de dados" |
| 11 | Estrutura mal formada | E1226 | "Estrutura descompactada mal formada." |
| 13 | Tipo de DF-e | E1242 | "Tipo DF-e não tratado pelo Sistema Nacional NFS-e." |
| 14 | — | E1228 | "Uso de prefixo de namespace não permitido na área de dados descompactada." |
| 15 | — | E1229 | "XML não está utilizando codificação UTF8." |
| 16 | — | E1235 | "Falha no esquema XML do DF-e." |

**(Interpretação)** "Descompactado da base 64" indica o mesmo transporte da DPS (XML compactado com GZip e codificado em Base64 num JSON). **O nome do campo JSON do pedido não aparece em nenhuma fonte lida** (ver Dúvidas).

### 3.2 Parte genérica (`RN EVENTO_PED.REG.EVENTO`)

Colunas K/L/M/N como explicado acima.

| # (rNN) | Campo | Regra (literal) | Código | Mensagem (literal) | Nível | K/L/M/N |
|---|---|---|---|---|---|---|
| 2 (r5) | evento/versao | "O prazo de aceitação da versão do leiaute do DF-e ultrapassado." | E1260 | "O prazo de aceitação da versão do leiaute do DF-e expirou." | 1 | V/V/V/V |
| 4 (r7) | infEvento/id | (formação EVT, ver seção 2) | E1802 | "Conteúdo do identificador informado no identificador do evento difere da concatenação dos campos correspondentes." | 1 | V/V/V/V |
| 6 (r9) | infEvento/id | "O id do evento gerado já existe no ADN." | E0802 | "Já existe um documento fiscal eletrônico identificado com este id no Sistema Nacional NFS-e." | 1 | V/V/X/X |
| 10 (r13) | dhProc | "A data/hora do registro do evento deve ser anterior à data/hora do processamento do documento pelo Sistema Nacional NFS-e." | E1278 | "A data e hora do processamento (geração) do DF-e deve ser anterior ou igual à data da recepção pelo Sistema Nacional NFS-e." | 1 | V/V/V/V |
| 17 (r20) | pedRegEvento/versao | "Prazo de aceitação da versão do leiaute do pedido de registro de evento ultrapassado." | E1825 | "Prazo de aceitação da versão do leiaute do pedido de registro de evento expirou." | 1 | V/V/V/V |
| 19 (r22) | infPedReg/id | (formação PRE, ver 1.2) | **E1827** | "Conteúdo do identificador informado no identificador do Pedido de Registro de Evento difere da concatenação dos campos correspondentes." | 1 | V/V/V/V |
| 21 (r24) | tpAmb | "Tipo do ambiente informado difere do ambiente utilizado." | **E1845** | "Ambiente informado diverge do ambiente de recebimento para o qual o emitente está enviando o evento." | 1 | V/V/V/V |
| 23 (r26) | dhEvento | "A data de emissão do pedido do registro do evento não pode ser posterior à data de recebimento do lote em que o Evento está sendo recebido pelo Sistema Nacional NFS-e." | **E1843** | "A data de emissão do pedido do registro do evento não pode ser posterior à data de recebimento pelo Sistema Nacional NFS-e." | 1 | **X**/V/V/V |
| 24 (r27) | CNPJAutor | "Se o autor do pedido de registro de evento for identificado por um CNPJ este deve corresponder ao mesmo CNPJ do certificado digital da assinatura, se informada no pedido. Verificar apenas o CNPJ base." | **E0812** | "O CNPJ do autor do pedido de registro de evento não corresponde à base do CNPJ informada no certificado digital da assinatura do pedido." | 1 | V/V/V/V |
| 25 (r28) | CNPJAutor | "O CNPJ autor identificado no pedido de registro de evento deve corresponder ao CNPJ conforme o "AUTOR DO PEDIDO DE REGISTRO DE EVENTO" da planilha "Tipo Eventos"." | **E0813** | "O CNPJ autor informado no pedido de registro de evento não corresponde ao "AUTOR DO PEDIDO DE REGISTRO DE EVENTO" indicado na planilha "Tipo Eventos"." | 1 | V/V/V/V |
| 26 (r29) | CPFAutor | (o mesmo para CPF, sem a ressalva do "CNPJ base") | E0815 | "O CPF do autor do pedido de registro de evento não corresponde ao CPF informado no certificado digital da assinatura do pedido." | 1 | V/V/V/V |
| 27 (r30) | CPFAutor | (o mesmo, planilha "Tipo Eventos") | E0816 | "O CPF autor informado no pedido de registro de evento não corresponde ao "AUTOR DO PEDIDO DE REGISTRO DE EVENTO" indicado na planilha "Tipo Eventos"." | 1 | V/V/V/V |
| 28 (r31) | chNFSe | "A NFS-e indicada não existe no ADN NFS-e." | **E1831** | "O pedido de registro de evento não pode ser validado pois a NFS-e indicada não existe no Ambiente de Dados Nacional NFS-e." | 1 | V/V/V/V |
| 29 (r32) | chNFSe | "Não é permitido realizar o evento de NFS-e, para a chave de NFS-e indicada neste pedido de registro de evento, pois, o emitente da nota possui um registro de bloqueio parametrizado e vigente para o evento pretendido, conforme parametrização do município emissor da NFS-e." | **E0820** (nova na 1.02) | (igual à regra) | **3** | V/V/X/X |
| 30 (r33) | chNFSe | "Não pode ocorrer cancelamento de NFS-e fora do prazo limite para o cancelamento da NFS-e, conforme parametrização do município emissor da NFS-e." | **E0822** | "O prazo para o cancelamento da NFS-e expirou, conforme parametrização do município emissor da NFS-e." | **3** | V/V/X/X |
| 31 (r34) | chNFSe | "Não pode ocorrer cancelamento de NFS-e acima de valor permitido pelo município emissor da NFS-e, conforme parametrização do município emissor da NFS-e." | **E0823** | "Valor da NFS-e a ser cancelada acima do permitido, conforme parametrização do município emissor da NFS-e." | **3** | V/V/X/X |
| 32 (r35) | chNFSe | "Não pode ocorrer o cancelamento de NFS-e que não esteja identificado o tomador de serviço para NFS-e emitidas por prestador de serviço (tpEmit = 1), conforme parametrização do município emissor da NFS-e." | **E0824** | "NFS-e sem indentificação do tomador do serviço e emitida pelo prestador de serviço não pode ser cancelada, conforme parametrização do município emissor da NFS-e." | **3** | V/V/X/X |
| 33 (r36) | chNFSe | "Não é permitido realizar um Evento de Cancelamento para NFS-e que possua Evento de Tributos Recolhidos vinculado, conforme parametrização do município de incidência do ISSQN da NFS-e." | **E0827** | (igual à regra) | **3** (parametrização do município **de incidência**) | V/V/X/X |
| 34 (r37) | chNFSe | "O pedido de registro deste evento de NFS-e deve ser enviado para o ambiente que gerou a NFS-e referenciada no pedido." | **E0831** | (igual à regra) | 1 | V/V/V/V |
| 35 (r38) | chNFSe | manifestação única por não emitente | E1833 | "Somente é permitido um único evento do tipo Manifestação de NFS-e (Confirmação e Rejeição), por não emitente da NFS-e indicada no evento." | 1 | V/V/V/V |
| 36 (r39) | chNFSe | anulação única | E1835 | (fora do escopo) | 1 | |

Regras que valem só para o ADN ou para o compartilhamento por município (K = X), irrelevantes para o app:
- E1805 ("Já existe um Evento com este identificador no ADN NFS-e.")
- E1274 (`ambGer`)
- E1818 (manifestações não podem ser compartilhadas por município). Mensagem v1.02: "…Estes eventos devem ser emitidos pelos não emitentes da NFS-e diretamente no ADN NFS-e." Na v1.01 dizia "…diretamente no SEFIN NFS-e.".

**(Interpretação)**
- As regras E0822, E0823 e E0824 falam em "cancelamento". Pela posição (campo `chNFSe`, genérico), valem para o pedido de cancelamento **e101101**. A planilha não diz explicitamente se valem para e101103.
- O desenho do sistema sugere que não valem: a análise fiscal é justamente o caminho quando o cancelamento direto é recusado. Não há regra de prazo própria para e101103.
- A substituição tem regras próprias de prazo e tomador na DPS (seção 3.5).

### 3.3 Assinatura do pedido (`evento/pedRegEvento/Signature`)

Coluna K = V em todas as regras abaixo. Na v1.01 os códigos eram E1980 a E1991 (ver seção 8).

| # | Regra (literal) | Código | Mensagem |
|---|---|---|---|
| 107 | "A assinatura do Pedido de Registro de Evento deve ser válida." | E0714 | "Arquivo enviado com erro na assinatura." |
| 108 | "Certificado Digital da assintura inválido: - Validade do Certificado (data início e data fim); - Verifica a Cadeia de Certificação; - Certificado do Transmissor revogado; - LCR indisponível ou inválida." | E0715 | "Certificado Digital da assinatura inválido." |
| 109 | "…- Versão diferente de 3; - Se informado, Basic Constraint deve ser true (não pode ser Certificado de AC); - KeyUsage não define 'Assinatura Digital' e 'Não Recusa'; - Falta a extensão de CNPJ (OtherName - OID=2.16.76.1.3.3) ou CPF (OtherName - OID=2.16.76.1.3.1); - Certificado Raiz difere da 'ICP-Brasil'." | E0716 | "Certificado Digital fora do padrão estabelecido." |
| 110 | "É obrigatória a existência da assinatura do Pedido de Registro de Evento quando for enviado para Web Service." | E0717 | "A assinatura é obrigatória quando for enviado para o Web Service." |
| 111 | Representação, caso PJ (texto completo abaixo) | E0812 | "O CNPJ do autor do pedido de registro de evento não corresponde à base do CNPJ informada no certificado digital da assinatura do pedido." |
| 112 | Representação, caso PF | E0815 | "O CPF do autor do pedido de registro de evento não corresponde ao CPF informado no certificado digital da assinatura do pedido." |

Texto literal da regra #111 (E0812):

> A assinatura deve ser feita com o certificado digital do autor do pedido de registro de evento ou, quando for diferente, deve existir uma representação válida de acordo com as regras e situações abaixo: Regras: a) Validar CNPJ BASE - Uma matriz pode representar uma filial e vice-versa. A validação ocorre pela comparação do CNPJ base (8 primeiras posições). Sendo igual, a representação é válida; b) Validar ENQUADRAMENTO NO MEI (autor do pedido de registro de evento for PJ) - Sendo uma PF quem assina o pedido de registro de evento e sendo o autor do pedido de registro de evento uma PJ enquadrada como MEI (validação no sistema do Simples Nacional), com o mesmo CPF da assinatura, a representação é válida; c) Validar PROCURAÇÃO - Sendo o assinador do pedido de registro de evento uma PF ou uma PJ, se existir uma representação ativa no sistema de procurações para o autor informado, a representação é válida; d)Validar REPRESENTANTE LEGAL do CNPJ - Sendo o autor do pedido de registro de evento uma PJ, ao obter do sistema CNPJ o CPF do responsável da empresa (seja para matriz ou filial) e o assinador do pedido de registro de evento for uma PF com CPF igual ao do responsável, a representação é válida. Situações: A validação ocorre respeitando a ordem de verificação aplicada nos cenários abaixo (sendo válida, não é necessário verificar as demais): 1) PJ (assinatura) representando outra PJ (Autor do pedido do registro de evento) A-Validar CNPJ BASE B-Validar PROCURAÇÃO 2) PJ (assinatura)representando uma PF (Autor do pedido do registro de evento) A-Validar PROCURAÇÃO

A regra #112 (E0815) tem as mesmas regras a) a d). As situações dela são: "1) PF (assinatura) representando uma PJ (Autor do pedido do registro de evento) A-Validar ENQUADRAMENTO NO MEI (Autor do pedido do registro de evento for PJ) B-Validar REPRESENTANTE LEGAL do CNPJ C-Validar PROCURAÇÃO 2)PF (assinatura) representando outra PF(Autor do pedido do registro de evento) A-Validar PROCURAÇÃO".

**(Interpretação)**
- Com o certificado A1 e-CNPJ do próprio prestador e `CNPJAutor` igual ao CNPJ do prestador, a validação passa na regra a), a do CNPJ base.
- Um certificado de outro CNPJ do mesmo grupo (matriz ou filial) também passaria.
- A conexão mTLS também é validada (E1200 a E1209). Na v1.01 havia a regra E1991: "A assinatura deve ser feita com o certificado digital do emitente do Pedido de Registro de Evento." A v1.02 relaxou essa exigência para as regras de representação.

### 3.4 Regras por grupo específico

| # (rNN) | Grupo | Regra (literal) | Código | Mensagem (literal) | Nível | K/L/M/N |
|---|---|---|---|---|---|---|
| 37 (r40) | e101101 | "O Sistema Nacional NFS-e deve responder à recepção do EVENTO DE CANCELAMENTO NFS-e, conforme indicado nas linhas da respectiva coluna deste evento na planilha "RN EVENTOSxEVENTOS - Sistema Nacional NFS-e"." | **E0840** | "O Sistema Nacional NFS-e não pode recepecionar o EVENTO DE CANCELAMENTO DE NFS-e pois, o evento de <nome_evento_vinculado_a_NFS-e> já está vinculado à NFS-e indicada no evento enviado, impedindo sua recepção." | 1 | V/V/V/V |
| 38 (r41) | e101101 | "Não é permitido o cancelamento a NFS-e referida no Pedido de Registro de Evento de NFS-e (chNFSe) pois, o Evento de Cancelamento de NFS-e de está contido em um registro de bloqueio ativo na parametrização do município emissor da NFS-e referida, e a data de competência desta NFS-e está compreendida na data de vigência do registro de bloqueio ativo." | **E0844** (nova na 1.02) | "Não é permitido o cancelamento desta NFS-e, pois há um bloqueio do Evento de Cancelamento de NFS-e ativo, definido pelo município emissor da NFS-e, que abrange o período de competência da nota." | 1 (descrita como "parametrização" do município) | V/V/X/X |
| 39 a 41 | e101101/xDesc, cMotivo, xMotivo | "-" (sem regra além do XSD) | | | | |
| 42 (r45) | e105102 | "…responder à recepção do EVENTO DE CANCELAMENTO DE NFS-e POR SUBSTITUIÇÃO, conforme indicado nas linhas da respectiva coluna…" | **E0845** | "O Sistema Nacional NFS-e não pode recepecionar o EVENTO DE CANCELAMENTO DE NFS-e POR SUBSTITUIÇÃO pois, o evento de <nome_evento_vinculado_a_NFS-e> já está vinculado à NFS-e indicada no evento enviado, impedindo sua recepção." | 1 | V/V/V/V |
| 43 (r46) | e105102 | "Não é permitido cancelar a NFS-e referida (chNFSe) no Pedido de Registro de Evento de NFS-e, pois existe um Bloqueio de Evento de Cancelamento de NFS-e por substituição registrada e vigente para o contribuinte na parametrização do Município emissor da NFS-e." | **E0846** (nova na 1.02) | (igual à regra) | 1 | V/V/V/V |
| 44 a 47 | e105102/xDesc, cMotivo, xMotivo, chSubstituta | "-" | | | | |
| 48 (r51) | e101103 | "…responder à recepção do EVENTO DE SOLICITAÇÃO DE ANÁLISE FISCAL PARA CANCELAMENTO DE NFS-e, conforme indicado nas linhas da respectiva coluna…" | **E0848** | "O Sistema Nacional NFS-e não pode recepecionar o EVENTO DE SOLICITAÇÃO DE ANÁLISE FISCAL PARA CANCELAMENTO DE NFS-e pois, o evento de <nome_evento_vinculado_a_NFS-e> já está vinculado à NFS-e indicada no evento enviado, impedindo sua recepção." | 1 | V/V/V/V |
| 49 a 51 | e101103/xDesc, cMotivo, xMotivo | "-" | | | | |
| 52 (r55) | e105104 | "Não é permitida a recepção do deferimento … sem que haja um Evento de Solicitação de Análise Fiscal para Cancelamento de NFS-e, que esteja pendente de deferimento ou indeferimento." | E0853 | "…pois não existe um EVENTO DE SOLICITAÇÃO DE ANÁLISE FISCAL PARA CANCELAMENTO DE NFS-e pendente para deferimento ou indeferimento." | 1 | |
| 59 (r62) | e105105 | (o mesmo, para o indeferimento) | E0856 | (análoga) | 1 | V/-/V/- |

**Não há regra específica de `xMotivo` para e101101 e e101103**, porque o XSD já o torna obrigatório. A regra "cMotivo 9 exige xMotivo" só existe nas rejeições de manifestação (E1944, E1949 e E1954: "A descrição do motivo é obrigatória caso o tipo do motivo seja "9 - Outros".").

### 3.5 Substituição: regras da DPS com `subst` (Anexo I, planilha `RN DPS_NFS-e 1.02`)

O evento e105102 é gerado pela própria Sefin (EMI 1.3.2, literal):

> Um caso à parte ocorre quando a DPS enviada contém uma chave de acesso de uma NFS-e já gerada pelo sistema para ser substituída. A API verifica a existência desta NFS-e e, encontrada, o sistema realiza os mesmos procedimentos descritos anteriormente para validação da DPS e gera um Evento de Cancelamento de NFS-e por Substituição. Este evento é vinculado à NFS-e original, cancelando-a. É gerada a NFS-e substituta e retornado ao solicitante o arquivo XML da NFS-e gerada com a DPS enviada.

Por isso, as rejeições relevantes da substituição vêm do Anexo I. A coluna K desse anexo é "RNs EXECUTADAS NA RECEPÇÃO DE DPS EVIADAS PELO EMITENTE PRESTADOR"; todas as linhas abaixo têm K = V.

| # | Regra (literal, resumida quando longa) | Código | Mensagem (literal) | Nível |
|---|---|---|---|---|
| 180 | "Chave de NFS-e a ser substituída é inválida. 1 - Verificar DV da chave de NFS-e a ser substituída informada nesta DPS; 2 - Verificar a correspondência exata dos campos (Cód.Mun. / Tipo de Inscrição / Inscrição) da chave de NFS-e a ser substituída informada e o id desta DPS;" | E0042 | "Chave de NFS-e a ser substituída é inválida." | 1 |
| 181 | "NFS-e inexistente." | E0044 | "NFS-e não existe na base de dados do autorizador de NFS-e nacional. Informe uma chave de NFS-e existente." | 1 |
| 182 | "NFS-e cancelada não pode ser substituída." | E0046 | "Uma NFS-e cancelada não pode ser substituída. Informe uma chave de NFS-e não cancelada anteriormente." | 1 |
| 183 | "Não poderá ocorrer a substituição de NFS-e fora do prazo permitido, conforme parametrização do município emissor da NFS-e, exceto quando a justificativa para substituição de NFS-e for Desenquadramento ou Enquadramento de NFS-e no Simples Nacional (cMotivo = 1 ou 2)." | E0050 | "Uma NFS-e não pode ser substituída fora do prazo estabelecido pelo município emissor da NFS-e." | 3 |
| 184 | "Não poderá ocorrer a substituição de NFS-e que não contenha identificação do tomador, conforme parametrização do município emissor da NFS-e." | E0056 | "NFS-e não pode ser substituída pois não possui identificação do tomador." | 3 |
| 185 | "Não poderá ocorrer a substituição de NFS-e com alteração da identificação do não emitente, conforme parametrização do município emissor da NFS-e." | E0058 | (igual à regra) | 3 |
| 190 | "Os campos data de competência (dCompet), identificação do Tomador (se identificado na DPS da nota original (CPF/CNPJ/NIF)) e valor do serviço (vServ), não podem ser alterados quando a opção do simples nacional for: 1) ME/EPP (opSimpNac = 3) na nota original e a opção do simples nacional continuar como ME/EPP (opSimpNac = 3) ou mudar para MEI (opSimpNac = 2), na data de competência da nota substituta;" | **E0063** | (igual à regra, terminando em ponto) | 2 |
| 191 | (ME/EPP que passa a Não Optante: `dCompet`, `cTribNac`, `cTribMun` e `cLocPrestacao` não podem mudar) | E0064 | | 2 |
| 192 | "Não poderá ocorrer a substituição de NFS-e que tenha sido gerada em ambientes geradores difentes." | E0065 | "Não é possível substituição da NFS-e que tenha sido gerada em ambientes geradores diferentes." | 1 |
| 193 | bloqueio ativo do e105102 na competência | E0066 | "Não é permitido cancelar esta NFS-e por substituição, pois há um bloqueio do Evento de Cancelamento de NFS-e ativo para este evento, definido pelo município emissor da NFS-e, que abrange o período de competência da nota." | 1 (K/L/M vazios; N/O/P = V) |
| 194 | análise fiscal pendente | E0068 | "Não é possível a substituição desta NFS-e pois a mesma possui registro de Evento de Solicitação de Análise Fiscal para Cancelamento de NFS-e aguardando resposta. Para mais informações, consultar a Administração Tributária Municipal do município emissor da NFS-e." | 1 |
| 195 | "Não poderá ocorrer a substituição de NFS-e que tenha registro de Evento de Manifestação de Confirmação da NFS-e." | **E0070** | "Não é possível a substituição desta NFS-e pois já ocorreu uma manifestação de confirmação de serviço. Para mais informações, consultar a Administração Tributária Municipal do município emissor da NFS-e." | 2 |
| 196 | "…Manifestação de Confirmação Tácita da NFS-e." | **E0072** | "Não é possível a substituição desta NFS-e pois já ocorreu uma manifestação tácita da NFS-e. Para mais informações, consultar a Administração Tributária Municipal do município emissor da NFS-e." | 2 |
| 197 | tributos recolhidos (município de incidência) | E0074 | "Não é permitido realizar a substituição para NFS-e que possua Evento de Tributos Recolhidos vinculado, conforme parametrização do município de incidência do ISSQN. Para mais informações, consultar a Administração Tributária Municipal do município emissor da NFS-e." Observação: "Aguarda para Implementar no Contexto do MAN." | 3 |
| 198 | bloqueio de ofício vigente para e105102 | E0076 | (igual à regra) | 1 |
| 202 | "Quando o campo cMotivo = 99, o campo xMotivo deve informado obrigatoriamente." | E0078 | (igual à regra) | 1 |

Observação do Anexo I no campo `chSubstda` (literal):

> O município conveniado ao Sistema Nacional NFS-e deverá parametrizar o prazo máximo permitido para que o emitente da NFS-e possa substituir uma NFS-e que o município tenha gerado. Prazo máximo parametrizável é 2 anos. O município conveniado ao Sistema Nacional NFS-e deverá parametrizar se impede ou não a substituição de nota caso a nota Substuída não tenha as informações do NI do tomador …

**(Interpretação, caso real do dono: ME/EPP, opSimpNac=3)**
- Pela regra E0063, a substituta **não pode mudar `dCompet`, a identificação do tomador nem `vServ`** enquanto a empresa continuar ME/EPP.
- A substituição serve, portanto, para corrigir outros campos (descrição, NBS, comExt etc.), **não o valor nem a competência**.
- Para corrigir valor ou competência, o caminho é cancelar e emitir de novo.

---

## 4. Matriz `RN EVENTOSxEVENTOS`

**Estrutura lida célula a célula:**
- **Linhas:** eventos **pré-existentes** (rótulo em B4: "EVENTOS DE NFS-e PRÉ-EXISTENTES NO SISTEMA AUTORIZADOR E RELACIONADOS À NFS-e").
- **Colunas:** eventos **recebidos** (E2, literal: "AO RECEBER OS POSSÍVEIS PEDIDOS DE REGISTROS DOS EVENTOS ABAIXO, O SISTEMA NACIONAL NFS-e PODE ACEITAR OU REJEITAR O PEDIDO DE REGISTRO DE EVENTO RECEBIDO OU EVENTO COMPARTILHADO, CONFORME INDICADO PELOS SINAIS V (Permitir) OU X (Não é Permitido), RESPECTIVAMENTE").
- **Legenda:** **V = permitido; X = não permitido.**
- **"X/V"** não está na legenda geral. Cada célula X/V tem um **comentário** que explica a condição; os comentários estão transcritos abaixo da tabela.

**Cabeçalhos das colunas** (linha 3; colunas S a AB têm subcabeçalho na linha 4):
- E = "Cancelamento de NFS-e" (**e101101**)
- F = "Cancelamento de NFS-e por Substituição" (**e105102**)
- G = "Solicitação de Análise Fiscal para Cancelamento de NFS-e" (**e101103**)
- H = "Cancelamento de NFS-e Deferido por Análise Fiscal"
- I = "…Indeferido…"
- J, K, L = Confirmação do Prestador, do Tomador e do Intermediário
- M = Confirmação Tácita
- N, O, P = Rejeição do Prestador, do Tomador e do Intermediário
- Q = Anulação da Rejeição
- R = Cancelamento por Ofício
- S a W = "Bloqueio de NFS-e por Ofício (É permitido SOMENTE para eventos que ainda não tenham sido bloqueados ou que já foram desbloqueados)" × {Cancelamento, Subst., Deferido, Indeferido, Ofício}
- X a AB = "Desbloqueio de NFS-e por Ofício (É permitido SOMENTE se houver um bloqueio pendente e se o desbloqueio corresponder exatamente ao identificador do bloqueio)" × as mesmas 5 colunas

### 4.1 Tabela

Colunas exatas lidas: **E** (e101101), **F** (e105102), **G** (e101103); H, I e R para contexto.

| Linha Excel | # | Evento pré-existente (literal) | **E: e101101** | **F: e105102** | **G: e101103** | H: Deferido | I: Indeferido | R: Ofício |
|---|---|---|---|---|---|---|---|---|
| r5 | 1 | NENHUM EVENTO PRÉ-EXISTENTE | **V** | **V** | **V** | X | X | V |
| r6 | 2 | Cancelamento de NFS-e | X | X | X | X | X | X |
| r7 | 3 | Cancelamento de NFS-e por Substituição | X | X | X | X | X | X |
| r8 | 4 | Solicitação de Análise Fiscal para Cancelamento de NFS-e (pendente) | X | X | X | V | V | X |
| r9 | 5 | Cancelamento de NFS-e Deferido por Análise Fiscal | X | X | X | X | X | X |
| r10 | 6 | Cancelamento de NFS-e Indeferido por Análise Fiscal | **X** | **X** | **X** | X | X | V |
| r11 | 7 | Manifestação - Confirmação do Prestador | X | V | X | V | V | V |
| r12 | 8 | Manifestação - Confirmação do Tomador | X | V | X | V | V | V |
| r13 | 9 | Manifestação - Confirmação do Intermediário | X | V | X | V | V | V |
| r14 | 10 | Manifestação - Confirmação Tácita | X | V | **V** | V | V | V |
| r15 | 11 | Manifestação - Rejeição do Prestador | V | V | V | V | V | V |
| r16 | 12 | Manifestação - Rejeição do Tomador | V | V | V | V | V | V |
| r17 | 13 | Manifestação - Rejeição do Intermediário | V | V | V | V | V | V |
| r18 | 14 | Manifestação - Anulação Rejeição | **X** | V | V | V | V | V |
| r19 | 15 | Cancelamento de NFS-e por Ofício | X | X | X | X | X | X |
| r20 | 16 | Bloqueio por Ofício para: Ev. de Cancelamento de NFS-e | **X/V** | V | V | V | V | V |
| r21 | 17 | Bloqueio para: Ev. de Cancelamento por Substituição | V | **X/V** | V | V | V | V |
| r22 | 18 | Bloqueio para: Ev. Deferido | V | V | V | X/V | V | V |
| r23 | 19 | Bloqueio para: Ev. Indeferido | V | V | V | V | X/V | V |
| r24 | 20 | Bloqueio para: Ev. Ofício | V | V | V | V | V | X/V |
| r25 a r29 | 21 a 25 | Desbloqueio de Ofício de (qualquer um dos 5) | V | V | V | V | V | V |

**Comentários literais das células X/V nas colunas E, F e G:**
- E20, F21, H22, I23 e R24: "X: Se não houver um desbloqueio para este evento; V: Se houver um desbloqueio para este evento;"
- C20 (rótulo "Bloqueio…"): "Depende do motivo".
- Nas colunas de manifestação (J a Q), as células X/V têm comentários como "X: Se o tomador for o emitente; V: Se o tomador for o não emitente;". Exemplo: na linha r11, uma confirmação do tomador depois da confirmação do prestador só é aceita se o tomador não for o emitente.
- Nas colunas S a W ("Bloqueio" recebido): "V: Se NFS-e identificada no Bloqueio que está chegando, já possuir um bloqueio anterior para o mesmo tipo de evento COM o respectivo desbloqueio; X: … SEM o respectivo desbloqueio;"

**Leitura para o app (interpretação):**
- **e101101 (cancelar)** só é aceito se:
  - não houver nenhum evento; ou
  - os eventos existentes forem só rejeições de manifestação (do prestador, tomador ou intermediário), bloqueios de outros tipos ou desbloqueios.
- **Bloqueiam** o cancelamento:
  - qualquer cancelamento anterior;
  - análise fiscal pendente, deferida ou **indeferida**;
  - qualquer **confirmação**, inclusive tácita;
  - a **anulação de rejeição**;
  - um bloqueio de cancelamento sem o desbloqueio.
  - O erro é E0840, com o nome do evento existente na mensagem.
- **e101103 (análise fiscal)** é aceito quando não há evento, depois de confirmação **tácita**, depois de rejeições e depois de anulação. **Não** é aceito depois de confirmação expressa (do prestador, tomador ou intermediário), nem depois de outra análise (pendente, deferida ou indeferida) ou cancelamento. O erro é E0848.
- **e105102 (substituição)**, pela matriz, é aceito também depois de confirmações e da tácita (coluna F = V). **Isso contradiz o Anexo I**, regras E0070 e E0072 (seção 7). Depois do indeferimento, a matriz diz X, mas o Anexo I não tem um código de rejeição específico da DPS para esse caso.
- **Indeferimento** (linha r10): a matriz proíbe novo cancelamento, nova análise **e** substituição. A nota fica válida "para sempre", salvo cancelamento por ofício (R = V).

### 4.2 Mudança v1.01 → v1.02 na matriz

Só mudaram 6 células: **H11, I11, H12, I12, H13 e I13**, de X para V. Ou seja, na v1.02 o município pode deferir ou indeferir a análise fiscal mesmo que já exista uma confirmação do prestador, do tomador ou do intermediário. As colunas E, F e G ficaram iguais.

---

## 5. Planilha `TIPO EVENTOS DE NFSe`

**Código "Categ./Autor/Amb./Seq."** (A18, literal):

> O código identificador do evento é formado por 6 dígitos. O 1º dígito identifica a categoria do evento; Os 2º e 3º dígitos identificam o(s) autor(es) do(s) evento(s); O 4º dígito identifica o ambiente receptor do evento e; Os dois últimos dígitos, 5º e 6º, são números crescentes por categorias de eventos;

**Autores** (D18, literal):

> 01 - Emite - Emitente da NFS-e; 02 - Prestador; 03 - Tomador; 04 - Intermediário; 05 - MEmis - Município Emissor; 06 - MIncid - Município de Incidência; 07 - Man - Módulo de Apuração Nacional; 08 - RespTrib - Responsável Tributário 56 - MEmis | MInci 67 - MInci | Man 99 - CGNFSe - Comitê Gestor da NFS-e

- **Categorias:** 1 - Cancelamentos, 2 - Manifestações, 3 - Ofícios.
- **Ambiente**, pela coluna I: 1 = "Sistema que gerou a NFS-e (Sistema próprio do município ou Sefin Nacional NFS-e)", 2 = "ADN".

**Visibilidade** (G18, literal):

> EM - Emitente NFS-e; NE - Não Emitente; SP - Sujeito Passivo; CP - Consulta Pública; AT - Administração Tributária;* * Município Emissor da NFS-e, Município(s) do(s) Não Emitente(s) da NFS-e, Município de Incidência do ISSQN e Município do local da prestação do serviço. Conforme regra de negócio a visibilidade poderá ser restrita a apenas algum(uns) desses municípios descritos que compõem a AT; ** Somente para NFS-e cujo cStat seja "102 - NFS-e de Decisão Judicial";

| # | Evento | Código | Autor (G) | Assin. obrig. (H) | Ambiente receptor (I) | Precisa existir no ADN (K) | Único (L) | Visibilidade (M) |
|---|---|---|---|---|---|---|---|---|
| 1 | Cancelamento de NFS-e | 1 01 1 01 | Emite | Sim | 1 - Sistema que gerou a NFS-e | Sim | Sim | EM / NE / CP / AT |
| 2 | Cancelamento por Substituição | 1 05 1 02 | **MEmis** | - | 1 | Sim | Sim | EM / NE / CP / AT |
| 3 | Solicitação de Análise Fiscal p/ Cancelamento | 1 01 1 03 | Emite | Sim | 1 | Sim | Sim | EM / NE / AT (**sem CP**) |
| 4 | Cancelamento Deferido por Análise Fiscal | 1 05 1 04 | MEmis | - | 1 | Sim | Sim | EM / NE / AT |
| 5 | Cancelamento Indeferido por Análise Fiscal | 1 05 1 05 | MEmis | - | 1 | Sim | Sim | EM / NE / AT |
| 6 | Manifestação - Confirmação do Prestador | 2 02 2 01 | Emite (Prestador) | Não | **2 - ADN** | Sim | Sim | EM / NE / CP / AT |
| 7 | Confirmação do Tomador | 2 03 2 02 | Emite (Tomador) | Não | 2 - ADN (célula mesclada I7:J9) | Sim | Sim | idem |
| 8 | Confirmação do Intermediário | 2 04 2 03 | Emite (Intermediário) | Não | 2 - ADN | Sim | Sim | idem |
| 9 | Confirmação Tácita | 2 05 2 04 | MIncid | - | "1 - Sistema que gerou a NFS-e (…) 2 - ADN" | Sim | Sim | idem |
| 10 a 12 | Rejeição do Prestador, do Tomador e do Intermediário | 2 02 2 05 / 2 03 2 06 / 2 04 2 07 | Emite (Prestador, Tomador ou Intermediário) | Não | 2 - ADN (célula mesclada I11:J14) | Sim | Sim | idem |
| 13 | Anulação da Rejeição | 2 05 2 08 | MIncid | - | 2 - ADN (mesma célula mesclada) | Sim | Sim | idem |
| 14 | Cancelamento por Ofício | 3 05 1 01 | MEmis | - | 1 | Sim | Sim | EM / NE / CP / AT |
| 15 e 16 | Bloqueio e Desbloqueio por Ofício | 3 05 1 02 / 3 05 1 03 | MEmis | - | 1 | Sim | **Não** | EM / AT |

**Pontos importantes:**
- Cancelamento e análise fiscal vão para o **sistema que gerou a NFS-e**. No caso do app é a **Sefin Nacional**, com `POST /nfse/{chave}/eventos` na mesma base de URL da emissão (regra E0831).
- **As manifestações (confirmação e rejeição) vão para o ADN**, não para a Sefin, e o pedido não exige assinatura. A regra E1818 da v1.02 reforça: "devem ser emitidos pelos não emitentes da NFS-e diretamente no ADN NFS-e".
- O e105102 tem como autor o município emissor (`MEmis`), porque é gerado pelo sistema a partir da DPS de substituição. O contribuinte **não envia** e105102. Se enviar, a regra E0813 rejeita (interpretação).
- "Evento único? Sim": o `nSeqEvento` desses eventos é sempre `001` (layout #7).

---

## 6. Situação da nota após cancelamento ou substituição

**Literal das fontes:**
- XSD `TStat` (tiposSimples), usado em `infNFSe/cStat`: "Situações possíveis: 100 - NFS-e Gerada; 102 - NFS-e de Decisão Judicial; 103 - NFS-e Avulsa; 107 - NFS-e MEI;". A enumeração é exatamente `100`, `102`, `103` e `107`. O Anexo I (layout #18) diz: "Código de Situações da NFS-e: 100 - NFS-e Gerada; 102 - NFS-e de Decisão Judicial ou Administrativa; 103 - NFS-e Avulsa; 107 - NFS-e MEI;".
- `TCInfNFSe` não tem nenhum campo de situação, cancelamento ou substituição. A ligação aparece em dois lugares:
  - na NFS-e **substituta**, por `DPS/infDPS/subst/chSubstda`;
  - no evento e105102 da **substituída**, por `chSubstituta`.
- EMI 1.5.2: "Um evento é o registro de um fato relacionado a uma NFS-e. Esse evento pode ou não modificar a situação do documento (por exemplo: cancelamento de NFS-e)…". EMI 1.3.2: "Este evento é vinculado à NFS-e original, cancelando-a."
- EMI, fluxo: "O sistema, caso aceite o pedido de registro de evento, gera o evento de NFS-e que ficará vinculado ao documento da nota".

**(Interpretação)**
- O XML da NFS-e é imutável: o `cStat` continua `100` e é assinado pela Sefin.
- **A situação (cancelada, substituída, análise pendente, deferida ou indeferida, bloqueada) só se descobre pelos eventos.** Eles podem ser consultados em `GET /nfse/{chave}/eventos` na Sefin, em `/NFSe/{chave}/Eventos` no ADN ou pela distribuição por NSU (que devolve DF-e de NFS-e e de evento).
- Regra sugerida:

| Eventos da nota | Situação |
|---|---|
| e101101, e105104 ou e305101 | cancelada |
| e105102 | substituída; a substituta está em `chSubstituta` |
| e101103 sem e105104 nem e105105 | análise fiscal pendente |
| e105105 | cancelamento indeferido; a nota continua válida |

- **Achado no repositório:** `src/easy_nfse/danfse.py:48` tem `SITUACAO = {"100": …, "101": "NFS-e de Substituição Gerada", "102": …, "103": …}`. O código `101` **não existe** no `TStat` do XSD v1.01, e falta o `107 - NFS-e MEI`. Não alterei nada; vale conferir com a NT 008.

---

## 7. Motivos e limites

| Tipo | Valores literais | Onde |
|---|---|---|
| `TSCodJustCanc` (e101101/cMotivo) | `1` "Erro na Emissão"; `2` "Serviço não Prestado"; `9` "Outros" | XSD e Anexo #26 |
| `TSCodJustAnaliseFiscalCanc` (e101103/cMotivo) | `1` "Erro na Emissão"; `2` "Serviço não Prestado"; `9` "Outros" (a documentação do XSD diz "3 - Outros.", mas a enumeração é `9`) | XSD e Anexo #35 |
| `TSCodJustSubst` (subst/cMotivo e e105102/cMotivo) | `01` "Desenquadramento de NFS-e do Simples Nacional"; `02` "Enquadramento de NFS-e no Simples Nacional"; `03` "Inclusão Retroativa de Imunidade/Isenção para NFS-e"; `04` "Exclusão Retroativa de Imunidade/Isenção para NFS-e"; `05` "Rejeição de NFS-e pelo tomador ou pelo intermediário se responsável pelo recolhimento do tributo"; `99` "Outros" | XSD e Anexo #30 |
| Respostas da análise | e105104: `1` ("Cancelamento de NFS-e Deferido"; o XSD diz "Cancelamento Extemporâneo Deferido"). e105105: `1` "…Indeferido", `2` "…Indeferido Sem Análise de Mérito" | |
| `xMotivo` (`TSMotivo`) | **mín. 15, máx. 255**, TSString (seção 1.5). Obrigatório em e101101 e e101103; opcional em e105102 e em `subst`, mas obrigatório em `subst` quando cMotivo = 99 (E0078) | |

---

## 8. Mudanças do Anexo II v1.01 (22/01/2026) para v1.02 (08/12/2026) relevantes ao app

1. **Planilha nova `RN_RECEP_PED.REG.EVENTO`**, com validação do certificado de transmissão e da área de dados: E1200 a E1209, E1225, E1226, E1242, E1228, E1229 e E1235.
2. **Códigos de assinatura renumerados:**
   - No pedido, a v1.01 usava E1980 (assinatura inválida), E1983 (certificado inválido), E1986 (fora do padrão), E1989 (assinatura obrigatória) e **E1991** ("A assinatura deve ser feita com o certificado digital do emitente do Pedido de Registro de Evento."). A v1.02 usa **E0714, E0715, E0716 e E0717**, e a E1991 virou **E0812 e E0815**, com as regras de **representação** (CNPJ base, MEI, procuração, representante legal).
   - No evento, a v1.01 usava E2020 a E2032; a v1.02 usa E1630 a E1638.
   - **Ao parsear erros, trate os dois conjuntos.**
3. **Regras novas de bloqueio:**
   - E0820 (genérica, nível 3);
   - **E0844** (e101101, bloqueio ativo que abrange a competência);
   - **E0846** (e105102);
   - E0854 e E0857 (deferido e indeferido);
   - E1964 (ofício).
4. **E0824 restringida a `tpEmit = 1`.**
   - Regra v1.01: "…que não esteja identificado o tomador de serviço, conforme parametrização…"
   - Regra v1.02: "…que não esteja identificado o tomador de serviço para NFS-e emitidas por prestador de serviço (tpEmit = 1), conforme parametrização…"
   - A mensagem mudou na mesma linha.
5. **Removidas** E0852 (e105104 × matriz) e E0855 (e105105 × matriz).
6. **Matriz:** H11, I11, H12, I12, H13 e I13 passaram de X para V (deferir ou indeferir depois de confirmação).
7. **Layout do evento:** grupo novo `infEvento/emitRepres` (0-1), que **não está no XSD v1.01**. Também houve ajustes de texto em `verAplic`, `chNFSe` e `CNPJAutor`, e o caminho `infPedReg/202201/` está sem o "e" (erro de digitação na 1.02).
8. **E1818:** a mensagem passou de "diretamente no SEFIN NFS-e" para "diretamente no ADN NFS-e".
9. A planilha TIPO EVENTOS não mudou. As regras E0822, E0823, E0827, E0831, E1843, E1845 e E1827 também não mudaram.

---

## 9. Contradições entre fontes

1. **Substituição depois de confirmação:**
   - A matriz do Anexo II (coluna F, linhas r11 a r14) diz que e105102 é **permitido** depois de Confirmação do Prestador, do Tomador, do Intermediário e Tácita.
   - O Anexo I diz **E0070** (confirmação) e **E0072** (tácita): a substituição é **rejeitada**.
   - Como a substituição entra pela DPS, o Anexo I deve prevalecer na prática (interpretação).
2. **Id do pedido:** a documentação do XSD fala em nPedRegEvento, mas o pattern `PRE[0-9]{56}` e o Anexo II mostram só chave + código. Vale o pattern.
3. **TSCodJustAnaliseFiscalCanc:** a documentação diz "3 - Outros", mas a enumeração e o Anexo usam `9`.
4. **E1843 (`dhEvento` futuro):** a coluna K ("recepção de PEDREGEVT enviados pelos emitentes") está **X**. Pela planilha, a Sefin não executaria essa regra para o contribuinte, embora a regra exista. Mesmo assim, não mande data futura.
5. **`emitRepres`** está no Anexo II v1.02, mas não no XSD v1.01 que o repositório tem.
6. **Assinatura do pedido:** `minOccurs=0` no XSD, mas obrigatória pela regra E0717 e pela planilha TIPO.
7. **E0066** (Anexo I, bloqueio do e105102): as colunas K, L e M estão vazias e só N, O e P têm V. Pode ser falha da planilha.
8. **E0050:** a exceção fala em "cMotivo = 1 ou 2", mas os valores no XSD são `01`/`02`.
9. **`danfse.py`:** usa `cStat` 101 e não tem o 107 (ver seção 6).

## 10. Dúvidas que não consegui resolver

- **Corpo JSON do `POST /nfse/{chave}/eventos`.** O manual não traz o nome do campo; por analogia com `dpsXmlGZipB64`, seria algo como `pedidoRegistroEventoXmlGZipB64`. O formato da resposta de sucesso (evento em GZip+Base64?) e o de erro também não aparecem. O Swagger (`sw.html`) devolveu 403. É preciso conferir no Swagger da Sefin ou em produção restrita.
- **E0824 e E0056 para tomador do exterior com `cNaoNIF`:** o tomador conta como "identificado"? A observação do Anexo I fala em "NI do tomador". No caso do dono (EUA, cNaoNIF = 1), se BH tiver parametrizado esse bloqueio, **o cancelamento e a substituição podem ser recusados**. Não achei a parametrização de BH. A API `GET /parametros_municipais/{cMun}/convenio` pode trazer isso, mas não confirmei os campos.
- **Prazo e valor de cancelamento de BH (E0822, E0823)** e prazo de substituição (E0050, com máximo parametrizável de 2 anos): são parametrização municipal. As fontes não dizem os valores de BH.
- Se **E0822, E0823 e E0824** também se aplicam ao **e101103**. A planilha não diz; pela lógica do processo, não se aplicam.
- **`Reference URI` da assinatura do pedido** (`#PRE…`) e se a Sefin exige a mesma forma da DPS (C14N 1.0, RSA-SHA256, enveloped). Nenhuma fonte lida descreve isso para eventos.
- **CNPJ do autor no e105102 gerado pela Sefin Nacional** (autor "MEmis"): é o da prefeitura? Só importa para exibição.
- **"Evento de Tributos Recolhidos"** (E0827 e E0074) não existe na lista de tipos de evento. A observação do Anexo I diz "Aguarda para Implementar no Contexto do MAN".
- **Versão aceita do `pedRegEvento`:** `TVerNFSe` aceita `1.00` e `1.01`, e a regra E1825 rejeita versão expirada. Supus `1.01`, a mesma da DPS.
