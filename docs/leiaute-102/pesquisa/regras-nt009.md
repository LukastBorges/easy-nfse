# Leiaute 1.02 (NT 009): regras de negócio e cronograma para os cenários do easy-nfse

Levantamento em 13/12/2026. **Literal** = texto copiado da fonte (entre aspas ou em bloco `>`).
**Interpretação** = conclusão minha, marcada assim. Fontes baixadas em
`<rascunho>/docs/` (subpastas indicadas em cada item).

Cenários do app: prestador ME/EPP (`opSimpNac=3`), MEI (`2`), Não Optante (`1`); tomador no Brasil PF/PJ,
tomador no exterior, sem tomador; caso real: ME/EPP de BH exportando TI para os EUA
(`tribISSQN=3`, `cNaoNIF=1`, `comExt` em USD). O app monta hoje DPS **1.01** sem `IBSCBS`
(`src/easy_nfse/dps.py`), envia a `https://sefin.producaorestrita.nfse.gov.br/SefinNacional` e
`https://sefin.nfse.gov.br/SefinNacional` (`sefin.py`).

## Fontes usadas

| Fonte | Arquivo local |
|---|---|
| NT 009 v1.02 (23/10/2026) | `docs/nt009/nt009-v102.pdf(.txt)` |
| Anexo I v1.02 (20261210, Produção — mesmo arquivo de `docs/anexo1.xlsx`, md5 4604627d…) | `docs/oficial/anexo1-v102-20261210.xlsx`; regras extraídas em `docs/rn102.json` |
| Anexo I v1.01 | `docs/v101/anexo1-v101.xlsx`; `docs/rn101.json`; diff em `docs/rn_diff.txt`, `docs/lei_diff.txt` |
| Anexo VI v1.04.02 (NT009, inclui release 4) | `docs/anexo6/anexovi.xlsx(.txt)`, `docs/rn6.json` |
| Anexo VII cIndOp v1.03.00 | `docs/anexo7/anexo7.xlsx(.txt)` |
| Anexo VIII v1.02.00 (correlação item × NBS × cIndOp × cClassTrib) | `docs/anexo8/anexo8.xlsx(.txt)` |
| Anexo II eventos v1.01 e v1.02 | `docs/anexo2v101/`, `docs/anexo2.xlsx(.txt)` |
| XSD v1.02 (Produção 20261208 = Produção restrita 20261208, idênticos) | `docs/xsd102/x/1.02/`, `docs/xsdpr/x/1.02/` |
| XSD v1.01 oficial (20260209) | `docs/xsd101of/x/` |
| Páginas gov.br (Documentação atual, RTC, Atualizações, Cronograma NT009, APIs, Produção restrita) | `docs/paginas/*.html.txt` |
| Notícias gov.br/nfse | `docs/noticias/*.html.txt` |
| Ato Conjunto RFB/CGIBS nº 4/2026 e nº 7/2026 | `docs/atos/ato4.pdf.txt`, `docs/atos/ato7.pdf.txt` |
| Tabela cClassTrib (portal DF-e SVRS, JSON embutido) | `docs/cclass/dfe.html`, `docs/cclass/cclass.json` |
| Receita (FAQ CNPJ alfanumérico) e Serpro (cálculo do DV) | `docs/cnpj/rfb.pdf.txt`, `docs/cnpj/serpro.pdf.txt` |

---

## 1. Cronograma

### 1.1 Releases da NT 009 (literal)

Fonte: "Cronograma das Releases da Nota Técnica 009", gov.br/nfse, atualizado em 09/12/2026
(`docs/paginas/cronograma.html.txt`):

| Release | Produção Restrita | Produção |
|---|---|---|
| Release 1 | 20/10/2026 Implantado | 08/12/2026 Implantado |
| Release 2 | 24/11/2026 Implantado | 08/12/2026 Implantado |
| Release 3 | 07/12/2026 Implantado | 08/12/2026 Implantado |
| Release 4 | 24/12/2026 | 24/12/2026 |

Conteúdo (literal, mesma página):

- **Release 1**: "NT009 v1.01, item 2.16: Reposicionamento dos códigos CST e cClassTrib e adequação de regras;
  NT007, item 3 e NT009 v1.01, itens 2.6 e 2.7: Novos Fatos Geradores (API de Emissão); NT009 v1.01, item 2.3:
  Criação do grupo “vAjusteBC”."
- **Release 2**: "item 2.9: Campo “verCalcIBSCBS” na Sefin Nacional; item 2.10: Validação de Endereços de
  Tom./Adquirente e Destinatário com regra específica para o subitem 17.05; item 2.11: Reorganização das
  informações do destinatário na estrutura da DPS; item 2.12: Refatoração dos campos do grupo de Comércio Exterior
  (“comExt” ); item 2.13: Criação do campo “vAjusteBCIBSCBSComExt” […]; item 2.14: […] município do evento […];
  Nota do Tomador/Intermediário para importação de serviços (Emissores Nacionais); Procuração e Alternância de
  Perfis; […] Novos serviços nas APIs de Parâmetros Municipais; Evolução das regras de retenção do ISSQN."
- **Release 3**: "item 2.15: Operações Condominiais; Emissor Web para os Novos Fatos Geradores (99.02 a 99.05)
  (Implantação prevista para 11/12/2026); DANFSe Especial […]; NT009 v1.02, item 2.17: Série da DPS no ID/CHAVE da
  NFS-e […]; NT009 v1.02, item 2.18: Novo grupo gerado pela Sefin Nacional para registro de notas emitidas por
  terceiros representantes […]; AnexoVII-IndOp_IBSCBS_v1.03.00 - Nova tabela de códigos “cIndOp”."
- **Release 4 (em desenvolvimento)**: "NT009 v1.01, item 2.4: Evoluções para o Simples Nacional. Reflexos nos
  Emissores, DANFSe, layout e regras."

Notícia "Releases 1, 2 e 3 da Nota Técnica 009 são disponibilizadas em Ambiente de Produção" (08/12/2026,
`docs/noticias/releases-1-2-e-3-em-producao.html.txt`), literal:

> "no ambiente de Produção , as Releases 1, 2 e 3 da NT 009 foram implantadas na data de hoje, 08/12/2026"
> "Sefin Nacional (v2): https://sefin.nfse.gov.br/v2/docs/index […] Os novos endpoints foram criados de forma
> apartada para suportar as alterações previstas na NT 009 e suportarão exclusivamente documentos na versão 1.02"
> "Os endpoints atualmente utilizados para emissão pela Sefin Nacional […] (https://sefin.nfse.gov.br/SefinNacional
> […]) permanecerão disponíveis durante o período de transição suportando a versão 1.01 do layout (NT004 + NT007).
> A data para a descontinuação desses endpoints será divulgada oportunamente em Nota Técnica específica."

Notícia de 04/12/2026 (`releases-1-2-e-3-da-nota…`), literal:

> "recomenda-se que municípios, empresas e demais usuários promovam a adequação de seus sistemas aos novos layouts
> e padrões até 01/01/2027 , garantindo a adoção integral das evoluções introduzidas pela NT009."

Página "Documentação atual" (atualizada 10/12/2026), literal:

> "Atualmente, encontram-se em operação, de forma paralela, dois endpoints de Produção para emissão pela Sefin
> Nacional e compartilhamento com o ADN: versões 1.01 (NT004+NT007) e 1.02 (NT009) do layout."

Página "APIs - Prod. Restrita e Produção" (08/12/2026): Produção Restrita lista **um único** endereço Sefin,
`https://sefin.producaorestrita.nfse.gov.br/API/SefinNacional/docs/index`; Produção lista "Ambiente 1 · v1.01"
(`/SefinNacional`) e "Ambiente 2 · v1.02 (Releases 1, 2 e 3)" (`https://sefin.nfse.gov.br/v2`). A página
"Documentação Técnica (Homologação/testes)" só publica Anexo I/II e XSD **1.02** para Produção Restrita.

**Interpretação.** 1.02 está em Produção desde 08/12/2026 (endpoint `/v2`), em paralelo com a 1.01, sem data de
desligamento da 1.01. A Produção Restrita parece já operar só a 1.02 (ver Dúvidas). AGENTS.md ("NT 009 … ainda não
em Produção") está desatualizado.

### 1.2 Obrigatoriedade de IBS/CBS na NFS-e (Ato Conjunto RFB/CGIBS nº 4/2026, alterado pelo nº 7/2026)

Ato Conjunto nº 7, de 11/11/2026 (`docs/atos/ato7.pdf.txt`), nova redação do art. 1º, III (NFS-e), literal:

> "a) nos fornecimentos de serviços promovidos pelas plataformas digitais […]: 1º de março de 2027;
> b) nos fornecimentos de serviços também sujeitos ao […] ISS, enquadrados nos subitens 1.03, 1.05 e 1.09 da lista
> de serviços anexa à Lei Complementar nº 116 […]: 1º de março de 2027;
> c) […] subitem 16.01 […]: 1º de março de 2027;
> […]
> e) nos fornecimentos de bens imateriais não enquadrados na lista […]: 1º de janeiro de 2027;
> f) na cobrança pelo condomínio edilício […]: 1º de janeiro de 2027;
> g) nas locações de bens móveis e nas locações, cessões onerosas e arrendamentos de bens imóveis […]: 1º de janeiro
> de 2027; e
> h) nos fornecimentos de serviços não enquadrados nas alíneas “a” a “g”: 1º de janeiro de 2027;"

A alínea "d" não foi alterada; vale a do Ato nº 4 (`docs/atos/ato4.pdf.txt`), literal:

> "d) nos fornecimentos de serviços também sujeitos ao ISS enquadrados na lista de serviços anexa à Lei Complementar
> nº 116, de 2003, não incluídos nas alíneas “a”, “b” e “c”: 1º de outubro de 2026;"

Simples Nacional, Ato nº 7, § 1º, literal:

> "§ 1º Para os contribuintes optantes pelo […] Simples Nacional, a obrigatoriedade de emissão dos documentos
> iniciar-se-á em: I - 1º de janeiro de 2027, em relação às hipóteses de que tratam as alíneas “d” a “h” do inciso
> III do caput; e II - 1º de março de 2027, em relação às demais hipóteses previstas no caput."

(O Ato nº 4 original dizia: "§ 1º Para os contribuintes optantes pelo Simples Nacional, a obrigatoriedade […]
iniciar-se-á em 1º de janeiro de 2027.")

Notícia CGNFS-e de 07/08/2026 (`cgnfs-e-orienta-sobre-os-prazos…`), literal:

> "a ausência ou omissão das informações relativas ao IBS e à CBS na NFS-e até 31 de dezembro de 2026 não acarretará
> a rejeição do documento fiscal pelo sistema nacional. Contudo, a falta dessas informações evidenciará a
> desconformidade do documento fiscal, sujeitando o emitente às sanções e aos prazos definidos no Ato Conjunto"

Notícia de 29/10/2026 (`nfs-e-nacional-confira…`), literal:

> "Flexibilidade de Recepção: o grupo de campos de IBS/CBS foi configurado de forma aberta no ADN. Isso significa
> que, mesmo para os contribuintes enquadrados na obrigatoriedade do Ato Conjunto, caso o grupo de IBS/CBS não seja
> informado, o documento fiscal não sofrerá rejeição técnica por esse motivo específico."
> "se o contribuinte, mesmo que ainda não obrigado […] optar por informar o grupo de IBS/CBS […], passará a ser
> obrigatório o preenchimento de todos os respectivos códigos e classificações […], inclusive a prestação completa
> das informações do adquirente/destinatário, quando o tipo de operação assim exigir."

Anexo I v1.02, LEIAUTE, linha de `IBSCBS` (nota explicativa, igual à da 1.01), literal:

> "IBSCBS | G | 0-1 | Grupo de informações declaradas pelo emitente referentes ao IBS e à CBS | Para optantes dos
> Simples Nacional, os grupos IBSCBS só serão obrigatórios a partir de 2027."

Anexo I v1.02, RN DPS_NFS-e 1.02, linha 608 (regra **nova**, não existe na 1.01; aplicada na Sefin: colunas K–S = V):

> "E0855 — É obrigatório declarar informações de IBS/CBS quando a data de competência for igual ou posterior a
> 01/10/2026."

**Interpretação (urgência por cenário).**

| Prestador | Serviço | Obrigação IBS/CBS na NFS-e |
|---|---|---|
| Não Optante (1) | subitens gerais (ex.: 1.01, 1.02, 1.04, 1.06, 1.07, 1.08) | desde **01/10/2026** (sem rejeição até 31/12/2026 pela notícia; mas o endpoint 1.02 tem E0855 sem exceção) |
| Não Optante (1) | 1.03, 1.05, 1.09 | 01/03/2027 |
| ME/EPP (3) e MEI (2) | subitens gerais | **01/01/2027** |
| ME/EPP (3) e MEI (2) | 1.03, 1.05, 1.09 | 01/03/2027 |

Para o dono (ME/EPP, TI exportada): se o subitem for 1.01/1.02/1.04/1.06/1.07/1.08, obrigação em 01/01/2027; se
for 1.03/1.05/1.09, em 01/03/2027. Na exportação o grupo é mínimo (CST 410, ver §2). A Release 4 (24/12/2026) muda o
leiaute para optantes do Simples (ver §1.3). A 1.01 continua aceita sem data de fim, mas a recomendação oficial é
migrar até 01/01/2027.

### 1.3 Release 4 — Simples Nacional (NT 009 item 2.4; só no Anexo VI v1.04.02, ainda não no Anexo I/XSD 1.02)

Verificação: `regApIBSCBSSN`, `cAtvSN`, `vReceitaBrutaSN`, `gTribSN`, `tpRBSN`, "Optante Pendente" aparecem 0 vezes no
Anexo I v1.02 de Produção e nos XSD 1.02 (20261208); aparecem no Anexo VI v1.04.02.

NT 009 v1.02, item 2.4 (literal):

> "Atualização do domínio do campo “opSimpNac” para inclusão da opção “4 – Optante Pendente”"
> "Inserção do campo “regApIBSCBSSN” […] NFSe/infNFSe/DPS/infDPS/prest/regTrib/ regApIBSCBSSN E N 0-1 1 —
> 1 - IBS e CBS apurados pelo SN; 2 - CBS apurada pelo SN e IBS apurado pelo regime regular; 3 - IBS e CBS apurados
> pelo regime regular"
> "Inserção do campo “cAtvSN” […] NFSe/infNFSe/DPS/infDPS/serv/cServ/ cAtvSN E N 0-1 2 — 7 - Prestação de serviços
> […] tributados exclusivamente pelo Anexo III. 8 - […] serviços contábeis […]. 9 - Prestação de serviços - Sujeitos
> ao Fator “R” – Anexo III ou V. 10 - […] transporte municipal […] 16.01 […]. 11 - Locação de bens móveis […] sem
> incidência de ISS - Anexo III. 12/13 - construção civil 7.02 e 7.05 (Anexo III/IV). 14 - Prestação de serviços -
> Anexo IV. 90 - Operações não tributadas."
> Na NFS-e (gerados pela Sefin): "vReceitaBrutaSN" e grupo "gTribSN" (pIBSSN, vIBSSN, pCBSSN, vCBSSN); segregação
> por "tpRBSN": "1 - Receita bruta - interna 2 - Receita bruta - interna sem cálculo de IBS e CBS 3 - Receita bruta -
> exportação direta 4 - Receita bruta - exportação indireta 5 - Receita Bruta - mercado interno e exportação (50/50)
> 0 - Não é receita bruta 9 - Fornecimento incompatível com SN"

Anexo VI v1.04.02, RN DPS (códigos ainda "EXXX"), literal:

> regApIBSCBSSN: "O regime de apuração tributária pelo Simples Nacional para IBS e CBS deve ser preenchido
> obrigatoriamente quando o prestador de serviço for optante do simples nacional ou com a opção pendente, ou seja, o
> campo opSimpNac = 3 (ME/EPP) ou 4 (Pendente)." / "[…] não deve ser preenchido quando […] opSimpNac = 1 (Não
> Optante) ou 2 (MEI)."
> cAtvSN: "O código da atividade do Simples Nacional deve ser preenchido quando opSimpNac = 3 (ME/EPP) ou 4
> (Pendente)." / "[…] não deve ser preenchido quando opSimpNac = 1 (Não Optante) ou 2 (MEI)." / regras
> bicondicionais: 16.01 ⇔ cAtvSN=10; 99.04.01 ⇔ 11; 7.02/7.05 ⇔ 12 ou 13.
> gTribSN: "Grupo deve ser destacado quando opSimpNac = 3 (ME/EPP) ou 4 (Pendente) e regApIBSCBSSN = 1 ou 2"; "Grupo
> não deve ser destacado quando opSimpNac = 1 (Não Optante) ou 2 (MEI) […]".
> vIBSSN/vCBSSN: "Se tpRBSN para o código da classificação tributária (cClassTrib) informado for diferente de 1
> (Receita bruta - interna), então vIBSSN (CBSSN) = 0."
> vReceitaBrutaSN: "deve ser informado se opSimpNac = 2, 3 ou 4."

Anexo VIII v1.02.00 (literal, aba "tabela geral"): COD_ATIV_SN dos subitens de TI = **9** ("Prestação de serviços -
Sujeitos ao Fator “R” – Anexo III ou V") para 1.01, 1.02, 1.04, 1.05, 1.06, 1.07, 1.08; **7** para 1.03 e 1.09.

Escolha do regime do IBS/CBS no Simples (notícia CGSN de 17/04/2026, Portal do Simples, `docs/atos/sn.html.txt`):

> "No mesmo período (setembro de 2026), a empresa deverá decidir se quer pagar o IBS e a CBS dentro do boleto único
> do Simples ou pelo regime regular (por fora). A validade dessa escolha será para os meses de janeiro a junho de
> 2027." "Se não fizer nada, eles continuam dentro da guia única." "essa nova regra de setembro não se aplica ao MEI"

**Interpretação.** A partir da Release 4 (24/12/2026), DPS de ME/EPP no endpoint 1.02 deve trazer
`regApIBSCBSSN` (provável `1` se o contribuinte não optou pelo regime regular) e `cAtvSN` (9 para a maior parte da
TI). Para MEI, nenhum dos dois. A exportação (cClassTrib 410004, `TipoRbSn=3`) gera `vIBSSN=vCBSSN=0`. O XSD que
trará esses campos ainda não foi publicado.

### 1.4 Emissor Nacional obrigatório para o Simples (contexto)

Notícia de 29/10/2026, literal: "A partir de 01/11/2026, as Microempresas (ME) e Empresas de Pequeno Porte (EPP)
optantes do Simples Nacional devem emitir a NFS-e exclusivamente pelo Emissor Nacional (Web ou API)." Regra E0163
(ADN): "Quando o emitente for ME/EPP (opSimpNac = 3) a NFS-e poderá ser compartilhada pelo município com o ADN
somente se a data de competência for igual ou menor que 01/11/2026." (Interpretação: não afeta o app, que já emite
pela Sefin Nacional.)

---

## 2. Grupo IBSCBS na DPS 1.02

### 2.1 Estrutura (XSD 1.02, `tiposComplexos_v1.02.xsd`)

Sequência de `infDPS` (literal do XSD): `tpAmb, dhEmi, verAplic, serie, nDPS, dCompet, tpEmit, cMotivoEmisTI?,
finNFSe, chNFSeRej?, cLocEmi, subst?, prest, toma?, indDest, dest?, interm?, serv, valores, IBSCBS?`.

`IBSCBS` (TCRTCInfoIBSCBS): `indFinal?, cIndOp?, tpOper?, gRefNFSe?, tpEnteGov?, imovel?, bensMoveis*,
condominios?, valores` → `valores/trib`: `CST, cClassTrib, gIBSCBS?` → `gIBSCBS`: `cCredPres?, gTribRegular?, gDif?`.

Ocorrências (Anexo I 1.02, LEIAUTE): `IBSCBS 0-1`; `indFinal 0-1`; `cIndOp 0-1` (era 1-1 na 1.01); `valores 1-1`;
`trib 1-1`; `CST 1-1 (3)`; `cClassTrib 1-1 (6)`; `gIBSCBS 0-1` (era 1-1 na 1.01, e CST/cClassTrib ficavam dentro dele).
`finNFSe` e `indDest` saíram de `IBSCBS` e foram para a raiz de `infDPS`, **obrigatórios (1-1)** mesmo sem IBSCBS.
XSD 1.02: `TSRTCFinNFSe` só aceita `0`; `TSRTCIndDest` aceita `0` e `1`.

### 2.2 Regras (Anexo I 1.02, RN DPS_NFS-e 1.02) — literal

- E0850: "É permitido declarar informações de IBS/CBS somente a partir da data de competência 01/01/2026."
- E0854: "Somente é permitio declarar informações de IBS/CBS a partir da versão 1.01 da DPS."
- **E0855 (nova)**: "É obrigatório declarar informações de IBS/CBS quando a data de competência for igual ou posterior
  a 01/10/2026."
- **E0859 (nova)**: "Não é permitido informar cIndOp quando não houver indicação de tributação IBS/CBS
  (ind_gIBSCBS = 0), conforme consulta à calculadora IBS/CBS."
- **E0860 (nova)**: "É obrigatório informar cIndOp quando houver indicação de tributação IBS/CBS (ind_gIBSCBS = 1),
  conforme consulta à calculadora IBS/CBS."
- E0901 (alterada). 1.01: "O código indicador da operação deve constar na tabela de códigos conforme ANEXO C."
  1.02: "Código indicador da operação - cIndOp informado não é suportado para as operações de prestação de serviços,
  conforme atualizações das tabelas referentes a cIndOp […]". Obs.: "Erro E1000 - A calculadora integrada ao sistema
  NFS-e retornou o seguinte erro: <mensagem específica da calculadora>."
- E0958: "Código da classificação tributária - cClassTrib informado não é suportado para as operações de prestação de
  serviços." (Obs.: CALCULADORA)
- E0959: "Código da classificação tributária - cClassTrib informado não pertence ao grupo do CST para IBS/CBS
  informado. 3 primeiros dígitos do cClassTrib devem ser iguais ao CST"
- **E0961 (nova)**: "Não é permitido informações relacionadas à tributação IBS/CBS quando não houver indicação de
  tributação IBS/CBS (ind_gIBSCBS = 0), conforme consulta à calculadora IBS/CBS."
- E0964/E0965 (gTribRegular), E0971/E0972 (gDif): obrigatórios ou proibidos conforme o cClassTrib (calculadora).
- Na NFS-e gerada (Sefin): E1515/E1517, E1524/E1525, E1526, E1518, E1562/E1563, E1573/E1574 — grupos de valores e
  localidade de incidência só existem quando `ind_gIBSCBS = 1`.
- **E0239 (nova)**: "Se 1) o emitente prestador de serviço (tpEmit = 1); e conforme resultado da consulta à
  calculadora do IBS/CBS, 2) o CST/cClasTrib indica que há obrigatoriedade da tributação do IBS/CBS (ind_IBSCBS = 1);
  e 3) o código indicador da operação (cIndOp) indica que o local do fornecimento (município de incidência) é o
  município do endereço do tomador/adquirente; então, o tomador/adquirente do serviço deve ser obrigatoriamente
  identifiicado por CNPJ ou CPF e o seu endereço nacional deve ser obrigatoriamente informado."
- **E0243 (nova)**: idem, com "o destinatário é o próprio adquirente (indDest = 0)" e cIndOp apontando o endereço do
  destinatário.
- Regras removidas da 1.01: E0187 ("Se campo cIndOp for igual a 030102, 050102, 100101, 100301, […] então o grupo toma
  deve ser informado.") e E0234 (endereço do tomador obrigatório para os mesmos cIndOp) — substituídas por E0239/E0243.

NT 009 v1.02, item 2.16 (literal):

> "As regras que relacionam quando determinado CST exige ou não o grupo de tributação do IBS/CBS estão evidenciadas
> no indicador de tributação IBS/CBS (“ind_gIBSCBS”), relacionado na Tabela CST e Classificação Tributária
> (cClassTrib), conforme Informe Técnico 2025.002 v.1.60 - Publicado em 23/06/2026"
> "A modificação torna especialmente viável o correto tratamento dos casos em que não há exigência de preenchimento
> das informações de tributação do IBS/CBS, em particular para os seguintes códigos de situação tributária: • CST 400
> – Isenção; • CST 410 – Imunidade e não incidência; • CST 820 – Tributação em documento específico."
> Campos que passaram a 0-1 na DPS: "NFSe/infNFSe/DPS/infDPS/IBSCBS/cIndOp" e
> "NFSe/infNFSe/DPS/infDPS/IBSCBS/valores/trib/gIBSCBS".
> "Na NFS-e, no processo de autorização/geração do documento, há uma integração online com a calculadora para
> validação de campos, verificação de regras e retorno de valores em conformidade."

NT 009 item 2.9 (literal): "verCalcIBSCBS […] Trata-se de informação que será gerada pela SEFIN Nacional da NFS-e"
(campo da NFS-e, não da DPS).

### 2.3 cClassTrib/CST para exportação de serviço

Tabela cClassTrib do portal DF-e (SVRS), JSON embutido na página (DthPublicacao 2026-06-22, coerente com o IT
2025.002 v1.60), literal:

> `"CodClassTrib":"410004","NomeClassTrib":"Exportações de bens e serviços, observado o art. 8º da Lei Complementar nº
> 214, de 2025.", "Cst":"410", "IndNfse":true, "TipoAliq":3, "TipoRbSn":3, "TexRegCbs":"Art. 9º São imunes à CBS as
> exportações de bens e de serviços […]"`; `CstNavigation: {"Cst":"410","NomeCst":"Imunidade e não incidência",
> "IndExigeTrib":false}`

Existe também `410027` ("Exportação de serviço ou de bem imaterial", nome longo: "Fornecimento de bens e serviços,
desde que vinculados direta e exclusivamente à exportação de bens materiais […]") — é para serviços vinculados à
exportação de **bens materiais** (agente, seguro de carga, despacho etc.), não para TI.

Para comparação: `000001` "Situações tributadas integralmente pelo IBS e CBS.", CST 000 ("Tributação integral",
`IndExigeTrib:true`), `TipoRbSn:1`.

**Interpretação (DPS mínima de exportação de TI na 1.02):**

```xml
<finNFSe>0</finNFSe> … <indDest>0</indDest> …
<IBSCBS>
  <valores><trib><CST>410</CST><cClassTrib>410004</cClassTrib></trib></valores>
</IBSCBS>
```

Sem `cIndOp` (E0859) e sem `gIBSCBS` (E0961), pois CST 410 não exige tributação (`ind_gIBSCBS = 0`). A Sefin
consulta a calculadora e não gera `valores`/`totCIBS` de IBS/CBS (E1524/E1562/E1573). Com isso, E0239/E0243 não se
aplicam (só valem com `ind_IBSCBS = 1`).

**Interpretação (operação interna tributada, para os outros cenários do app):** CST 000 / cClassTrib 000001 (ou um
200xxx com redução, quando couber), `cIndOp` obrigatório (100301 para TI; 100501 para 1.05; 050101/050102 em parte do
1.07), `gIBSCBS` conforme a calculadora. Com cIndOp 100301 ("Endereço do Tomador/Adquirente"), E0239 exige tomador
com CNPJ/CPF e endereço nacional → **"sem tomador" deixa de ser possível** para serviço tributado internamente quando
o IBS/CBS for informado.

### 2.4 Anexo VIII v1.02.00 — subitens de TI (literal, aba "tabela geral")

| Item | NBS (exemplos) | COD_ATIV_SN | INDOP | Local incidência IBS | cClassTrib |
|---|---|---|---|---|---|
| 01.01 Análise e desenvolvimento de sistemas | 1.1502.10.00, 1.1502.20.00, 1.1502.40.00, 1.1502.50.00, 1.1502.90.00, 1.1503.00.00, 1.1504/1505, 1.1507.x | 9 | 100301 | Domicílio principal do adquirente | 000001 (alguns NBS também 200043, 200044) |
| 01.02 Programação | 1.1502.10/20/90.00 | 9 | 100301 | idem | 000001, 200043, 200044 |
| 01.03 Processamento, hospedagem | 1.1506.x, 1.1509.00.00 | 7 | 100301 | idem | 000001 |
| 01.04 Elaboração de programas | 1.1502.10/20/90.00 | 9 | 100301 | idem | 000001, 200043, 200044 |
| 01.05 Licenciamento de software | 1.1103.2x, 1.1106.20, 1.1107.20, 1.1506.21 | 9 | 100501 | idem | 000001 |
| 01.06 Assessoria e consultoria em informática | 1.1501.10/20.00, 1.1507.x, 1.1510.00.00 | 9 | 100301 | idem | 000001, 200043, 200044 |
| 01.07 Suporte técnico | 1.1501.30.00, 1.1508.00.00, 1.1502.x | 9 | 050101 / 050102 / 100301 | prestador / local da prestação / adquirente | 000001 |
| 01.08 Páginas eletrônicas | 1.1502.30.00 | 9 | 100301 | idem | 000001, 200040 |
| 01.09 Conteúdo sem cessão definitiva | 1.1703.x | 7 | 100301 | idem | 000001 |

O Anexo VIII **não tem linhas de exportação**. Aba "REGRA OP NÃO ONE_EXT" (literal): onerosa + adquirente no
exterior → 100102 / 100302 / 100502 (local = destinatário no País). Página RTC sobre o Anexo VIII (literal):
"ATENÇÃO: Este Anexo é apenas um trabalho inicial, ainda em desenvolvimento; NÃO HÁ REGRAS DE NEGÓCIO BASEADAS NESTE
ANEXO NO AMBIENTE DO PILOTO RTC (PRODUÇÃO RESTRITA) NEM EM PRODUÇÃO".

Anexo VII v1.03.00 (literal): "100301 | Demais serviços, em operações onerosas | […] | Local do domicílio principal do
adquirente residente ou domiciliado no País." "100302 | […] | Local do domicílio principal do destinatário residente
ou domiciliado no País, caso o adquirente não seja residente ou domiciliado no País".
(Interpretação: 100302 é para adquirente no exterior **com destinatário no Brasil** — não é exportação.)

---

## 3. Campos novos/alterados fora do IBSCBS e regras (1.01 → 1.02)

### 3.1 Raiz da DPS

- `versao`: XSD 1.02 `TVerNFSe` pattern `1\.02`. E1260 (1.02): "O prazo de aceitação da versão do leiaute do DF-e
  expirou." (antes: "Prazo de aceitação da versão do leiaute NFS-e ultrapassado.")
- `finNFSe` (novo na raiz, 1-1): "Indicador da finalidade da emissão de NFS-e 0 - NFS-e regular 1 - NFS-e de crédito
  2 - NFS-e de débito". XSD aceita só `0`. NT 2.2: as notas de ajuste ainda estão "em evolução" (regras tachadas).
- `indDest` (raiz, 1-1) e `dest` (0-1), logo após `toma`. Regras: E0908 (nova): "Não é permitido identificar o
  destinatário quando o indicador do destinatário for igual a zero (indDest = 0)." E0910 (1.02): "É obrigatório
  identificar o destinatário quando o indicador do destinatário for igual a um (indDest = 1)." (1.01: "O destinatário
  só deve ser identificado quando indDest for 1."). E0923 (nova): endExt do destinatário obrigatório com NIF/cNaoNIF.
- Id da DPS (TSIdDPS) — mesmo formato de 45 posições, agora admitindo CNPJ alfanumérico:
  `DPS[0-9]{7}(1[0-9]{14}|2[0-9A-Z]{14})[0-9]{20}` (1.01: `DPS[0-9]{42}`).
- `dhEmi`/`dCompet`: E0008 e E0015 inalterados.

### 3.2 Prestador

- `prest/CNPJ`: tipo N → C: "Número Código da inscrição federal (CNPJ - pode ser alfanumérico) do prestador".
- `opSimpNac` no Anexo I 1.02 ainda "1 - Não Optante; 2 - Optante - MEI; 3 - Optante - ME/EPP" (o "4" vem na
  Release 4). `regApTribSN` inalterado (E0162/E0166).
- E0718 (assinatura) ampliada, 1.02 literal: "A assinatura deve ser feita com o certificado digital do emitente da DPS
  ou , quando for diferente, deve existir uma representação válida […] a) Validar CNPJ BASE […] b) Validar
  ENQUADRAMENTO NO MEI […] c) Validar PROCURAÇÃO […] d) Validar REPRESENTANTE LEGAL do CNPJ". (1.01: "A assinatura
  deve ser feita com o certificado digital do emitente da DPS.")
- E0121 (prest/xNome com tpEmit=1) e E0712/E0710/E0713 (totTrib por regime) só mudaram a redação.
- E0312 (cTribNac administrado pelo município), 1.02: "Exceto quando o emitente da DPS for: MEI (opSimpNac = 2) ou
  ME/EPP (opSimpNac = 3) e Regime de apuração dos tributos federais e municipal pelo SN (regApTribSN = 1) […]"
  (1.01: "Exceto quando o emitente da DPS for MEI").
- E0313 (nova): "Náo é permitido informar o código de tributação municipal quando o emitente da DPS for MEI".

### 3.3 Tomador no Brasil (PF/PJ)

- `toma/CNPJ` vira C (alfanumérico); `toma/xNome` 1-1 → **0-1**; `CEP` C → N ("Informar os zeros não
  significativos").
- E0233, 1.01: "Se NIF for preenchido então o campo xNome deve ser preenchido obrigatoriamente." 1.02: "Se o CNPJ, CPF
  ou NIF for preenchido, então o campo xNome deve ser preenchido obrigatoriamente, exceto se o emitente for o próprio
  tomador/adquirente."
- E0235 (CNPJ ⇒ endNac obrigatório) continua no texto, mas na 1.02 está marcada **X** (não executada) em todas as
  colunas dos Emissores Públicos (Sefin) e V só no ADN.
- E0241 (nova na 1.02 com este código): tomador com CNPJ/CPF e endNac obrigatórios quando a incidência do ISSQN for no
  tomador ou houver retenção.
- E0239/E0243 (novas, §2.2): com IBS/CBS tributado e cIndOp no endereço do tomador, tomador identificado e endNac
  obrigatórios.
- **E0244/E0245 (novas)**: "Quando o endereço nacional do tomador for informado na DPS e o mesmo for identificado pelo
  CNPJ [CPF], o código do município do endereço do tomador deve existir e corresponder ao município do seu endereço no
  cadastro CNPJ [CPF], na data de competência informada na DPS." (Colunas de aplicação em branco no Anexo; a NT 009
  item 2.10, Release 2, diz: "Para todas as operações (todos os subitens), a DPS […] deverá ser rejeitada quando o
  código IBGE do município informado divergir daquele constante no respectivo cadastro do Tomador/Adquirente e/ou do
  Destinatário.")
- E0653 (nova na posição do CEP; substitui E0240): "O CEP informado deve existir e pertencer ao município
  correspondente ao código do município informado para o endereço do tomador do serviço."

### 3.4 Tomador no exterior

- E0242, 1.01: "Se o NIF do tomador de serviço foi informado e o emitente da DPS for identificado por CNPJ, então o
  grupo de informações de endereço no exterior do tomador do serviço deve ser informado obrigatoriamente." 1.02: "Se o
  NIF **ou cNaoNIF** do tomador de serviço foi informado, então o grupo de informações de endereço no exterior do
  tomador do serviço deve ser informado obrigatoriamente." (Interpretação: com `cNaoNIF=1`, endExt passa a ser
  exigido por regra; o app já envia.)
- E0223 inalterada (endExt ⇒ NIF ou cNaoNIF). E0226: "Se o valor do campo cNaoNIF do tomador, informado na DPS, for
  0, então a DPS deve ser rejeitada." Nota do leiaute de cNaoNIF: "O valor 0 deve ser utilizado […] somente no
  compartilhamento de NFS-e pelo municipio com o ADN NFS-e."
- E0246, 1.02 (acréscimo): "Obs 1: Se o código de país […] não possui a informação no sistema próprio, então campo
  cPais deve ser preenchido com "ZZ". Obs 2: […] (cPais = ZZ), não é permitido na DPS enviada para a Sefin Nacional
  NFS-e (ambGer = 2)."
- `endExt/cEndPost`, `xCidade`, `xEstProvReg`, `nro`, `xBairro` continuam 1-1 (XSD).

### 3.5 Sem tomador

`toma` continua 0-1. Interpretação: segue possível quando não há IBS/CBS tributado no endereço do tomador nem
incidência de ISSQN no tomador/retenção (E0241); com IBSCBS CST 000 + cIndOp 100301, E0239 exige tomador.

### 3.6 Tributação municipal / exportação

- E0529/E0530 passam a valer só para `tpEmit = 1` (texto: "Quando o emitente da NFS-e for o prestador de serviço
  (tpEmit = 1), não é permitido […] exportação de serviço (tribISSQN = 3) para os cenários 6, 10, 34, 38, 66, 80").
- E0590/E0591 (cPaisResult): só redação (acrescentam "(tribISSQN = 3)"); cenários 2, 30, 58, 62, 72, 76 inalterados.
- E0580 (sem retenção em imunidade/exportação/não incidência) e E0172 (`regEspTrib=0` na exportação) inalteradas.
- E0532, 1.02: "Quando o serviço prestado for 99.XX.XX […] não há incidência do ISSQN (tribISSQN = 4)." (1.01:
  99.01.01).
- `vDedRed`/`gReeRepRes` → `vAjusteBC` (o app não usa).
- `vAjusteBCIBSCBSComExt` (novo, 0-1). E0500: "Este campo não deve ser informado quando o tpEmit = 1 e tribISSQN igual
  a "Operação Tributável" ou "Imunidade" ou "Não Incidência" […] o campo somente pode ser informado se tpEmit = 1 e
  tribISSQN = 3 ou tpEmit = 2 ou 3 e tribISSQN = 1." NT 2.13: usado para "Divergência de taxa de conversão de moeda
  estrangeira" quando a conversão do ISSQN difere da PTAX. (Interpretação: o app já usa PTAX, então não precisa.)
- `xDescServ`: 1000 → 2000 caracteres.

---

## 4. CNPJ alfanumérico

- Receita (FAQ, `docs/cnpj/rfb.pdf.txt`), literal: "A data para início de entrada em produção dos primeiros CNPJ
  alfanuméricos será a partir de Julho de 2026." "AA.AAA.AAA/AAAA-DV onde: A – Alfanumérico. Poderá ser numerais de 0
  a 9 e letras maiúsculas de A até Z. DV – Dígito Verificador utilizando o cálculo pelo módulo 11". "Para quem já tem
  o número do CNPJ nada muda." "O formato alfanumérico do CNPJ alcançará novas inscrições, inclusive de filiais de
  empresas já constituídas no formato atual." Base: IN RFB 2.119/2022 alterada pela IN RFB 2.229/2024.
- DV (Serpro, `docs/cnpj/serpro.pdf.txt`), literal: "O CNPJ alfanumérico é composto por doze caracteres
  alfanuméricos e dois dígitos verificadores numéricos." "atribuir o valor da coluna “Valor para cálculo do DV” […]
  (ou subtrair 48 do “Valor ASCII”)". "Distribuir os pesos de 2 a 9 da direita para a esquerda (recomeçando depois
  do oitavo caracter)". "Se o resto da divisão for igual a 1 ou 0, o primeiro dígito será igual a 0 (zero). Senão, o
  primeiro dígito será igual ao resultado de 11 – resto." "Para o cálculo do segundo dígito é necessário acrescentar o
  primeiro DV ao final do CNPJ, formando assim treze caracteres, e repetir os passos". Exemplo oficial:
  `12.ABC.345/01DE-35` (A=17, B=18, C=19, D=20, E=21; soma 459 → DV1=3; soma 424 → DV2=5).
- NFS-e: notícia de 28/07/2026, literal: "No dia 10 de agosto de 2026 entram em Produção: - CNPJ Alfanumérico; […]";
  "Atualizações e implantações": "10/08/2026 | Evolução para tratamento do CNPJ alfanumérico". NT 009 2.1: "Todos os
  campos CNPJ tiveram seus tipos alterados: de numérico (N) para caractere (C)."
- XSD 1.02: `TSCNPJ` pattern `[0-9A-Z]{14}` (1.01 oficial de Produção 20260209 e a cópia do app: `[0-9]{14}`).
- Chave/Id: `TSIdDPS` admite CNPJ alfanumérico no mesmo formato de 45 posições (§3.1). O **Id da NFS-e mudou** por
  causa da série (NT 2.17), não do CNPJ, literal: ""NFS" + Cód.Mun. (7) + Amb.Ger. (1) + Tipo de Inscrição Federal (1)
  + Inscrição Federal (14 […]) + nNFSe (13) + AnoMes Emis. (4) + Série da DPS (5) + Cód.AlfaNum. (4) + DV (1)" (1.01:
  "… + Cód.Num. (9) + DV (1)"). XSD: `TSChaveNFSe` `[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]` (1.01:
  `[0-9]{50}`). Nota do Anexo I: "A adoção do CNPJ alfanumérico não demanda ajustes na regra de cálculo do dígito
  verificador (DV) do "id" da NFS-e, uma vez que o algoritmo atualmente empregado, baseado no módulo 11, permanece
  plenamente aplicável. A metodologia de cálculo admite o tratamento de caracteres alfanuméricos por meio de sua
  representação numérica".
- **Interpretação:** o app trata chave de acesso como 50 dígitos e CNPJ como dígitos (`util.digits`, `cnpj_valido`);
  na 1.02 a chave tem letras (CNPJ e código aleatório) e a série dentro dela.

---

## 5. Exportação e tomador no exterior

### 5.1 comExt (XSD 1.02 `TCComExterior`, literal da sequência)

`mdPrestacao, vincPrest, tpMoeda, nFatura?, vFatura?, mecAFComexP, mecAFComexT, movTempBens, nDUIMP?, nDUE?, mdic,
nContCambio?`

Diferenças para a 1.01 (`mdPrestacao, vincPrest, tpMoeda, vServMoeda, mecAFComexP, mecAFComexT, movTempBens, nDI?,
nRE?, mdic`):

- **`vServMoeda` foi removido** (não está no XSD 1.02 nem no Anexo I/VI 1.02; a NT não comenta a remoção). Valor em
  moeda estrangeira passa a ir, opcionalmente, em `vFatura`: "Valor total da fatura de serviços ou do documento que
  comprove a transação, expresso na moeda identificada em tpMoeda (DECRETO Nº 12.955 […] Art. 74, §1º)".
- Novos opcionais `nFatura` (nota: "Preencher apenas quando exigido documento fiscal para acobertar a importação do
  serviço, nos termos do Art. 74, §1º, do Decreto nº 12.955/2026 (aguarda ato conjunto RFB/CGIBS que definirá o escopo
  exato da exigência).") e `nContCambio`.
- `nDI`/`nRE` → `nDUIMP` (15) / `nDUE` (14).
- `mdPrestacao` ganha "5 - Consumo concomitante no território nacional e exterior" (nota: "Na Exportação: informar no
  campo vServ da DPS apenas a parcela exportada. Nesse caso, uma NFS-e regular deve ser emitida para a parcela
  consumida no país"). O Anexo I 1.02 chama o campo de "codigoLocalFornecimento", mas o XSD mantém `mdPrestacao`.
- **E0335 (nova)**: "O código da moeda informado deve ser válido e estar vigente na data de competência da emissão da
  NFS-e, conforme tabela de moedas do Banco Central do Brasil."
- Inalteradas: E0330 (comExt obrigatório na exportação), E0333/E0341/E0343/E0345 (valor 0 rejeitado na Sefin),
  E0352/E0354/E0356 (agora sobre nDUIMP/nDUE).
- NT 2.12: "a partir de 01/01/2027, o domínio "Desconhecido […]" […] não será admitido nas NFS-e compartilhadas pelos
  municípios ao Ambiente de Dados Nacional (ADN)." (Interpretação: a Sefin já rejeita; não muda para o app.)

### 5.2 Planilha EXPORTACAO_EMISSÃO_NFS-e (1.01 × 1.02)

`diff` das 118 linhas: só mudou o rótulo da mensagem nos cenários 64 e 78 ("MENSAGEM AVISO 1" → "MENSAGEM AVISO 4") e
92 e 106 ("MENSAGEM ERRO 2" → "MENSAGEM ERRO 5"). Nenhuma obrigatoriedade mudou. Cenário do dono (58: tomador Ext,
intermediário Brasil/ausente, LP Brasil, incidência EP, Exportação de Serviço), literal:
"58 | Ext | Brasil | Brasil | EP | Sim | Exportação de Serviço | NÃO | SIM | - | - | SIM | SIM | SIM" → NBS SIM, País
Resultado SIM, Grupo Comex SIM.

### 5.3 NIF/cNaoNIF

Ver §3.4: E0242 passou a exigir endExt também com cNaoNIF; E0226 (0 rejeitado) inalterada.

---

## 6. Eventos (Anexo II v1.02, XSD 1.02)

- `versao` do evento/pedido: XSD 1.02 (`1\.02`).
- Id do pedido (literal do Anexo II 1.02): ""PRE" + Chave de acesso da NFS-e (50) + Código do evento (6)" —
  XSD `TSIdPedRegEvt`: `PRE[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9][0-9]{6}` (1.01: `PRE[0-9]{56}`). Regra E1827
  (Id ≠ concatenação). `TSIdEvento`: `EVT…[0-9A-Z]…[0-9]{10}`.
- `CNPJAutor` usa `TSCNPJ` (alfanumérico no 1.02).
- Novo grupo no **evento** (gerado pela Sefin, não pelo autor): `evento/infEvento/emitRepres` (0-1) com
  `indReprentacao` ("1 - Emissão por Representante Legal; 2 - Emissão por CNPJ Raiz; 3 - Emissão por Procurador"),
  `CNPJ`/`CPF` do representante. Na NFS-e: `NFSe/infNFSe/emitRepres` (NT 2.18: "O referido grupo será gerado pela Sefin
  Nacional e exclusivamente nas hipóteses de emissão realizadas por representante legal ou procurador").
- Nova aba "RN_RECEP_PED.REG.EVENTO" (certificado de transmissão E1200–E1209, base64 E1225/E1226, prefixo de namespace
  E1228, UTF-8 E1229, esquema E1235).
- Mudanças na tabela "TIPO EVENTOS DE NFSe": só nas colunas de aplicação das manifestações (7, 8, 9).
- Interpretação: o app não emite eventos (há só os XSD 1.01); se for implementar cancelamento, usar o Id novo.

### NT 010 (NFS-e Via)

Literal (notícia 09/10/2026): "A NT 010 atualiza a NFS-e Via e regulamenta a manifestação do adquirente sobre a nota
recebida." "O campo de modalidade de pagamento (modPagamento) ganhou a opção "6. Sem cobrança"." Produção em 19/10/2026.
Interpretação: NFS-e Via é das concessionárias de rodovia (subitem 22.01); **não afeta o app**.

---

## 7. Resumo do que muda na DPS do app (interpretação)

1. `versao="1.02"`, XSD 1.02 (sem `^…$`), endpoint `https://sefin.nfse.gov.br/v2` (Produção); Produção restrita a
   confirmar.
2. `finNFSe=0` após `tpEmit`/`cMotivoEmisTI`; `indDest=0` após `toma` (obrigatórios no XSD).
3. `comExt`: tirar `vServMoeda`; opcionalmente `vFatura` (valor em USD) e `nFatura`; `tpMoeda` validado pela tabela do
   BCB (E0335).
4. `IBSCBS` (obrigatório pela E0855 na 1.02; por lei: 01/01/2027 para Simples nos subitens gerais, 01/03/2027 para
   1.03/1.05/1.09, 01/10/2026 para Não Optante): exportação = CST 410 / cClassTrib 410004, sem cIndOp e sem
   gIBSCBS; interno = CST 000 / 000001 (ou redução) + cIndOp (100301 na maior parte da TI) + gIBSCBS conforme
   calculadora, exigindo tomador com CNPJ/CPF e endNac (E0239).
5. Após a Release 4 (24/12/2026): ME/EPP envia `regApIBSCBSSN` e `cAtvSN` (9 ou 7 para TI); MEI não envia.
6. Tomador: cMun deve bater com o cadastro CNPJ/CPF da Receita (E0244/E0245); CEP numérico; endExt exigido também
   com cNaoNIF (E0242); `cPais=ZZ` proibido.
7. CNPJ alfanumérico (prestador/tomador) e chave de acesso com letras e série (parse, validação, DANFSe, consulta).

---

## Dúvidas em aberto

1. **E0855 × "não rejeição até 31/12/2026" × nota "Simples só a partir de 2027".** O Anexo I 1.02 aplica E0855 na
   Sefin sem exceção para Simples, nem por subitem (1.03/1.05/1.09 só em 01/03/2027 pelo Ato 7). Na prática o
   endpoint `/v2` rejeita DPS de ME/EPP sem IBSCBS com competência ≥ 01/10/2026? Só testando em Produção restrita.
2. **Produção restrita só 1.02?** A página de APIs lista um único endereço de PR
   (`https://sefin.producaorestrita.nfse.gov.br/API/SefinNacional`, com `/API`) e só documentação 1.02. O app usa
   `…/SefinNacional` (sem `/API`) com DPS 1.01. Falta confirmar se a PR ainda aceita 1.01 e qual é o caminho correto.
   As páginas `docs/index` dão 403 sem mTLS.
3. **Release 4 (24/12/2026):** virá XSD novo (1.02 revisado ou 1.03)? `regApIBSCBSSN`/`cAtvSN` serão exigidos de
   imediato para ME/EPP no `/v2` ou só para competências de 2027? Os códigos de erro ainda são "EXXX" no Anexo VI.
4. **Data de desligamento da 1.01:** "será divulgada oportunamente em Nota Técnica específica". Há só a recomendação
   de adequação até 01/01/2027.
5. **`ind_gIBSCBS`:** inferi que corresponde a `IndExigeTrib` do CST na tabela cClassTrib (CST 410 = false). A NT
   remete ao IT 2025.002 v1.60 (não baixado: o link do portal NF-e entra em laço de redirecionamento).
6. **MEI:** qual CST/cClassTrib usar e se o IBSCBS é obrigatório para MEI em 2027 (gTribSN não se aplica a MEI;
   vReceitaBrutaSN sim).
7. **`vServMoeda` removido sem menção na NT:** confirmar se a Sefin passa a exigir `vFatura` na exportação ou se o
   valor em moeda estrangeira some da NFS-e. Hoje AGENTS.md diz que `vServMoeda` é informado a cada emissão.
8. **E0244/E0245** têm colunas de aplicação em branco no Anexo I, mas a NT 2.10 (Release 2, já em Produção) diz que
   rejeita. Confirmar o comportamento.
9. **Sem tomador com IBS/CBS tributado:** E0239 exige tomador para cIndOp de endereço do adquirente; não achei regra
   para consumidor não identificado.
10. **Colunas K–M × N–P** do Anexo I 1.02 (dois blocos "EMISSORES PÚBLICOS NACIONAIS"): o significado da diferença não
    está explicado (talvez API × Web). Usei K (emitente prestador) como "aplicada na Sefin".
11. **CNPJ alfanumérico na 1.01:** o XSD 1.01 oficial de Produção (20260209) ainda tem `TSCNPJ [0-9]{14}`, embora a
    notícia diga que o CNPJ alfanumérico entrou em Produção em 10/08/2026 "com atualização dos schemas XML" (o zip
    `esquemas-nfse-rtc-v1-01-20260727.zip` citado não está mais disponível: devolve HTML).
12. **Anexo VIII** é declarado não vinculante; para exportação não há correlação oficial, só a tabela cClassTrib.
13. **Subitem do dono:** a data (01/01 ou 01/03/2027) depende de ser 1.03/1.05/1.09 ou outro subitem de TI.
