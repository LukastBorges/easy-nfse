# Plano: situação, cancelamento, substituição e sincronização pelo ADN

Plano de implementação para agentes de código. Escrito em 13/12/2026, sobre a versão 1.1.0 (`main` em `eea521e`).
Junto com [`docs/leiaute-102/plano.md`](../leiaute-102/plano.md), cobre a issue #26. **Depende da Fase A daquele
plano** (leiaute 1.02): a Produção restrita só aceita 1.02, então cancelamento e substituição só podem ser testados
lá com notas e pedidos 1.02. Ordem dos PRs dos dois planos: seção 12 do plano do leiaute 1.02.

Quatro funcionalidades, nesta ordem:

1. **Situação da nota**: consultar os eventos de uma NFS-e e mostrar se ela está cancelada, substituída ou em análise
   (Histórico, home, DANFSe e estatísticas).
2. **Cancelamento** (evento `e101101`) e, como complemento, a **solicitação de análise fiscal** (`e101103`).
3. **Substituição**: emitir uma DPS nova com o grupo `subst`. A Sefin cancela a original sozinha (evento `e105102`).
4. **Sincronização pelo ADN**: baixar, pela distribuição por NSU, as notas e os eventos do prestador, inclusive os
   emitidos fora do app.

Antes delas vem uma **Fase 0** (fundação sem tela), da qual as quatro dependem.

## Situação

Acompanhamento: issue #28. Quem concluir uma fase atualiza esta tabela **no mesmo PR** (e leva o que for durável
para o `AGENTS.md`).

| Fase | Situação | PR |
|---|---|---|
| 0 — fundação | feita (o script opcional T0.7 ficou para quando o dono quiser conferir o contrato) | #34 |
| F1 — situação da nota | feita | #38 |
| F2 — cancelamento e análise fiscal | feita; cancelamento conferido pelo dono na restrita (14/12/2026) | #43 |
| F3 — substituição | feita (falta o roteiro do dono, seção 10, passos 4 a 6) | #48 |
| F4 — sincronização pelo ADN | feita (sob demanda; a automática ficou para depois; falta o roteiro do dono, passos 7 e 8) | branch `feat/eventos-f4-adn` |
| Roteiro do dono (seção 10) | passos 2 e 3 feitos (14/12/2026); análise fiscal, substituição e ADN pendentes | — |
| Liberação em Produção (D8) | por operação (`LIBERADOS_EM_PRODUCAO`): cancelamento liberado; análise fiscal e substituição travadas | #47 |

## 0. Como usar este documento

- Leia o `AGENTS.md` inteiro antes. Todas as regras dele continuam valendo: Conventional Commits, `encoding="utf-8"`,
  identidade visual, ícones Tabler, `hx-confirm`/`data-confirm`, nada de `slate`/`dark:` dentro da folha de papel etc.
- **Regras de negócio** têm identificador (`R-SIT-1`, `R-CAN-3`…). Cada regra precisa de **pelo menos um teste** que
  cite o identificador no nome ou numa docstring (ex.: `def test_cancelamento_bloqueado_apos_confirmacao():  # R-CAN-4`).
- A fonte de cada regra está em `docs/eventos/pesquisa/` (texto literal das planilhas oficiais, com o número da
  linha). **Não invente regra**: se algo não estiver aqui nem na pesquisa, pergunte ou registre como dúvida (seção 11).
- Onde a fonte é de baixa confiança, o plano diz isso e manda o código **tolerar as variações** em vez de escolher uma.
- **Nunca** emita nota nem registre evento em Produção (`tpAmb=1`) em testes ou automações. Os testes não usam rede
  (seção 9). A validação real é feita pelo dono, em Produção restrita, pelo roteiro da seção 10.
- **Não leia `data/`.** Para conferir telas, use `EASY_NFSE_DATA=/tmp/x uv run python scripts/dados_demo.py`.

## 1. O que mudou na documentação oficial (contexto obrigatório)

Leia isto antes de qualquer tarefa: afeta o desenho.

1. **Leiaute 1.02 (NT 009) entrou em Produção em 08/12/2026, em paralelo com o 1.01.**
   - Produção 1.01: `https://sefin.nfse.gov.br/SefinNacional` (o que o app usa hoje).
   - Produção 1.02: `https://sefin.nfse.gov.br/v2`. Mesmas rotas e mesmo JSON; aceita só documentos 1.02.
   - O 1.01 ainda não tem data de desligamento ("Nota Técnica específica").
   - A frase do `AGENTS.md` "NT 009 … ainda não em Produção" está **desatualizada** (tarefa T0.8).
2. **A Produção restrita aceita só o 1.02 desde 07/12/2026** (confiança alta: cinco fontes independentes, nenhuma
   oficial; ver `docs/leiaute-102/pesquisa/operacao-issue26.md` A.1). O app **já não emite em Produção restrita**, e
   cancelamento e substituição só serão testados lá depois da Fase A do plano do leiaute 1.02. Ver portão G0 (seção 10).
3. **Pela regra E0831, o evento vai para o ambiente que gerou a nota.** Nota 1.01 → eventos na base `/SefinNacional`.
   Por isso cada emissão passa a guardar a versão do leiaute (T0.2).
4. **A NFS-e é imutável.** O `cStat` só tem `100`, `102`, `103` e `107`; não existe "cancelada" no XML da nota. A
   situação **só** se descobre pelos eventos.
5. **A Sefin não lista eventos.** Só existe `GET /nfse/{chave}/eventos/{tipo}/{seq}`; as rotas sem tipo ou sem
   sequência, citadas no manual, não existem no Swagger. Para listar os eventos de uma nota, use o **ADN**
   (`GET /NFSe/{chave}/Eventos`).
6. **Parâmetros municipais saíram da Sefin** para `adn…/parametrizacao`, e **nenhum** deles traz prazo ou valor
   máximo de cancelamento nem bloqueios. Essas regras só aparecem como rejeição (E0822, E0823, E0824, E0820, E0844).
   O app não consegue avisar o prazo antes de tentar.
7. **Anexo I e Anexo II v1.02** (10/12 e 08/12/2026): as regras de substituição mudaram de código e de recorte
   (para ME/EPP que continua ME/EPP, **E0061 → E0063**, mesmo efeito; nas outras combinações o efeito mudou, ver
   R-SUB-5) e os erros de assinatura do pedido foram renumerados (E1980–E1991 → E0714–E0717, E0812, E0815). Como a
   emissão passa a ser só 1.02 (L2 do plano do leiaute 1.02), a **substituta** é validada pelas regras 1.02. Os
   **eventos** de notas 1.01 antigas ainda vão à base 1.01, e não há fonte dizendo qual versão do Anexo II ela
   aplica: por isso o app trata **os dois conjuntos de códigos** de erro.

## 2. Decisões de arquitetura (fixas)

Estas decisões já foram tomadas. Siga-as; se uma delas se mostrar impossível, pare e registre o motivo no PR.

| # | Decisão | Por quê |
|---|---|---|
| D1 | A **situação** é **derivada dos eventos**, nunca guardada como campo editável. Os eventos ficam num índice `data/eventos.json` (por chave) e o XML de cada evento em `emissoes/<pasta>/eventos/<Id>.xml`. | Fonte única. O XML da nota não muda. |
| D2 | `emissoes.jsonl` continua **só de acréscimo**. Campos novos em `Emissao` sempre com default. Nenhuma regravação do `.jsonl`. | Linhas antigas precisam validar; `list_emissoes` não tolera erro. |
| D3 | Toda operação sobre uma nota usa o **ambiente e a versão da nota** (`Emissao.ambiente`, `Emissao.versao_leiaute`), **nunca** `cfg.ambiente`. **Exceção:** a DPS substituta é uma emissão nova e usa `cfg.ambiente` (exigindo `cfg.ambiente == e.ambiente`, seção 7, passo 7) e a versão de emissão, 1.02 (R-SUB-10). | E0831/E1845. Evita cancelar em Produção uma nota de teste e vice-versa. |
| D4 | O certificado do evento é escolhido pelo **documento do emitente da chave** (`chave[9:23]` ou `chave[12:23]`): **primeiro** um certificado com o documento **exato** (mesmas regras de `certificado_do_prestador`); só se não houver, um da **mesma raiz de CNPJ** (8 primeiros caracteres; o CNPJ pode ser alfanumérico), sabendo que pode vir E1991 (regra da v1.01: "certificado do emitente"). Raiz **só** vale para CNPJ; CPF exige o mesmo CPF (E0815). O autor (`CNPJAutor`/`CPFAutor`) é **o documento da chave**. **Não** reaproveite `app.problema_certificado` (ele recusa documento diferente citando E0718, regra da emissão); crie `app.certificado_para_evento`. | E0812/E0815 (Anexo II v1.02 aceita CNPJ base; v1.01 exigia o do emitente). |
| D5 | Clientes HTTP recebem um `transport` opcional (`httpx.BaseTransport`) e o app cria clientes por funções-fábrica (`app.criar_sefin`, `app.criar_adn`) que os testes trocam por versões falsas. | Hoje não há como testar `/emitir` sem rede. |
| D6 | Cancelamento, análise fiscal, substituição e sincronização rodam **dentro de `app._emissao_em_andamento()`**. | A atualização automática não pode reiniciar o app no meio. |
| D7 | Uma trava de módulo (`storage._trava = threading.RLock()`) protege `save_config`, `save_emissao`, o índice de eventos e a gravação do NSU. Leitura-modificação-gravação de config passa por `storage.atualizar_config(fn)`. | A sincronização roda em thread. |
| D8 | **Liberação em Produção**: cancelamento, análise fiscal e substituição ficam disponíveis **só para notas de Produção restrita** até o dono concluir o roteiro E2E (seção 10) e um commit trocar `eventos.LIBERADO_EM_PRODUCAO = False` para `True`. Situação (F1) e sincronização (F4) são só leitura e valem nos dois ambientes desde o início. | Evento em Produção é irreversível. |
| D9 | Leitura de XML de nota e de evento é **tolerante**: por `local-name()`, sem validar contra o XSD (o evento 1.02 tem `emitRepres`, que não existe no XSD 1.01; a chave 1.02 é alfanumérica). Geração de XML (DPS, pedido) é **estrita**: valida no XSD antes de enviar. | Eventos de outros emissores e de versões novas. |
| D10 | O código que reconhece chave de acesso aceita os dois formatos: 1.01 `[0-9]{50}` e 1.02 `[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]`. Use uma função só (`util.chave_valida`). | Notas 1.02 chegarão pelo ADN. |

## 3. Regras de negócio (normativas)

Cada regra cita a fonte entre colchetes: A1 = Anexo I v1.02, A2 = Anexo II v1.02, XSD = `src/easy_nfse/xsd/`,
API = `pesquisa/api-contrato.md`, NT8 = NT 008 v1.03.

### 3.1 Chave de acesso e identidade da nota

- **R-CHV-1** Chave 1.01 (50 dígitos, sem o "NFS" do `infNFSe/@Id`): `cMun(7) | ambGer(1) | tpInsc(1) |
  inscrição(14) | nNFSe(13) | AAMM(4) | cNum(9) | DV(1)`. `tpInsc` 1 = CPF (inscrição com 3 zeros à esquerda),
  2 = CNPJ. A chave **não contém o `tpAmb`**. [XSD `TSIdNFSe`; os valores de `tpInsc` e o preenchimento com zeros
  são inferidos de `TSIdDPS`/`dps.id_dps` e do uso em `importers/__init__.py:137`. A chave 1.02 tem outra composição
  (série(5) + código alfanumérico(4) no lugar de cNum(9)), mas os índices abaixo continuam valendo.]
- **R-CHV-2** O documento do emitente sai da chave: `chave[9:23]` se `chave[8] == "2"`, senão `chave[12:23]`. [idem]
- **R-CHV-3** Situação e eventos são sempre por **chave**; a chave é a identidade única da nota no app. Se a mesma
  chave aparecer duas vezes no `emissoes.jsonl`, vale a linha **mais recente**, como já faz `storage.find_emissao`
  (não mude esse comportamento). Não acrescente outra linha para uma chave já conhecida (dedupe na sincronização, F4,
  e no E0014 da substituição, seção 7).

### 3.2 Pedido de registro de evento (`pedRegEvento`)

- **R-PED-1** Raiz `pedRegEvento`, namespace padrão `http://www.sped.fazenda.gov.br/nfse` **sem prefixo** (E1228),
  atributo `versao` = **a versão da nota** (`Emissao.versao_leiaute`): `1.01` para notas 1.01 (validar em
  `xsd/1.01/pedRegEvento_v1.01.xsd`, base `/SefinNacional`) e `1.02` para notas 1.02 (validar em
  `xsd/1.02/pedRegEvento_v1.02.xsd`, base de `sefin.base_sefin(ambiente, "1.02")`). **Exceção: na Produção restrita
  o pedido é sempre 1.02**, mesmo para nota 1.01 antiga (a restrita recusa pedido 1.01 desde 07/12/2026; L3 do plano
  do leiaute 1.02). As pastas de XSD por versão
  vêm da Fase A do plano do leiaute 1.02 (L6). [XSD `TCPedRegEvt`, A2, plano 1.02 L3]
- **R-PED-2** Filhos de `infPedReg`, **nesta ordem**: `tpAmb`, `verAplic`, `dhEvento`, `CNPJAutor` **ou** `CPFAutor`,
  `chNFSe`, e o grupo do evento (`e101101` ou `e101103`). [XSD `TCInfPedReg`]
- **R-PED-3** `infPedReg/@Id` = `"PRE" + chave(50) + código do evento(6)`, ex.: `PRE<chave>101101`. Pattern 1.01
  `PRE[0-9]{56}`; pattern 1.02 `PRE[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9][0-9]{6}` (chave alfanumérica). Os dois
  têm 59 caracteres. **Não existe** `nPedRegEvento`. Id errado → E1827. [A2 #17/#19, XSD 1.01 e 1.02]
- **R-PED-4** `tpAmb` = ambiente da nota (`1` ou `2`). Divergente → E1845. [A2 #21]
- **R-PED-5** `verAplic` = o mesmo da DPS (`easy-nfse-<versão>`), **no máximo 20 caracteres** (corte se passar).
  [XSD `TSVerAplic`]
- **R-PED-6** `dhEvento` = agora em `America/Sao_Paulo` **menos 1 minuto**, formato `AAAA-MM-DDThh:mm:ss±hh:00`
  (segundos obrigatórios, sem fração, sem `Z`). Mesmo formato do `dhEmi`. [XSD `TSDateTimeUTC`, A2 #20/E1843]
- **R-PED-7** Autor = documento do emitente da chave (R-CHV-2): 14 caracteres → `CNPJAutor` (pode ser alfanumérico na
  1.02), 11 → `CPFAutor`. [D4, A2 #24–#27]
- **R-PED-8** **Assinatura obrigatória** (E0717), apesar de `minOccurs=0` no XSD: XMLDSig enveloped, RSA-SHA256,
  C14N 1.0, `Signature` sem prefixo como **irmã de `infPedReg`** (último filho de `pedRegEvento`),
  `Reference URI="#PRE…"`. Use `Certificado.assinar(raiz_pedRegEvento, id_pre)` **sem alterá-la**. [A2 #107–#110;
  a forma do `Reference` é **interpretação** (nenhuma fonte a descreve para eventos): confirmar no roteiro, passo 2]
- **R-PED-9** O XML enviado tem declaração XML com `encoding` UTF-8 (sem ela, E1229). Use `dps.serializar` (o lxml
  escreve `<?xml version='1.0' encoding='UTF-8'?>`, com aspas simples: não teste o literal com aspas duplas). [API A.1]
- **R-PED-10** Grupos (valores fixos **exatos**, `xDesc` é enumeração de um valor só): [XSD, A2]

  | Grupo | `xDesc` (literal) | `cMotivo` | `xMotivo` |
  |---|---|---|---|
  | `e101101` | `Cancelamento de NFS-e` (sem acento) | `1` Erro na Emissão, `2` Serviço não Prestado, `9` Outros | **obrigatório**, 15–255 |
  | `e101103` | `Solicitação de Análise Fiscal para Cancelamento de NFS-e` (ç, ã, á pré-compostos, NFC) | `1`, `2`, `9` (o XSD documenta "3 - Outros", mas a enumeração é `9`) | **obrigatório**, 15–255 |

- **R-PED-11** Texto livre (`xMotivo`, também o da substituição) segue `TSString`: só U+0020–U+00FF, sem quebra de
  linha, sem espaço nas pontas, 15 a 255 caracteres. O app **normaliza** antes de validar: **primeiro**
  `unicodedata.normalize("NFC", texto)` (texto colado no macOS vem em NFD, com acentos combinantes fora do Latin-1);
  depois troca quebras de linha e
  tabs por espaço, junta espaços repetidos, apara as pontas, troca `“ ” ‘ ’` por `" '`, `– —` por `-` e `…` por
  `...`. Se sobrar caractere fora do Latin-1, recusa citando o caractere. Contar o tamanho **depois** da
  normalização. [XSD `TSMotivo`]
- **R-PED-12** O pedido é validado **antes** de assinar (como a DPS), contra o `pedRegEvento` **da versão do pedido**:
  `dps.validar_xsd(raiz, versao, nome="pedRegEvento")` (TA.1 do plano do leiaute 1.02). [D9]

### 3.3 Transporte (Sefin e ADN)

- **R-API-1** `POST {base_sefin}/nfse/{chave}/eventos` com JSON `{"pedidoRegistroEventoXmlGZipB64": "<gzip+base64>"}`.
  Sucesso: HTTP **201** (aceite 200 também) com `eventoXmlGZipB64` (gzip + uma camada de base64), `tipoAmbiente`,
  `versaoAplicativo`, `dataHoraProcessamento`. [API A.1, confiança alta]
- **R-API-2** Erro do POST de eventos: 400 (ou 401; 403/5xx tratados como certificado/falha transitória) com `erro`
  como **lista ou objeto** de `{codigo, descricao, complemento?}`; às vezes `erros`. O `sefin._mensagens` atual já
  cobre as duas formas. **Caso de borda a corrigir:** se vier `"erros": null` ou `[]` junto com `"erro": [...]`, o
  `_get` devolve o `erros` vazio e ignora o `erro`; faça `_mensagens` usar o primeiro **não vazio**. Teste as três
  formas. [API A.1, confiança média]
- **R-API-3** `GET {base_sefin}/nfse/{chave}/eventos/{tipo}/{seq}`: 404 = não existe; 422 = regra de negócio (trate
  como erro). O 200 vem em **duas formas**:
  `eventoXmlGZipB64` (uma camada de base64) **ou** `eventos[].arquivoXml` (**duas** camadas de base64 sobre o gzip).
  O decodificador aceita as duas: decodifica base64; se começar com `1f 8b`, descompacta; se não começar com `<` nem
  com `1f 8b`, decodifica base64 de novo. [API A.2, confiança média]
- **R-API-4** ADN Contribuintes: base `https://adn.nfse.gov.br/contribuintes` (Produção) e
  `https://adn.producaorestrita.nfse.gov.br/contribuintes` (restrita), mTLS, `Accept: application/json`. Campos em
  **PascalCase** (use `sefin._get`, que ignora maiúsculas). [API B.0]
- **R-API-5** `GET /DFe/{NSU}?lote=true`: o NSU do path é **exclusive** (devolve os seguintes). A próxima chamada usa o
  **maior `NSU` recebido**, sem somar 1. Resposta: `StatusProcessamento`, `LoteDFe[]` com `NSU`, `ChaveAcesso`,
  `TipoDocumento` (`NFSE`, `EVENTO`, …), `TipoEvento` (só em eventos; nomes como `CANCELAMENTO`), `ArquivoXml`
  (gzip+base64), `DataHoraGeracao`. Lotes de até ~50. [API B.1]
- **R-API-6** Fim da fila: HTTP **404** com `StatusProcessamento = NENHUM_DOCUMENTO_LOCALIZADO` e `E2220`. **Não é
  erro.** Decida sempre pelo trio HTTP + `StatusProcessamento` + `Erros`, nunca por um só. [API B.1]
- **R-API-7** `GET /NFSe/{ChaveAcesso}/Eventos` (ADN): mesma estrutura. **Só E2240** (404) significa "nenhum
  documento". **E2241** ("a chave não referencia o solicitante") é **recusa**: levante `AdnError` (aciona o plano B da
  T1.1). O `LoteDFe` pode trazer **a própria NFS-e** junto com os eventos: filtre por `TipoDocumento == "EVENTO"`.
  [API B.2]
- **R-API-8** `GET /DFe/PrimeiroNSU/{data}` devolve o primeiro NSU gerado **naquele dia** (data de geração do NSU).
  - Rota inexistente (405, ou 404 **sem** `StatusProcessamento`) → comece do NSU 0.
  - 404 **com** `NENHUM_DOCUMENTO_LOCALIZADO` = o dia não teve documento: tente os dias seguintes, um a um, até 31
    dias; se nenhum tiver, avise o usuário e não sincronize (não caia para 0, que baixaria o histórico inteiro).
  [API B.1, confiança média]
- **R-API-9** Não há limite de consultas documentado. O app é conservador: pausa de 0,3 s entre chamadas ao ADN, no
  máximo 200 lotes por execução, e para (com aviso "tente mais tarde") em 429/503. [API B.1]
- **R-API-10** Em Produção restrita foi observada `REJEICAO` com `Erros` vazio em `/DFe/0` sem `cnpjConsulta`. Nesse
  caso (e só nele), repita **uma vez** com `cnpjConsulta=<CNPJ do certificado>` (só se tiver 14 dígitos). [API B.1, baixa]

### 3.4 Situação da nota (F1)

- **R-SIT-1** Códigos de evento (6 dígitos; no XML o grupo leva `e` na frente) e nomes no ADN:

  | Código | ADN `TipoEvento` | Efeito na situação |
  |---|---|---|
  | 101101 | CANCELAMENTO | cancelada |
  | 105102 | CANCELAMENTO_POR_SUBSTITUICAO | substituída (`chSubstituta` = a nova) |
  | 101103 | SOLICITACAO_CANCELAMENTO_ANALISE_FISCAL | análise pendente (até 105104/105105) |
  | 105104 | CANCELAMENTO_DEFERIDO_ANALISE_FISCAL | cancelada |
  | 105105 | CANCELAMENTO_INDEFERIDO_ANALISE_FISCAL | continua autorizada; marca `indeferida` |
  | 305101 | CANCELAMENTO_POR_OFICIO | cancelada |
  | 202201, 203202, 204203 | CONFIRMACAO_PRESTADOR/TOMADOR/INTERMEDIARIO | marca `confirmada` |
  | 205204 | CONFIRMACAO_TACITA | marca `confirmada_tacita` |
  | 202205, 203206, 204207 | REJEICAO_* | marca `rejeitada` |
  | 205208 | ANULACAO_REJEICAO | marca `anulacao_rejeicao` |
  | 305102 / 305103 | BLOQUEIO_POR_OFICIO / DESBLOQUEIO_POR_OFICIO | bloqueio do evento indicado em `codEvento` (vem **com** o "e", ex.: `e101101`) |

  [A2 "TIPO EVENTOS", API A.2]

  - O tipo do evento sai **sempre do XML** (R-SIT-3). O `TipoEvento` do ADN é só informativo: o pareamento
    código ↔ nome da tabela é inferência pela ordem e pelo nome.
  - Um bloqueio (305102) está vigente até existir um desbloqueio (305103) cujo `idBloqOfic` (59 dígitos) seja igual
    ao `infEvento/@Id` do bloqueio **sem o prefixo `EVT`** (inferência pelo tipo `TSIdNumEvento`; confirmar quando
    aparecer um caso real).
- **R-SIT-2** Precedência: **substituída** > **cancelada** > **análise pendente** > **autorizada**. (Cancelada e
  substituída não coexistem; se coexistirem nos dados, mostre substituída e registre aviso no log.)
- **R-SIT-3** O tipo de um evento lido sai do nome do único filho de `infPedReg` que começa com `e` seguido de 6
  dígitos; confira com `infPedReg/@Id[-6:]`. A data é `infEvento/dhProc`. Na substituição, a nova chave é
  `e105102/chSubstituta`. [A2, eventos-regras §2]
- **R-SIT-4** Uma nota é **substituta** se o XML dela tem `DPS/infDPS/subst/chSubstda`. Isso é informação da própria
  nota, não situação: mostre "Substitui a NFS-e …".
- **R-SIT-5** Eventos **provisórios**: logo depois de uma substituição aceita, o app registra no índice um 105102
  provisório na nota original (`provisorio: true`, `ch_substituta` = nova). Ele é trocado pelo evento real quando este
  for lido (F1/F4). Mesma coisa para um cancelamento cujo POST deu certo mas cujo XML de resposta não pôde ser lido.
- **R-SIT-6** **Estatísticas** (`estatisticas.resumir`, que alimenta o resumo do Histórico) **excluem** notas canceladas e substituídas
  (inclusive no período anterior da comparação). A substituta conta normalmente. O resumo ganha a contagem de
  canceladas/substituídas do período.

### 3.5 Cancelamento (F2) e análise fiscal

- **R-CAN-1** Quem envia: o emitente (prestador, `tpEmit=1`), para a Sefin que gerou a nota (D3). [A2 "TIPO EVENTOS"]
- **R-CAN-2** Antes de habilitar o botão, o app checa os eventos conhecidos. **Bloqueiam o cancelamento** (E0840): já
  existir 101101, 105102, 101103 (pendente), 105104, 105105 (indeferida bloqueia para sempre), 305101, qualquer
  **confirmação** (202201, 203202, 204203, **205204 tácita**), **anulação de rejeição** (205208), ou um bloqueio por
  ofício de `e101101` sem desbloqueio. **Não bloqueiam**: rejeições (202205, 203206, 204207), bloqueios de outros
  eventos, desbloqueios. [A2 matriz "RN EVENTOSxEVENTOS", coluna E]
- **R-CAN-3** A checagem local é só orientação: os eventos podem estar desatualizados. Se a situação não foi
  atualizada nos últimos 10 minutos, o diálogo de cancelamento **atualiza os eventos antes** (F1). A Sefin é a
  autoridade: qualquer rejeição dela é mostrada (seção 3.8).
- **R-CAN-4** Depois de uma **confirmação expressa** (prestador, tomador ou intermediário), nem cancelamento nem
  análise fiscal são aceitos: mostre "Esta nota já foi confirmada (<pelo tomador | pelo prestador | pelo
  intermediário>). Para cancelar, procure a prefeitura de <município>." [A2 matriz, colunas E e G]
- **R-CAN-5** Regras do município (só aparecem como rejeição): prazo (E0822), valor máximo (E0823), nota sem
  tomador identificado emitida pelo prestador (E0824), tributos recolhidos (E0827), bloqueios (E0820, E0844; o Anexo
  marca E0844 como nível 1, mas ele também depende de bloqueio cadastrado pelo município). Para
  **E0822, E0823 e E0824**, a mensagem oferece a **solicitação de análise fiscal** (R-ANA-1). [A2 #29–#33, #38]
- **R-CAN-6** Idempotência e falhas de rede (vale para `e101101` e `e101103`; `<tipo>` = o tipo enviado):
  - Timeout ou erro de conexão **depois** de enviar o POST: o resultado é desconhecido. **Não reenvie às cegas.**
    Consulte `GET …/eventos/<tipo>/1`: se existir, grave e trate como sucesso; se 404, ofereça "Tentar de novo".
  - Rejeição **E0840**, **E0848** ou **E0802** ("já existe um documento com este id"): **nunca decida pelo texto** da
    mensagem (a mensagem de E0840 sempre contém "CANCELAMENTO", e o nome do evento vinculado também pode conter, ex.:
    "Solicitação de Análise Fiscal para Cancelamento"). Consulte `GET …/eventos/<tipo>/1`: se o evento do **mesmo
    tipo** existir, grave e trate como sucesso; se vier 404, atualize a situação (T1.1) e mostre a mensagem da seção 3.9.
- **R-CAN-7** Sucesso: grava o XML do evento (`eventoXmlGZipB64` decodificado) na pasta da nota, atualiza o índice,
  **apaga o `danfse.pdf` guardado** (para ser regerado com a marca d'água) e mostra a confirmação.
- **R-ANA-1** Solicitação de análise fiscal (`e101103`): mesmo transporte, mesmo autor, mesmos motivos. **Aceita**
  quando não há eventos, ou depois de confirmação **tácita** (205204), rejeições, anulação de rejeição ou
  bloqueios/desbloqueios. **Bloqueada** (E0848) por 101101, 105102, 101103, 105104, 105105, 305101 e confirmações
  **expressas**. Não há prazo próprio documentado. A prefeitura responde com 105104 (deferido → cancelada) ou 105105
  (indeferido → a nota não pode mais ser cancelada, analisada nem substituída). [A2 matriz, coluna G; #48]
- **R-ANA-2** O botão de análise fiscal aparece em dois lugares: depois de uma rejeição E0822/E0823/E0824 e, no
  diálogo da nota, quando o cancelamento estiver bloqueado localmente **e** todas as razões de bloqueio forem das que
  permitem a análise: confirmação tácita (205204), anulação de rejeição (205208) ou bloqueio de ofício de `e101101`
  vigente (matriz: coluna E = X e coluna G = V nessas linhas).

### 3.6 Substituição (F3)

- **R-SUB-1** A substituição é uma **DPS nova** (nDPS novo, da numeração normal; E0014 continua tratado como hoje)
  com o grupo `subst` **entre `cLocEmi` e `prest`**: `chSubstda` (chave original), `cMotivo` (**2 dígitos**: `01`,
  `02`, `03`, `04`, `05`, `99`) e `xMotivo` (opcional; **obrigatório quando `cMotivo = 99`**, E0078; 15–255,
  R-PED-11). O app **não envia** o evento 105102: a Sefin gera. [XSD `TCSubstituicao`, A1 #119–#122, #202]
- **R-SUB-2** Motivos (literal): `01` Desenquadramento de NFS-e do Simples Nacional; `02` Enquadramento de NFS-e no
  Simples Nacional; `03` Inclusão Retroativa de Imunidade/Isenção para NFS-e; `04` Exclusão Retroativa de
  Imunidade/Isenção para NFS-e; `05` Rejeição de NFS-e pelo tomador ou pelo intermediário se responsável pelo
  recolhimento do tributo; `99` Outros. Na tela, `99` vem pré-selecionado e o campo de descrição é obrigatório com ele.
- **R-SUB-3** Mesmo emitente: `cMun`, `tpInsc` e inscrição da chave original têm de ser iguais aos do Id da DPS nova
  (cLocEmi e documento do prestador). Senão E0042. O app recusa antes de enviar. [A1 #180]
- **R-SUB-4** A nota original precisa existir e não pode estar cancelada nem substituída (E0044, E0046). Bloqueios
  pelos eventos conhecidos: análise pendente (E0068), indeferida (matriz, coluna F, linha r10 = X*), confirmação
  expressa (E0070), confirmação tácita (E0072), bloqueio de ofício (305102) com `codEvento = e105102` sem desbloqueio
  (E0076). Nestes casos o botão fica desabilitado com o motivo. **Vale o Anexo I** quando ele contradiz a matriz do
  Anexo II (confirmações). E0066 e E0846 são bloqueios da **parametrização municipal**: não dá para detectar
  localmente, só aparecem como rejeição. [A1 #181–#198]

  \* As pesquisas divergem nessa célula: `eventos-regras.md` §4.1 (leitura célula a célula) dá X;
  `substituicao-danfse.md` §2 dá V (leitura do texto convertido, que descarta células repetidas). **Prevalece X.**
- **R-SUB-5** **Campos travados** pela opção do Simples: `opSimpNac` da original, lida do XML original em
  `prest/regTrib/opSimpNac`; e `opSimpNac` da substituta, que é a **vigente na competência original** (a `dCompet`
  não muda e E0160 exige que a opção bata com o cadastro do Simples naquela competência). O app usa a do cadastro do
  prestador; se ela for diferente da original, **avise** ("A opção do Simples do prestador mudou desde esta nota. Só
  substitua se a mudança vale para a competência <mm/aaaa>, motivos 01/02.") e só envie com confirmação. [A1 #186–#191, #244]

  | Original → substituta | Código | Não podem mudar |
  |---|---|---|
  | 1 → 1 | E0059 | `dCompet`, `cTribNac`, `cTribMun`, local da prestação |
  | 1 → 2 ou 3 | E0060 | `dCompet`, tomador (se identificado), `vServ` |
  | 2 → 1 | E0062 | `dCompet`, `cTribNac`, `cTribMun`*, local da prestação |
  | 2 → 2 ou 3 | E0061 | `dCompet`, tomador (se identificado), `vServ` |
  | 3 → 1 | E0064 | `dCompet`, `cTribNac`, `cTribMun`, local da prestação |
  | **3 → 2 ou 3** | **E0063** | **`dCompet`, tomador (se identificado), `vServ`** |

  \* A regra E0062 omite `cTribMun`, mas a mensagem inclui: trate como travado.

  A substituta é sempre 1.02 (L2 do plano do leiaute 1.02), então vale esta tabela (Anexo I v1.02). No Anexo I v1.01
  os códigos E0060/E0061 tinham outro significado; por segurança, a mensagem de rejeição da Sefin para E0059–E0064
  mostra a **`descricao` que a Sefin devolveu**, nunca uma lista de campos derivada do código. (Exceção: no modo de
  emergência 1.01 do plano do leiaute 1.02 a substituição fica **desabilitada**; ver R-SUB-10.)

  Definições para a comparação:
  - `dCompet`: igualdade de data.
  - `vServ`: igualdade de `Decimal` (`valores/vServPrest/vServ`).
  - "Tomador identificado" = a original tem `toma/CNPJ`, `toma/CPF` ou `toma/NIF`. **`cNaoNIF` não conta**. Se
    identificado, a substituta precisa ter **o mesmo tipo e o mesmo número**. Nome, endereço e e-mail podem mudar.
  - "Local da prestação" = conteúdo de `serv/locPrest` (`cLocPrestacao` **ou** `cPaisPrestacao`).
  - `vServMoeda`, descrição, NBS e demais campos podem mudar (respeitadas as outras regras da DPS).
- **R-SUB-6** Consequência para ME/EPP (o caso do dono): **valor e competência não se corrigem por substituição.** A
  tela de substituição mostra competência e valor **travados** (somente leitura) quando a regra trava, e explica:
  "Para corrigir o valor ou a competência, cancele esta nota e emita outra." O servidor valida de novo (não confie no
  formulário).
- **R-SUB-7** Regras do município (só como rejeição): prazo (E0050, até 2 anos; não vale para motivos `01`/`02`),
  nota sem tomador identificado (E0056), alteração da identificação do "não emitente", isto é, tomador ou
  intermediário (E0058). **Risco conhecido**: o tomador do exterior com `cNaoNIF` pode não contar como identificado;
  se Belo Horizonte ligou E0056, essas notas só podem ser canceladas. A mensagem de E0056 diz isso. [A1 #183–#185]
- **R-SUB-8** Sucesso: grava a emissão nova com `chave_substituida = <original>`, registra o 105102 provisório na
  original (R-SIT-5), apaga o `danfse.pdf` guardado da original e, em segundo plano, tenta buscar o evento real
  (`GET …/eventos/105102/1` na original). A tela de sucesso mostra as duas notas.
- **R-SUB-9** A substituta é uma NFS-e normal: pode ser substituída ou cancelada depois (nenhuma regra proíbe).
- **R-SUB-10** Versão da substituta = `versao_emissao(cfg)`, isto é, **1.02** (L2 do plano do leiaute 1.02). Casos:
  - Original 1.02 → substituta 1.02 na mesma base. Caminho normal.
  - Original **1.01** em Produção (todas as notas emitidas até a Fase A) → a substituta 1.02 vai para a `/v2` com
    `chSubstda` de uma nota gerada na `/SefinNacional`. **Não se sabe se a `/v2` encontra a nota** (dúvida 11.11 e
    11.3 do plano do leiaute 1.02). Tente; se vier E0044 (nota inexistente) ou E0065 (ambiente gerador diferente),
    mostre: "Esta nota foi emitida no leiaute antigo e a Sefin não permite substituí-la pelo novo. Cancele esta nota
    e emita outra." (o cancelamento de nota 1.01 continua pela base 1.01, R-PED-1).
  - Modo de emergência 1.01 ligado → botão "Substituir" desabilitado ("Substituição indisponível no modo de
    emergência do leiaute 1.01."). Não vale a pena manter substituição no leiaute que sai em 01/2027.

### 3.7 Distribuição pelo ADN (F4)

- **R-ADN-1** Sincroniza por **(ambiente, documento do certificado)**, com o ambiente atual de Configurações e cada
  certificado válido (não vencido). O NSU fica em `Config.adn_nsu["<amb>|<doc>"]`.
- **R-ADN-2** Laço: `nsu = salvo` → `GET /DFe/{nsu}?lote=true` → processa todos os itens → grava `nsu = max(NSU do lote)`
  **depois** de processar → repete até R-API-6 (fim), erro, 429/503 ou o limite R-API-9.
- **R-ADN-3** Primeira sincronização: o usuário escolhe "Desde o início" (NSU 0) ou "A partir de <data>" (padrão:
  1º de janeiro do ano corrente), que usa `PrimeiroNSU(data) - 1` (porque o NSU é exclusive) e cai para 0 se a rota
  não existir.
- **R-ADN-4** Item `NFSE`: lê o XML (D9). Se o emitente (`infNFSe/emit/CNPJ` ou `CPF`) for o documento sincronizado:
  - chave já conhecida → não cria emissão; preenche o XML da nota na pasta se faltar;
  - chave nova → cria `Emissao(origem="adn", …)` (T4.2) e grava `nfse.xml` numa pasta nova.

  Se o documento sincronizado for tomador ou intermediário → **ignora** (conta como "recebidas, ignoradas").
- **R-ADN-5** Item `EVENTO`: se a chave do evento for de uma nota conhecida → grava o evento (substitui provisório,
  R-SIT-5). Senão → ignora (conta).
- **R-ADN-5a** Itens com `TipoDocumento` `DPS`, `PEDIDO_REGISTRO_EVENTO`, `CNC`, `NENHUM` ou desconhecido: ignore,
  conte e **avance o NSU** do mesmo jeito.
- **R-ADN-6** A fila mistura papéis e pode trazer documentos de anos. Não mostre notas recebidas no Histórico (fora
  do escopo).

### 3.8 DANFSe (F1)

- **R-DAN-1** Nota cancelada: marca d'água **"CANCELADA"**; substituída: **"SUBSTITUÍDA"** (só esta, não as duas).
  Diagonal subindo da esquerda para a direita (~55–60°), por cima do conteúdo, tamanho ≥ 50 pt, Helvetica (equivale à
  Arial exigida), cinza K35 (`setFillGray(0.65)`). [NT8 2.5.1/2.5.2]
- **R-DAN-2** Nota substituta: nas informações complementares, **logo depois** de `Inf. Cont.:`, a linha
  `NFS-e Subst.: <chSubstda>`. Hoje o `danfse.py` (~linhas 441–442) escreve o `xInfComp` **sem** o prefixo
  `Inf. Cont.:`: acrescente o prefixo também, como pede a NT. [NT8, Nota 8]
- **R-DAN-3** Campo "Situação da NFS-e" continua sendo a descrição do `cStat` (não muda com eventos): `100` NFS-e
  Gerada, `102` NFS-e de Decisão Judicial ou Administrativa, `103` NFS-e Avulsa, `107` NFS-e MEI; texto acima de 37
  caracteres é cortado com "..." (`NFS-e de Decisão Judicial ou Administ...`). Remova o `101`, que não existe. [NT8 2.4.5, XSD `TStat`]
- **R-DAN-4** `danfse.gerar(nfse_xml, situacao=None)`: `situacao` em `{"cancelada", "substituida", None}`. A rota
  `/emissoes/{chave}/danfse.pdf` passa a situação atual. O `POST /danfse` (XML avulso) continua sem situação.

### 3.9 Mensagens de erro (seção obrigatória para todas as features)

Toda rejeição mostra **o que fazer** e o código. Implementar como um dicionário `eventos.MENSAGENS` (código →
texto) usado por cancelamento, análise e sincronização; a substituição acrescenta os seus em `dps` (ou reaproveita).
Códigos sem entrada mostram a descrição da Sefin como vier.

| Códigos | Texto ao usuário (base; adapte o nome do município/documento) |
|---|---|
| E0714, E1980 | "A Sefin recusou a assinatura do pedido. Isso é um defeito do app: reporte o problema (E0714)." |
| E0715, E0716, E1983, E1986, E1200–E1209 | "O certificado foi recusado (vencido, revogado ou fora do padrão ICP-Brasil). Confira em Configurações." |
| E0717, E1989, E1225, E1226, E1228, E1229, E1242, E1827 | "O pedido saiu com defeito de formato. É um defeito do app: reporte o problema (código)." |
| E1235 | Mesmo texto da R-VER-4 do plano do leiaute 1.02 (por ambiente). |
| E0812, E0815 | "Use o certificado do CNPJ <doc> (ou de outro estabelecimento da mesma raiz) para esta nota." Para CPF: "Use o certificado do CPF <doc>." |
| E1991 | "Use o certificado do próprio CNPJ <doc> (a Sefin não aceitou o de outro estabelecimento)." |
| E0813, E0816 | "O autor do pedido não é quem pode registrar este evento. É um defeito do app: reporte o problema (código)." |
| E1843 | "A data do pedido ficou no futuro. Confira o relógio do computador e tente de novo." |
| E0802 | (não mostrar direto: aplicar R-CAN-6) |
| E1260, E1825 | "Esta versão do leiaute não é mais aceita. Atualize o app." |
| E1831 | "A nota ainda não chegou ao Ambiente Nacional. Espere alguns minutos e tente de novo." |
| E1845, E0831 | "Esta nota é de outro ambiente. Isso é um defeito do app: reporte o problema (código)." |
| E0840 | "Não é possível cancelar: a nota já tem o evento '<nome>'. Atualize a situação." (+ R-CAN-6) |
| E0848 | "Não é possível pedir a análise fiscal: a nota já tem o evento '<nome>'." |
| E0822 | "O prazo de cancelamento definido pela prefeitura de <município> acabou. Você pode pedir o cancelamento por análise fiscal." (+ botão) |
| E0823 | "O valor da nota passa do limite de cancelamento direto da prefeitura. Peça o cancelamento por análise fiscal." (+ botão) |
| E0824 | "A prefeitura não permite cancelar direto nota sem tomador identificado. Peça o cancelamento por análise fiscal." (+ botão) |
| E0820, E0844, E0846, E0066, E0076 | "A prefeitura bloqueou este evento para esta nota. Procure a prefeitura de <município>." |
| E0827, E0074 | "A nota já tem tributos recolhidos. Procure a prefeitura de <município>." |
| E0042 | "A nota a substituir é de outro emitente ou município. Escolha uma nota deste prestador." |
| E0044 | "A Sefin não encontrou a nota a substituir neste ambiente." |
| E0046 | "A nota a substituir já foi cancelada ou substituída. Atualize a situação." |
| E0050 | "O prazo de substituição definido pela prefeitura acabou. Cancele (ou peça análise fiscal) e emita outra." |
| E0056 | "A prefeitura não permite substituir nota sem tomador identificado (CPF/CNPJ/NIF). Cancele esta nota e emita outra." |
| E0058 | "A prefeitura não permite mudar o tomador ou o intermediário na substituição." |
| E0059–E0064 | "<descricao devolvida pela Sefin> Para mudar esses campos, cancele esta nota e emita outra." (**não** derive os campos do código; ver R-SUB-5) |
| E0160 | "A opção do Simples Nacional do prestador não confere com o cadastro do Simples na competência da nota. Confira o cadastro do prestador." |
| E0065 | "Esta nota foi gerada por outro sistema emissor e não pode ser substituída por aqui." |
| E0068 | "Há um pedido de análise fiscal em andamento para esta nota. Aguarde a resposta da prefeitura." |
| E0070, E0072 | "A nota já foi confirmada (pelo tomador ou tacitamente) e não pode ser substituída." |
| E0078 | "Com o motivo 'Outros', descreva o motivo da substituição." |
| E2210–E2214 | "O certificado foi recusado pelo Ambiente Nacional. Confira em Configurações." |
| E2241 | "O Ambiente Nacional não reconhece este certificado como parte da nota. Use o certificado do CNPJ <doc>." (e aciona o plano B da T1.1) |
| E2243–E2247 | "Consulta recusada pelo Ambiente Nacional (código). Reporte o problema." |
| E2220, E2230, E2240 | (não são erro: "nenhum documento"; ver R-API-6/7) |
| E999 | "Falha no Ambiente Nacional. Tente mais tarde (o texto traz um identificador para o suporte)." |

## 4. Fase 0: fundação (sem tela)

Um PR, vários commits. Nada visível muda para o usuário. Todas as tarefas com testes.

### T0.1 Clientes HTTP testáveis — `sefin.py`
- `SefinClient.__init__(…, transport: httpx.BaseTransport | None = None)`, repassado ao `httpx.Client`.
- `decodificar_xml_b64(valor: str) -> bytes` (R-API-3), usado por todos os pontos que hoje chamam `ungzip_b64`.
- `registrar_evento(chave: str, pedido_assinado: bytes) -> ResultadoEvento(evento_xml: bytes | None, resposta: dict)`
  (R-API-1/2). Status ≥ 400 → `SefinError`. 201/200 sem `eventoXmlGZipB64` → `ResultadoEvento(None, …)` (R-SIT-5).
- `consultar_evento(chave: str, tipo: str, seq: int = 1) -> bytes | None` (R-API-3; 404 → `None`).
- **Não** crie `consultar_eventos` (listagem): ela não existe (seção 1, item 5).
- Base por versão: use `sefin.base_sefin(ambiente, versao)` e `SefinClient(cert, ambiente, versao, …)` da TA.2 do
  plano do leiaute 1.02 (L1). Se esta fase vier antes, crie-as exatamente como está lá (restrita → base única;
  Produção 1.01 → `/SefinNacional`; Produção 1.02 → `/v2`).

### T0.2 Modelo e armazenamento — `models.py`, `storage.py`
- `Emissao`: acrescente, todos com default: `origem: Literal["app", "adn"] = "app"`,
  `versao_leiaute: str = "1.01"`, `chave_substituida: str = ""`. Torne `template_id` e `template_nome` opcionais
  (`= ""`). Teste que uma linha antiga do `.jsonl` continua validando.
- `Config`: `adn_nsu: dict[str, int] = {}` e `adn_sincronizado_em: dict[str, str] = {}` (chave `"<amb>|<doc>"`).
- `storage._trava = threading.RLock()` em `save_config`, `save_emissao` e no índice de eventos (D7);
  `atualizar_config(fn: Callable[[Config], None]) -> Config` (carrega, aplica, grava, sob a trava).
- **Obrigatório:** converter para `atualizar_config` **todos** os pontos que hoje fazem `load_config` … `save_config`
  com um `cfg` carregado antes (senão eles sobrescrevem o `adn_nsu` gravado pela thread da F4). Na revisão foram
  achados em `app.py` perto das linhas 138 (`info_certificados`), 786 e 809 (`emitir`, depois de até 60 s de rede),
  984, 1005, 1018, 1032 e 1078; confira com `grep -n "save_config" src/easy_nfse/*.py` e não deixe nenhum de fora.
- `save_emissao` passa a gravar os arquivos com `_write_private` (hoje usa `write_bytes`) e aceita
  `dps_xml: bytes | None` (notas vindas do ADN não têm a DPS separada; ela está dentro do `nfse.xml`).
- Índice de eventos `EVENTOS_INDEX = DATA_DIR / "eventos.json"`, formato:
  ```json
  {"<chave>": {"atualizado_em": "2026-12-13T10:00:00-03:00",
               "eventos": [{"id": "EVT…", "tipo": "101101", "n_seq": 1, "dh_proc": "…", "c_motivo": "1",
                            "x_motivo": "…", "ch_substituta": "", "cod_evento_bloqueado": "", "id_bloqueio": "",
                            "arquivo": "emissoes/<pasta>/eventos/EVT….xml", "provisorio": false}]}}
  ```
  Funções: `salvar_evento(chave, xml: bytes) -> EventoLido`, `registrar_provisorio(chave, tipo, **campos)`,
  `eventos_de(chave) -> list[EventoLido]`, `indice_eventos() -> dict` (uma leitura para listar o Histórico inteiro),
  `marcar_atualizado(chave)`. Gravar o evento real remove o provisório do mesmo tipo. Evento repetido (mesmo `id`)
  não duplica.
- `invalidar_danfse(e: Emissao)`: apaga `danfse.pdf` da pasta, se existir.
- Acrescente `EVENTOS_INDEX` e qualquer caminho novo à fixture `dados` (`tests/conftest.py`).

### T0.3 Eventos — novo módulo `eventos.py`
- Constantes: `TIPOS` (código → `xDesc` literal, nome do ADN, efeito; R-SIT-1, R-PED-10), `MENSAGENS` (seção 3.9),
  `LIBERADO_EM_PRODUCAO = False` (D8).
- `normalizar_motivo(texto: str) -> str` (R-PED-11; levanta `EventoError` com mensagem que diz o que fazer).
- `montar_pedido(chave, tipo, autor_doc, ambiente, c_motivo, x_motivo, *, versao, agora=None)` (`versao` obrigatório:
  a da nota, ou 1.02 na Produção restrita, R-PED-1)
  -> tuple[etree._Element, str]` (R-PED-1…7, 10, 12). Só aceita `tipo` em `{"101101", "101103"}`.
- `ler_evento(xml: bytes) -> EventoLido` (dataclass; D9, R-SIT-3).
- `situacao(eventos: list[EventoLido]) -> Situacao` (dataclass: `estado` em `autorizada | cancelada | substituida |
  analise_pendente`, `ch_substituta`, flags `indeferida`, `confirmada` (com quem confirmou: prestador, tomador ou
  intermediário), `confirmada_tacita`, `rejeitada`, `anulacao_rejeicao`, `bloqueios: set[str]` com os `codEvento`
  bloqueados e ainda sem desbloqueio).
- `pode_cancelar(s) -> tuple[bool, str]`, `pode_pedir_analise(s) -> tuple[bool, str]`,
  `pode_substituir(s) -> tuple[bool, str]` (R-CAN-2/4, R-ANA-1, R-SUB-4): a string é o motivo para a tela.
- `dps.py`: `_schema(versao, nome)` e `validar_xsd(root, versao, nome="DPS")`, exatamente como na TA.1 do plano do
  leiaute 1.02 (cache por `(versao, nome)`, sem `maxsize=1`: DPS e pedido não podem se expulsar do cache).
  `ver_aplic()` compartilhado (R-PED-5).
- `util.chave_valida(chave) -> bool` (D10) e `util.documento_da_chave(chave) -> str` (R-CHV-2).

### T0.4 Cliente do ADN — novo módulo `adn.py`
- `BASE_ADN` (R-API-4), `AdnError(SefinError)`.
- `AdnClient(cert, ambiente, verificar_tls=True, timeout=60, transport=None)`, context manager, mesmo mTLS do
  `SefinClient` (reaproveite `cert.ssl_context`).
- `dfe(nsu: int, cnpj_consulta: str | None = None) -> LoteAdn(status, itens: list[DocAdn], erros, alertas, http)`
  (R-API-5/6/10).
- `eventos_da_nota(chave) -> list[DocAdn]` (R-API-7; só `EVENTO`).
- `primeiro_nsu(data: date) -> int | None` (R-API-8).
- `DocAdn(nsu: int, chave: str, tipo_documento: str, tipo_evento: str | None, xml: bytes, gerado_em: str)`.
- 429/503 → `AdnError` com `tentar_mais_tarde=True`.

### T0.5 Fábricas e falsos para testes
- `app.criar_sefin(cert, ambiente)` e `app.criar_adn(cert, ambiente)`: as rotas usam só elas.
- `tests/fakes.py`: transportes `httpx.MockTransport` com respostas roteirizadas nos formatos da seção 3.3 (inclusive
  `erro` em lista e em objeto, `arquivoXml` com duas camadas, 404 de fim de fila, `REJEICAO` sem `Erros`), e
  construtores de XML sintético: `nfse_xml(...)` (a partir de `tests/test_core._nfse`, com `subst` e `opSimpNac`
  opcionais) e `evento_xml(chave, tipo, n_seq=1, **campos)`.

### T0.6 Teste de assinatura do pedido
- Duplicar `test_assinatura_valida_com_xmlsec` para o `pedRegEvento` (montar → validar XSD → assinar → `xmlsec`
  verifica → adulterar → falha). Também conferir: `Signature` é o último filho de `pedRegEvento`, sem prefixo;
  `Reference/@URI == "#" + id`.

### T0.7 Script do dono para conferir o contrato (opcional, não executado por agentes)
- `scripts/swagger_nfse.py`: com um certificado escolhido pelo dono (caminho e senha por argumento/variável de
  ambiente, **nunca** lendo `data/` sozinho), baixa por mTLS os Swaggers de Produção restrita (Sefin
  `…/SefinNacional/swagger/docs/v1` ou o link achado no HTML de `…/API/SefinNacional/docs/index`; ADN
  `…/contribuintes/swagger/v1/swagger.json` e `…/parametrizacao/swagger/v1/swagger.json`) para uma pasta escolhida
  e imprime as rotas e os nomes de campo usados pelo plano. Só `GET`. Serve ao portão G1.

### T0.8 Documentação
- `AGENTS.md`: corrigir o item da NT 009 (seção 1, item 1), acrescentar `eventos.py` e `adn.py` ao mapa do código,
  as decisões D1–D10 em forma curta e a armadilha "a Sefin não lista eventos; use o ADN".
- Commits: `refactor(sefin): aceitar transport e decodificar xml em uma ou duas camadas`,
  `feat(storage): guardar eventos por nota e proteger gravações com trava`,
  `feat(eventos): montar pedido de registro de evento e derivar a situação`,
  `feat(adn): cliente da distribuição por NSU`, `test: …`, `docs(agents): …`.

### Critérios de aceite da Fase 0
- `uv run pytest -q` verde; nenhum teste usa rede.
- Pedidos `e101101` e `e101103` gerados validam no XSD e passam no `xmlsec`.
- `situacao()` cobre cada linha da tabela R-SIT-1 e a precedência R-SIT-2; `pode_*` cobre cada célula das colunas
  E, F e G da matriz (tabela em `pesquisa/eventos-regras.md` §4.1, com a correção de E0070/E0072 da R-SUB-4).
- Um `emissoes.jsonl` antigo (sem os campos novos) carrega.

## 5. Feature 1: situação da nota

### Escopo
Atualizar e mostrar a situação de cada nota; diálogo de detalhes com a linha do tempo dos eventos; DANFSe com marca
d'água; estatísticas sem notas canceladas.

### Tarefas
- **T1.1 Atualizar situação** — `app.atualizar_eventos(e: Emissao) -> list[EventoLido]`:
  1. certificado pela D4 (sem certificado válido → erro "Adicione o certificado do CNPJ <doc>");
  2. `AdnClient(…, e.ambiente).eventos_da_nota(chave)` → `storage.salvar_evento` para cada um;
  3. **plano B** na Sefin (`consultar_evento`, seq 1, para `101101`, `105102`, `101103`, `105104`, `105105` e
     `305101`) quando:
     - o ADN falhar: erro de rede, `AdnError` ou **E2241** (R-API-7); ou
     - o ADN responder E2240 (nenhum evento) e a nota tiver menos de 30 dias, porque o ADN só tem o que já foi
       compartilhado e pode estar atrasado (dúvida 11.6). Neste caso basta `101101` e `105102`.
     Antes de **habilitar Cancelar ou Substituir** (F2/F3), consulte sempre `101101` e `105102` na Sefin, mesmo com o
     ADN em dia;
  4. `storage.marcar_atualizado(chave)`.
  Rotas: `POST /emissoes/{chave}/eventos/atualizar` (devolve o partial de detalhes) e
  `GET /emissoes/{chave}/eventos/{id}.xml` (download, com a mesma proteção de caminho de `/emissoes/{chave}/{arquivo}`).
  **Ordem das rotas:** `GET /emissoes/{chave}/{arquivo}` (`baixar_arquivo`, `app.py` ~888) casa com qualquer
  `/emissoes/{chave}/<nome>` e responde 404 para nomes fora da lista. Declare as rotas novas (`/detalhes`,
  `/cancelar`, `/substituir`, `/eventos/...`) **antes** dela, e teste que cada uma responde.
- **T1.2 Diálogo "Detalhes da nota"** — `<dialog id="nota">` em `base.html` (altura **definida**, por causa do
  WKWebView; siga o `#notas`) e `GET /emissoes/{chave}/detalhes` → `partials/nota_detalhes.html`: situação (selo),
  dados (número, competência, tomador, valor, ambiente, origem), "Substitui a NFS-e …" / "Substituída pela NFS-e …"
  com link, linha do tempo dos eventos (data, nome, motivo, link do XML), "Atualizado em …" + botão "Atualizar
  situação", e a área de ações (F2/F3 acrescentam botões; aqui só o espaço).
- **T1.3 Histórico** — selo por situação na coluna NFS-e (`historico.html:99-104`):
  - autorizada → selo atual (`text-sucesso`);
  - cancelada → `text-perigo` + ícone `ban`;
  - substituída → `text-texto-2` + ícone `replace`;
  - análise pendente → `text-acento` + ícone `clock-exclamation`;
  - Produção restrita: hoje o selo "teste" **substitui** o "autorizada" (`historico.html:101-102`). Mantenha isso
    para notas autorizadas de restrita; para as demais situações, mostre o selo da situação **e** o "teste".
  Ação nova "Detalhes" (ícone `list-details`) que abre o diálogo. Linha de nota cancelada/substituída com valor
  riscado (`line-through`) e opacidade menor. Filtro por situação com o padrão `data-filtro` (chips: Todas,
  Autorizadas, Em análise, Canceladas, Substituídas). Ao receber `HX-Trigger: {"nota-atualizada": {"chave": …}}`, o `app.js`
  recarrega a lista (`htmx.ajax('GET', location.href, {target: '#lista-emissoes', select: '#lista-emissoes',
  swap: 'outerHTML'})`; crie o `id`).
- **T1.4 Outros lugares** — `_emissoes.html` (home), "Última emissão" dos cards da home (dados em `app.py` ~300-303,
  selo em `index.html` ~160-197) e
  `emitir.html:172-184` mostram o selo de situação. As páginas usam `storage.indice_eventos()` (uma leitura) e
  **não** abrem `.pfx` (há teste: `test_paginas_nao_abrem_os_pfx`).
- **T1.5 Estatísticas** — `estatisticas.resumir(…, situacoes: dict[str, str] | None = None)` (R-SIT-6). Texto
  "autorizadas" (`historico.html:40`) passa a contar só as válidas; acrescente "N canceladas" quando > 0.
- **T1.6 DANFSe** — R-DAN-1…4; a rota de download regera o PDF se a situação mudou (o `danfse.pdf` é apagado em
  `invalidar_danfse`). Cuidado com o teste do PDF (`tests/test_core.py:256-271`): texto girado sai embaralhado no
  `pdfplumber`; teste a marca d'água procurando a string no conteúdo da página ou com `extract_words` e ângulo.
- **T1.7** Ícones novos (`ban`, `replace`, `list-details`, `cloud-download`, `file-x`): rode
  `uv run python scripts/icones_tabler.py`. `dados_demo.py`: notas cancelada, substituída/substituta e em análise.

### Testes obrigatórios (além dos da Fase 0)
- Atualização usa o ADN e cai para a Sefin quando o ADN falha; grava os eventos; usa `e.ambiente` (nota de restrita
  com config em Produção consulta restrita) (D3).
- Histórico mostra os quatro selos; filtro por situação; estatísticas excluem cancelada/substituída nos dois períodos.
- DANFSe: marca d'água presente só quando deve; "NFS-e Subst.:" na substituta; `107` e o corte em 37 caracteres.
- Telas: claro, escuro e 390 px (regra do `AGENTS.md`).

### Commits sugeridos
`feat(eventos): atualizar a situação da nota pelo ADN com plano B na Sefin`, `feat(ui): mostrar situação e eventos
da nota no histórico`, `feat(danfse): marca d'água de nota cancelada ou substituída`, `fix(danfse): situações do
leiaute (107, corte em 37 caracteres)`, `feat(ui): estatísticas sem notas canceladas`.

## 6. Feature 2: cancelamento e análise fiscal

### Fluxo
1. No diálogo de detalhes (T1.2), botão **"Cancelar nota"** (`btn-ghost` com ícone `ban`; não é `btn-perigo`, que é
   só para confirmar). Desabilitado com o motivo quando `pode_cancelar` for falso, quando
   `e.ambiente == "1" and not eventos.LIBERADO_EM_PRODUCAO` ("O cancelamento em Produção será liberado depois de
   testado em Produção restrita.") ou sem certificado válido para o documento da chave.
2. `GET /emissoes/{chave}/cancelar?tipo=101101` → formulário no mesmo diálogo (troca o conteúdo): motivo (rádios 1, 2,
   9 com os textos de R-PED-10), descrição (`textarea`, contador de 15–255 com a normalização R-PED-11 aplicada no
   cliente só como prévia), aviso do que acontece ("A nota fica cancelada para todos. Não é possível desfazer."), e
   em Produção o aviso de produção. R-CAN-3: se os eventos têm mais de 10 minutos, atualiza antes de mostrar.
3. Envio: `POST /emissoes/{chave}/cancelar` com `hx-confirm` (em Produção, `data-confirm-perigo` com o título
   "Cancelar NFS-e em PRODUÇÃO").
4. Servidor (`app.registrar_evento_da_nota(e, tipo, c_motivo, x_motivo)`):
   1. `storage.find_emissao`; 404 se não existir.
   2. Revalida `pode_cancelar`/`pode_pedir_analise`, D8 e o certificado (D4).
   3. `montar_pedido` → `validar_xsd` → `cert.assinar(raiz, id)` → `serializar`.
   4. `with _emissao_em_andamento(), criar_sefin(cert, e.ambiente) as cli: cli.registrar_evento(chave, xml)`.
   5. Sucesso → R-CAN-7 → partial de sucesso no diálogo + `HX-Trigger: nota-atualizada`.
   6. `SefinError` → mensagem da seção 3.9; para E0822/E0823/E0824 o partial traz o botão "Pedir cancelamento por
      análise fiscal" (que abre o mesmo formulário com `tipo=101103`); para E0840 aplica R-CAN-6.
   7. `httpx.TimeoutException`/`HTTPError` → R-CAN-6 (consulta antes de oferecer nova tentativa).
5. Guarde também o pedido enviado (`emissoes/<pasta>/eventos/PRE….xml`) para suporte.

### Análise fiscal
Mesmo formulário e mesma rota com `tipo=101103` (título "Pedir cancelamento por análise fiscal"; texto explicando que
a prefeitura decide e que a nota continua válida até lá). Regras R-ANA-1/2. Depois de enviada, a situação fica
"análise pendente".

### Testes obrigatórios
- Pedido enviado: XSD, assinatura, Id, `xDesc` exato, autor = documento da chave, `tpAmb` = ambiente da nota, corpo
  JSON com `pedidoRegistroEventoXmlGZipB64` (inspecione a requisição no transporte falso).
- Sucesso grava o evento, apaga o `danfse.pdf` e muda a situação.
- Cada código das linhas de cancelamento da seção 3.9 mostra a mensagem certa; E0822/E0823/E0824 oferecem análise.
- R-CAN-6: timeout + evento existente → sucesso; timeout + 404 → "Tentar de novo"; E0840 com evento existente → sucesso.
- Botão bloqueado por cada evento da regra R-CAN-2; liberado com rejeição; R-CAN-4 com confirmação expressa;
  análise liberada com confirmação tácita.
- D8: nota de Produção não pode ser cancelada com `LIBERADO_EM_PRODUCAO = False` (rota recusa, não só o botão).
- `xMotivo` com 14 caracteres, com "–", com quebra de linha, com emoji.
- `_emissao_em_andamento` ativo durante o envio.

### Commits sugeridos
`feat(eventos): cancelar NFS-e pela Sefin (e101101)`, `feat(eventos): pedir cancelamento por análise fiscal (e101103)`,
`docs(agents): regras de cancelamento e armadilhas da API de eventos`.

## 7. Feature 3: substituição

### Fluxo
1. Botão **"Substituir"** (ícone `replace`) no diálogo de detalhes. Desabilitado com o motivo por `pode_substituir`
   (R-SUB-4), por D8 e se a nota não for de um prestador com cadastro.
2. `GET /emissoes/{chave}/substituir`:
   - garante o XML original (pasta da nota; senão `baixar_xml(cfg)(chave)` e grava);
   - acha o template: `e.template_id` se existir **e** o prestador do template tiver o documento da chave; senão,
     página curta "Para substituir, crie um template a partir desta nota" com botão que usa o importador existente
     (`importers.de_arquivo` com o `nfse.xml` guardado) e volta para cá;
   - redireciona para `/templates/{id}?substituir={chave}`.
3. Página de emissão em **modo substituição** (`pagina_emissao` lê `substituir`):
   - faixa no alto da folha: "Substituindo a NFS-e nº <n> de <competência> (<valor>)", com link para os detalhes;
   - competência e valor pré-preenchidos com os da original e **somente leitura** quando R-SUB-5 travar (para
     ME/EPP, sempre); com o valor travado, **esconda o botão da PTAX** (`app.js` ~121-136 escreve em `[name=valor]`
     mesmo com `readonly`);
   - tomador: o da **nota original**, não o do template. Use o cadastro cuja chave (`storage.chave_tomador`) bate
     com o tomador do XML original; se não existir, crie-o a partir do XML (`storage.vincular_*`, como o importador).
     Quando o tomador estiver travado, a troca fica desabilitada;
   - bloco "Motivo da substituição": select de R-SUB-2 (99 pré-selecionado) + descrição (obrigatória com 99);
   - o resto da emissão (descrição, NBS, comExt…) funciona como hoje.
4. Revisão (`partials/revisao.html`): mostra "Esta nota substitui a NFS-e <n> (chave …). A original será cancelada."
   e leva `substituir`, `subst_c_motivo` e `subst_x_motivo` nos campos ocultos até `/emitir`. Em Produção, o
   `hx-confirm` diz que a original será cancelada.
5. `dps.py`:
   - `DadosEmissao.subst: Substituicao | None = None` (`chave`, `c_motivo`, `x_motivo`);
   - `montar` escreve `subst` entre `cLocEmi` e `prest` (R-SUB-1);
   - `validar_substituicao(original_xml: bytes, t: Template, d: DadosEmissao) -> None` levanta `DPSError` com as
     mensagens da seção 3.9 para R-SUB-3, R-SUB-5 (campos travados) e E0078. Chamada por `revisar` e por `emitir`.
6. `emitir`: igual ao de hoje, mais `validar_substituicao` antes de montar, e R-SUB-8 no sucesso
   (`Emissao.chave_substituida`). Rejeições da Sefin usam a seção 3.9.
   **E0014 em modo substituição:** o fluxo atual (`app.py` ~783-793) só mostra a nota existente e não grava
   `Emissao`. Se a resposta da substituta se perdeu (timeout) e o reenvio devolve E0014, nunca se registrariam
   `chave_substituida` nem o 105102 provisório. Então, em modo substituição: pegue a chave por `consultar_dps`, baixe o
   XML (`consultar_nfse`), confira que ele tem `subst/chSubstda` igual à original, grave a `Emissao` (se a chave ainda
   não estiver no `.jsonl`, R-CHV-3) e aplique R-SUB-8.
7. Também validar que a original é do mesmo **ambiente** que a emissão atual (`cfg.ambiente == e.ambiente`); senão
   "Esta nota é de <ambiente>; mude o ambiente em Configurações para substituí-la."

### Testes obrigatórios
- DPS com `subst` valida no XSD, `subst` na posição certa, `cMotivo` com 2 dígitos, `xMotivo` obrigatório com 99.
- Matriz R-SUB-5: um teste por linha (9 combinações), com campo travado alterado → `DPSError` com o código certo; e
  campos livres alterados → passa. Tomador: original com CNPJ → trocar CNPJ falha, trocar nome passa; original com
  `cNaoNIF` → trocar passa (não identificado).
- R-SUB-3: chave de outro CNPJ ou município → recusa local.
- R-SUB-4: cada evento bloqueante desabilita o botão e a rota recusa.
- Sucesso: `Emissao.chave_substituida`, 105102 provisório na original, `danfse.pdf` da original apagado, situação da
  original = substituída; ao ler o evento real, o provisório some.
- E0014 na substituta: grava a `Emissao` com `chave_substituida` e o provisório (passo 6); sem duplicar se já existir.
- Opção do Simples do prestador diferente da original → aviso e exigência de confirmação (R-SUB-5).
- R-SUB-10: original 1.01 + E0044/E0065 na `/v2` → mensagem "cancele e emita outra"; modo de emergência 1.01 →
  substituição desabilitada.
- Tomador da substituta = o da original, mesmo quando o template aponta outro cadastro.
- Modo substituição: campos travados aparecem `readonly`; o servidor recusa valor alterado mesmo se o formulário
  vier adulterado.

### Commits sugeridos
`feat(dps): grupo subst e validação dos campos travados na substituição`, `feat(ui): emitir em modo substituição a
partir do histórico`, `docs(agents): regras de substituição (E0059–E0064)`.

## 8. Feature 4: sincronização pelo ADN

### Fluxo (tarefas T4.1 a T4.6, na ordem dos passos)
1. **Configurações**, nova seção "Ambiente Nacional" (abaixo da lista de certificados): para cada certificado válido,
   no ambiente atual, "Último NSU", "Sincronizado em" e botão **"Sincronizar"**; na primeira vez, escolha entre
   "Desde o início" e "A partir de <data>" (R-ADN-3).
2. `POST /adn/sincronizar` (`certificado_id`, `inicio`) dispara a thread (padrão de `atualizacao.py`: trava de
   módulo, estado em memória, nunca deixa exceção escapar); `GET /adn/estado` devolve o partial com polling a cada
   2 s enquanto roda (`hx-trigger="every 2s"` só enquanto `rodando`).
3. `sincronizacao.sincronizar(cert, ambiente, doc, inicio) -> ResumoSync` (módulo novo `sincronizacao.py`, que
   **não** importa `app`): laço R-ADN-2, itens por R-ADN-4/5/5a, NSU gravado por `storage.atualizar_config` depois de
   cada lote. Quem envolve a execução em `_emissao_em_andamento()` é a **thread criada em `app`** (o contador está em
   `app.py`; importar `app` de dentro de `adn.py`/`sincronizacao.py` criaria importação circular). Estado exposto:
   `rodando`, `lotes`, `notas_novas`, `eventos_novos`, `ignorados`, `nsu`, `erro`, `tentar_mais_tarde`.
4. **T4.2** `importers/nfse_xml.emissao_de_nfse(xml: bytes) -> Emissao`: `chave` (`infNFSe/@Id` sem "NFS"),
   `numero_nfse` (`nNFSe`), `id_dps` (`infDPS/@Id`), `serie`, `n_dps`, `ambiente` (`infDPS/tpAmb`), `competencia`
   (`dCompet`), `valor` (`vServ`), `valor_moeda`/`moeda` (`comExt/vServMoeda`, `tpMoeda` → código pelo
   `dominios.MOEDAS`), `tomador` (`toma/xNome`), `prestador_id`/`tomador_id` (cadastros existentes pela chave única
   do `storage`; **não** cria cadastro), `emitida_em` (`infNFSe/dhProc` convertido para `America/Sao_Paulo`, sem
   fuso, como as demais), `origem="adn"`, `versao_leiaute` (`NFSe/@versao`), `chave_substituida` (`subst/chSubstda`).
   A pasta usa a data de `dhProc`.
5. Notas `origem="adn"` aparecem no Histórico com "Emitida fora do app" no lugar do template; não aparecem nos cards
   da home (não têm template). Entram nas estatísticas (são notas do prestador).
6. Sem sincronização automática nesta entrega (só sob demanda). Registre como melhoria futura.

### Testes obrigatórios
- Paginação: dois lotes + 404 E2220 → para, NSU = maior recebido, gravado só depois de processar.
- NSU exclusive: a segunda chamada usa o maior NSU, sem +1.
- Dedupe: nota emitida pelo app que volta pelo ADN não cria linha nova.
- Nota em que o documento é tomador → ignorada e contada.
- Evento de nota conhecida → gravado; de nota desconhecida → ignorado; substitui provisório.
- `REJEICAO` sem `Erros` → repete uma vez com `cnpjConsulta`.
- 429 → para com `tentar_mais_tarde`; erro no meio não perde o NSU já gravado.
- `PrimeiroNSU`: 405 → começa do 0; 404 com `NENHUM_DOCUMENTO_LOCALIZADO` → tenta o dia seguinte; 31 dias sem
  documento → avisa e não sincroniza (R-API-8).
- Itens `DPS`/`PEDIDO_REGISTRO_EVENTO`/`CNC`/`NENHUM` → ignorados, contados, NSU avança (R-ADN-5a).
- `emissao_de_nfse` com nota de exportação (comExt, `cNaoNIF`), com `subst` e com chave 1.02 alfanumérica (só leitura).
- A trava: sincronização e gravação de numeração ao mesmo tempo não perdem nenhuma das duas.

### Commits sugeridos
`feat(adn): sincronizar notas e eventos pela distribuição por NSU`, `feat(importador): criar emissão a partir do XML
da NFS-e`, `feat(ui): sincronização com o Ambiente Nacional em Configurações`.

## 9. Estratégia de testes

- **Sem rede, sempre.** Clientes por `transport` falso (T0.5) ou fábricas trocadas por `monkeypatch`. Um teste que
  tentar abrir conexão deve falhar (considere um `autouse` que troca `httpx.HTTPTransport` por um que levanta).
- **XML sintético**, nunca notas reais. Os formatos JSON dos falsos seguem a seção 3.3 e `pesquisa/api-contrato.md`.
- Cada regra `R-*` tem teste; o nome ou a docstring cita a regra.
- Rotas com `fastapi.testclient.TestClient(webapp.app)`, como em `test_estatisticas.py`/`test_cadastros.py`.
- Assinatura: todo XML assinado novo passa no `xmlsec`.
- Ao fim de cada feature: `uv run pytest -q`, servidor isolado (`EASY_NFSE_DATA=/tmp/x`, `scripts/dados_demo.py`) e
  conferência visual nos temas claro e escuro e em 390 px.

## 10. Portões e roteiro de validação do dono

Agentes **não** executam esta seção: ela usa o certificado real do dono.

- **G0 — leiaute aceito em Produção restrita (antes de F2/F3 chegarem ao dono):** é o portão G1 do plano do leiaute
  1.02 (a restrita só aceita 1.02). Enquanto a Fase A daquele plano não estiver em `main` e o G1 não tiver passado,
  cancelamento e substituição ficam presos em D8. F1 e F4 seguem normalmente.
- **G1 — contrato (opcional):** rodar `scripts/swagger_nfse.py` (T0.7) e comparar com a seção 3.3. Divergência → abrir
  issue e ajustar antes do roteiro.
- **Roteiro em Produção restrita** (registrar cada resultado no PR e as descobertas no `AGENTS.md`):
  1. Emitir a nota A. "Atualizar situação" → autorizada, sem eventos (ou só a própria nota no ADN).
  2. Cancelar A (motivo 1). Conferir 201, evento salvo, selo "cancelada", DANFSe com "CANCELADA". Isto também
     confirma a forma do `Reference` da assinatura (R-PED-8). Na restrita a nota e o pedido são 1.02 (L3 do plano do
     leiaute 1.02); a regra "evento de nota 1.01 vai à `/SefinNacional`" (D3) só se confirma em Produção, no primeiro
     cancelamento real de uma nota 1.01, depois da liberação D8.
  3. Cancelar A de novo pela rota (forçando) → E0840 (ou E0802); conferir que o app consulta o evento e trata como
     sucesso (R-CAN-6).
  4. Emitir B. Substituir B com motivo 99, mudando só a descrição → C emitida, B "substituída", DANFSe de C com
     "NFS-e Subst.:".
  5. Tentar substituir C mudando o valor → recusa **local** (E0063).
  6. Tentar substituir B de novo → recusa local; forçando, anotar o código que a Sefin devolve (dúvida 11.4).
  7. Sincronizar pelo ADN do zero → A, B e C presentes sem duplicar, eventos coerentes, NSU gravado.
  8. Anotar quanto tempo o evento leva para aparecer no ADN depois do POST (dúvida 11.6).
- **Leitura em Produção (permitido, só `GET`):** "Atualizar situação" de uma nota real e uma sincronização do ADN.
  Nenhum evento.
- **Liberação (D8):** depois do roteiro completo, um commit `feat(eventos): liberar cancelamento e substituição em
  produção` troca `LIBERADO_EM_PRODUCAO` para `True`.

## 11. Dúvidas abertas (não resolva por suposição)

| # | Dúvida | Como o código lida até resolver | Como resolver |
|---|---|---|---|
| 11.1 | A Produção restrita aceita só o 1.02? (confiança alta: sim) | D8 + G0 | G1 do plano do leiaute 1.02 |
| 11.2 | O `cNaoNIF` conta como tomador identificado para E0824/E0056/E0058 em BH? | Mensagens da seção 3.9; nada bloqueado localmente por isso | Roteiro 10 com nota de exportação |
| 11.3 | Formato real do 200 de `GET …/eventos/{tipo}/{seq}` | Decodificador aceita os dois (R-API-3) | G1 / roteiro |
| 11.4 | Código ao substituir nota já substituída | Recusa local por R-SUB-4 | Roteiro passo 6 |
| 11.5 | E0822/E0823/E0824 valem para a análise fiscal? | Não bloqueia localmente | Só se acontecer |
| 11.6 | Atraso entre o POST do evento e o ADN | Plano B na Sefin (T1.1) e evento provisório | Roteiro passo 8 |
| 11.7 | `GET/HEAD /dps/{id}` exige 42 dígitos sem o prefixo `DPS` (E2400)? | Fora deste plano (tarefa lateral 12.2) | Teste do dono em restrita |
| 11.8 | Tamanho máximo do lote do ADN e existência de `PrimeiroNSU` em restrita | Laço não depende do tamanho; R-API-8 cai para 0 só se a rota não existir | Roteiro passo 7 |
| 11.9 | Qual versão do Anexo II a base 1.01 aplica aos eventos de notas 1.01 (E1991 × E0812) | Trata os dois conjuntos de códigos; certificado exato primeiro (D4) | Primeiro cancelamento real de nota 1.01 |
| 11.10 | Como o desbloqueio (305103) aponta o bloqueio (`idBloqOfic` × `@Id` sem `EVT`) | Inferência da R-SIT-1 | Só quando aparecer caso real |
| 11.11 | A `/v2` aceita substituta 1.02 de uma nota emitida na `/SefinNacional` (1.01)? | Tenta; E0044/E0065 → "cancele e emita outra" (R-SUB-10) | Primeira substituição real de nota 1.01 |

## 12. Fora de escopo (tarefas laterais registradas)

1. **Leiaute 1.02 (NT 009)**: planejado em [`docs/leiaute-102/plano.md`](../leiaute-102/plano.md). A Fase A de lá é
   pré-requisito para testar F2/F3.
2. **`/dps/{id}` com 42 dígitos**: coberto pela R-VER-3 do plano do leiaute 1.02 (TA.2).
3. **Monitor da documentação e issue #26**: Fase F do plano do leiaute 1.02 (correções do monitor, retrato e
   fechamento da issue).
4. **Manifestação** (confirmar/rejeitar nota recebida): vai para o ADN, sem assinatura; só faz sentido com notas
   recebidas, que este plano ignora.
5. **Parâmetros municipais** (`adn…/parametrizacao`): alíquota, regimes, retenções. Úteis para validar antes de
   emitir; não trazem prazo de cancelamento.
6. **Sincronização automática** periódica e notas recebidas (como tomador) no app.
