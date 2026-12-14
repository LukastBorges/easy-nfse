# Substituição de NFS-e e DANFSe de notas canceladas/substituídas: regras oficiais

Levantamento feito em 13/12/2026. **Nada no repositório foi alterado.**

Convenção: blocos `> ` são **texto literal** da fonte (copiado sem cortes; só espaços múltiplos e quebras de linha foram
normalizados). O que vem em **Interpretação** é análise minha.

## Fontes usadas

| Sigla | Documento | Onde está |
|---|---|---|
| A1-102 | ANEXO I – Leiautes e RN DPS/NFS-e **v1.02** (xlsx modificado em 10/12/2026; abas "LEIAUTE DPS_NFS-e 1.02" e "RN DPS_NFS-e 1.02") | `<rascunho>/docs/anexo1.xlsx` (+ `.txt`) |
| A1-101 | ANEXO I **v1.01** de 09/02/2026 (abas "LEIAUTE DPS_NFS-e " e "RN DPS_NFS-e") | `<rascunho>/docs/v101/anexo1-v101.xlsx` (+ `.txt`) |
| A2-102 | ANEXO II – Eventos v1.02 (xlsx modificado em 08/12/2026) | `<rascunho>/docs/anexo2.xlsx.txt` |
| XSD-101 | XSDs do app | `src/easy_nfse/xsd/` |
| XSD-102 | `esquemas-xsd-v1.02-20261208.zip` (gov.br) | `<rascunho>/docs/xsd102/x/1.02/` |
| NT008 | NT SE/CGNFS-e nº 008 **v1.03 (02/12/2026)**: versão atual na página RTC. Também baixei a v1.02 (14/07/2026) para comparar | `<rascunho>/docs/nt008/nt008-v103.pdf` (+ `.txt`), `.../nt008-v102.pdf` |
| ManAPI | Manual de Contribuintes – API do Emissor Público | `<rascunho>/docs/emissor.pdf.txt` |
| Doc atual | Página "Documentação Atual" (atualizada em 10/12/2026 14h43) e "APIs – Prod. Restrita e Produção" (atualizada em 08/12/2026) | `.../docs/nt008/atual.html`, `.../docs/apis.html` |

**Atenção às colunas da planilha de RN v1.02:** a aba "RN DPS_NFS-e 1.02" tem 9 colunas de execução V/X, mas as
colunas **K, L e M estão ocultas** na planilha. As visíveis são: **N** = recepção de DPS do emitente **prestador**
(Sefin/Web/App), **O** = emitente tomador, **P** = NFS-e de decisão judicial/administrativa (cStat 102), **Q/R/S** =
compartilhamento com o ADN pelos municípios (prestador / tomador / cStat 102). Para o app (Sefin, `tpEmit=1`) a coluna
relevante é a **N**. Nas linhas abaixo reproduzo "Nível | K L M | N O P | Q R S".

Também: em várias regras a coluna "MSG. ERRO" é **idêntica** ao texto da regra (o conversor para `.txt` deduplicava
células iguais e por isso essas mensagens parecem vazias no `.txt`; conferi direto no xlsx).

---

## 1. Leiaute do grupo `subst`

### Literal (A1-102, aba "LEIAUTE DPS_NFS-e 1.02", linhas 119–122)

> 119 | NFSe/infNFSe/DPS/infDPS/ | subst | G | - | 0-1 | - | Grupo de informações relativas à NFS-e a ser substituída | -

> 120 | NFSe/infNFSe/DPS/infDPS/subst | chSubstda | E | C | 1-1 | 50 | Chave de Acesso da NFS-e a ser substituída. | O município conveniado ao Sistema Nacional NFS-e deverá parametrizar o prazo máximo permitido para que o emitente da NFS-e possa substituir uma NFS-e que o município tenha gerado. Prazo máximo parametrizável é 2 anos. O município conveniado ao Sistema Nacional NFS-e deverá parametrizar se impede ou não a substituição de nota caso a nota Substuída não tenha as informações do NI do tomador Um evento de bloqueio de ofício para qualquer outro tipo de evento é considerado vigente se não há um correspondente evento de desbloqueio de ofício que contemple o tipo de evento bloqueado.

> 121 | NFSe/infNFSe/DPS/infDPS/subst | cMotivo | E | N | 1-1 | 2 | Código de justificativa para substituição de NFS-e: 01 - Desenquadramento de NFS-e do Simples Nacional; 02 - Enquadramento de NFS-e no Simples Nacional; 03 - Inclusão Retroativa de Imunidade/Isenção para NFS-e; 04 - Exclusão Retroativa de Imunidade/Isenção para NFS-e; 05 - Rejeição de NFS-e pelo tomador ou pelo intermediário se responsável pelo recolhimento do tributo; 99 - Outros; | Rejeição de NFS-e pelo tomador ou pelo intermediário se responsável pelo recolhimento do tributo.

> 122 | NFSe/infNFSe/DPS/infDPS/subst | xMotivo | E | C | 0-1 | 15-255 | Descrição do motivo da substituição da NFS-e quando o emitente deve descrever o motivo da substituição para outros motivos (cMotivo = 99). | -

### Literal (XSD-101, `tiposComplexos_v1.01.xsd`, posição dentro de `TCInfDPS`)

Sequência de `infDPS` (v1.01): `tpAmb, dhEmi, verAplic, serie, nDPS, dCompet, tpEmit, cMotivoEmisTI?, chNFSeRej?,
cLocEmi, `**`subst?`**`, prest, toma?, interm?, serv, valores, IBSCBS?`.

```xml
<xs:element name="subst" type="TCSubstituicao" minOccurs="0">   <!-- logo depois de cLocEmi, antes de prest -->
<xs:complexType name="TCSubstituicao">
  <xs:sequence>
    <xs:element name="chSubstda" type="TSChaveNFSe">        <!-- "Chave de acesso da NFS-e a ser substituída" -->
    <xs:element name="cMotivo" type="TSCodJustSubst">
    <xs:element name="xMotivo" type="TSMotivo" minOccurs="0"> <!-- "Descrição do motivo da substituição da NFS-e" -->
```

- `TSChaveNFSe` (v1.01): `maxLength 50`, `pattern [0-9]{50}`.
- `TSCodJustSubst` (v1.01): enumeração **`01`, `02`, `03`, `04`, `05`, `99`** (string de 2 posições), documentação:
  > 01 - Desenquadramento de NFS-e do Simples Nacional; 02 - Enquadramento de NFS-e no Simples Nacional; 03 - Inclusão Retroativa de Imunidade/Isenção para NFS-e; 04 - Exclusão Retroativa de Imunidade/Isenção para NFS-e; 05 - Rejeição de NFS-e pelo tomador ou pelo intermediário se responsável pelo recolhimento do tributo; 99 - Outros;
- `TSMotivo`: base `TSString` (pattern `[!-ÿ]{1}[ -ÿ]{0,}[!-ÿ]{1}|[!-ÿ]{1}`, isto é, sem espaço no início/fim e
  sem quebra de linha), **minLength 15, maxLength 255**.

### Interpretação
- `subst` vai **entre `cLocEmi` e `prest`**. Na v1.02 a posição é a mesma (ver item 5).
- `cMotivo` deve ser enviado com **2 dígitos** (`"01"`, não `"1"`): o XSD v1.01 já exige isso, embora o Anexo I
  v1.01 dissesse "TAM. 1" e "1 - …" (ver item 5).
- `xMotivo`: obrigatório só quando `cMotivo=99` (E0078). Quando informado, precisa ter 15 a 255 caracteres, sem
  espaços nas pontas. O XSD não proíbe `xMotivo` com outros motivos.
- O mesmo `cMotivo`/`xMotivo` é copiado pela Sefin para o evento `e105102` (XSD `tiposEventos_v1.01.xsd`, `TE105102`:
  "Obtido do campo da DPS "DPS/infDPS/subst/cMotivo"" / "…/xMotivo"), junto com `chSubstituta` (chave da nova nota).
- ManAPI (literal): "Um caso à parte ocorre quando a DPS enviada contém uma chave de acesso de uma NFS-e já gerada pelo
  sistema para ser substituída. A API verifica a existência desta NFS-e e, encontrada, o sistema realiza os mesmos
  procedimentos descritos anteriormente para validação da DPS e gera um Evento de Cancelamento de NFS-e por
  Substituição. Este evento é vinculado à NFS-e original, cancelando-a. É gerada a NFS-e substituta e retornado ao
  solicitante o arquivo XML da NFS-e gerada com a DPS enviada." **Portanto o app não envia o evento e105102**: basta o
  `POST /nfse` com a DPS contendo `subst`.

---

## 2. Todas as regras de validação ligadas à substituição (A1-102, aba "RN DPS_NFS-e 1.02")

Formato: `nº | caminho | campo | REGRA | APLIC. | EFEITO | CÓD. | MSG. | Nível | K L M | N O P | Q R S | Observação`.
Numeração v1.01 entre colchetes.

**179 [v1.01: 166]** `NFSe/infNFSe/DPS/infDPS/ | subst`: linha de grupo, sem regra.

**180 [167] E0042** (campo `chSubstda`)
> Regra: Chave de NFS-e a ser substituída é inválida. 1 - Verificar DV da chave de NFS-e a ser substituída informada nesta DPS; 2 - Verificar a correspondência exata dos campos (Cód.Mun. / Tipo de Inscrição / Inscrição) da chave de NFS-e a ser substituída informada e o id desta DPS;
> Msg: Chave de NFS-e a ser substituída é inválida.
> Obrig. | Rej. | Nível 1 | V V V | V V V | V V V | -

**181 [168] E0044**
> Regra: NFS-e inexistente.
> Msg: NFS-e não existe na base de dados do autorizador de NFS-e nacional. Informe uma chave de NFS-e existente.
> Obrig. | Rej. | Nível 1 | V V V | V V V | V V V | -

**182 [169] E0046**
> Regra: NFS-e cancelada não pode ser substituída.
> Msg: Uma NFS-e cancelada não pode ser substituída. Informe uma chave de NFS-e não cancelada anteriormente.
> Obrig. | Rej. | Nível 1 | V V V | V V V | X X X | -

**183 [170] E0050**
> Regra: Não poderá ocorrer a substituição de NFS-e fora do prazo permitido, conforme parametrização do município emissor da NFS-e, exceto quando a justificativa para substituição de NFS-e for Desenquadramento ou Enquadramento de NFS-e no Simples Nacional (cMotivo = 1 ou 2).
> Msg: Uma NFS-e não pode ser substituída fora do prazo estabelecido pelo município emissor da NFS-e.
> Obrig. | Rej. | Nível 3 | V V X | V V X | X X X | -

**184 [171] E0056**
> Regra: Não poderá ocorrer a substituição de NFS-e que não contenha identificação do tomador, conforme parametrização do município emissor da NFS-e.
> Msg: NFS-e não pode ser substituída pois não possui identificação do tomador.
> Obrig. | Rej. | Nível 3 | V V X | V V X | X X X | -

**185 [172] E0058**
> Regra: Não poderá ocorrer a substituição de NFS-e com alteração da identificação do não emitente, conforme parametrização do município emissor da NFS-e.
> Msg: (idêntica à regra) Não poderá ocorrer a substituição de NFS-e com alteração da identificação do não emitente, conforme parametrização do município emissor da NFS-e.
> Obrig. | Rej. | Nível 3 | V V X | V V X | X X X | -

**186 [nova] E0059**
> Regra: Os campos data de competência (dCompet), subitem da lista nacional de serviços (cTribNac), código complementar municipal (cTribMun) e local da prestação (cLocPrestacao), não podem ser alterados quando a opção do simples nacional for: 1) Não Optante (opSimpNac = 1) na nota original e a opção do simples nacional continuar como Não Optante (opSimpNac = 1) na data de competência da nota substituta.
> Msg: Os campos data de competência (dCompet), subitem da lista nacional de serviços (cTribNac), código complementar municipal (cTribMun) e local da prestação (cLocPrestacao), não podem ser alterados quando a opção do simples nacional for Não Optante (opSimpNac = 1), se a opção do simples nacional continuar como Não Optante (opSimpNac = 1) na data de competência da nota substituta.
> Obrig. | Rej. | Nível 2 | V V X | V V X | X X X | -

**187 [173, com outro texto] E0060**
> Regra: Os campos data de competência (dCompet), identificação do Tomador (se identificado na DPS da nota original (CPF/CNPJ/NIF)) e valor do serviço (vServ), não podem ser alterados quando a opção do simples nacional for: 1) Não Optante (opSimpNac = 1) na nota original e a opção do simples nacional mudar para MEI (opSimpNac = 2) ou ME/EPP (opSimpNac = 3) na data de competência da nota substituta.
> Msg: (idêntica à regra, em uma linha) Os campos data de competência (dCompet), identificação do Tomador (se identificado na DPS da nota original (CPF/CNPJ/NIF)) e valor do serviço (vServ), não podem ser alterados quando a opção do simples nacional for: 1) Não Optante (opSimpNac = 1) na nota original e a opção do simples nacional mudar para MEI (opSimpNac = 2) ou ME/EPP (opSimpNac = 3) na data de competência da nota substituta.
> Obrig. | Rej. | Nível 2 | V V X | V V X | X X X | -

**188 [174, com outro texto] E0061**
> Regra: Os campos data de competência (dCompet), identificação do Tomador (se identificado na DPS da nota original (CPF/CNPJ/NIF)) e valor do serviço (vServ), não podem ser alterados quando a opção do simples nacional for: 1) MEI (opSimpNac = 2) na nota original e a opção do simples nacional continuar como MEI (opSimpNac = 2) ou ME/EPP (opSimpNac = 3), na data de competência da nota substituta;
> Msg: Os campos data de competência (dCompet), identificação do Tomador (se identificado na DPS da nota original (CPF/CNPJ/NIF)) e valor do serviço (vServ), não podem ser alterados quando a opção do simples nacional for: 1) MEI (opSimpNac = 2) na nota original e a opção do simples nacional continuar como MEI (opSimpNac = 2) ou ME/EPP (opSimpNac = 3), na data de competência da nota substituta.
> Obrig. | Rej. | Nível 2 | V V X | V V X | X X X | -

**189 [nova] E0062**
> Regra: Os campos data de competência (dCompet), subitem da lista nacional de serviços (cTribNac) e local da prestação (cLocPrestacao), não podem ser alterados quando a opção do simples nacional for: 1) MEI (opSimpNac = 2) na nota original e a opção do simples nacional mudar para Não Optante (opSimpNac = 1), na data de competência da nota substituta;
> Msg: Os campos data de competência (dCompet), subitem da lista nacional de serviços (cTribNac), código complementar municipal (cTribMun) e local da prestação (cLocPrestacao), não podem ser alterados quando a opção do simples nacional for: 1) MEI (opSimpNac = 2) na nota original e a opção do simples nacional mudar para Não Optante (opSimpNac = 1), na data de competência da nota substituta.
> Obrig. | Rej. | Nível 2 | V V X | V V X | X X X | -

⚠ Divergência na própria fonte: a **regra** de E0062 não cita `cTribMun`, mas a **mensagem** cita.

**190 [nova] E0063**
> Regra: Os campos data de competência (dCompet), identificação do Tomador (se identificado na DPS da nota original (CPF/CNPJ/NIF)) e valor do serviço (vServ), não podem ser alterados quando a opção do simples nacional for: 1) ME/EPP (opSimpNac = 3) na nota original e a opção do simples nacional continuar como ME/EPP (opSimpNac = 3) ou mudar para MEI (opSimpNac = 2), na data de competência da nota substituta;
> Msg: Os campos data de competência (dCompet), identificação do Tomador (se identificado na DPS da nota original (CPF/CNPJ/NIF)) e valor do serviço (vServ), não podem ser alterados quando a opção do simples nacional for: 1) ME/EPP (opSimpNac = 3) na nota original e a opção do simples nacional continuar como ME/EPP (opSimpNac = 3) ou mudar para MEI (opSimpNac = 2), na data de competência da nota substituta.
> Obrig. | Rej. | Nível 2 | V V X | V V X | X X X | -

**191 [nova] E0064**
> Regra: Os campos data de competência (dCompet), subitem da lista nacional de serviços (cTribNac), código complementar municipal (cTribMun) e local da prestação (cLocPrestacao), não podem ser alterados quando a opção do simples nacional for: 1) ME/EPP (opSimpNac = 3) na nota original e a opção do simples nacional mudar para Não Optante (opSimpNac = 1), na data de competência da nota substituta;
> Msg: Os campos data de competência (dCompet), subitem da lista nacional de serviços (cTribNac), código complementar municipal (cTribMun) e local da prestação (cLocPrestacao), não podem ser alterados quando a opção do simples nacional for: 1) ME/EPP (opSimpNac = 3) na nota original e a opção do simples nacional mudar para Não Optante (opSimpNac = 1), na data de competência da nota substituta.
> Obrig. | Rej. | Nível 2 | V V X | V V X | X X X | -

**192 [175] E0065**
> Regra: Não poderá ocorrer a substituição de NFS-e que tenha sido gerada em ambientes geradores difentes.
> Msg: Não é possível substituição da NFS-e que tenha sido gerada em ambientes geradores diferentes.
> Obrig. | Rej. | Nível 1 | V V V | V V V | V V V | -

**193 [nova] E0066**
> Regra: Não é permitido o cancelamento por substituição da NFS-e referenciada, pois o Evento de Cancelamento de NFS-e por Substituição está contido em um registro de bloqueio ativo na parametrização do município emissor da NFS-e referenciada; e a data de competência desta NFS-e está compreendida na data de vigência do registro de bloqueio ativo.
> Msg: Não é permitido cancelar esta NFS-e por substituição, pois há um bloqueio do Evento de Cancelamento de NFS-e ativo para este evento, definido pelo município emissor da NFS-e, que abrange o período de competência da nota.
> Obrig. | Rej. | Nível 1 | (K L M vazias) | V V V | X X X | (Observação vazia)

**194 [176] E0068**
> Regra: Não é possível a substituição desta NFS-e pois a mesma possui registro de Evento de Solicitação de Análise Fiscal para Cancelamento de NFS-e aguardando resposta.
> Msg: Não é possível a substituição desta NFS-e pois a mesma possui registro de Evento de Solicitação de Análise Fiscal para Cancelamento de NFS-e aguardando resposta. Para mais informações, consultar a Administração Tributária Municipal do município emissor da NFS-e.
> Obrig. | Rej. | Nível 1 | V V V | V V V | V V V | -

**195 [177] E0070**
> Regra: Não poderá ocorrer a substituição de NFS-e que tenha registro de Evento de Manifestação de Confirmação da NFS-e.
> Msg: Não é possível a substituição desta NFS-e pois já ocorreu uma manifestação de confirmação de serviço. Para mais informações, consultar a Administração Tributária Municipal do município emissor da NFS-e.
> Obrig. | Rej. | Nível 2 | V V X | V V X | X X X | -

**196 [178] E0072**
> Regra: Não poderá ocorrer a substituição de NFS-e que tenha registro de Evento de Manifestação de Confirmação Tácita da NFS-e.
> Msg: Não é possível a substituição desta NFS-e pois já ocorreu uma manifestação tácita da NFS-e. Para mais informações, consultar a Administração Tributária Municipal do município emissor da NFS-e.
> Obrig. | Rej. | Nível 2 | V V X | V V X | V V X | -

**197 [179] E0074**
> Regra: Não é permitido realizar a substituição para NFS-e que possua Evento de Tributos Recolhidos vinculado, conforme parametrização do município de incidência do ISSQN.
> Msg: Não é permitido realizar a substituição para NFS-e que possua Evento de Tributos Recolhidos vinculado, conforme parametrização do município de incidência do ISSQN. Para mais informações, consultar a Administração Tributária Municipal do município emissor da NFS-e.
> Obrig. | Rej. | Nível 3 | V V X | V V X | X X X | Observação: "Aguarda para Implementar no Contexto do MAN."

**198 [180] E0076**
> Regra: Não é permitido realizar a substituição para NFS-e que possua Evento de Bloqueio de Ofício para o Evento de Cancelamento de NFS-e por Substituição vigente.
> Msg: (idêntica à regra) Não é permitido realizar a substituição para NFS-e que possua Evento de Bloqueio de Ofício para o Evento de Cancelamento de NFS-e por Substituição vigente.
> Obrig. | Rej. | Nível 1 | V V V | V V V | V V V | -

**199 [181] E1308** (só ADN/compartilhamento municipal; não executa na Sefin)
> Regra: Uma NFS-e substituta não pode ser compartilhada com o ADN pelo município conveniado antes que o cancelamento por sustituição de NFS-e da nota a ser substituída tenha sido compartilhada anteriormente. Obs: Verificar se já houve o compartilhamento com o ADN do cancelamento por substituição de NFS-e, quando uma NFS-e que está sendo compartilhada possuir uma chave de NFS-e válida informada no leiaute.
> Msg: NFS-e a ser substituída não possui um evento de Cancelamento por substituição compartilhado com o ADN e por isso não pode ser substituída.
> Obrig. | Rej. | Nível 1 | X X X | X X X | V V V | -

**200 [182] E1310** (só ADN)
> Regra: Uma NFS-e substituta não pode ser compartilhada com o ADN pelo município conveniado antes que o evento de cancelamento por sustituição de NFS-e, compartilhado anteriormente, contenha a referência ao identificador da NFS-e substituta que está sendo conpartilhada. Obs: Obs: Verificar se o identificador da NFS-e substituta corresponde à chave de acesso informada no campo evento/pedRegEvento/infPedReg/e105102/chSubstituta do evento de cancelamento por sustituição da NFS-e substituída;
> Msg: O identificador desta NFS-e substituta não está referenciado no evento de Cancelamento por substituição da NFS-e substituída.
> Obrig. | Rej. | Nível 1 | X X X | X X X | V V V | -

**201 [183]** `subst | cMotivo`: sem regra (todas as colunas "-").

**202 [184] E0078** (campo `xMotivo`)
> Regra: Quando o campo cMotivo = 99, o campo xMotivo deve informado obrigatoriamente.
> Msg: (idêntica à regra) Quando o campo cMotivo = 99, o campo xMotivo deve informado obrigatoriamente.
> Obrig. | Rej. | Nível 1 | V V X | V V X | V V X | -

### Regras gerais que também valem para a DPS substituta (não citam `subst`, mas importam)

- **158 E0010** (`serie`): "A série informada na DPS não pertence à faixa definida para o tipo de emissor utilizado para a sua emissão."
- **159 E0014**: "Conjunto de Série, Número, Código do Município Emissor e CNPJ/CPF informado nesta DPS já existe em uma NFS-e gerada a partir de uma DPS enviada anteriormente." → a substituta é uma **DPS nova, com nDPS novo**.
- **155 E0008** (`dhEmi`) e **161 E0015** (`dCompet`): "A data de competência informada na DPS deve ser anterior ou igual à data de emissão (dhEmi) da DPS."
- **244 E0160** (`opSimpNac`): "Opção de situação perante o Simples Nacional do prestador, informada na DPS, não está de acordo com o cadastro Simples Nacional na data de competência informada na DPS. Se CNPJ do prestador não consta no cadastro então opSimpNac é igual a 1;" → o `opSimpNac` "na data de competência da nota substituta" é o do cadastro do Simples para aquela competência.

### Regras do Anexo II (eventos) que tocam a substituição (A2-102)

- Tabela de eventos, linha 2: "Cancelamento de NFS-e por Substituição | 1 05 1 02 | MEmis | - | 1 - Sistema que gerou a NFS-e (Sistema próprio do município ou Sefin Nacional NFS-e) | Sim | Sim | EM / NE / CP / AT" (autor: município emissor; **evento único**; visível ao emitente, não emitente, consulta pública e administração).
- RN 42 **E0845**: "O Sistema Nacional NFS-e deve responder à recepção do EVENTO DE CANCELAMENTO DE NFS-e POR SUBSTITUIÇÃO, conforme indicado nas linhas da respectiva coluna deste evento na planilha "RN EVENTOSxEVENTOS - Sistema Nacional NFS-e"." Msg: "O Sistema Nacional NFS-e não pode recepecionar o EVENTO DE CANCELAMENTO DE NFS-e POR SUBSTITUIÇÃO pois, o evento de <nome_evento_vinculado_a_NFS-e> já está vinculado à NFS-e indicada no evento enviado, impedindo sua recepção."
- RN 43 **E0846**: "Não é permitido cancelar a NFS-e referida (chNFSe) no Pedido de Registro de Evento de NFS-e, pois existe um Bloqueio de Evento de Cancelamento de NFS-e por substituição registrada e vigente para o contribuinte na parametrização do Município emissor da NFS-e."
- Matriz "RN EVENTOSxEVENTOS", coluna **Cancelamento de NFS-e por Substituição** (V = permite, X = não), por evento já existente: nenhum evento → V; Cancelamento → **X**; Cancelamento por Substituição → **X**; Solicitação de Análise Fiscal → **X**; Deferido → X; Indeferido → **X** (corrigido na revisão: a leitura célula a célula em eventos-regras.md §4.1 dá X; esta linha vinha do texto convertido, que descarta células repetidas); Confirmação do Prestador/Tomador/Intermediário → **V**; Confirmação Tácita → **V**; Rejeições → V; Anulação da Rejeição → V; Cancelamento por Ofício → X; Bloqueio de ofício do e105102 → X/V.

---

## 3. Matriz `opSimpNac` × campos inalteráveis (A1-102)

| opSimpNac na nota original | opSimpNac na competência da substituta | Regra | Campos que **não** podem mudar |
|---|---|---|---|
| 1 Não Optante | 1 Não Optante | E0059 | dCompet, cTribNac, cTribMun, cLocPrestacao |
| 1 Não Optante | 2 MEI | E0060 | dCompet, tomador (CPF/CNPJ/NIF, se identificado na original), vServ |
| 1 Não Optante | 3 ME/EPP | E0060 | dCompet, tomador (CPF/CNPJ/NIF, se identificado na original), vServ |
| 2 MEI | 1 Não Optante | E0062 | dCompet, cTribNac, cLocPrestacao (a **mensagem** inclui também cTribMun) |
| 2 MEI | 2 MEI | E0061 | dCompet, tomador (se identificado), vServ |
| 2 MEI | 3 ME/EPP | E0061 | dCompet, tomador (se identificado), vServ |
| 3 ME/EPP | 1 Não Optante | E0064 | dCompet, cTribNac, cTribMun, cLocPrestacao |
| 3 ME/EPP | 2 MEI | E0063 | dCompet, tomador (se identificado), vServ |
| **3 ME/EPP** | **3 ME/EPP** (caso do dono) | **E0063** | **dCompet, tomador (se identificado), vServ** |

**Interpretação**
- **Nenhum dos 9 casos fica sem restrição.** `dCompet` nunca pode mudar.
- O padrão: se a substituta fica **no Simples (MEI ou ME/EPP)**, travam `dCompet` + tomador + `vServ`. Se a
  substituta fica **Não Optante**, travam `dCompet` + `cTribNac` + `cTribMun` + `cLocPrestacao` (o valor e o tomador
  podem mudar). No caso MEI→Não Optante (E0062) há dúvida sobre `cTribMun` (regra × mensagem); por segurança, tratar
  como travado.
- Como `dCompet` não muda, o `opSimpNac` "na data de competência da nota substituta" é o que o cadastro do Simples
  Nacional diz **hoje** sobre aquela mesma competência (E0160). Na prática, ele só muda em relação à original quando
  houve enquadramento/desenquadramento retroativo, exatamente os motivos `01`/`02` (que também escapam do prazo, E0050).
- Para o dono (ME/EPP → ME/EPP): a substituta **não corrige valor (`vServ`) nem competência**. Pode corrigir
  descrição, NBS, `cTribNac`, local da prestação, comExt (`vServMoeda`, moeda etc., desde que o `vServ` em R$ continue
  igual), endereço/nome do tomador etc., respeitado E0058 (abaixo). Para corrigir o valor, o caminho é cancelar
  (e101101) e emitir outra nota normal.

**"Identificação do tomador"**: o texto das regras define entre parênteses "(se identificado na DPS da nota original
(CPF/CNPJ/NIF))". A nota do leiaute de `chSubstda` fala em "informações do NI do tomador" (NI = número de
identificação). Pela letra, `cNaoNIF` **não** é CPF/CNPJ/NIF, então um tomador do exterior só com `cNaoNIF` **não
conta como "identificado"**: a trava de tomador de E0060/E0061/E0063 não teria o que travar. Mas isso tem um efeito
colateral importante para o dono: **E0056** (nível 3, parametrização do município) **pode bloquear a substituição de
notas cujo tomador não tem NI**, e o tomador dele usa `cNaoNIF=1`. Se Belo Horizonte tiver ligado esse parâmetro,
as notas de exportação dele não poderiam ser substituídas (só canceladas). Não há como saber o parâmetro pela
documentação; só testando (em Produção restrita a parametrização pode ser outra).

**"Não emitente"** (E0058): o termo não é definido no Anexo I. No Anexo II ("VISIBILIDADE: EM - Emitente NFS-e; NE - Não
Emitente"; autores "02 - Prestador; 03 - Tomador; 04 - Intermediário") e no ManAPI ("Emitentes da NFS-e; Não Emitentes
da NFS-e; Município Emissor…"), "não emitente" são as **outras partes da nota que não emitiram a DPS**. Com
`tpEmit=1` (prestador), são o **tomador e o intermediário**. "Identificação" deve ser o documento (CPF/CNPJ/NIF;
possivelmente também `cNaoNIF`). E0058 é nível 3: só vale se o município parametrizou.

---

## 4. Regras sobre a chave substituída

| Pergunta | Resposta | Base |
|---|---|---|
| A chave precisa ser do mesmo emitente? | **Sim.** Cód.Mun. + Tipo de Inscrição + Inscrição da chave têm de ser exatamente os do `Id` da DPS substituta, e o DV tem de conferir. Consequência: o `cLocEmi` da substituta precisa ser o mesmo município da original (quem mudou de município não substitui) | E0042 (literal acima) |
| A nota precisa existir na Sefin? | Sim | E0044 |
| Pode substituir nota já cancelada? | Não | E0046 |
| Pode substituir nota **já substituída**? | **Não.** A substituída fica cancelada pelo evento e105102 ("Este evento é vinculado à NFS-e original, cancelando-a", ManAPI). A matriz de eventos tem a linha "Cancelamento de NFS-e por Substituição" toda em X, e o evento é único | ManAPI, A2-102 (matriz e "EVENTO ÚNICO? Sim"); o código de erro exato (E0046 ou outro) **não está documentado** |
| Pode substituir uma nota que **é** substituta? | **Nenhuma regra proíbe.** A substituta é uma NFS-e normal sem evento de cancelamento; a matriz permite e105102 quando não há evento anterior | Interpretação (ausência de regra) |
| Pode substituir nota de outra série? | **Nenhuma regra exige a mesma série.** E0042 confere só Cód.Mun./Tipo/Inscrição. A substituta é uma DPS nova: precisa de **nDPS novo** (E0014) numa série válida (E0010) | E0042, E0014, E0010 |
| A `dCompet` precisa ser igual? | **Sim, em todos os casos** (E0059–E0064) | Matriz do item 3 |
| Regra sobre `dhEmi`? | Nenhuma específica. Valem as gerais: E0008 (`dhEmi` ≤ processamento) e E0015 (`dCompet` ≤ `dhEmi`), que são naturalmente satisfeitas. O **prazo** é parametrizado pelo município (máximo 2 anos); motivos 01/02 escapam do prazo | E0050, nota de `chSubstda` |
| A substituta pode ter tomador quando a original não tinha? | E0060/E0061/E0063 só travam o tomador "se identificado na DPS da nota original (CPF/CNPJ/NIF)". Então, pelas regras de nível 2, **incluir** é permitido. Mas, se o município ligou E0056, a original sem tomador nem pode ser substituída, e se ligou E0058, incluir um tomador pode contar como "alteração da identificação do não emitente" | Interpretação; E0056/E0058 dependem do município |
| Outras situações que bloqueiam | Análise fiscal de cancelamento pendente (E0068), confirmação do tomador/prestador/intermediário (E0070), confirmação tácita (E0072), tributos recolhidos (E0074, nível 3, "Aguarda para Implementar no Contexto do MAN"), bloqueio de ofício (E0066, E0076), gerada em ambiente gerador diferente, ou seja, nota de sistema municipal × Sefin (E0065) | Itens do 2 |
| Original em Produção, substituta em Produção restrita (ou o contrário)? | Bases diferentes: a chave não existiria (E0044). Não é o `ambGer` de E0065 | Interpretação |

---

## 5. Diferenças entre o Anexo I v1.01 e v1.02 (só substituição e situação)

Comparei célula a célula (regra, mensagem, nível) as regras de substituição das duas planilhas.

| Item | v1.01 (09/02/2026) | v1.02 (10/12/2026) |
|---|---|---|
| E0042, E0044, E0046, E0050, E0056, E0058, E0065, E0068, E0070, E0072, E0074, E0076, E0078, E1308, E1310 | presentes | **texto, mensagem e nível idênticos** (só mudou a numeração das linhas: 167–184 → 180–202) |
| Matriz opSimpNac | **2 regras**: E0060 "Os campos data de competência, subitem da lista nacional de serviços, código complementar municipal e local da prestação não podem ser alterados quando a opção do simples nacional for Não Optante (opSimpNac = 1)." e E0061 "Os campos identificação do Tomador (se identificado na DPS), data de competência (dCompet), e valor do serviço (vServ), não podem ser alterados quando a opção do simples nacional for MEI (opSimpNac = 2) ou ME/EPP (opSimpNac = 3)." (mensagens = texto das regras) | **6 regras** pela transição original → substituta: E0059 (nova), E0060 (**muda de significado**: agora é Não Optante → MEI/ME-EPP), E0061 (agora só MEI original), E0062, E0063, E0064 (novas). "Identificação do tomador" passa a dizer "(CPF/CNPJ/NIF)" |
| Efeito prático para ME/EPP que continua ME/EPP | E0061: dCompet, tomador, vServ | E0063: **os mesmos campos** (só o código de erro muda: E0061 → E0063) |
| E0066 (bloqueio municipal do cancelamento por substituição) | não existe | **nova** |
| `cMotivo` no leiaute | TAM. **1**, "1 - …; 2 - …; 3 - …; 4 - …; 5 - …; 99 - Outros" | TAM. **2**, "01 - …; 02 - …; 03 - …; 04 - …; 05 - …; 99 - Outros" (alinha o leiaute ao XSD, que nas duas versões exige `01`…`05`, `99`) |
| Nota de `chSubstda` (prazo ≤ 2 anos, parâmetro do NI do tomador) | igual | igual |
| Colunas de execução | prestador, cStat 102, ADN, ADN 102 | separa emitente prestador e tomador/intermediário (colunas K–M ocultas) |
| `cStat` | "100 - NFS-e Gerada; 102 - NFS-e de Decisão Judicial ou Administrativa; 103 - NFS-e Avulsa; 107 - NFS-e MEI;" | **igual** |
| Chave de acesso (`infNFSe/Id`) | "NFS" + Cód.Mun.(7) + Amb.Ger.(1) + Tipo Inscr.(1) + Inscrição(14) + nNFSe(13) + AnoMes Emis.(4) + **Cód.Num.(9)** + DV(1) | "NFS" + Cód.Mun.(7) + Amb.Ger.(1) + Tipo Inscr.(1) + Inscrição(14) + nNFSe(13) + AnoMes Emis.(4) + **Série da DPS(5) + Cód.AlfaNum.(4)** + DV(1). No XSD-102, `TSChaveNFSe` = `[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]` (alfanumérica; v1.01 = `[0-9]{50}`) |

**XSD v1.02 e vigência**
- Existe XSD novo: `esquemas-xsd-v1.02-20261208.zip` (`DPS_v1.02.xsd`, `NFSe_v1.02.xsd`, `TVerNFSe` = `1\.02`).
  `TCSubstituicao`, `TSCodJustSubst`, `TSMotivo` e `TStat` são **iguais** aos da v1.01, e `subst` continua depois de
  `cLocEmi`. Mas `infDPS` v1.02 ganhou **`finNFSe` obrigatório** (antes de `chNFSeRej`; o XSD só aceita `0`) e
  **`indDest` obrigatório** + `dest?` (depois de `toma`), além de `TSChaveNFSe` e `TSCNPJ` alfanuméricos.
- O Anexo I v1.02 **não traz data de vigência** própria. A página "Documentação Atual" (atualizada em 10/12/2026)
  diz, literal: "Atualmente, encontram-se em operação, de forma paralela, dois endpoints de Produção para emissão
  pela Sefin Nacional e compartilhamento com o ADN: versões 1.01 (NT004+NT007) e 1.02 (NT009) do layout. Apenas os
  itens relacionados na primeira tabela abaixo possuem versões específicas para cada ambiente, sendo os demais
  componentes comuns a ambos." Ambiente 1 = Sefin Nacional v1.01 (`https://sefin.nfse.gov.br/SefinNacional`),
  Ambiente 2 = Sefin Nacional v1.02 (`https://sefin.nfse.gov.br/v2`). Na página de APIs, Produção restrita tem um
  só endereço (`https://sefin.producaorestrita.nfse.gov.br/API/SefinNacional`), sem dizer a versão.
- **Interpretação:** a v1.02 **já está em Produção, em paralelo** (não substitui a v1.01, que continua aceita no
  endpoint antigo). O app com XSD v1.01 no endpoint `/SefinNacional` segue válido. Não achei data de desligamento da
  v1.01; o `E1260` ("O prazo de aceitação da versão do leiaute do DF-e expirou.") indica que um dia haverá. A
  substituição em si não depende da v1.02: as regras que se aplicam ao caso do dono são as mesmas. Só muda o código
  de erro (E0061 → E0063), que o app deve reconhecer pelos dois nomes.
- Nota sobre o `AGENTS.md`: a frase "NT 009 … em Produção restrita desde 20/10/2026, ainda não em Produção" está
  **desatualizada**, segundo a página de 10/12/2026.

---

## 6. Campos da NFS-e que informam situação/substituição

**`cStat`** (literal, A1-101 e A1-102 linha 18): "Código de Situações da NFS-e: 100 - NFS-e Gerada; 102 - NFS-e de
Decisão Judicial ou Administrativa; 103 - NFS-e Avulsa; 107 - NFS-e MEI;". XSD (`TStat`, v1.01 e v1.02): enumeração
`100`, `102`, `103`, `107`, documentação "100 - NFS-e Gerada; 102 - NFS-e de Decisão Judicial; 103 - NFS-e Avulsa;
107 - NFS-e MEI;". No XSD `cStat` é obrigatório em `infNFSe` (`<xs:element name="cStat" type="TStat">`, "Código do
Status da mensagem").

**Interpretação**
- **Não existe `cStat` 101** nem `cStat` de "cancelada"/"substituída" no leiaute 1.01/1.02: o XSD rejeitaria. A NFS-e é
  imutável. Cancelamento e substituição ficam só nos **eventos** (e101101, e105102), e a nota substituta sai com
  `cStat` normal (100, ou 107 se MEI), presumivelmente.
- A substituta **traz a referência à substituída** dentro da DPS embutida: `NFSe/infNFSe/DPS/infDPS/subst/chSubstda`
  (+ `cMotivo`, `xMotivo?`). `infNFSe` não tem nenhum campo próprio de substituição. A substituída **não** tem
  referência à substituta no XML dela: o vínculo inverso está no evento e105102 (`chSubstituta`).
- Para o Histórico: "substituída" = existe evento e105102 na nota (ou a nota foi usada como `chSubstda` numa
  emissão do próprio app); "cancelada" = evento e101101 (ou 105104/305101); "substituta" = o XML tem `subst`.

---

## 7. NT 008 (DANFSe), v1.03 de 02/12/2026

Comparei com a v1.02 (14/07/2026): os itens abaixo são iguais nas duas. Só muda o número da nota de rodapé
("Nota 7" na v1.02, "Nota 8" na v1.03).

### Literal

**2.5.1 Cancelamento da NFS-e** (p. 25):
> Quando do cancelamento da NFS-e, deverá constar no DANFSe marca d'água com a descrição "CANCELADA".
> A marca d'água será disposta na diagonal, impressa em formato normal, com tamanho mínimo de cinquenta (50) pontos, fonte Arial e em cinza (K35), conforme modelo abaixo:

**2.5.2 Substituição da NFS-e** (p. 25):
> Quando da substituição da NFS-e, deverá constar no DANFSe marca d'água com a descrição "SUBSTITUÍDA".
> A marca d'água será disposta na diagonal, impressa em formato normal, com tamanho mínimo de cinquenta (50) pontos, fonte Arial e em cinza (K35), conforme modelo abaixo:

(O modelo, conferido na imagem da página, mostra a palavra uma vez, **subindo da esquerda para a direita** (~60°),
sobre o corpo da página, por cima do conteúdo, em cinza claro.)

**Campo "Situação da NFS-e"** (tabela 2.4.5): `SITUAÇÃO DA NFS-E | NFSe/infNFSe/ | cStat | 0,67 | 5,09 | 5,41 | 3,65 | 40`
> Utilizar a descrição das opções previstas no leiaute. Preencher com reticências (...), caso a descrição supere 37 caracteres. Ex.: NFS-e de Decisão Judicial ou Administ...

**Informações complementares** (tabela 2.4.5, campo de 2000 posições; composição `xInfComp + chSubstda + docRef + …`):
> União de todos os campos de informações complementares. As informações devem ser descritas e dispostas na seguinte ordem: Inf. Cont.:; NFS-e Subst.: (Nota 8); Doc. Ref.:; Inf. Obra: (Nota 9); Inf. Imóvel: (Nota 10); Insc. Imob.: (Nota 9 e Nota 10); Cod. Evt.: (Nota 11); Doc. Tec.:; Núm. Ped.:; Item Ped.:; Inf. A. T. Mun.:; Obrigatoriamente, deve-se constar a informação de Totais Aproximados dos Tributos (Nota 12).

> 8. Em caso de substituição da NFS-e, deve-se informar, no campo de informações complementares, a chave de acesso da NFS-e substituída, conforme campo "chSubstda", do leiaute da DPS/NFS-e. Esta informação deverá ser disposta da seguinte forma: NFS-e Subst.: + chave de acesso da NFS-e substituída.

DANFSe Especial (3.5): "As especificações para o DANFSe Especial quanto ao cancelamento da NFS-e, substituição da NFS-e
e as limitações da impressora observarão o disposto no item 2.5 dessa nota técnica."

### Interpretação: o que cada nota deve mostrar

| Nota | Marca d'água | "Situação da NFS-e" | Informações complementares |
|---|---|---|---|
| Normal | nenhuma | descrição do `cStat` | — |
| **Cancelada** (e101101 e similares) | **"CANCELADA"**, diagonal, ≥ 50 pt, Arial (Helvetica serve), cinza K35 | descrição do `cStat` (não muda) | — |
| **Substituída** (tem e105102) | **"SUBSTITUÍDA"**, idem | descrição do `cStat` | — |
| **Substituta** (tem `subst` na DPS) | nenhuma | descrição do `cStat` | **`NFS-e Subst.: <chSubstda>`**, logo depois de `Inf. Cont.:` |

- A NT **não proíbe** gerar o DANFSe de nota cancelada: manda gerar **com a marca d'água**. Portanto o DANFSe
  continua disponível, marcado.
- A NT não diz se a substituída leva "CANCELADA" + "SUBSTITUÍDA". Como são itens separados e o evento é
  "Cancelamento por Substituição", o natural é **só "SUBSTITUÍDA"**.
- Situação vem de evento, não do XML da nota. Logo o DANFSe só pode ser gerado corretamente com o estado conhecido
  (eventos consultados/sincronizados).

### Comparação com `src/easy_nfse/danfse.py` (estado atual)

| Linha(s) | Hoje | O que falta / está errado |
|---|---|---|
| 48–49 | `SITUACAO = {"100": "NFS-e Gerada", "101": "NFS-e de Substituição Gerada", "102": "NFS-e de Decisão Judicial", "103": "NFS-e Avulsa"}` | `101` **não existe** no leiaute nem no XSD 1.01/1.02 (sobra de versão antiga; não faz mal, mas não identifica substituta). Falta **`107` "NFS-e MEI"** (cai em `_d(cStat)` e imprime "107"). O texto de `102` no leiaute é "NFS-e de Decisão Judicial ou Administrativa", que a NT manda truncar em 37 caracteres + "..." → `NFS-e de Decisão Judicial ou Administ...` (o próprio exemplo da NT) |
| 236 `def gerar(nfse_xml: bytes)` | só recebe o XML | Não há como informar "cancelada"/"substituída" (estado vem de eventos). Precisa de um parâmetro (ex.: situação/eventos) |
| 245–268 | trata só `tpAmb=2` ("NFS-e SEM VALIDADE JURÍDICA") | Nenhuma **marca d'água** "CANCELADA"/"SUBSTITUÍDA" (diagonal, ≥ 50 pt, cinza K35 ≈ 35% de preto). Ela deve ser desenhada por cima do conteúdo, antes do `showPage()` (linha 472) |
| 294 | `SITUAÇÃO DA NFS-e` = `SITUACAO.get(cStat)` | Correto pela NT (continua sendo o `cStat`). Só ajustar o dicionário e o truncamento em 37 + "..." |
| 440–462 | `info` = `xInfComp`, `xOutInf`, comExt, totais | Falta **`NFS-e Subst.: <chSubstda>`** quando `DPS/infDPS/subst` existir, **na 2ª posição** (depois de `Inf. Cont.:`). Detalhe: a NT pede o prefixo `Inf. Cont.:` antes de `xInfComp`; hoje ele vai sem prefixo |
| `app.py` 827 e 898–900 | o PDF é gravado em `danfse.pdf` na emissão e reaproveitado se existir | Depois de cancelar/substituir, o `danfse.pdf` em cache **fica sem a marca**: precisa ser regerado (ou invalidado) quando a situação mudar |

---

## Dúvidas não resolvidas

1. **E0056 com `cNaoNIF`**: o município pode impedir a substituição de nota "sem NI do tomador". Não há definição se
   `cNaoNIF` conta como identificação. Se BH ligou o parâmetro, as notas de exportação do dono (cNaoNIF=1) não
   poderão ser substituídas. Só se descobre testando: a parametrização de Produção restrita pode diferir.
2. **E0058 "não emitente"**: termo não definido no Anexo I; inferido como tomador/intermediário (com tpEmit=1). Não
   se sabe se incluir um tomador onde não havia, ou trocar `cNaoNIF` por NIF, conta como "alteração".
3. **E0062**: a regra omite `cTribMun`, a mensagem inclui. Tratar como travado por segurança.
4. **Matriz de eventos × E0070/E0072**: o Anexo II marca **V** (permite) o cancelamento por substituição após
   confirmação (prestador/tomador/intermediário/tácita), mas o Anexo I rejeita a DPS substituta nesses casos
   (E0070/E0072). Como a DPS é validada antes de o evento ser gerado, valem E0070/E0072.
5. **Código de erro ao tentar substituir uma nota já substituída**: provavelmente E0046 (a nota está "cancelada" por
   substituição), mas não há regra explícita com "substituída".
6. **Prazo de substituição em cadeia** (substituir a substituta): não se sabe se o prazo de E0050 conta da
   substituta ou da original. O prazo de BH é desconhecido (máximo parametrizável: 2 anos).
7. **`cStat` da substituta**: pelo XSD só pode ser 100/102/103/107. O app tem "101" no dicionário (talvez de versão
   antiga ou de outro documento). Não verifiquei uma substituta real.
8. **Versão do leiaute em Produção restrita**: a página de APIs lista um só endpoint de Produção restrita, sem dizer
   se é v1.01 ou v1.02. Se for só v1.02, os testes de substituição do app (XSD v1.01) podem ser rejeitados por
   esquema (E1235/E1260). Vale confirmar antes de testar.
9. **Marca d'água dupla**: a NT não diz se a substituída leva também "CANCELADA". Assumi só "SUBSTITUÍDA".
