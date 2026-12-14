# Leiaute NFS-e v1.01 → v1.02 (NT 009): comparação estrutural dos XSDs e impacto no easy-nfse

Data: 13/12/2026. Fontes comparadas:

- **v1.01**: `src/easy_nfse/xsd/` (cópia do repositório, com o patch `^...$` já aplicado).
- **v1.02**: `esquemas-xsd-v1.02-20261208.zip` (gov.br), extraído em
  `<rascunho>/docs/xsd102/x/1.02/`.

Ferramentas (todas em `<rascunho>/scripts/`, rodadas com
`.venv/bin/python -I`):

| Script | O que faz |
|---|---|
| `comparar_xsd.py` | Carrega os dois conjuntos com lxml (sem DTD/entidades/rede) e compara cada `simpleType`, `complexType` e elemento global: partículas (ordem, grupo sequence/choice, `minOccurs`/`maxOccurs`, tipo), atributos, patterns, enumerações, tamanhos e documentação. Saída: `out/diff.json` |
| `relatorio.py` | Converte o `diff.json` em relatório legível (`out/relatorio.txt`) |
| `mostrar_tipos.py` | Imprime a estrutura de complexTypes com a documentação de cada elemento |
| `exemplo_102.py` | Monta a DPS do caso real com `dps.montar` (1.01), converte para 1.02 passo a passo, valida contra o `DPS_v1.02.xsd` e testa variações (saídas em `out/*.xml`) |
| `assinar_102.py` | Assina a DPS 1.02 de exemplo com `Certificado.assinar` (certificado autoassinado fictício) e valida o XML assinado contra o XSD 1.02 |

Também foi feito `diff` texto a texto (CRLF/BOM normalizados) de todos os arquivos.

---

## 1. Visão geral dos arquivos

| Arquivo 1.01 | Arquivo 1.02 | Mudança |
|---|---|---|
| `DPS_v1.01.xsd` | `DPS_v1.02.xsd` | Só o `include` (`tiposComplexos_v1.02.xsd`) |
| `NFSe_v1.01.xsd` | `NFSe_v1.02.xsd` | Só o `include` |
| `evento_v1.01.xsd` | `evento_v1.02.xsd` | Só o `include` (`tiposEventos_v1.02.xsd`) |
| `pedRegEvento_v1.01.xsd` | `pedRegEvento_v1.02.xsd` | Só o `include` |
| `tiposSimples_v1.01.xsd` | `tiposSimples_v1.02.xsd` | 4 tipos removidos, 11 novos, 21 alterados (detalhe na seção 3) |
| `tiposComplexos_v1.01.xsd` | `tiposComplexos_v1.02.xsd` | 6 removidos, 14 novos, 15 alterados (seção 4) |
| `tiposEventos_v1.01.xsd` | `tiposEventos_v1.02.xsd` | `TCInfEvento` ganha `emitRepres` (seção 5) |
| `tiposCnc_v1.00.xsd` | `tiposCnc_v1.02.xsd` | Só os `include` (agora 1.02). Estrutura idêntica |
| `CNC_v1.00.xsd` | `CNC_v1.00.xsd` (**mesmo nome, conteúdo diferente**) | Passa a incluir `tiposCnc_v1.02.xsd`; sem BOM. Não dá para pôr os dois conjuntos na mesma pasta |
| `xmldsig-core-schema.xsd` | `xmldsig-core-schema.xsd` | A cópia 1.02 não tem o `<!DOCTYPE ...>` interno; o resto é igual |

O elemento raiz e o `TCDPS` não mudaram: `DPS@versao` (`TVerNFSe`), `infDPS` + `ds:Signature` irmã. A assinatura
feita à mão pelo app (`Certificado.assinar`) continua válida: a DPS 1.02 de exemplo, assinada, **valida** contra o
`DPS_v1.02.xsd` (`assinar_102.py` → `assinada valida 1.02: True`).

## 2. O problema dos `^...$` nos patterns

- Os XSDs oficiais 1.02 **não têm** nenhum `pattern value="^...$"` (`grep 'pattern value="\^'` → 0 em todos os
  arquivos). Os únicos `^` que aparecem são de classes negadas, `[\s\S]*[^\s][\s\S]*` (o novo pattern dos `TSDesc*`),
  que são válidos e corretos em XSD.
- O `sed` do AGENTS.md (`s/pattern value="\^([^"]*)\$"/pattern value="\1"/`) foi rodado em todos os arquivos 1.02 e
  **não altera nada** (`cmp` idêntico). Ou seja, é inofensivo reaplicá-lo, mas desnecessário.
- `DPS_v1.02.xsd`, `NFSe_v1.02.xsd`, `pedRegEvento_v1.02.xsd`, `evento_v1.02.xsd` e `CNC_v1.00.xsd` (1.02)
  **compilam sem patch** com `lxml.etree.XMLSchema` (parser com `no_network=True, load_dtd=False, resolve_entities=False`).

---

## 3. `tiposSimples`: diferenças

### 3.1 Alterados

| Tipo | v1.01 | v1.02 | Observação |
|---|---|---|---|
| `TVerNFSe` | `1\.00\|1\.01` | `1\.02` | **A versão 1.02 não aceita mais 1.00/1.01.** Vale para `DPS@versao`, `NFSe@versao`, `pedRegEvento@versao` e `evento@versao` |
| `TSCNPJ` | `[0-9]{14}` | `[0-9A-Z]{14}` | **CNPJ alfanumérico** em todo lugar que usa `TSCNPJ` (prest, toma, interm, dest, CNPJAutor, emitRepres...). `TSCPF` continua `[0-9]{11}` |
| `TSIdDPS` | `DPS[0-9]{42}` | `DPS[0-9]{7}(1[0-9]{14}\|2[0-9A-Z]{14})[0-9]{20}` | Alfanumérico só quando `tpInsc=2` (CNPJ). Continua com 45 posições. `"DPS"+"0"*42` (usado em `sefin.testar`) **não casa mais** (posição do tpInsc tem de ser 1 ou 2) |
| `TSIdNFSe` | `NFS[0-9]{50}` | `NFS[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]` | Documentação nova: `cMun(7)+ambGer(1)+tpInsc(1)+inscrição(14)+nNFSe(13)+AAMM(4)+`**`série DPS(5)+código alfanumérico aleatório(4)`**`+DV(1)`. O código aleatório é **alfanumérico mesmo para CNPJ/CPF numérico**. DV continua módulo 11 (appinfo) |
| `TSChaveNFSe` | `[0-9]{50}` | `[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]` | Mesma regra (chave = Id sem `NFS`). Usada em `chNFSeRej`, `subst/chSubstda`, `pedRegEvento/chNFSe`, docs referenciados |
| `TSChaveNFe` | `[0-9]{44}` | `[0-9]{6}([0-9A-Z]{14})[0-9]{24}` | Chave de NF-e com CNPJ alfanumérico (só em documentos referenciados) |
| `TSIdPedRegEvt` | `PRE[0-9]{56}` | `PRE[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9][0-9]{6}` | `PRE` + chave(50) + tpEvento(6) |
| `TSIdEvento` | `EVT[0-9]{59}` | `EVT[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]{10}` | `EVT` + chave(50) + tpEvento(6)+nSeq(3)... |
| `TSIdNumEvento` | `[0-9]{59}` | `[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]{7}` | idem |
| `TSSerieDPS` | `0{0,4}\d{1,5}` | `[0-9]{1,4}\|[0-8][0-9]{4}` | **Séries 90000–99999 deixam de ser aceitas**; zeros à esquerda com 5 dígitos ainda passam (`00001`). O app usa série 1 (faixa 1–49999): sem impacto |
| `TSDateTimeUTC` | `...[\-,\+](0[0-9]\|10\|11):00...` e `0[1,3-9]` | `...[-+]...` e `0[13-9]` | Correção de regex: a vírgula deixa de ser aceita como sinal de fuso / mês. Sem impacto (o app gera `-03:00`) |
| `TSDesc40`, `TSDesc150`, `TSDesc255`, `TSDesc500`, `TSDesc600`, `TSDesc1000`, `TSDesc2000`, `TSDescInfCompl` | sem pattern | `[\s\S]*[^\s][\s\S]*` | **Texto só com espaços é rejeitado.** Afeta `xDescServ` (TSDesc2000), `dest/xNome` (TSDesc150), `xInfComp` etc. O app já recusa descrição vazia (`d.descricao.strip()`) |
| `TSModoPrestacao` | enum 0–4 | enum 0–**5** | Novo `5 – Consumo concomitante no território nacional e exterior` (appinfo: na exportação, `vServ` só com a parcela exportada; emitir NFS-e regular para a parcela consumida no país). A doc do simpleType também corrigiu os textos de 3/4 |
| `TSMovTempBens` | (só doc) | (só doc) | `2`/`3` passam a citar **Declaração Única** de Importação/Exportação (DUIMP/DU-E) |
| `TSIdDPS`/`TSIdNFSe` | — | — | Também mudou a doc (aspas) |

### 3.2 Removidos

| Tipo | Uso em 1.01 | Substituto em 1.02 |
|---|---|---|
| `TSNumDocImport` (1–12) | `comExt/nDI` | `TSNumDUIMP` (exatamente 15) → `comExt/nDUIMP` |
| `TSNumRegExport` (1–12) | `comExt/nRE` | `TSNumDUE` (exatamente 14) → `comExt/nDUE` |
| `TSIdeDedRed` (1..9, 99) | `vDedRed/documentos/docDedRed/tpDedRed` | `TSRTCTpAjusteBC` (2,5,6,7,8,9,99,101–105,199) |
| `TSRTCTpReeRepRes` (01–04, 99) | `IBSCBS/valores/gReeRepRes/.../tpReeRepRes` | incorporado em `TSRTCTpAjusteBC` (101–105, 199) |

### 3.3 Novos

| Tipo | Restrição | Uso |
|---|---|---|
| `TSNumDUE` | string, 14 | `comExt/nDUE` |
| `TSNumDUIMP` | string, 15 | `comExt/nDUIMP` |
| `TSNumFatura` | `[0-9]{1,20}` | `comExt/nFatura` |
| `TSNumContCambio` | `[0-9]{1,20}` | `comExt/nContCambio` |
| `TSDec15V2Neg` | `-?(0\|0\.[0-9]{2}\|[1-9][0-9]{0,14}(\.[0-9]{2})?)` | `vAjusteBC/vAjusteBCIBSCBSComExt` |
| `TSRTCTpAjusteBC` | enum 2,5–9,99,101–105,199 | `docAjusteBC/tpAjusteBC` |
| `TSAjusteBCLocImoveis` | enum 01–04, 99 | locação de imóveis (99.03) |
| `TSNCM` | `[0-9]{8}` | `bensMoveis/cNCMBemMovel` |
| `TSRTCTpCobranca`, `TSRTCTpDetCobranca`, `TSRTCTpDesconto` | enums | `condominios` (99.05) |

Enums **inalterados** e relevantes: `TSRTCFinNFSe` (só `0`), `TSRTCIndDest` (`0`/`1`), `TSRTCCodIndOp` (`[0-9]{6}`),
`TSRTCCodSitTrib` (`[0-9]{3}`), `TSRTCCodClassTrib` (`[0-9]{6}`), `TSMotivoEmisTI` (1–4), `TSCodNaoNIF` (0–2),
`TSOpSimpNac`, `TSRegimeApuracaoSimpNac`, `TSRegEspTrib`, `TSTribISSQN`, `TSTipoRetISSQN`, `TSTipoIndTotTrib`,
`TSNumDPS`, `TSVerAplic` (1–20). (A documentação de vários `TSRTC*` está vazia no XSD; o significado vem da NT.)

---

## 4. `tiposComplexos`: diferenças

### 4.1 Alterados (estrutura)

| complexType | v1.01 | v1.02 |
|---|---|---|
| **`TCInfDPS`** | `... tpEmit, cMotivoEmisTI?, chNFSeRej?, cLocEmi, subst?, prest, toma?, interm?, serv, valores, IBSCBS?` | `... tpEmit, cMotivoEmisTI?, `**`finNFSe` (1..1)**`, chNFSeRej?, cLocEmi, subst?, prest, toma?, `**`indDest` (1..1), `dest?`**`, interm?, serv, valores, IBSCBS?` |
| **`TCCServ`** | `cTribNac, cTribMun?, xDescServ, cNBS?, cIntContrib?` | `cTribNac, cTribMun?, cNBS?, cIntContrib?, `**`xDescServ`** (mudou de posição: agora é o último) |
| **`TCComExterior`** | `mdPrestacao, vincPrest, tpMoeda, `**`vServMoeda` (1..1)**`, mecAFComexP, mecAFComexT, movTempBens, nDI?, nRE?, mdic` | `mdPrestacao, vincPrest, tpMoeda, `**`nFatura?, vFatura?`**`, mecAFComexP, mecAFComexT, movTempBens, `**`nDUIMP?, nDUE?`**`, mdic, `**`nContCambio?`** — **`vServMoeda` foi removido** |
| `TCInfoPessoa` (toma/interm) | `xNome` 1..1 | `xNome` **0..1** |
| `TCInfoValores` | `vServPrest, vDescCondIncond?, `**`vDedRed?`**`, trib (1..1)` | `vServPrest, vDescCondIncond?, `**`vAjusteBC?`**`, trib `**`(0..1)`** |
| `TCRTCInfoIBSCBS` (DPS/IBSCBS) | `finNFSe, indFinal?, cIndOp (1..1), tpOper?, gRefNFSe?, tpEnteGov?, indDest, dest?, imovel?, valores` | `indFinal?, cIndOp `**`(0..1)`**`, tpOper?, gRefNFSe?, tpEnteGov?, imovel?, `**`bensMoveis? (0..1000), condominios?`**`, valores` — `finNFSe`, `indDest`, `dest` **saíram** para `infDPS` |
| `TCRTCInfoValoresIBSCBS` | `gReeRepRes?, trib (TCRTCInfoTributosIBSCBS)` | `trib (`**`TCRTCInfoTribIBSCBS`**`)`; `gReeRepRes` removido (virou `valores/vAjusteBC/documentos`) |
| `TCRTCInfoTributosSitClas` (`gIBSCBS`) | `CST, cClassTrib, cCredPres?, gTribRegular?, gDif?` | `cCredPres?, gTribRegular?, gDif?` (CST/cClassTrib subiram para `trib`) |
| `TCRTCInfoImovel` | `inscImobFisc?, (cCIB \| end)` | `cMun, gLocacao?, gUnidImob (0..99)` (reestruturado para locação/unidades) |
| **`TCInfNFSe`** | `... ambGer, tpEmis ... emit, valores, xOutInf?, IBSCBS?, DPS` | `... ambGer, `**`verCalcIBSCBS?`**`, tpEmis ... emit, `**`emitRepres?`**`, valores, ...` |
| `TCValoresNFSe` | `vCalcDR?` | `vCalcAjusteBCISSQN?` (renomeado) |
| `TCRTCIBSCBS` (NFSe/IBSCBS, gerado pela Sefin) | `cLocalidadeIncid`, `xLocalidadeIncid`, `valores` obrigatórios | os três **0..1** |
| `TCRTCValoresIBSCBS` | `vBC` 1..1, `vCalcReeRepRes?` | `vBC` **0..1**, `vCalcAjusteBCLocImoveis?`, `vCalcAjusteBCIBSCBS?` |
| `TCRTCTotalCIBS` | `gIBS`, `gCBS` 1..1 | `gIBS`, `gCBS` **0..1** |
| `TCAtvEvento` | — | novo `cMun?` (só subitens 12.13/17.10 com local do evento diferente) |

### 4.2 Removidos

| complexType | Substituto |
|---|---|
| `TCInfoDedRed` (`vDedRed`: `pDR \| vDR \| documentos`) | `TCInfoAjusteBC` (`vAjusteBC`) |
| `TCListaDocDedRed`, `TCDocDedRed` | `TCListaDocAjusteBC`, `TCDocAjusteBC` |
| `TCRTCInfoReeRepRes`, `TCRTCListaDoc` (`gReeRepRes`) | `TCDocAjusteBC` (tpAjusteBC 101–105/199) |
| `TCRTCInfoTributosIBSCBS` | `TCRTCInfoTribIBSCBS` |

### 4.3 Novos

| complexType | Estrutura | Uso |
|---|---|---|
| `TCInfoAjusteBC` | `(pAjusteBCISSQN \| vAjusteBCISSQN)?, documentos?, vAjusteBCIBSCBSComExt?` | `valores/vAjusteBC` |
| `TCListaDocAjusteBC` / `TCDocAjusteBC` | `docAjusteBC (1..1000)`: `tpAjusteBC, xTpAjusteBC?, vTotDoc, vAjusteAplic, dtEmiDoc?, dtCompDoc?, (dFeNacional \| docFiscalOutro \| docOutro), fornec?` | ajuste de BC |
| `TCRTCInfoTribIBSCBS` | `CST, cClassTrib, gIBSCBS?` | `IBSCBS/valores/trib` |
| `TCEmitRepres` | `indRepresentacao (1\|2\|3, sem doc), (CNPJ \| CPF)` | `infNFSe/emitRepres`, `infEvento/emitRepres` |
| `TCRTCInfoBensMoveis` | `cNCMBemMovel, xNCMBemMovel, qtdNCMBemMovel` | locação de bens móveis |
| `TCRTCInfoCondominios`, `TCRTCCobrancaCondominio`, `TCRTCDetCobrancaCondominio`, `TCRTCDescontoCondominio` | — | subitem 99.05 |
| `TCRTCLocacaoImovel`, `TCRTCUnidadesImobiliarias`, `TCRTCValoresBCImoveis`, `TCEnderImovel` | — | locação de imóveis (99.03) |

### 4.4 Mudanças só de documentação/appinfo relevantes

- `NFSe/infNFSe/IBSCBS` — appinfo: **"Para optantes do Simples Nacional, os grupos IBSCBS só serão obrigatórios a partir de 2027."**
- `comExt/nFatura` — appinfo: "Preencher apenas quando exigido documento fiscal para acobertar a **importação** do serviço
  (art. 74, §1º, Decreto 12.955/2026; aguarda ato conjunto RFB/CGIBS)". `vFatura` = valor total da fatura **na moeda de `tpMoeda`**.
- `comExt/tpMoeda` — appinfo: moeda tem de estar vigente na data de competência (tabela BCB).
- `comExt/mdic` — doc reescrita ("Indicador se a NFS-e deverá ser disponibilizada ao MDIC").
- `infNFSe/verCalcIBSCBS` — appinfo: gerado pela Sefin (ambGer=2); não vem em notas compartilhadas por municípios.
- `vServ`, `vDescIncond`, `vDescCond`, `vBC` — fórmulas atualizadas para 99.03/99.05 e para `vAjusteBC*`.

## 5. `tiposEventos` / `pedRegEvento`

| Tipo | Mudança |
|---|---|
| `TCInfEvento` (evento gerado pela Sefin) | novo `emitRepres?` (`TCEmitRepres`) entre `nDFSe` e `pedRegEvento` |
| `TCPedRegEvt` / `TCInfPedReg` | **estrutura idêntica**. Mudam só, por tipos herdados: `versao` = `1.02` obrigatório (`TVerNFSe`), `Id` (`TSIdPedRegEvt`) e `chNFSe` (`TSChaveNFSe`) alfanuméricos, `CNPJAutor` alfanumérico |
| Tipos de evento (`TE101101` etc.) | inalterados |

O app **não emite eventos** hoje (nenhum `pedRegEvento`/`e101101` no código), então o impacto (c) é nulo até existir
cancelamento/substituição pelo app.

---

## 6. O que o app emite hoje (`dps.montar`) e o status em 1.02

| Elemento gerado (caminho) | Condição no app | 1.02 |
|---|---|---|
| `DPS@versao="1.01"` | sempre | **muda** para `"1.02"` (único valor aceito) |
| `infDPS@Id` (`id_dps`: `digits(doc).zfill(14)`) | sempre | igual para CNPJ/CPF numérico; com CNPJ alfanumérico, `digits()` destruiria o Id |
| `tpAmb`, `dhEmi`, `verAplic` (`easy-nfse-X.Y.Z`), `serie`, `nDPS`, `dCompet`, `tpEmit=1` | sempre | iguais |
| — | — | **novo obrigatório** `finNFSe=0` logo após `tpEmit`/`cMotivoEmisTI` |
| `cLocEmi` | sempre | igual |
| `prest/CNPJ\|CPF`, `IM?`, `fone?`, `email?` | sempre | iguais (CNPJ pode ser alfanumérico) |
| `prest/regTrib/opSimpNac`, `regApTribSN` (se 3), `regEspTrib` | sempre | **iguais** (`TCRegTrib` não mudou) |
| `toma/NIF\|cNaoNIF\|CNPJ\|CPF`, `IM?`, `xNome`, `fone?`, `email?` | se há tomador | iguais (`xNome` virou opcional; continuar enviando) |
| `toma/end/endExt/(cPais, cEndPost, xCidade, xEstProvReg)`, `xLgr`, `nro`, `xCpl?`, `xBairro` | tomador exterior | **iguais** (`TCEndereco`/`TCEnderExt` não mudaram) |
| `toma/end/endNac/(cMun, CEP)`, ... | tomador no Brasil | iguais |
| — | — | **novo obrigatório** `indDest` (0 = destinatário é o próprio tomador) após `toma` (ou após `prest` se sem tomador); `dest?` só se `indDest=1` |
| `serv/locPrest/cLocPrestacao\|cPaisPrestacao` | sempre | iguais |
| `serv/cServ/cTribNac`, `cTribMun?`, `xDescServ`, `cNBS?` | sempre | **`xDescServ` tem de ir depois de `cNBS`** (nova ordem) |
| `serv/comExt/mdPrestacao, vincPrest, tpMoeda` | exportação | iguais (`mdPrestacao` aceita `5`) |
| `serv/comExt/vServMoeda` | exportação, valor digitado a cada emissão | **removido** — enviar causa erro de esquema; substituto opcional `nFatura`/`vFatura` |
| `serv/comExt/mecAFComexP, mecAFComexT, movTempBens, mdic` | exportação | iguais |
| `serv/comExt/nDI?`, `nRE?` (cortados em 12) | se preenchidos | **renomeados** `nDUIMP` (15 fixos) / `nDUE` (14 fixos), nova posição (antes de `mdic`) |
| `valores/vServPrest/vServ` | sempre | igual |
| `valores/trib/tribMun/tribISSQN, cPaisResult?, tpImunidade?, tpRetISSQN, pAliq?` | sempre | **iguais** (`TCTribMunicipal` não mudou) |
| `valores/trib/totTrib/pTotTribSN` (ME/EPP) ou `indTotTrib=0` | sempre | **iguais** (`TCTribTotal` não mudou) |
| `IBSCBS` | nunca | continua **opcional** no XSD (minOccurs=0) |

---

## 7. Itens pedidos: impacto em (a) DPS gerada, (b) leitura de notas/eventos, (c) pedido de evento, (d) só grupos não usados

| Item | O que mudou no XSD | (a) DPS | (b) leitura | (c) pedRegEvento | (d) |
|---|---|---|---|---|---|
| `versao` (`TVerNFSe`) | só `1.02` | **Sim**: trocar `VERSAO` | NFS-e/eventos novos vêm com `1.02`; a leitura usa `local-name()`, não depende da versão | **Sim** (se um dia emitir) | — |
| `finNFSe` | saiu de `IBSCBS` e virou **obrigatório** em `infDPS` (após `tpEmit`/`cMotivoEmisTI`); enum só `0` | **Sim**: enviar `0` | DANFSe "FINALIDADE" hoje deduz pela presença de `IBSCBS`; em 1.02 ler `infDPS/finNFSe` | — | — |
| `indDest`/`dest` | saíram de `IBSCBS` e foram para `infDPS`, após `toma`; `indDest` **obrigatório** (0/1), `dest` opcional | **Sim**: enviar `indDest=0` (tomador = destinatário) | DANFSe imprime sempre "DESTINATÁRIO NÃO IDENTIFICADO"; com `dest` deveria imprimir o bloco | — | — |
| `chNFSeRej` / `cMotivoEmisTI` | posição/ocorrência iguais; `chNFSeRej` agora alfanumérico (`TSChaveNFSe`) | Não (app não usa; `tpEmit=1`) | — | — | Sim |
| `TSChaveNFSe` | `[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]` | Não | **Sim**: o código aleatório (4) é alfanumérico em **toda** chave 1.02; `importers/__init__.py` (`digits(chave)`, `len==50`, regex `\d{50}`) quebra | `chNFSe` alfanumérico | — |
| `TSIdDPS` | `DPS[0-9]{7}(1[0-9]{14}\|2[0-9A-Z]{14})[0-9]{20}` | Só com CNPJ alfanumérico (`id_dps` usa `digits`) | `GET /dps/{id}` idem | — | — |
| `TSIdNFSe` | alfanumérico (mesma regra da chave) | Não | **Sim** (`infNFSe@Id`) | — | — |
| `TSIdPedRegEvt` / `TSIdEvento` | alfanuméricos | Não | eventos lidos | **Sim** (se emitir) | — |
| `TSCNPJ` | `[0-9A-Z]{14}` | Só se o prestador/tomador tiver CNPJ alfanumérico (`util.digits`/`cnpj_valido`/`id_dps`/`app.py:1029`) | idem | `CNPJAutor` | — |
| `toma/endExt` | **sem mudança** (`TCEndereco`, `TCEnderExt` iguais); só `toma/xNome` virou 0..1 | Não | Não | — | — |
| `comExt` | `vServMoeda` **removido**; `nFatura?`/`vFatura?`/`nContCambio?` novos; `nDI/nRE` → `nDUIMP/nDUE`; `mdPrestacao` ganha `5` | **Sim** (remover `vServMoeda`; renomear nDI/nRE) | **Sim** (`nfse_xml` e `danfse` leem `vServMoeda`/`nDI`/`nRE`; ler também `vFatura`/`nDUIMP`/`nDUE`) | — | — |
| `tribMun`/exportação | `TCTribMunicipal` **sem mudança** (`tribISSQN=3`, `cPaisResult`, `tpRetISSQN`) | Não | Não | — | — |
| `regTrib` (`opSimpNac`/`regApTribSN`) | **sem mudança** | Não | Não | — | — |
| `totTrib`/`pTotTribSN` | **sem mudança** (choice `vTotTrib\|pTotTrib\|indTotTrib\|pTotTribSN`) | Não | Não | — | — |
| `valores/trib` | virou **0..1** no XSD | Não (continuar enviando) | tratar nota sem `trib` (o importer já usa `or` com padrão) | — | — |
| `IBSCBS` (DPS) | continua **opcional** (minOccurs=0). Dentro: `finNFSe`/`indDest`/`dest` saíram; `cIndOp` virou opcional; mínimo pelo XSD = `valores/trib/(CST, cClassTrib)`; appinfo: obrigatório para optantes do SN só **a partir de 2027** | Não em 2026 para o dono (ME/EPP) | aviso "nota tem IBS/CBS" continua válido | — | **Sim** (grupo não usado) |
| `vDedRed` → `vAjusteBC` | `TCInfoDedRed` removido; `TCInfoAjusteBC` novo (ISSQN + IBS/CBS + comércio exterior) | Não (app não envia) | **Já tratado** (importer e DANFSe aceitam os dois) | — | Sim |
| `vCalcDR` → `vCalcAjusteBCISSQN` | renomeado em `TCValoresNFSe` | Não | **Já tratado** no DANFSe | — | — |
| `cIndOp` / `cClassTrib` / `CST` | `cIndOp` 1..1 → 0..1; `CST`/`cClassTrib` saíram de `gIBSCBS` e subiram para `IBSCBS/valores/trib` | Não | DANFSe imprime "- / -" no bloco IBS/CBS; poderia ler `valores/trib/CST` (1.02) e `valores/trib/gIBSCBS/CST` (1.01-RTC) | — | Sim |
| `verCalcIBSCBS` | novo, opcional, em `infNFSe` (gerado pela Sefin) | Não | opcional (não precisa ler) | — | Sim |
| `emitRepres` | novo, opcional, em `infNFSe` e em `infEvento` (`indRepresentacao` 1/2/3 + CNPJ/CPF) | Não | opcional (DANFSe poderia mostrar) | Não (está no evento gerado, não no pedido) | Sim |
| `xDescServ` (ordem) | agora depois de `cNBS`/`cIntContrib` | **Sim** | Não (leitura por nome) | — | — |
| `TSDesc*` não-vazio | pattern exige um caractere não-branco | Já coberto (descrição obrigatória) | — | `xMotivo` de evento (TSDesc*) | — |
| `TSSerieDPS` | séries 90000–99999 proibidas | Não (série 1) | — | — | — |
| Imóvel/obra/bens móveis/condomínio/atvEvento | reestruturados/novos | Não | Não | — | **Sim** |
| **Elementos novos obrigatórios** | Só **`infDPS/finNFSe`** e **`infDPS/indDest`**. Nenhum outro elemento novo é obrigatório fora de grupos opcionais (os obrigatórios novos dentro de `TCDocAjusteBC`, `TCRTCInfoTribIBSCBS`, `TCRTCInfoImovel/cMun`, condomínios e bens móveis só valem se o grupo pai for enviado) | | | | |

---

## 8. XML mínimo 1.02 do caso real (validado)

Caso: ME/EPP (`opSimpNac=3`, `regApTribSN=1`), Belo Horizonte (`cMun 3106200`), TI exportado (`tribISSQN=3`,
`cPaisResult=US`, NBS `115022000`), `comExt` em USD (`tpMoeda=220`), tomador nos EUA com `cNaoNIF=1` e `endExt`.
Dados fictícios (CNPJ de teste do projeto `51925143000145`, tomador "ACME Inc.").

Processo (`exemplo_102.py`): `Template` montado como em `tests/test_core.py` → `dps.montar` (valida no 1.01) →
conversão manual → `XMLSchema(DPS_v1.02.xsd).validate()`.

### 8.1 Erros encontrados e como foram resolvidos

| Passo | Erro do lxml contra o `DPS_v1.02.xsd` | Correção |
|---|---|---|
| A. DPS 1.01 como está | `DPS@versao: [facet 'pattern'] The value '1.01' is not accepted by the pattern '1\.02'` + `cLocEmi: This element is not expected. Expected is one of (cMotivoEmisTI, finNFSe)` | — |
| B. só `versao="1.02"` | `cLocEmi: ... Expected is one of (cMotivoEmisTI, finNFSe)` | inserir `<finNFSe>0</finNFSe>` antes de `cLocEmi` |
| C. + `finNFSe` | `serv: This element is not expected. Expected is (indDest)` | inserir `<indDest>0</indDest>` depois de `toma` |
| D. + `indDest` | `cNBS: This element is not expected.` e `vServMoeda: This element is not expected. Expected is one of (nFatura, vFatura, mecAFComexP)` | mover `xDescServ` para o fim de `cServ` |
| E. + `xDescServ` no fim | `vServMoeda: This element is not expected. Expected is one of (nFatura, vFatura, mecAFComexP)` | remover `vServMoeda` (opcionalmente, `nFatura`/`vFatura`) |
| **F/G. conversão completa** | **válido** (com e sem `nFatura`/`vFatura`) | — |
| + assinatura (`Certificado.assinar`) | **válido** | — |

Variações testadas (para registrar o comportamento do XSD):

| Variação | Resultado |
|---|---|
| H. manter `vServMoeda` | inválido (`vServMoeda` not expected) |
| I. `finNFSe=1` | inválido (`enumeration ... not an element of the set {'0'}`) |
| J. `indDest=1` sem `dest` | **válido no XSD** (a obrigatoriedade de `dest` deve ser regra de negócio da Sefin) |
| K. `toma` sem `xNome` | válido no XSD |
| L. `valores` sem `trib` | válido no XSD (regra de negócio deve exigir para serviços comuns) |
| M. com `IBSCBS` mínimo (`valores/trib/CST+cClassTrib`, sem `cIndOp`) | válido |
| N. `IBSCBS` com `cIndOp` | válido |
| O. `finNFSe` dentro de `IBSCBS` (forma 1.01-RTC) | inválido (esperado `indFinal, cIndOp, ...`) |
| P. CNPJ alfanumérico no `Id` (tpInsc=2) e em `prest/CNPJ` | válido |
| Q. letras no `Id` com tpInsc=1 (CPF) | inválido |
| R. `serie=90000` | inválido |
| S. `xDescServ` só com espaços | inválido (pattern `[\s\S]*[^\s][\s\S]*`) |

### 8.2 XML mínimo (valida contra `DPS_v1.02.xsd`; sem assinatura)

Arquivo: `<rascunho>/out/dps_102_sem_fatura.xml`. As linhas marcadas são as
diferenças em relação ao que `dps.montar` gera hoje.

```xml
<?xml version='1.0' encoding='UTF-8'?>
<DPS xmlns="http://www.sped.fazenda.gov.br/nfse" versao="1.02">           <!-- era 1.01 -->
  <infDPS Id="DPS310620025192514300014500001000000000000042">
    <tpAmb>2</tpAmb>
    <dhEmi>2026-12-13T10:00:00-03:00</dhEmi>
    <verAplic>easy-nfse-1.1.0</verAplic>
    <serie>1</serie>
    <nDPS>42</nDPS>
    <dCompet>2026-12-01</dCompet>
    <tpEmit>1</tpEmit>
    <finNFSe>0</finNFSe>                                                    <!-- NOVO, obrigatório -->
    <cLocEmi>3106200</cLocEmi>
    <prest>
      <CNPJ>51925143000145</CNPJ>
      <IM>1234567</IM>
      <email>contato@exemplo.com.br</email>
      <regTrib>
        <opSimpNac>3</opSimpNac>
        <regApTribSN>1</regApTribSN>
        <regEspTrib>0</regEspTrib>
      </regTrib>
    </prest>
    <toma>
      <cNaoNIF>1</cNaoNIF>
      <xNome>ACME Inc.</xNome>
      <end>
        <endExt>
          <cPais>US</cPais>
          <cEndPost>94105</cEndPost>
          <xCidade>San Francisco</xCidade>
          <xEstProvReg>CA</xEstProvReg>
        </endExt>
        <xLgr>Market Street</xLgr>
        <nro>100</nro>
        <xBairro>-</xBairro>
      </end>
    </toma>
    <indDest>0</indDest>                                                    <!-- NOVO, obrigatório -->
    <serv>
      <locPrest>
        <cLocPrestacao>3106200</cLocPrestacao>
      </locPrest>
      <cServ>
        <cTribNac>010101</cTribNac>
        <cNBS>115022000</cNBS>
        <xDescServ>Software development services - Nov/2026</xDescServ>   <!-- agora depois de cNBS -->
      </cServ>
      <comExt>
        <mdPrestacao>1</mdPrestacao>
        <vincPrest>0</vincPrest>
        <tpMoeda>220</tpMoeda>
        <!-- vServMoeda REMOVIDO; opcional: <nFatura>…</nFatura><vFatura>5000.00</vFatura> -->
        <mecAFComexP>01</mecAFComexP>
        <mecAFComexT>01</mecAFComexT>
        <movTempBens>1</movTempBens>
        <mdic>0</mdic>
      </comExt>
    </serv>
    <valores>
      <vServPrest>
        <vServ>27500.00</vServ>
      </vServPrest>
      <trib>
        <tribMun>
          <tribISSQN>3</tribISSQN>
          <cPaisResult>US</cPaisResult>
          <tpRetISSQN>1</tpRetISSQN>
        </tribMun>
        <totTrib>
          <pTotTribSN>6.00</pTotTribSN>
        </totTrib>
      </trib>
    </valores>
  </infDPS>
</DPS>
```

Variante com fatura (também válida): `out/dps_102_minimo.xml` (`<nFatura>2026110001</nFatura><vFatura>5000.00</vFatura>`
entre `tpMoeda` e `mecAFComexP`). Pela appinfo, `nFatura` é para **importação**; para exportação o `vFatura` é opcional
e o significado ("valor total da fatura na moeda de `tpMoeda`") é o mais próximo do antigo `vServMoeda`. **Confirmar
nas regras de negócio (Anexo I v1.02) se a Sefin exige/aceita `vFatura` na exportação** antes de decidir.

### 8.3 IBSCBS: é necessário?

- **Pelo XSD, não**: `infDPS/IBSCBS` tem `minOccurs="0"` em 1.01 e em 1.02. O exemplo acima valida sem ele.
- appinfo do XSD 1.02: "Para optantes do Simples Nacional, os grupos IBSCBS só serão obrigatórios **a partir de 2027**".
  O dono é ME/EPP (SN) → não precisa em 2026. Para não optantes, a obrigatoriedade (se houver) está nas regras de
  negócio da NT, não no XSD.
- Se precisar enviar (2027+), o **mínimo estrutural** em 1.02 é (validado, variação M):

```xml
    <IBSCBS>                      <!-- último filho de infDPS, depois de valores -->
      <valores>
        <trib>
          <CST>410</CST>              <!-- [0-9]{3} -->
          <cClassTrib>410004</cClassTrib>  <!-- [0-9]{6} -->
        </trib>
      </valores>
    </IBSCBS>
```

  `CST 410`/`cClassTrib 410004` são **ilustrativos** (escolhidos só para passar no pattern); os códigos corretos para
  exportação de serviço precisam ser conferidos na tabela de cClassTrib dos Informes Técnicos. `cIndOp` é opcional no
  XSD 1.02 (era obrigatório no 1.01), mas pode ser exigido por regra de negócio.

---

## 9. Mudanças necessárias no app

### 9.1 Emissão (DPS) — obrigatórias para emitir em 1.02

| Arquivo / função | O que mudar | Obrigatório? |
|---|---|---|
| `src/easy_nfse/xsd/` | Adicionar os XSDs 1.02. **Usar pasta separada** (ex.: `xsd/v1.01/`, `xsd/v1.02/`): `CNC_v1.00.xsd` e `xmldsig-core-schema.xsd` têm o mesmo nome e conteúdo diferente. Sem patch `^$` (desnecessário). Atualizar o monitor (`scripts/monitor_nfse.py --atualizar`) | Obrigatório |
| `dps.py`: `VERSAO`, `_schema`, docstring | `"1.02"` e `DPS_v1.02.xsd`. Se for preciso emitir 1.01 e 1.02 em paralelo (Produção aceita as duas; restrita só 1.02), parametrizar versão/esquema por ambiente | Obrigatório |
| `dps.montar` | `_sub(inf, "finNFSe", "0")` entre `tpEmit` e `cLocEmi` | Obrigatório |
| `dps.montar` | `_sub(inf, "indDest", "0")` depois de `toma` (ou de `prest` quando não há tomador), antes de `serv` | Obrigatório |
| `dps.montar` | Gerar `xDescServ` **depois** de `cNBS` (`cTribNac, cTribMun?, cNBS?, xDescServ`) | Obrigatório |
| `dps.montar` (comExt) | Remover `vServMoeda`. Trocar `nDI`/`nRE` por `nDUIMP` (15 caracteres exatos) / `nDUE` (14 exatos) e gerá-los **depois de `movTempBens` e antes de `mdic`** (já é a posição atual). Não truncar em 12 | Obrigatório |
| `dps.validar_template` | Regra E0352 (`movTempBens=2` exige nº) passa a falar de DUIMP; validar tamanhos 15/14; revisar código de erro na NT | Obrigatório |
| `dps.montar` / `DadosEmissao.valor_moeda` / `app._dados_emissao` / `emitir.html` / `app.js` | O valor em moeda estrangeira deixa de ser exigido pelo leiaute. Decidir: (1) torná-lo opcional e enviar como `vFatura` (após confirmar a regra), ou (2) mantê-lo só para o histórico/estatísticas (`estatisticas.py` soma `valor_moeda`). Em ambos, remover o erro "Informe o valor do serviço na moeda estrangeira" de `montar` | Obrigatório (remoção do envio); destino do campo é decisão de produto |
| `models.ComercioExterior` (`n_di`, `n_re`), `template_form.html`, `storage` | Renomear para `n_duimp`/`n_due` (ou reaproveitar os campos com novo rótulo) e migrar JSON de templates | Obrigatório se manter os campos |
| `dominios._enum_xsd` | Ler `tiposSimples_v1.02.xsd` (o select de `mdPrestacao` ganha `5`; rótulos de `movTempBens` passam a DUIMP/DU-E) | Obrigatório |
| `sefin.BASE_URL` | Endpoint da v2 (`https://sefin.nfse.gov.br/v2`, informado na tarefa; confirmar o da Produção restrita) — fora do escopo do XSD | Obrigatório |
| `sefin.SefinClient.testar` | `"DPS" + "0"*42` não casa com o novo `TSIdDPS` (posição 11 tem de ser 1/2). Usar ex. `"DPS" + "0"*7 + "2" + "0"*34` caso a v2 valide o formato do Id na URL | Recomendado |
| `tests/test_core.py` | Testes para `finNFSe`, `indDest`, ordem de `xDescServ`, ausência de `vServMoeda`, `nDUIMP`/`nDUE`, validação no XSD 1.02; o teste com `xmlsec` deve continuar passando (a assinatura já valida com o 1.02) | Obrigatório |
| `AGENTS.md` | Atualizar as seções de leiaute/regras (vServMoeda, NT 009 "não em Produção", XSD v1.01, patch `^$`) | Obrigatório (regra do projeto) |

### 9.2 Leitura de notas/eventos — obrigatórias para não quebrar com notas 1.02

| Arquivo / função | O que mudar | Obrigatório? |
|---|---|---|
| `importers/__init__.py` (`_de_campos`, `de_chave`) | Chave de 50 posições **alfanumérica** (código aleatório de 4 posições `[0-9A-Z]`, inscrição `[0-9A-Z]{14}`): não usar `digits()`; regex `[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]` (maiúsculas, removendo espaços/pontos); mensagem "50 caracteres". O fatiamento `chave[9:23]` continua válido se não passar por `digits()` | **Obrigatório** (afeta toda nota 1.02, não só CNPJ alfanumérico) |
| `importers/danfse_pdf.py` | Conferir se a chave lida do PDF preserva letras (rótulo "Chave de Acesso") | Obrigatório |
| `importers/nfse_xml.parse` | Ler `vFatura` (1.02) além de `vServMoeda` (1.01); `nDUIMP`/`nDUE` além de `nDI`/`nRE`; tolerar `trib` ausente; avisar se houver `dest` (indDest=1) ou `vAjusteBC` (já avisa) | Obrigatório |
| `danfse.gerar` | "FINALIDADE": ler `infDPS/finNFSe` (1.02) ou `IBSCBS/finNFSe` (1.01-RTC); bloco "DESTINATÁRIO": usar `infDPS/dest` quando `indDest=1` (ou `IBSCBS/dest` em 1.01); comércio exterior: `vFatura` ou `vServMoeda`; IBS/CBS: `IBSCBS/valores/trib/CST`+`cClassTrib` (1.02) ou `.../trib/gIBSCBS/CST` (1.01) e totais de `infNFSe/IBSCBS/totCIBS` quando houver | Obrigatório (finalidade/dest/comExt); IBS/CBS recomendado |
| `danfse.gerar` | `emitRepres` e `verCalcIBSCBS` (novos em `infNFSe`) | Opcional |
| `app.py` (download/histórico) | Nomes de arquivo com a chave continuam válidos (A–Z/0–9) | — |

### 9.3 CNPJ alfanumérico (habilitado pelo XSD 1.02)

| Arquivo / função | O que mudar | Obrigatório? |
|---|---|---|
| `util.digits`, `util.cnpj_valido`, `dps.validar_prestador/validar_tomador`, `dps.id_dps` (`digits(doc).zfill(14)`), `dps.montar` (`digits(p.documento)`), `app.py:1029` (regex `[12]\|\d{11,14}\|\d{1,5}` da numeração), `Config.chave_numeracao`, `storage.chave_*`, certificado (`certificado.py`: CNPJ das OIDs ICP-Brasil) | Aceitar `[0-9A-Z]{12}[0-9]{2}` (DV pelo novo algoritmo da RFB) para CNPJ; manter CPF numérico | Opcional para o dono (CNPJ numérico); obrigatório para atender prestadores/tomadores com CNPJ novo |

### 9.4 Eventos (pedRegEvento)

| Arquivo / função | O que mudar | Obrigatório? |
|---|---|---|
| (não existe) | O app não emite eventos. Se implementar cancelamento: `versao="1.02"`, `Id` `PRE` + chave alfanumérica + tpEvento, `chNFSe` alfanumérica, validar com `pedRegEvento_v1.02.xsd`; `emitRepres` só aparece no evento devolvido | Não se aplica hoje |

### 9.5 Opcionais / sem ação

- `IBSCBS`: opcional pelo XSD; para optantes do SN só obrigatório a partir de 2027 (appinfo). Planejar para 2027
  (`CST`, `cClassTrib`, talvez `cIndOp`).
- `toma/xNome` opcional e `valores/trib` opcional: continuar enviando.
- `nFatura`/`nContCambio`: só importação (appinfo); o app exporta.
- `regTrib`, `totTrib/pTotTribSN`, `tribMun` (exportação, `cPaisResult`), `toma/end/endExt`: **sem mudança**.
- Grupos de obra, imóvel, bens móveis, condomínio, `atvEvento/cMun`, `vAjusteBC`, `gRefNFSe`: não usados pelo app.
- Séries 90000–99999 proibidas: o app usa 1 (faixa 1–49999).
