# Plano: leiaute 1.02 (NT 009), IBS/CBS, CNPJ alfanumérico e fechamento da issue #26

Plano de implementação para agentes de código. Escrito em 13/12/2026, sobre a versão 1.1.0 (`main` em `eea521e`).
Resolve a issue #26 ("Documentação da NFS-e mudou: revisar o easy-nfse") junto com o plano
[`docs/eventos/plano.md`](../eventos/plano.md), que **depende** das fases A e F deste.

## Situação

Acompanhamento: issue #27. Quem concluir uma fase atualiza esta tabela **no mesmo PR** (e leva o que for durável
para o `AGENTS.md`).

| Fase | Situação | PR |
|---|---|---|
| A — emitir em 1.02 | em andamento (branch `feat/leiaute-102-fase-a`) | — |
| G1 — roteiro do dono na restrita | feito (14/12/2026): exportação 1.02 com IBS/CBS aceita, chave com letras, importação pela chave e teste de conexão OK; operação interna do Simples sem IBS/CBS aceita (E0855 não aplicada); repetir depois da release 4 | — |
| D — CNPJ alfanumérico | pendente | — |
| B — IBS/CBS no template | pendente | — |
| E — DANFSe v2.1 | pendente | — |
| F — monitor e fechamento da #26 | pendente | — |
| G2 — primeira nota 1.02 em Produção | pendente | — |
| C — release 4 (Simples Nacional) | aguardando XSD oficial (G3) | — |
| G4 — remover a emissão 1.01 | depois de 01/01/2027 | — |

## 0. Como usar este documento

- Leia o `AGENTS.md` inteiro antes. Todas as regras dele valem (Conventional Commits, `encoding="utf-8"`, identidade
  visual, nada de emitir em Produção em testes, não ler `data/`).
- **Regras de negócio** têm identificador (`R-VER-1`, `R-IBS-2`…). Cada uma precisa de pelo menos um teste que cite o
  identificador no nome ou numa docstring.
- A fonte de cada regra está em `docs/leiaute-102/pesquisa/` (texto literal, com regra e código de erro). **Não
  invente regra.** O que não estiver aqui nem na pesquisa vai para "Dúvidas" (seção 11).
- Onde a fonte é de baixa confiança, o plano diz e manda o código **tolerar** a variação.
- A validação real é do dono, em Produção restrita, pelo roteiro da seção 10.

## 1. Situação em 13/12/2026 (contexto obrigatório)

| Fato | Confiança | Efeito no app |
|---|---|---|
| **Produção restrita aceita só o leiaute 1.02** desde 07/12/2026; desde 20/10 já exigia `finNFSe` e desde 24/11 `indDest` (E1235 para a DPS do app) | alta (5 fontes independentes, nenhuma oficial) | **Emitir em teste está quebrado hoje.** É o ambiente padrão do app. |
| Produção tem **dois endpoints**: `https://sefin.nfse.gov.br/SefinNacional` só 1.01 e `https://sefin.nfse.gov.br/v2` só 1.02 (desde 08/12/2026). Mesmas rotas e mesmo JSON | alta (notícia oficial de 08/12) | Produção segue funcionando em 1.01, sem data de desligamento ("Nota Técnica específica") |
| Adequação recomendada **até 01/01/2027** | alta (notícia de 04/12) | prazo |
| **IBS/CBS obrigatório na NFS-e** (Ato Conjunto RFB/CGIBS 4/2026 alterado pelo 7/2026): Não Optante desde 01/10/2026 (serviços gerais); **Simples Nacional (ME/EPP e MEI) a partir de 01/01/2027** nos subitens gerais (ex.: 1.01, 1.02, 1.04, 1.06, 1.07, 1.08); subitens **1.03, 1.05 e 1.09 a partir de 01/03/2027** | alta | O dono (ME/EPP, TI) precisa enviar o grupo `IBSCBS` a partir de 2027 |
| Regra **E0855** do Anexo I 1.02 ("É obrigatório declarar informações de IBS/CBS quando a data de competência for igual ou posterior a 01/10/2026"), aplicada na Sefin, **sem exceção para o Simples** — contra uma notícia oficial ("não rejeição até 31/12/2026") e a nota do leiaute ("Simples só a partir de 2027") | contradição oficial | Só o teste resolve (G1, passos 3 e 3b). Até lá, o app envia `IBSCBS` na exportação e, nos outros casos, só a partir da data de obrigação (R-IBS-1) |
| **Release 4** (Simples Nacional) prevista para **24/12/2026** no cronograma oficial ("em desenvolvimento"), nos dois ambientes: `opSimpNac = 4` (pendente), `regApIBSCBSSN` e `cAtvSN` obrigatórios para ME/EPP. **XSD ainda não publicado**; regras só no Anexo VI com códigos "EXXX" | data prevista no cronograma oficial; formato desconhecido | Fase C, presa ao portão G3. **Faça o G1 antes de 24/12 ou repita-o depois**: se as regras valerem já nessa data, a emissão 1.02 de ME/EPP pode voltar a falhar |
| **A chave de acesso 1.02 pode conter letras em qualquer nota** (série da DPS + código aleatório de 4 posições `[0-9A-Z]`; pode sair só com dígitos) | alta (XSD + NT 2.17) | **Notas 1.02 de terceiros (inclusive do Emissor Web) já quebram a importação por chave** |
| **CNPJ alfanumérico** (novas inscrições desde jul/2026; NFS-e desde 10/08/2026): `TSCNPJ = [0-9A-Z]{14}` no 1.02; 1.01 continua `[0-9]{14}` | alta | O app apaga as letras do CNPJ ao salvar um cadastro (`app._normalizar_*`) |
| `GET/HEAD /dps/{id}` na Sefin nova aceita só os 42 dígitos, sem o prefixo `DPS` (400 E2400 com o prefixo) | média (2 fontes) | "Testar conexão" mostra diagnóstico errado de certificado na restrita |

## 2. Decisões de arquitetura (fixas)

| # | Decisão | Por quê |
|---|---|---|
| L1 | A **versão do leiaute** é independente do **ambiente**. A base da Sefin sai de `(ambiente, versão)`: restrita → `https://sefin.producaorestrita.nfse.gov.br/SefinNacional` (só aceita 1.02); Produção 1.01 → `https://sefin.nfse.gov.br/SefinNacional`; Produção 1.02 → `https://sefin.nfse.gov.br/v2`. Função única `sefin.base_sefin(ambiente, versao)`; `SefinClient(cert, ambiente, *, versao, …)` com `versao` **obrigatório e só por nome** (sem padrão: esquecer o parâmetro não pode mandar a chamada calada para a `/v2`). O "Testar conexão" usa `versao_emissao(cfg)`. | Padrão de todas as bibliotecas que já fizeram a transição (pesquisa `operacao-issue26.md` A.5) |
| L2 | **Emissão só em 1.02**, nos dois ambientes, a partir da versão do app que trouxer a Fase A. **Sem seletor na tela.** A emissão 1.01 fica só como **interruptor de emergência escondido** em Produção: a variável de ambiente `EASY_NFSE_LEIAUTE_PRODUCAO=1.01` (documentada no `AGENTS.md`), para o caso de a `/v2` ou a release 4 quebrarem a emissão em dezembro. O ramo 1.01 da emissão é **o código de hoje, sem validações novas**. Data para sair: **o primeiro PR depois de 01/01/2027** remove a variável e o ramo 1.01 da emissão (G4). | A restrita não aceita 1.01; para competências de 2027 a 1.01 não serve (não dá para mandar o IBS/CBS da exportação nela, ver G2); um seletor seria mais uma decisão do dono e o dobro de testes |
| L3 | Toda emissão grava `Emissao.versao_leiaute`, **criado na TA.4** (default `"1.01"` para as linhas antigas; a T0.2 do plano de eventos só confere). Em **Produção**, consulta, cancelamento e substituição de uma nota usam **a versão e a base da nota**, nunca a da configuração. Na **Produção restrita**, o pedido de evento é **sempre 1.02** (ela recusa todo pedido 1.01 desde 07/12; o `TSChaveNFSe` 1.02 aceita chave numérica); se recusar, a nota 1.01 antiga da restrita fica sem eventos. Na consulta de nota de terceiros por chave, tente as duas bases de Produção (`/SefinNacional` e `/v2`) e a restrita. | E0831 ("ambiente que gerou"); não há resposta oficial sobre consultar nota 1.01 na `/v2` (dúvida 11.3) |
| L4 | **Não** use a chave para descobrir a versão da nota (uma chave 1.02 pode sair só com dígitos). A versão vem de `Emissao.versao_leiaute` ou do atributo `versao` do XML da nota. | NT 2.17 |
| L5 | `dps.montar(t, d, versao)`: **um** montador com ramos por versão, não dois montadores. As diferenças estão na seção 3.2 e são poucas. | Evita duplicar regras de negócio |
| L6 | XSDs em subpastas: `src/easy_nfse/xsd/1.01/` (os atuais, com o patch `^...$`) e `src/easy_nfse/xsd/1.02/` (oficiais, **sem** patch: não precisam). `CNC_v1.00.xsd` e `xmldsig-core-schema.xsd` têm o mesmo nome e conteúdo diferente nas duas versões: **nunca** numa pasta só. O `.spec` não muda (`collect_data_files` é recursivo). | `xsd-diff.md` §1–2 |
| L7 | **Numeração da DPS continua única** por `(ambiente, documento, série)` (`Config.chave_numeracao`), compartilhada pelas duas versões. **Proteção contra nota duplicada entre endpoints:** (a) `revisar` leva a `versao` num campo oculto e `emitir` recusa se ela mudou ("O leiaute mudou desde a revisão. Revise a emissão de novo."); (b) ao emitir um nDPS numa versão diferente da última emissão daquele `(ambiente, documento, série)` — ou ao reemitir depois de timeout —, consulte antes `GET /dps/{id}` daquele nDPS **na base da outra versão**; se existir, mostre a nota existente (como no E0014) e avance a numeração; (c) registre no `AGENTS.md`, seção "Numeração da DPS". | O Id da DPS é igual nas duas; não há fonte sobre E0014 entre endpoints: timeout na 1.01 + troca para 1.02 + reenvio do mesmo nDPS poderia gerar nota duplicada |
| L8 | **Documento (CNPJ/CPF) normalizado** por uma função só, `util.doc(valor) -> str`: remove tudo que não for `[0-9A-Za-z]` e põe em maiúsculas. `util.digits` deixa de ser usado para CNPJ/CPF/chave (continua para CEP, telefone, códigos). | Hoje `digits()` apaga as letras sem avisar |
| L9 | Chave de acesso reconhecida por `util.chave_valida` (mesma função da D10 do plano de eventos): 1.01 `[0-9]{50}` **ou** 1.02 `[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]`, depois de `util.doc`. | Notas 1.02 de terceiros |
| L10 | Leitura de XML de nota é tolerante (D9 do plano de eventos): por `local-name()`, sem XSD, aceitando os dois leiautes (`vServMoeda`/`vFatura`, `nDI`/`nDUIMP`, `nRE`/`nDUE`, `finNFSe` na raiz ou dentro de `IBSCBS`, `dest` na raiz ou dentro de `IBSCBS`, `CST`/`cClassTrib` em `IBSCBS/valores/trib` ou em `…/gIBSCBS`). | Notas de outros emissores e versões |

## 3. Regras de negócio (normativas)

Fontes: A1 = Anexo I v1.02 (10/12/2026), A6 = Anexo VI v1.04.02, NT9 = NT 009 v1.02, XSD2 = XSDs 1.02 (08/12/2026),
NT8 = NT 008 v1.03, ATO = Atos Conjuntos 4 e 7/2026. Detalhes e texto literal em `pesquisa/`.

### 3.1 Versão e transporte

- **R-VER-1** `DPS/@versao = "1.02"` na 1.02 (`TVerNFSe` aceita só esse valor). Validar contra `xsd/1.02/DPS_v1.02.xsd`
  antes de assinar. [XSD2]
- **R-VER-2** Base por L1. O corpo do `POST /nfse` é o mesmo (`dpsXmlGZipB64`). [`operacao-issue26.md` A.1]
- **R-VER-3** `GET /dps/{id}` (`consultar_dps`): mande primeiro os **42 caracteres sem o prefixo `DPS`** (com CNPJ
  alfanumérico são caracteres, não dígitos); em 400 (ou E2400), tente de novo com o Id completo (45).
  `testar` passa a usar **GET** (resposta de HEAD não tem corpo, não dá para ler E2400) com o Id falso
  `"0"*7 + "2" + "0"*34` (42 caracteres; o tpInsc na posição 8 tem de ser 1 ou 2 no `TSIdDPS` 1.02) e considera
  conexão mTLS OK: 200, 404, e 400 com E2400. [média; `operacao-issue26.md` A.1, `xsd-diff.md` §9.1]
- **R-VER-4** Mensagem para **E1235** ao emitir:
  - Produção restrita: "A Sefin recusou o leiaute. A Produção restrita só aceita o leiaute 1.02 (E1235)."
  - Produção no modo de emergência 1.01: "A Sefin recusou o leiaute 1.01. Se ela deixou de aceitá-lo, remova a
    variável EASY_NFSE_LEIAUTE_PRODUCAO para voltar ao 1.02; senão, reporte o problema (E1235)."
  - Produção com versão 1.02: "O documento saiu fora do esquema da Sefin. É um defeito do app: reporte o problema
    (E1235)."

### 3.2 DPS 1.02: o que muda na montagem (`dps.montar`)

Ordem de `infDPS` no XSD 1.02: `tpAmb, dhEmi, verAplic, serie, nDPS, dCompet, tpEmit, cMotivoEmisTI?, finNFSe,
chNFSeRej?, cLocEmi, subst?, prest, toma?, indDest, dest?, interm?, serv, valores, IBSCBS?`. [XSD2]

- **R-DPS-1** `finNFSe = 0` logo depois de `tpEmit` (o XSD só aceita `0`; notas de crédito/débito ainda "em evolução").
- **R-DPS-2** `indDest = 0` logo depois de `toma` (ou depois de `prest`, se não houver tomador). O app **não** envia
  `dest` nesta entrega (o destinatário é sempre o próprio tomador). Com `indDest = 0`, enviar `dest` é rejeição
  (E0908). [A1]
- **R-DPS-3** `cServ` na ordem nova: `cTribNac`, `cTribMun?`, `cNBS?`, `xDescServ` (`xDescServ` **por último**).
  O limite de 2000 caracteres não muda (o XSD 1.01 já era `TSDesc2000`). [XSD2]
- **R-DPS-4** `comExt` 1.02: `mdPrestacao, vincPrest, tpMoeda, nFatura?, vFatura?, mecAFComexP, mecAFComexT,
  movTempBens, nDUIMP?, nDUE?, mdic, nContCambio?`.
  - **`vServMoeda` não existe** na 1.02: não envie (o XSD recusa).
  - **Não envie `nFatura`/`vFatura`/`nContCambio`** nesta entrega: são opcionais e não têm regra de negócio no Anexo
    I; o `nFatura` é "só para importação" (appinfo do XSD 1.02); o `vFatura` não tem uso definido e o significado
    ("valor total da fatura… na moeda de `tpMoeda`") não é o do antigo `vServMoeda` (dúvida 11.5).
  - `nDI` → **`nDUIMP`** (exatamente 15 caracteres) e `nRE` → **`nDUE`** (exatamente 14), na posição antes de `mdic`.
    Não truncar; recusar com mensagem se o tamanho não bater. Regras locais de `movTempBens`: E0352 (`= 2` exige
    `nDUIMP`), **E0354** (`= 1` proíbe `nDUIMP` e `nDUE`), **E0356** (`= 3` exige `nDUE`).
  - `mdPrestacao` ganhou o valor `5` ("Consumo concomitante no território nacional e exterior"; na exportação, `vServ`
    só com a parcela exportada). A UI só oferece `5` quando a versão de emissão for 1.02.
  - **Ramo 1.01 (só emergência, L2):** comportamento de hoje (`nDI`/`nRE` como hoje), sem validações novas. Se o
    template tiver algo que só a 1.02 aceita (`mdPrestacao = 5`, CNPJ alfanumérico), o erro do XSD aparece como
    vier: aceitável num modo de emergência temporário.
  - `tpMoeda` precisa estar na tabela do Banco Central vigente na competência (E0335); o app já usa a lista BACEN.
  [XSD2, A1, `regras-nt009.md` §5]
- **R-DPS-5** O **valor em moeda estrangeira** continua sendo pedido a cada emissão de exportação (o app usa para a
  PTAX, o Histórico e as estatísticas: `Emissao.valor_moeda`), mas **não vai na DPS 1.02** (no modo de emergência
  1.01 continua indo em `vServMoeda`, como hoje). O texto da tela de emissão diz: "Não vai na nota; fica no seu
  histórico."
- **R-DPS-6** Prestador e tributação municipal **não mudam**: `regTrib` (`opSimpNac`, `regApTribSN`, `regEspTrib`),
  `totTrib` (`pTotTribSN` para ME/EPP), `tribMun` (exportação com `cPaisResult`) e `toma/end/endExt` são iguais.
  [`xsd-diff.md` §6]
- **R-DPS-7** Regras novas ou alteradas da 1.02 a validar **antes de enviar** (em `dps.validar_template`, ramo 1.02):
  - E0313: MEI (`opSimpNac = 2`) **não** pode informar `cTribMun`.
  - E0242: tomador com NIF **ou** `cNaoNIF` exige `endExt` (o app já envia; vire regra explícita).
  - E0246: `cPais = ZZ` proibido. Só o select da tela exclui `ZZ` hoje; o importador copia o `cPais` cru. Regra local
    em `validar_tomador` (as duas versões): país do `endExt` precisa estar em `dominios.paises()`.
  - E0241/E0237: retenção do ISSQN (`tpRetISSQN` ≠ 1) ou incidência do ISSQN no tomador exige tomador com CPF/CNPJ e
    endereço nacional (confira o texto exato no Anexo I antes de codificar; se a condição de incidência não for
    determinável localmente, só mensagem).
  - `TSDesc*`: texto só com espaços é recusado (descrição do serviço).
  - Série 90000–99999 proibida (`TSSerieDPS`); a faixa do app (1–49999) já respeita.
- **R-DPS-8** Regras que só a Sefin consegue checar, tratadas como **mensagem** (seção 3.7): E0244/E0245 (o município do
  endereço do tomador tem de bater com o cadastro CNPJ/CPF da Receita na competência), E0653 (CEP do município).

### 3.3 Grupo IBSCBS

Estrutura 1.02 (`TCRTCInfoIBSCBS`): `indFinal?, cIndOp?, tpOper?, gRefNFSe?, tpEnteGov?, imovel?, bensMoveis*,
condominios?, valores` → `valores/trib`: `CST`, `cClassTrib`, `gIBSCBS?`. É o **último** filho de `infDPS`.
[XSD2, `regras-nt009.md` §2]

- **R-IBS-1** Quando enviar `IBSCBS` na 1.02:
  - **Nunca** se `dCompet < 2026-01-01` (E0850: "É permitido declarar informações de IBS/CBS somente a partir da data
    de competência 01/01/2026"). O app aceita competência retroativa.
  - **Perfil exportação** (R-IBS-2): sempre (a partir de 2026). Não gera imposto, não exige tomador nacional e cobre a
    E0855 caso ela já esteja valendo.
  - **Perfis integral e manual, e MEI**: só a partir da data de obrigação do Ato Conjunto 7/2026 para o prestador
    (Não Optante: competência ≥ 01/10/2026; Simples: ≥ 01/01/2027, ou ≥ 01/03/2027 nos subitens 1.03, 1.05 e 1.09),
    **ou** se o G1 provar que a E0855 rejeita operação interna sem o grupo. Antes disso, enviar o grupo faria a
    calculadora tributar e a E0239 exigir tomador nacional para quem ainda não é obrigado.
  - "Se informar, informe completo": enviar o grupo antes da obrigação é aceito, mas com todas as regras.
- **R-IBS-2** **Exportação de serviço** (`tribISSQN = 3`), o caso do dono:
  ```xml
  <IBSCBS><valores><trib><CST>410</CST><cClassTrib>410004</cClassTrib></trib></valores></IBSCBS>
  ```
  CST 410 = "Imunidade e não incidência" (não exige tributação). **Sem `cIndOp`** (E0859) e **sem `gIBSCBS`**
  (E0961), porque `ind_gIBSCBS = 0`. [tabela cClassTrib do portal DF-e (SVRS), A1 E0859/E0961]
  - **cClassTrib: 410004 é o padrão provisório** ("Exportações de bens e serviços, observado o art. 8º da Lei
    Complementar nº 214, de 2025"). O **410027** também pode servir: o nome completo fala de serviços vinculados à
    exportação de bens materiais, mas o nome reduzido é "Exportação de serviço ou de bem imaterial" e o texto legal
    citado é o art. 92 da LC 214, cujo inciso I é "o fornecimento para residente ou domiciliado no exterior e consumo
    no exterior" (o caso do dono). A tabela é ambígua: **o dono confirma com o contador** (dúvida 11.10). Por isso o
    `cClassTrib` do perfil exportação é **editável** (lista com os dois e explicação curta); a estrutura é a mesma.
- **R-IBS-3** **Operação interna tributada integralmente** (tomador no Brasil, serviço comum): CST `000`, cClassTrib
  `000001` ("Situações tributadas integralmente pelo IBS e CBS"), **com `cIndOp`** obrigatório (E0860). `cIndOp` vem
  do template; o padrão sugerido para TI é `100301` (local = domicílio do adquirente); para licenciamento (1.05),
  `100501`. Com esse `cIndOp`, **E0239** exige tomador identificado por CNPJ/CPF **e** com endereço nacional: o app
  recusa antes de enviar (inclusive "sem tomador").
- **R-IBS-4** Outros CST/cClassTrib: o template aceita qualquer par informado pelo usuário (avançado), com estas
  checagens locais: CST `[0-9]{3}`, cClassTrib `[0-9]{6}`, **os 3 primeiros dígitos do cClassTrib iguais ao CST**
  (E0959). O resto (E0958 "não suportado", E0964/E0965/E0971/E0972, E1000 da calculadora) só a Sefin sabe: mensagem.
  **Limite conhecido:** o app não gera `gTribRegular`, `gDif` nem `cCredPres`; um `cClassTrib` que os exija
  (E0965/E0972) não pode ser emitido pelo app. A tela diz isso no perfil manual.
- **R-IBS-5** O app **não calcula** IBS/CBS: a Sefin consulta a calculadora oficial e devolve os valores na NFS-e
  (`verCalcIBSCBS`, `totCIBS`). O app só lê e imprime (DANFSe).
- **R-IBS-6** Padrão do template:
  - `tribISSQN = 3` → exportação (R-IBS-2);
  - `tribISSQN = 1` com tomador nacional ou sem tomador → integral (R-IBS-3);
  - demais casos (`tribISSQN` 2 ou 4, tomador no exterior sem exportação) → perfil **manual vazio** e pendência no
    checklist: "Escolha a classificação de IBS/CBS (CST/cClassTrib) deste serviço." (Integral aqui declararia
    tributação errada; com tomador no exterior, o `cIndOp` 100301 cai na E0239 e o 100302 exigiria `dest`, que o
    app não envia.)
  Templates antigos ganham esse padrão na migração (`storage`), sem perguntar. A pendência só bloqueia a emissão
  quando R-IBS-1 mandar enviar o grupo.

### 3.4 Release 4 — Simples Nacional (24/12/2026, XSD não publicado)

**Não implemente antes do portão G3** (XSD oficial publicado). O que se sabe (Anexo VI v1.04.02, NT9 2.4):

- **R-SN-1** `opSimpNac` ganha `4` ("Optante Pendente").
- **R-SN-2** `prest/regTrib/regApIBSCBSSN` (1 = IBS e CBS apurados pelo SN; 2 = CBS pelo SN e IBS pelo regime
  regular; 3 = IBS e CBS pelo regime regular): **obrigatório** para `opSimpNac` 3 ou 4; **proibido** para 1 e 2. Padrão
  do cadastro: `1` (quem não optou em set/2026 fica no boleto único).
- **R-SN-3** `serv/cServ/cAtvSN`: **obrigatório** para `opSimpNac` 3 ou 4; proibido para 1 e 2. Para TI, pelo Anexo
  VIII: `9` (Fator R, Anexo III ou V) nos subitens 1.01, 1.02, 1.04, 1.05, 1.06, 1.07, 1.08; `7` (Anexo III) em
  1.03 e 1.09. O template sugere pelo `cTribNac` e o usuário confirma.
- **R-SN-4** A Sefin gera `vReceitaBrutaSN` e `gTribSN` na nota; o DANFSe imprime (bloco Simples Nacional).
- Quando o XSD sair, conferir nome, posição e enumeração de cada campo **antes** de codificar e registrar no
  `AGENTS.md`. Se vier com versão de leiaute nova (1.03?), este plano precisa de revisão.

### 3.5 CNPJ alfanumérico

- **R-CNPJ-1** Formato: 12 caracteres `[0-9A-Z]` + 2 dígitos verificadores numéricos. DV: cada caractere vale
  `ord(c) - 48` (dígitos 0–9, `A` = 17 … `Z` = 42); pesos 2 a 9 da direita para a esquerda, recomeçando depois do
  oitavo; resto 0 ou 1 → DV 0, senão `11 - resto`; o segundo DV repete o cálculo com o primeiro DV no fim. Exemplo
  oficial: `12ABC34501DE35` é válido. Para CNPJ só numérico, o resultado é o mesmo do algoritmo atual. [Receita/Serpro]
- **R-CNPJ-2** Entrada do usuário: aceite minúsculas e pontuação; guarde normalizado (L8). Exiba com a máscara
  `AA.AAA.AAA/AAAA-DV` (`util.fmt_doc`); nunca formate como CPF por contar dígitos.
- **R-CNPJ-3** CNPJ alfanumérico só existe na 1.02, que passa a ser o único leiaute de emissão (L2). Não há
  validação nova para o modo de emergência 1.01 (o XSD 1.01 recusa).
- **R-CNPJ-4** `TSIdDPS` 1.02: `DPS[0-9]{7}(1[0-9]{14}|2[0-9A-Z]{14})[0-9]{20}`. CPF continua numérico, completado com
  zeros à esquerda até 14.
- **R-CNPJ-5** Certificado: a OtherName ICP-Brasil (OID `2.16.76.1.3.3`) pode trazer CNPJ alfanumérico. O
  `other.value` é DER (tem bytes de tag e tamanho): **decodifique a string ASN.1** e só então normalize com
  `util.doc` (não aplique `util.doc` nem `\D` nos bytes DER). No CN, use `:([0-9]{11}|[0-9A-Z]{14})$`.

### 3.6 DANFSe v2.1 (NT 008 v1.03) para notas 1.02

[NT8; `operacao-issue26.md` A.6]

- **R-DAN-1** Cabeçalho "DANFSe v2.1" para **todas** as notas (a NT 008 v1.03, item 2.4.3, não distingue leiaute), com
  "-" nos campos que a nota não tiver.
- **R-DAN-2** Finalidade: descrição de `infDPS/finNFSe` (1.02) ou `IBSCBS/finNFSe` (1.01-RTC); `0` = "NFS-e regular".
- **R-DAN-3** Destinatário, lendo `indDest`/`dest` na raiz do `infDPS` (1.02) **ou** dentro de `IBSCBS` (1.01-RTC, onde
  `indDest` é obrigatório no grupo): `indDest = 0` → "O DESTINATÁRIO É O PRÓPRIO TOMADOR/ADQUIRENTE DA OPERAÇÃO";
  `indDest = 1` → bloco com os dados de `dest`; sem `indDest` em nenhum dos caminhos → o texto atual "DESTINATÁRIO DA
  OPERAÇÃO NÃO IDENTIFICADO NA NFS-e".
- **R-DAN-3a** Prestador: célula nova "Reg. Apur. Tributária pelo SN para IBS/CBS" (`regTrib/regApIBSCBSSN`, "-" até
  a release 4). Serviço: linha "Descrição do Código da Atividade do Simples Nacional" (`cAtvSN`; pode ser suprimida
  sem dados).
- **R-DAN-4** Bloco IBS/CBS com os dados reais quando a nota tiver o grupo (CST/cClassTrib, cIndOp, município de
  incidência, ajustes de base, alíquotas e valores), lendo os dois caminhos (L10); "-" quando não houver.
  "Total do IBS/CBS" e "Valor líquido + IBS/CBS" vêm de `vTotNF` quando existir.
- **R-DAN-5** Bloco "Simples Nacional" (novo) obrigatório quando `opSimpNac ≠ 1`, com "-" até a release 4 trazer os
  campos; depois, receita bruta e IBS/CBS do SN (`gTribSN`).
- **R-DAN-6** Rótulo "Total de Ajustes (Deduções/Reduções)" no lugar de "Total Deduções/Reduções".
- **R-DAN-7** Informações complementares na ordem da NT (`Inf. Cont.:`, `NFS-e Subst.:`, `Doc. Ref.:`, …, depois os
  totais aproximados). A linha de comércio exterior com `vServMoeda` só sai em nota 1.01.
- **R-DAN-8** `SITUACAO`: tire o `101` (não existe), acrescente `107` "NFS-e MEI", texto do `102` cortado em 37
  caracteres + "...". (Igual à R-DAN-3 do plano de eventos: quem chegar primeiro faz; o outro só confere.)

### 3.7 Mensagens de erro novas

Acrescentar ao tratamento de erros da emissão (texto diz o que fazer e cita o código):

| Código | Texto |
|---|---|
| E1235 | R-VER-4 |
| E0001, E1260 | "A Sefin deixou de aceitar o leiaute 1.01. Remova a variável EASY_NFSE_LEIAUTE_PRODUCAO para voltar ao 1.02 (código)." (só aparece no modo de emergência) |
| E0855 | "A Sefin exige as informações de IBS/CBS para esta competência. Confira a seção IBS/CBS do template (E0855)." |
| E0850 | "IBS/CBS só pode ser informado para competência a partir de 01/2026 (E0850). É um defeito do app: reporte o problema." |
| E0859, E0860, E0901 | "O código indicador da operação (cIndOp) não combina com a classificação tributária escolhida. Confira a seção IBS/CBS do template (código)." |
| E0958, E0959, E0961, E0964, E0965, E0971, E0972 | "A classificação tributária do IBS/CBS foi recusada (código). Confira CST e cClassTrib no template." |
| E1000 | "A calculadora de IBS/CBS da Sefin recusou a nota: <descrição>. (E1000)" |
| E0239, E0243 | "Com IBS/CBS tributado no endereço do tomador, informe um tomador com CPF/CNPJ e endereço no Brasil (código)." |
| E0244, E0245 | "O município do tomador não confere com o cadastro dele na Receita (CNPJ/CPF). Corrija o endereço do tomador (código)." |
| E0653 | "O CEP do tomador não existe ou não é do município informado. Corrija o endereço do tomador (E0653)." |
| E0241, E0237 | "Com retenção do ISSQN ou incidência no tomador, informe um tomador com CPF/CNPJ e endereço no Brasil (código)." |
| E0242 | "Tomador no exterior precisa do endereço no exterior (E0242)." |
| E0246 | "País do tomador inválido (E0246). Escolha o país na lista." |
| E0352, E0354, E0356 | "Número de DUIMP/DU-E incompatível com a movimentação temporária de bens escolhida (código). Confira o comércio exterior do template." |
| E0335 | "A moeda não é aceita pelo Banco Central para esta competência (E0335)." |
| E0313 | "MEI não informa código de tributação municipal. Deixe o campo vazio no template (E0313)." |
| E0908, E0910, E0923 | "Destinatário da operação inconsistente (código). É um defeito do app: reporte o problema." |

## 4. Fase A — emitir em 1.02 (urgente: devolve a Produção restrita ao app)

Pré-requisito do plano de eventos (cancelamento e substituição só se testam na restrita). Um PR.

- **TA.1 XSDs** — mover os atuais para `xsd/1.01/` (com o patch) e copiar os oficiais 1.02 (pacote
  `esquemas-xsd-v1.02-20261208.zip` da página "Documentação atual") para `xsd/1.02/` **sem alterar**. Assinatura
  única nos dois planos: `dps._schema(versao: str, nome: str)` (cache por `(versao, nome)`, sem `maxsize=1`) e
  `dps.validar_xsd(root, versao: str, nome: str = "DPS")` (carrega `xsd/<versao>/<nome>_v<versao>.xsd`; o pedido de
  evento usa `nome="pedRegEvento"`). Atualize a chamada de `app.py` (~773). `dominios._enum_xsd(tipo, versao)` e
  `scripts/monitor_nfse.py` (`XSD_LOCAL`). Teste: os dois conjuntos compilam no lxml.
- **TA.2 Transporte** — `sefin.base_sefin(ambiente, versao)` (L1; a T0.1 do plano de eventos reaproveita),
  `SefinClient(cert, ambiente, *, versao, …)` sem padrão, `consultar_dps`/`testar` por R-VER-3 (`testar` com GET).
  `app.baixar_xml` tenta as bases por L3.
- **TA.3 Versão de emissão** — `app.versao_emissao(cfg) -> str`: Produção restrita → `"1.02"`; Produção →
  `"1.01"` só se `EASY_NFSE_LEIAUTE_PRODUCAO == "1.01"`, senão `"1.02"` (L2). Sem campo em `Config` e sem tela. No
  modo de emergência, a revisão mostra um aviso discreto na folha ("Emitindo no leiaute 1.01 (modo de emergência).").
  Documente a variável no `AGENTS.md` (lista de variáveis de ambiente) com a data de remoção.
- **TA.4 Montagem** — `dps.montar(t, d, versao)`: R-VER-1, R-DPS-1…5; `validar_template(t, versao)` com R-DPS-7 e
  R-CNPJ-3; `DadosEmissao` ganha `versao`. `revisar` e `emitir` usam `versao_emissao(cfg)` com a proteção L7(a)/(b)
  (na prática, ela age na virada 1.01 → 1.02 e se o modo de emergência for ligado ou desligado);
  `Emissao` ganha `versao_leiaute: str = "1.01"` (L3) e a emissão grava a versão usada. `app.erros_template` (cards
  da home, checklist, `pagina_emissao`, `salvar`) passa a receber `versao_emissao(cfg)`.
  **IBSCBS na Fase A:** só o perfil exportação (`tribISSQN = 3` → R-IBS-2 com 410004 fixo, respeitando a E0850) é
  enviado, sem campo novo no template. Os demais casos **não** enviam o grupo até a Fase B (que traz o modelo, o
  `cIndOp`, a E0239 local e a escolha 410004/410027).
- **TA.9 Documento alfanumérico (núcleo)** — `util.doc`, `util.cnpj_valido` (R-CNPJ-1), `util.fmt_doc` (R-CNPJ-2),
  `app._normalizar_prestador`/`_normalizar_tomador`, `dps.id_dps`, `dps.validar_prestador`/`validar_tomador` e os
  `digits()` de documento em `dps.montar`. Sem isso as letras somem ao salvar e a emissão 1.02 com CNPJ
  alfanumérico sai "CNPJ inválido". O resto do CNPJ alfanumérico fica na Fase D.
- **TA.10 DANFSe mínimo** — `danfse.gerar` não pode quebrar com NFS-e 1.02 (a rota de emissão engole a exceção,
  `app.py` ~826, e o PDF sumiria calado). Nesta fase só: ler `finNFSe`/`indDest` nos dois caminhos (R-DAN-2/3) e não
  depender de `vServMoeda`. O layout v2.1 completo é a Fase E.
- **TA.5 Comércio exterior** — `models.ComercioExterior`: renomear `n_di`/`n_re` para `n_duimp`/`n_due` com migração
  dos templates (`storage`, como a de cadastros; mantenha leitura dos nomes antigos). Na 1.01 eles continuam saindo
  como `nDI`/`nRE`. Tela: rótulos DUIMP/DU-E; `mdPrestacao = 5` só na 1.02 (R-DPS-4).
- **TA.6 Chave alfanumérica (leitura)** — `util.chave_valida`/`util.doc` (L8, L9); `importers.de_chave`,
  `importers/__init__._de_campos` (o fallback `(?<!\d)\d{50}(?!\d)` vira `(?<![0-9A-Z])` + regex 1.01|1.02 +
  `(?![0-9A-Z])`), `_importador.html` (texto "50 caracteres", sem
  `inputmode="numeric"`), `importers/nfse_xml.parse` com L10 (`vFatura`, `nDUIMP`, `nDUE`, `finNFSe`, `dest`). Os
  índices `chave[:7]`, `chave[8]`, `chave[9:23]`, `chave[12:23]` continuam valendo.
- **TA.7 Mensagens** — seção 3.7 (E1235 por ambiente primeiro).
- **TA.8 Documentação** — `AGENTS.md`: endpoints por (ambiente, versão), "restrita só 1.02", pastas de XSD (o patch
  `^...$` é só da 1.01), regras novas do leiaute, `vServMoeda` só na 1.01; corrigir "NT 009 … ainda não em Produção";
  `README.md` ("Leiaute v1.01").

**Testes obrigatórios da Fase A**
- DPS 1.02 do caso do dono (ME/EPP, exportação, `cNaoNIF`, USD) valida no XSD 1.02 e passa no `xmlsec`; a mesma
  DPS 1.01 continua validando no XSD 1.01 (as duas versões no mesmo teste, parametrizado).
- Ordem: `finNFSe` antes de `cLocEmi`; `indDest` depois de `toma` e também sem tomador; `xDescServ` depois de `cNBS`;
  sem `vServMoeda` na 1.02; `nDUIMP`/`nDUE` com tamanho exato.
- `base_sefin` para as 4 combinações (2 ambientes × 2 versões; restrita ignora a versão); `testar` (GET) com 200,
  404 e 400/E2400 = OK; `SefinClient` sem `versao` dá `TypeError`.
- L7: `emitir` recusa se a versão mudou desde a revisão; troca de versão consulta o nDPS na base antiga antes de
  enviar (transporte falso devolvendo a nota existente → mostra a nota e avança a numeração).
- E0850: competência de 2025 não envia `IBSCBS`; exportação de 2026 envia 410004 sem `cIndOp`/`gIBSCBS`; operação
  interna não envia nesta fase.
- CNPJ alfanumérico (TA.9): cadastro salvo preserva as letras; a DPS 1.02 com CNPJ alfanumérico valida no XSD.
- `danfse.gerar` com NFS-e 1.02 sintética (chave alfanumérica, `finNFSe`/`indDest` na raiz, sem `vServMoeda`) gera
  o PDF sem exceção.
- Regras locais: E0354/E0356 e país fora da lista.
- Importar por chave uma chave 1.02 alfanumérica (`importers.de_chave` com transporte falso) e um XML 1.02 com
  `vFatura` e `dest`.
- `Emissao.versao_leiaute` gravado; linha antiga sem o campo carrega como 1.01.
- `versao_emissao`: Produção e restrita montam 1.02; com `EASY_NFSE_LEIAUTE_PRODUCAO=1.01`, Produção monta 1.01
  (a DPS de hoje, que os testes atuais já cobrem) e a restrita continua 1.02. Os testes da emissão 1.01 que já
  existem continuam; **não** escreva testes novos para o ramo 1.01.

## 5. Fase B — IBS/CBS no template

- **TB.1 Modelo** — `models.IbsCbs` (seção nova do `Template`): `perfil: Literal["exportacao", "integral",
  "manual"]`, `cst: str`, `c_class_trib: str`, `c_ind_op: str`. Siga a convenção "Campo novo no template" do
  `AGENTS.md` (incluir `"ibscbs"` na tupla de seções de `app.salvar`). Migração: templates antigos recebem o perfil
  de R-IBS-6.
- **TB.2 Tela** — seção "IBS/CBS (reforma tributária)" em `template_form.html`: escolha do perfil (rádios com texto
  curto: "Exportação de serviço — imune (CST 410)", "Tributação integral (CST 000 / 000001)", "Outra
  classificação"); no perfil exportação, select do cClassTrib com 410004 (padrão) e 410027, cada um com a descrição
  da R-IBS-2 e "confirme com seu contador"; `cIndOp` aparece no perfil integral (padrão sugerido pelo `cTribNac`:
  R-IBS-3) e no manual.
  Pendência do template (checklist) quando o perfil não combina com `tribISSQN` (ex.: exportação com perfil integral).
- **TB.3 Validação** — R-IBS-2…4 em `validar_template` (ramo 1.02); E0239 local (R-IBS-3).
- **TB.4 Leitura** — `importers/nfse_xml`: preencher o perfil a partir do `IBSCBS` da nota importada (os dois
  caminhos, L10).
- **TB.5 Revisão** — `partials/revisao.html` mostra a classificação que vai na nota ("IBS/CBS: exportação, imune").

**Testes**: os três perfis validam no XSD 1.02; exportação sem `cIndOp` e sem `gIBSCBS`; integral sem tomador é
recusado localmente; E0959 local; importação de nota com `IBSCBS` nos dois caminhos; migração de template antigo.

## 6. Fase C — release 4 do Simples Nacional (presa ao portão G3)

Só depois de o XSD oficial da release 4 ser publicado (previsão 24/12/2026). Antes disso, **nada** desta fase entra no
código.

- **TC.0** Baixar o XSD novo, comparar com o 1.02 (mesmo método de `pesquisa/xsd-diff.md`), atualizar `xsd/1.02/`
  (ou criar `xsd/1.03/`, se a versão mudar) e revisar este plano.
- **TC.1** `Prestador.reg_ap_ibscbs_sn` (R-SN-2; padrão `1`; só aparece para ME/EPP) e `opSimpNac = 4` (R-SN-1) —
  convenção "Campo novo do prestador" do `AGENTS.md`.
- **TC.2** `Servico.c_atv_sn` (R-SN-3; sugestão pelo `cTribNac`).
- **TC.3** Montagem, validação, importação e DANFSe (R-DAN-5) com os campos novos; testes.

## 7. Fase D — CNPJ alfanumérico em todo o app

O núcleo (normalização, DV, cadastro, Id da DPS) já entrou na TA.9. Esta fase cobre o resto e pode correr em
paralelo com B, logo depois da A. Lista de pontos (mapa feito em 13/12; confira com
`grep -n "digits(" src/easy_nfse`):

| Onde | Hoje | Mudar para |
|---|---|---|
| `util.cnpj_valido` | só dígitos, `int(a)` | R-CNPJ-1 |
| `util.fmt_doc` | conta dígitos (CNPJ alfanumérico vira "CPF") | R-CNPJ-2 |
| `app._normalizar_prestador`/`_normalizar_tomador` | `digits()` **apaga letras ao salvar** | `util.doc` (prioridade máxima) |
| `storage.chave_prestador`/`chave_tomador` | `digits()` (colisão de cadastros) | `util.doc`; migração não é necessária (cadastros só numéricos hoje) |
| `dps.id_dps`, `dps.montar` (`prest`/`toma`), `validar_prestador`/`validar_tomador` | `digits()` | `util.doc` + R-CNPJ-4 (já na TA.9) |
| `certificado.documento` | `re.sub(rb"\D", …)` e regex `\d` no CN | R-CNPJ-5 |
| `app.certificado_do_prestador`, `problema_certificado`, numeração (`proximo_numero`, `emitir`, `_proxima_dps`, `_pagina_config`) | `digits()` | `util.doc` |
| `app.salvar_numeracao` | regex `[12]\|\d{11,14}\|\d{1,5}` | `[12]\|[0-9A-Z]{11,14}\|\d{1,5}` |
| `importers/__init__._de_campos` | `digits` na chave e no documento; tomador com letras vira NIF | `util.doc`; NIF só se não for CPF/CNPJ válido |
| Templates (`\|doc`) | máscara por quantidade de dígitos | R-CNPJ-2 |

**Testes**: DV com o exemplo oficial `12ABC34501DE35` (válido) e variações inválidas; cadastro salvo preserva as
letras; chave única sem colisão; certificado de teste com OtherName alfanumérica; DPS 1.02 com CNPJ alfanumérico
de prestador e de tomador valida no XSD.

## 8. Fase E — DANFSe v2.1

R-DAN-1…8 (e R-DAN-3a) em `danfse.py`, lendo os dois leiautes (L10). Testes com NFS-e sintética 1.01 e 1.02 (a
função auxiliar `_nfse` de `tests/test_core.py`, hoje com `versao="1.01"` fixo, ganha parâmetros de versão e chave
alfanumérica). Também: o leitor de PDF (`importers/danfse_pdf._ler_grade`) com um DANFSe v2.1 gerado pelo app (blocos
novos de Destinatário e Simples Nacional não podem confundir os rótulos). Conferir visualmente o PDF (as duas
versões) e registrar no PR.

## 9. Fase F — monitor e fechamento da issue #26

A issue é quase toda **renomeação sem mudança de conteúdo** (Anexos A, B, I–V, XSD 1.01 e quatro manuais são idênticos
byte a byte; `operacao-issue26.md` B.1). O que mudou de fato está coberto por este plano e pelo de eventos (manual do
ADN v1.1, NT 009, Anexos I/II v1.02, XSD 1.02, NT 008 v1.03).

- **TF.1 Monitor** (`scripts/monitor_nfse.py`, PR próprio, antes de atualizar o retrato):
  - acompanhar `xsd-v1.01` **e** `xsd-v1.02`, escolhendo o zip pela versão no href (`v1\.01`, `v1\.02`), e o hash
    local por subpasta (L6);
  - documentos chaveados pelo **título** + **SHA-256 do conteúdo** (renomeação com mesmo hash = sem mudança; hash novo
    = conteúdo alterado);
  - anúncios lidos pela **tabela** (data × Produção × Produção restrita), com espaços e marcadores normalizados (hoje
    o texto é partido em cada data citada);
  - normalizar o texto do link como o href (o par texto/href da página de APIs sai errado);
  - fontes novas: página "Produção restrita", "Cronograma das releases da NT 009", notícias (`/nfse/pt-br/noticias`);
  - testes com HTML gravado (sem rede);
  - o formato do `estado.json` muda (chave `xsd-v1.02`, hash por documento): atualize a seção "Monitor da
    documentação oficial" do `AGENTS.md`;
  - opcional: `continue-on-error` no passo do monitor em `.github/workflows/monitor-nfse.yml`, para a issue ser
    atualizada com as fontes lidas mesmo quando uma estiver fora do ar.
- **TF.2 Fechamento** (depois de TF.1 e da Fase A em `main`):
  1. o dono decide se abre uma issue de acompanhamento para as fases B–E (recomendado) ou mantém a #26 aberta;
  2. rode `uv run python scripts/monitor_nfse.py` **sem** `--atualizar` e leia o relatório. Se aparecer documento
     novo que este plano não revisou (ex.: XSD ou Anexo da release 4, depois de 24/12), **não atualize o retrato**:
     abra issue para ele (o retrato é "o registro do que o código já cobre");
  3. `uv run python scripts/monitor_nfse.py --atualizar` (com rede; se avisar que os XSDs oficiais diferem da cópia
     local, **pare** e revise);
  4. commit só do `.github/nfse-monitor/estado.json`:
     `chore(monitor): atualizar retrato da documentação da NFS-e`, com o corpo resumindo o que foi revisado e, **só se
     no passo 1 o dono escolheu fechar a #26**, o rodapé `Closes #26`.
  Commit e push só quando o dono pedir (`AGENTS.md`).
- **Sem ação** (registrado na revisão): Anexo A × `paises.json` (só falta `ZZ`, de propósito); Anexo B/C (o app não
  usa); renumeração de 24/04/2026 (o app não cita códigos antigos); itens de 13/03, 01/07, 03/08 e 27/11. Os
  documentos renomeados sem mudança estão listados na tabela B.1 de `pesquisa/operacao-issue26.md`.

## 10. Portões e roteiro do dono

Agentes **não** executam esta seção (usa o certificado real).

- **G1 — na branch da Fase A, antes do merge, em Produção restrita (antes de 24/12; repita depois da release 4).**
  Tem de ser **antes do merge**: o merge gera uma release, o app do dono se atualiza e passa a emitir em Produção no
  1.02 (L2). Rode o app pelo código-fonte da branch (`uv run easy-nfse`).
  1. "Testar conexão" → OK (R-VER-3).
  2. Emitir uma nota de exportação (competência atual) **com** `IBSCBS` (perfil exportação) → aceita; DANFSe gerado
     (o layout v2.1 completo vem na Fase E).
  3. Emitir outra exportação **sem** `IBSCBS` (forçando, só para o teste) → anotar se vem E0855 (dúvida 11.1).
  3b. Emitir uma **operação interna** (tomador nacional) **sem** `IBSCBS` → anotar se vem E0855 (decide R-IBS-1 para
     os perfis integral e manual).
  4. Importar a nota emitida pela chave (alfanumérica) e por XML.
  5. Registrar no PR e no `AGENTS.md` o que a Sefin respondeu.
- **G2 — primeira nota 1.02 em Produção:** é a primeira emissão do dono depois da release com a Fase A. Confira a
  nota, o DANFSe e o Histórico. Se a Sefin recusar por algo que não dá para corrigir no template (ex.: a release 4
  quebrou a emissão de ME/EPP antes da Fase C), ligue o modo de emergência (`EASY_NFSE_LEIAUTE_PRODUCAO=1.01`) **só
  para competências de 2026** e abra issue. Para competências de 2027 o modo de emergência não resolve: a 1.01 não
  carrega o IBS/CBS da exportação (lá o `cIndOp` é obrigatório no grupo, o que não combina com o CST 410, NT 2.16);
  a saída é corrigir a 1.02 (Fase C).
- **G3 — release 4:** XSD oficial publicado → Fase C → repetir G1 com ME/EPP.
- **G4 — fim da emissão 1.01:** no primeiro PR depois de 01/01/2027, remova `EASY_NFSE_LEIAUTE_PRODUCAO` e o ramo
  1.01 da **emissão** (`dps.montar`, `validar_template`, `vServMoeda`, `nDI`/`nRE` na DPS). **Mantenha** a leitura de
  notas 1.01 (Histórico, DANFSe, importação, ADN) e os eventos de notas 1.01 (pedido 1.01 na `/SefinNacional`)
  enquanto a Sefin mantiver essa base (Nota Técnica de desligamento).

## 11. Dúvidas abertas (não resolva por suposição)

| # | Dúvida | Como o código lida | Como resolver |
|---|---|---|---|
| 11.1 | E0855 já rejeita DPS sem IBS/CBS (Simples, competência ≥ 10/2026)? | **Não**, na Produção restrita em 14/12/2026 (ME/EPP, operação interna, competência 12/2026): R-IBS-1 mantida (grupo só na exportação até a obrigação) | resolvida no G1; reconferir depois da release 4 |
| 11.2 | Formato da release 4 (versão 1.03? campos e posição) | Fase C presa a G3 | XSD oficial |
| 11.3 | A `/v2` consulta e aceita evento de nota emitida na `/SefinNacional` (e vice-versa)? | sempre a base da nota (L3) | teste do dono em Produção (só consulta) |
| 11.4 | Data de desligamento da base 1.01 (`/SefinNacional`) | emissão já é 1.02 (L2); leitura e eventos de notas 1.01 ficam até o desligamento | Nota Técnica específica |
| 11.5 | A Sefin exige ou aceita `vFatura` na exportação? (`vServMoeda` sumiu sem menção na NT) | não envia (R-DPS-4/5) | regra nova no Anexo I ou rejeição em G1 |
| 11.6 | CST/cClassTrib e obrigatoriedade para **MEI** em 2027 | mesmo tratamento do Simples (perfis da Fase B) | Informe Técnico 2025.002 / testes |
| 11.7 | E0244/E0245 (município do tomador × cadastro) estão em vigor? (colunas em branco no Anexo, NT diz que sim) | só mensagem | ocorrências reais |
| 11.8 | `GET/HEAD /dps/{id}` com 42 ou 45 caracteres em cada base | tenta 42 e depois 45 (R-VER-3) | G1 passo 1 |
| 11.9 | O subitem exato do dono (1.01–1.09) define 01/01 ou 01/03/2027 | o perfil de IBS/CBS é o mesmo (exportação) | conferir o `cTribNac` do template |
| 11.10 | cClassTrib da exportação de TI: 410004 ou 410027? (a tabela oficial é ambígua, ver R-IBS-2) | 410004 por padrão, editável | dono + contador; G1 com os dois |
| 11.11 | A release 4 vale já em 24/12 para competências de 12/2026 ou só a partir de 2027? | Fase C presa a G3 | XSD/Anexo da release 4 |

## 12. Ligação com o plano de eventos

- A **Fase A** deste plano resolve o portão G0 do plano de eventos: a restrita aceita só 1.02, então cancelamento e
  substituição são testados com notas 1.02.
- O plano de eventos passa a suportar o pedido de evento **1.02** (`versao="1.02"`, Id `PRE` + chave alfanumérica +
  código, validado em `xsd/1.02/pedRegEvento_v1.02.xsd`) além do 1.01; a versão do pedido é a da nota (L3).
- `base_sefin` e `SefinClient(…, *, versao)` são definidos aqui (TA.2); a T0.1 de lá só os reaproveita.
- `dps.validar_xsd(root, versao, nome)` é definido aqui (TA.1); o pedido de evento usa `nome="pedRegEvento"`.
- `Emissao.versao_leiaute` nasce na TA.4; a T0.2 de lá só confere.
- Na Produção restrita, pedido de evento sempre 1.02 (L3).
- `util.chave_valida`/`util.doc` são as mesmas funções nos dois planos (D10 de lá, L8/L9 daqui): quem implementar
  primeiro cria, o outro reaproveita.
- `SITUACAO` do DANFSe (R-DAN-8 aqui, R-DAN-3 lá): uma implementação só.

**Ordem sugerida dos PRs:** Fase A (merge só depois do G1) → Fase D → Fase 0 dos eventos → Fase B → F1 (situação) →
TF.1/TF.2 (fecha a #26) → F2/F3 (cancelamento, substituição) → Fase E → F4 (ADN) → Fase C quando G3 abrir (antes, se
a release 4 bloquear a emissão de ME/EPP) → G4 (remoção da emissão 1.01, depois de 01/01/2027).
