# AGENTS.md — easy-nfse

Instruções para agentes de código (Claude Code e outros) que trabalham neste repositório.
Leia tudo antes de alterar código. Atualize este arquivo quando aprender algo que o próximo agente precisa saber.

## O que é

App **local, de um único usuário**, para emitir **NFS-e do padrão nacional** (Sefin Nacional / nfse.gov.br)
a partir de uma nota anterior. O usuário importa o PDF (DANFSe) ou o XML de uma nota já emitida, o app cria um
**template**, e cada nova emissão pede só **data de competência + valor** (e o valor em moeda estrangeira, na exportação).

Caso de uso real do dono: ME/EPP de Belo Horizonte, que **exporta serviço** (TI) para tomador nos EUA,
com cNaoNIF = 1, NBS obrigatório, comExt em USD e conversão pela PTAX.

## Stack e comandos

- Python 3.13 com **uv**, FastAPI, Jinja2, **htmx**, **Tailwind v4 (browser build)**, lxml, cryptography, pdfplumber, reportlab, httpx.
- Front sem build: `static/vendor/` tem htmx, Tailwind e os ícones Tabler usados (`tabler-icons/`) versionados. Não adicione npm nem bundler.

```bash
uv run easy-nfse                     # sobe em http://127.0.0.1:8000 e abre o navegador
EASY_NFSE_NO_BROWSER=1 EASY_NFSE_PORT=8765 EASY_NFSE_DATA=/tmp/x uv run easy-nfse   # servidor de teste isolado
uv run pytest -q                     # testes (assinatura verificada com libxmlsec1 via pacote xmlsec)
EASY_NFSE_SAMPLES=pasta/com/pdfs uv run pytest -q   # inclui leitura de PDFs reais (não versionados)
```

Variáveis de ambiente: `EASY_NFSE_DATA` (pasta de dados), `EASY_NFSE_CERT_SENHA`, `EASY_NFSE_HOST`, `EASY_NFSE_PORT`, `EASY_NFSE_NO_BROWSER`,
`EASY_NFSE_SEM_ATUALIZACAO` (não consulta releases; os testes ligam no `conftest.py`), `EASY_NFSE_UPDATE_URL` (URL da "última release", para testar com um servidor falso),
`EASY_NFSE_LEIAUTE_PRODUCAO=1.01` (**modo de emergência**: emite em Produção no leiaute 1.01; só para competências de
2026, se a `/v2` falhar; sai no primeiro PR depois de 01/01/2027).

## Mapa do código (`src/easy_nfse/`)

| Arquivo | Responsabilidade |
|---|---|
| `app.py` | Rotas FastAPI, fluxo importar → editar → revisar → emitir, cadastros, histórico, configurações, `/cotacao`, `/danfse` |
| `models.py` | Pydantic: `Prestador` (com `certificado_id`) e `Tomador` (cadastros), `Template` (`prestador_id`, `tomador_id`, serviço, tributação, `com_ext`), `Config` (com a lista `certificados`), `CertificadoSalvo`, `Emissao` |
| `dps.py` | `validar_prestador`, `validar_tomador`, `validar_template`, `montar` (DPS 1.02; 1.01 só no modo de emergência) e validação XSD por versão. **Regras de negócio da Sefin ficam aqui** |
| `certificado.py` | Leitura do .pfx, CNPJ/CPF pelas OIDs ICP-Brasil, **XMLDSig feito à mão**, contexto mTLS |
| `sefin.py` | Cliente da API (`POST /nfse`, `GET /nfse/{chave}`, `GET /dps/{id}`, `POST /nfse/{chave}/eventos`, `GET /nfse/{chave}/eventos/{tipo}/{seq}`), parse de erros, `decodificar_xml_b64` |
| `eventos.py` | Pedido de registro de evento (cancelamento 101101, análise fiscal 101103), leitura de eventos, situação da nota e o que ela admite (cancelar, analisar, substituir), textos das rejeições |
| `adn.py` | Cliente do ADN Contribuintes: distribuição por NSU (`/DFe/{NSU}`), eventos de uma nota (`/NFSe/{chave}/Eventos`), `PrimeiroNSU` |
| `sincronizacao.py` | Sincronização com o ADN por NSU (F4): laço por lotes, notas emitidas fora do app (`origem="adn"`) e eventos das notas conhecidas; uma execução por vez, em thread |
| `danfse.py` | Gera o PDF **DANFSe v2.1** (NT 008 v1.03) a partir do XML da NFS-e dos dois leiautes (reportlab) |
| `importers/` | `nfse_xml.py` (fiel), `danfse_pdf.py` (heurístico: grade v1/v2 + lista da Consulta Pública), `__init__.py` (campos → Template, ligando aos cadastros) |
| `dominios.py` | Países ISO2 (`paises.json`, do Anexo A oficial), moedas BACEN, enums lidos do XSD |
| `estatisticas.py` | Resumo do Histórico por período (este ano, último mês, 6 meses, personalizado): soma só notas de Produção, pela competência, com barras por dia/mês e comparação com o período anterior |
| `ibge.py`, `ptax.py` | Códigos IBGE (API do IBGE, cache em `data/cache`) e cotação PTAX (BCB) |
| `storage.py` | JSON em `data/`: `config.json`, `templates/*.json`, `prestadores/*.json`, `tomadores/*.json`, `emissoes/` + `emissoes.jsonl`, `certificados/<id>.pfx`; chave única e migração dos cadastros |
| `xsd/` | XSDs oficiais por versão: `xsd/1.01/` (com um patch, ver abaixo) e `xsd/1.02/` (sem alteração). Nunca numa pasta só: `CNC_v1.00.xsd` e `xmldsig-core-schema.xsd` têm o mesmo nome e conteúdo diferente |
| `atualizacao.py` | Atualização do app empacotado: checa a release mais recente (6 h), baixa o pacote da plataforma, confere o SHA-256 (`digest` da API do GitHub) e instala por troca de pastas |
| `desktop.py` | Modo desktop: servidor em thread + janela pywebview, porta fixa 47318 (segunda instância só mostra a primeira), logs em `<dados>/logs/` |
| `packaging/` | `easy-nfse.spec` (PyInstaller), `launcher.py` e ícones `.icns`/`.ico` |
| `templates/`, `static/` | Jinja + htmx + Tailwind; `app.js` com comportamentos pequenos (dropzone, condicionais, PTAX, tema, diálogo de cadastro) |
| Páginas | `/` home (boas-vindas sem templates; com templates: busca/filtro + cards de emissão (até 3 linhas, depois rola), cada um com o estado do seu certificado + últimas emissões), `/templates` (importador + lista de templates), `/templates/{id}` (emissão, com troca do prestador/tomador só para a nota), `/templates/{id}/editar`, `/cadastros/{prestadores|tomadores}` (lista, `/novo`, `/{id}`; `?dialogo=1` devolve o formulário para o diálogo), `/historico`, `/configuracoes` (Emissão global no topo; abaixo, adicionar certificado + busca/filtro + lista com a numeração da DPS de cada CNPJ) |
| Blocos reutilizáveis | `templates/_importador.html`, `_checklist.html`, `_template_linha.html`, `_emissoes.html`, `_macros.html`, `_prestador_campos.html`, `_tomador_campos.html`, `partials/resumo_cadastro.html` |

## Regras que NÃO podem ser quebradas

### Segurança e dados
- `data/` contém **certificado A1, senha, notas fiscais e dados de clientes**. Nunca versione, nunca imprima em logs,
  nunca envie a serviços externos. Testes e servidores de teste usam `EASY_NFSE_DATA` apontando para uma pasta temporária.
- O servidor escuta só em `127.0.0.1`. Não mude o padrão.
- **Nunca emita nota em Produção (`tpAmb=1`) em testes ou automações.** Ambiente padrão é Produção restrita (`2`).
  Emissão em produção é irreversível (só cancelamento/substituição).

### Certificados (vários, um por prestador)
- Biblioteca em Configurações: cada `.pfx` fica em `data/certificados/<id>.pfx` e a senha em `config.certificados[]`.
  Reenviar o mesmo certificado (mesma `impressao` SHA-256) substitui o registro em vez de duplicar.
- Titular, documento e validade são **guardados no `config.json` ao salvar**: as páginas usam esses dados e o `.pfx` só
  é decifrado para assinar/conectar (`app.abrir_certificado`). Decifrar todos a cada página custava ~36 ms por
  certificado. Registros sem esses dados (antigos/migrados) são abertos uma vez por `info_certificados` e completados.
- O **prestador** usa `certificado_id` se escolhido no cadastro; senão (**automático**) o certificado do CNPJ/CPF dele,
  preferindo o não vencido de validade mais longa (renovar = adicionar o novo, sem mexer nos cadastros).
  Lógica em `app.certificado_do_prestador` / `app.problema_certificado`; a Sefin exige o certificado do emitente (E0718).
- Remover um certificado volta ao automático os prestadores que o tinham escolhido.
- `data/certificado.pfx` + `config.certificado_senha` (até a 0.2.x) são migrados sozinhos em `storage.load_config`.
- `EASY_NFSE_CERT_SENHA` agora é só **fallback** para certificado salvo sem senha (antes sobrepunha a senha salva).
- Importar pela chave tenta todos os certificados válidos, primeiro os cujo documento aparece na chave.

### Cadastros de prestadores e tomadores
- Desde a 0.5 o template **aponta** para os cadastros (`prestador_id`, `tomador_id`; vazio = sem tomador). `storage`
  preenche `t.prestador`/`t.tomador` ao carregar (`resolver`); esses campos têm `exclude=True` e nunca vão no JSON do
  template, então `dps.py` e as telas continuam lendo `t.prestador`/`t.tomador`.
- **Chave única**: prestador = tipo + CNPJ/CPF; tomador = CPF/CNPJ, NIF ou, no exterior sem NIF, nome + país
  (`storage.chave_*`). Importar uma nota liga ao cadastro existente **sem sobrescrevê-lo** e avisa as diferenças
  (`storage.vincular_*`); só cria se não houver. As rotas recusam cadastro sem chave ou repetido.
- O **documento do prestador não muda** depois de gravado (numeração e certificado dependem dele): para outro, crie
  um cadastro novo. Excluir cadastro usado por template é bloqueado.
- Editar um cadastro vale para todos os templates dele; a rota mostra os templates que ficaram com pendência.
- Na **emissão** o usuário pode trocar o prestador/tomador só para aquela nota (`app._para_emissao`): o template não
  muda. "Sem tomador" na emissão é `tomador_id=sem` — o FastAPI trata campo de formulário vazio como ausente
  (`Form(None)` vira `None`, isto é, "o do template"). `Emissao` guarda os ids usados.
- Cadastros → Emitir leva a `/?prestador_id=` ou `/?tomador_id=`: a home avisa e os cards levam o cadastro para a emissão.
- **Migração** (`storage.migrar_cadastros`): templates no formato até a 0.4 (sem `prestador_id`) são convertidos ao
  serem lidos; o mais recente define o cadastro quando há divergência, o certificado escolhido vai para o prestador e
  os JSON originais ficam em `data/backup/templates-0.4/`. Pode rodar de novo sem duplicar.
- Diálogo de cadastro (`#cadastro` em `base.html`, `partials/cadastro_dialogo.html`): ao salvar, a rota responde **204 +
  `HX-Trigger: cadastro-salvo`** e o `app.js` atualiza o select (o `change` atualiza o resumo ou recarrega a emissão).
  Condição pela opção escolhida: `data-show-if="tomador_id@tipo:NIF"` lê o `data-tipo` da opção.
- Na emissão, a troca de cadastro recarrega a página levando o que já foi digitado por `hx-vals="js:...valoresDaEmissao()"`:
  com `hx-include` o htmx valida os campos obrigatórios ainda vazios e **cancela** a requisição sem avisar.

### Numeração da DPS
- O `nDPS` **só avança quando a Sefin aceita** a nota. Reenviar o mesmo número é seguro: duplicata → **E0014**, e o app
  consulta `GET /dps/{id}` e mostra a nota existente. Não "auto-incremente e tente de novo" (geraria nota duplicada).
- Série padrão `1`: faixa de aplicativo próprio é **1–49999** (Emissor Web usa 70000–79999; antigo usava 900).
- Id da DPS: `"DPS" + cMun(7) + tpInsc(1: CPF, 2: CNPJ) + inscrição(14) + série(5) + nDPS(15)` = 45 caracteres
  (no 1.02 a inscrição pode ser CNPJ alfanumérico). `GET /dps/{id}` na Sefin nova aceita só os 42 caracteres sem `DPS`
  (400/E2400 com o prefixo): o cliente tenta os 42 e depois o Id completo.
- A numeração é **uma só para os dois leiautes**. Como não há fonte sobre E0014 entre `/SefinNacional` e `/v2`, a
  revisão leva a versão (a emissão recusa se ela mudou) e, ao emitir numa versão diferente da última emissão daquela
  numeração, o app consulta antes a DPS na base da versão anterior (`app._dps_em_outra_versao`).

### Leiaute e regras da Sefin (Anexo I — ver `dps.py`)
- `tpEmit=1`: **não enviar** `prest/xNome` nem `prest/end` (E0121).
- ME/EPP (`opSimpNac=3`): exige `regApTribSN`; **não pode** `indTotTrib` (E0712) → enviar `pTotTribSN`.
- `pAliq`: só em cenários específicos (E0617/E0619/…); por padrão **vazio** (alíquota parametrizada pelo município).
- Exportação (`tribISSQN=3`): sem retenção e sem `pAliq`; `regEspTrib=0` (E0172); **NBS obrigatório** (E0318);
  **comExt obrigatório** (E0330); valores "0/00 – Desconhecido" são rejeitados. O valor em moeda estrangeira é pedido
  **a cada emissão** (PTAX, Histórico), mas **só vai na nota no 1.01** (`vServMoeda`): o 1.02 não tem esse campo.
  No 1.02, `nDI`/`nRE` viram `nDUIMP` (15)/`nDUE` (14).
- **IBS/CBS** (`Template.ibscbs`, `dps.envia_ibscbs`/`classificacao_ibscbs`): perfil automático pela tributação do
  ISSQN ou escolhido no template (exportação CST 410 / 410004, confirmado pelo dono; integral CST 000 / 000001 com
  `cIndOp`; manual). O grupo vai na nota: nunca antes da competência 01/2026 (E0850); na exportação, sempre (MEI só a
  partir da obrigação); nos demais casos, só a partir da obrigação do Ato Conjunto RFB/CGIBS 7/2026 (Simples:
  01/2027, ou 03/2027 nos subitens 1.03, 1.05 e 1.09; Não Optante: 10/2026). Com `cIndOp` no endereço do adquirente
  (100301, 100501), o tomador precisa de CPF/CNPJ e endereço no Brasil (E0239). O app não gera `gIBSCBS`.
- `cPaisResult`: obrigatório na exportação **prestada no Brasil** para tomador no exterior (E0590); **proibido** se a
  prestação for no exterior (E0591).
- Tomador do exterior: `NIF` **ou** `cNaoNIF` (1/2; nunca 0), `end/endExt` (cPais ≠ BR, cEndPost, xCidade, xEstProvReg);
  `nro`/`xBairro` são obrigatórios no XSD → app envia `S/N` e `-` se vazios.
- `dCompet` ≤ data de `dhEmi` (E0015); `dhEmi` é enviado com 1 min de margem (E0008).
- No DANFSe, o NIF impresso como `1`/`2` significa **cNaoNIF**, não um NIF.

## Identidade visual ("Mata, mostarda e papel")

- Especificação em `docs/design/README.md`, plano de implantação em etapas em `docs/design/plano.md`, telas de
  referência em `docs/design/telas/` (fontes HTML em `docs/design/conceitos/`, regerar com `renderizar.py --png`).
  Implantada (etapas 0 a 8). O ícone (`static/logo.svg`, `favicon.svg`, PNGs e `packaging/icons/`) é gerado por
  `uv run --with fonttools --with brotli --with playwright --with pillow python scripts/icone.py`: não edite à mão.
- **Sem as paletas do Tailwind**: todas as telas usam as cores da identidade. `slate`, `indigo`, `amber`, `emerald`,
  `rose`, `sky` etc. voltaram às cores padrão do Tailwind e não combinam com nada: não use. Use as cores por variável
  (abaixo), que mudam com o tema, ou as fixas da identidade (`text-mostarda`, `bg-mata-2`, `text-papel`…).
- Utilitários: `btn-primary` (mostarda, um por área de decisão), `btn-ghost` (vidro), `btn-perigo` (barro, só para
  confirmar ação destrutiva), `card`/`vidro` (vidro fosco; em
  `<a>`/`<button>` ou com `.toque`, o hover acende a borda), `dialogo` (todo `<dialog>`), `input`, `label`, `hint`.
- **Cores por variável como classes**: `text-texto`, `text-texto-2`, `text-rotulo`, `text-apagado`, `bg-vidro`,
  `border-borda`, `text-acento` (mostarda legível no tema), `text-perigo`, `text-sucesso` (e `/10`, `/40`…). Mudam
  com o tema e **dentro da folha de papel**, então dispensam `dark:`.
- **Folha de papel** (`papel`, na emissão): redefine as variáveis de tema (texto, rótulos, campos, vidro, estados) para
  tinta sobre papel nos dois temas. Tudo que o htmx põe no `#painel` (revisão, sucesso, erro, DPS já usada) precisa
  usar essas classes, nunca `slate`/`dark:`, senão fica claro sobre claro no tema escuro. O carimbo do ambiente fica
  fora do `#painel` (sobrevive às trocas); aviso que abre a folha recebe margem para não passar por baixo dele.
- Fontes locais em `static/vendor/fonts` (`uv run python scripts/fontes.py`), nunca do Google Fonts: o app roda sem
  internet. Dados fictícios para conferir telas: `EASY_NFSE_DATA=/tmp/x uv run python scripts/dados_demo.py`.
- Tela nova ou alterada segue a especificação: fundo verde-floresta com grão, painéis em vidro fosco, mostarda só na
  ação principal e na marca, a nota em emissão como folha de papel. Nada de `slate`/`indigo`/`emerald` em telas novas.
- Fontes: **Bricolage Grotesque** em títulos, valores e marca; **Public Sans** no resto. A marca é o lettering
  `easyNFSe` (sem símbolo) com o ponto quadrado mostarda.
- Movimento: troca de página por View Transitions (CSS em `base.html`; o realce do menu desliza entre os itens pelo
  `view-transition-name: realce`), uma entrada por página (não em trocas htmx), hover dos
  cards acende só a borda, tudo desligado com `prefers-reduced-motion`.
- Os conceitos são HTML/CSS puros para referência de valores; na implementação os valores viram tokens e `@utility`
  do Tailwind em `base.html`.

### Eventos da NFS-e (`docs/eventos/plano.md`, #28)
- **A NFS-e é imutável**: o `cStat` não muda com cancelamento ou substituição. A situação **sempre** sai dos eventos,
  guardados em `data/eventos.json` (índice por chave) e `<pasta da nota>/eventos/<Id>.xml`. Nunca grave "situação"
  como campo editável.
- **A Sefin não lista eventos**: só existe `GET /nfse/{chave}/eventos/{tipo}/{seq}`. Para listar os de uma nota, use o
  ADN (`/NFSe/{chave}/Eventos`); a Sefin é o plano B, consultando tipo a tipo.
- Evento de uma nota usa **o ambiente e a versão da nota**, nunca os da configuração (na Produção restrita o pedido é
  sempre 1.02). O certificado é o do documento da chave (`util.documento_da_chave`); raiz de CNPJ só como reserva.
- O pedido (`eventos.montar_pedido`) é validado no XSD antes de assinar e assinado com `Certificado.assinar` (Signature
  irmã de `infPedReg`). Qualquer mudança precisa passar no teste com `xmlsec` de `tests/test_eventos.py`.
- `emissoes.jsonl` continua só de acréscimo: campos novos de `Emissao` sempre com default. A ordem do arquivo não é a
  das notas (a sincronização acrescenta notas antigas): `storage.list_emissoes` ordena pela data de emissão (mais
  recente primeiro), e `find_emissao` usa a ordem do arquivo (chave repetida: vale a linha gravada por último).
- **Config gravado por thread**: o NSU do ADN é gravado em segundo plano. Toda gravação de config passa por
  `storage.atualizar_config(fn)` (carrega, aplica e grava sob `storage._trava`); nunca `load_config` → operação demorada →
  `save_config`, que apagaria o que a outra thread gravou.
- Rotas criam clientes por `app.criar_sefin` / `app.criar_adn`; nos testes, troque essas funções ou use
  `transport=httpx.MockTransport` (`tests/fakes.py` tem XML e respostas sintéticas). Nenhum teste usa rede.
- **Liberação em Produção por operação** (`eventos.LIBERADOS_EM_PRODUCAO`): cada operação só vale para notas de
  Produção restrita até o dono conferi-la lá. Liberados: cancelamento (`101101`, conferido em 14/12/2026) e
  substituição (`substituicao`, liberada pelo dono em 14/12/2026). Travada: análise fiscal (`101103`). Libere uma
  operação só quando o dono pedir, num commit próprio. O primeiro cancelamento real de nota 1.01 (pedido 1.01 na `/SefinNacional`) ainda confirma a D3.
- **Situação na tela** (F1): `app.atualizar_eventos` consulta o ADN e, se ele falhar (ou não tiver nada numa nota de
  menos de 30 dias), a Sefin tipo a tipo (`app.PLANO_B`). As páginas usam `app.situacoes()` (uma leitura do índice,
  sem rede nem `.pfx`) e a macro `selo_situacao` (`_macros.html`). Estatísticas tiram canceladas e substituídas da
  soma, inclusive do período anterior. O diálogo `#nota` (`base.html`, `partials/nota_detalhes.html`) abre por
  `data-abrir-nota="<chave>"`; a rota de atualizar responde `HX-Trigger: nota-atualizada`, que recarrega a lista.
- As rotas `/emissoes/{chave}/detalhes`, `/emissoes/{chave}/eventos/...` ficam **antes** de
  `/emissoes/{chave}/{arquivo}`, que casa com qualquer nome e responderia 404.
- **DANFSe** de nota cancelada ou substituída leva a marca d'água da NT 008 (`danfse.gerar(xml, situacao=...)`); o
  `danfse.pdf` guardado é apagado quando os eventos mudam (`storage.invalidar_danfse`) e refeito no próximo download.
  A substituta traz "NFS-e Subst.: <chave>" depois de "Inf. Cont.:". O texto girado não sai inteiro no
  `extract_text` do pdfplumber: nos testes, junte `page.chars`.
- **Cancelamento e análise fiscal** (F2): `GET/POST /emissoes/{chave}/cancelar?tipo=101101|101103` troca o conteúdo
  do diálogo `#nota`; o GET atualiza os eventos antes se a última consulta tem mais de 10 min (R-CAN-3). A permissão é
  `app.permissao_evento` (D8 + matriz do Anexo II) e é conferida **de novo na rota**, não só no botão. O envio
  (`app.registrar_evento_da_nota`) guarda o pedido `PRE….xml` ao lado dos eventos e nunca reenvia às cegas: sem
  resposta (timeout) ou com E0840/E0848/E0802, consulta `GET …/eventos/<tipo>/1` e, achando o evento do mesmo tipo,
  trata como sucesso (R-CAN-6); a decisão nunca sai do texto da rejeição. Aceito sem XML legível vira evento
  provisório. O contador da descrição (`[data-motivo]` no `app.js`) repete a normalização de
  `eventos.normalizar_motivo`: mudou uma, mude a outra.
- **Substituição** (F3): é uma **DPS nova** (numeração normal) com o grupo `subst` entre `cLocEmi` e `prest`; a Sefin
  gera o 105102 na original. "Substituir" no diálogo leva a `/templates/{id}?substituir=<chave>` (o template que emitiu
  a nota; sem ele, o app oferece criar um a partir do XML). Os campos que a Sefin não deixa mudar dependem da opção
  do Simples (`dps.travas_substituicao`, E0059–E0064): para ME/EPP, **competência, valor e tomador identificado ficam
  travados** (corrigir valor = cancelar e emitir outra). `dps.validar_substituicao` revalida no servidor em `revisar` e
  `emitir`; `cNaoNIF` não conta como tomador identificado. No sucesso: `Emissao.chave_substituida`, 105102
  provisório na original e busca do evento real em segundo plano (`app._em_segundo_plano`, trocado nos testes).
  E0014 de uma substituta cuja resposta se perdeu registra a nota (se ela traz `chSubstda` da original). Bloqueada no
  modo de emergência 1.01. Em Produção, liberada em 14/12/2026 (`LIBERADOS_EM_PRODUCAO`). A primeira substituição
  real de nota 1.01 confirma se a `/v2` aceita (E0044/E0065 → "cancele e emita outra", R-SUB-10).
- **Sincronização pelo ADN** (F4, `sincronizacao.py`, seção "Ambiente Nacional" em Configurações): por (ambiente,
  documento do certificado), sob demanda. O NSU do caminho é **exclusive**: a próxima chamada usa o maior NSU recebido,
  sem +1, gravado (`Config.adn_nsu`, por `atualizar_config`) só **depois** de processar o lote. Na primeira vez o
  usuário escolhe "desde o início" (NSU 0) ou uma data (`PrimeiroNSU - 1`; sem documento em 31 dias, não sincroniza
  em vez de cair para 0). Notas do próprio documento viram `Emissao(origem="adn")` (`nfse_xml.emissao_de_nfse`, sem
  criar cadastro; "Emitida fora do app" no Histórico); notas em que ele é tomador, DPS, pedidos e CNC são ignorados,
  mas o NSU avança. `sincronizacao` não importa `app`: a rota passa o cliente e roda em `app._em_segundo_plano`
  (os testes trocam por execução imediata). Sincronização automática periódica ficou para depois.
## Armadilhas técnicas já resolvidas (não "conserte" de volta)

- **XSD oficial com `^...$` nos patterns**: em XSD isso é literal. Removido na cópia local
  (`xsd/1.01/tiposSimples_v1.01.xsd`). Se atualizar os XSDs 1.01, reaplique:
  `sed -E 's/pattern value="\^([^"]*)\$"/pattern value="\1"/'`. Os XSDs 1.02 não têm o problema.
- **C14N do lxml em subárvore** (`etree.tostring(sub, method="c14n")`) emite `xmlns=""` espúrios com libxml2 2.14
  → assinatura inválida (E0714). Use `certificado.c14n()` (canonicaliza uma cópia isolada).
- **signxml** não serve: no modo sem prefixo cria elementos fora do namespace ds. A assinatura é feita à mão em
  `Certificado.assinar` (enveloped, RSA-SHA256, C14N 1.0, `Signature` sem prefixo, irmã de `infDPS`).
  Qualquer mudança na assinatura **precisa** passar no teste com `xmlsec` (`test_assinatura_valida_com_xmlsec`).
- **Fundo com textura**: o `<html>` precisa de `background` próprio. Sem ele o navegador leva o fundo do `body` para
  a tela inteira, e o grão e as fibras (com `mix-blend-mode`) se misturam com transparência: a página inteira fica
  ~30 pontos mais clara em vez de texturizada.
- **CSS fora de camada ganha dos utilitários**: regras soltas no `<style type="text/tailwindcss">` (ex.: `.marca`)
  vencem classes como `text-[18px]`, que ficam em `@layer utilities`. Não ponha nelas o que deve variar por classe
  (o tamanho da marca vem das classes).
- **View Transitions**: `view-transition-name` precisa ser único na página (só o item ativo leva o `.realce`). O realce
  viaja numa camada acima do cabeçalho; os itens do menu têm nomes próprios (`nav-N`, classe `item-nav`) com
  `z-index` maior para o realce passar por trás dos nomes. `mix-blend-mode: screen` resolvia no escuro, mas apagava
  o texto no tema claro. Animar o `root` (que inclui o fundo) escurece a tela no meio da troca: anime o `main`
  (`.conteudo-app`). O Firefox não tem a transição entre documentos e ainda pisca na troca de página; não é motor
  do app.
- **Scripts com versão na URL**: `base.html` inclui os scripts por `{{ estatico('app.js') }}` (`/static/app.js?v=<hash>`).
  O `StaticFiles` não manda `Cache-Control`, e sem a versão o navegador reaproveitava por dias o `app.js` velho
  (cache heurístico): a tela nova aparecia, mas os botões que dependem do JavaScript novo não faziam nada.
- **Animação de entrada usa `translate`**, não `transform`: `transform` no keyframe apagaria a rotação das folhas de
  papel (`.pousa` + `rotate`).
- **Vidro dos cards clicáveis e `clip-path`**: no Chrome, com 3 cards na grade, o hover no terceiro redesenhava parte
  do `backdrop-filter` do primeiro com o fundo errado (faixa clara na borda direita). Só `clip-path` no card resolve
  (`will-change`, `isolation`, `contain` não); ele é folgado (`inset(-24px -24px -64px)`) para não cortar a sombra nem
  o anel do hover. O Playwright headless não reproduz: use o Chrome com janela e mouse real (`screencapture`).
- **Tailwind v4**: classes reutilizáveis são `@utility` (não `@layer components` + `@apply` de classe custom — quebra
  todo o CSS). Modo escuro via `@custom-variant dark` + `data-theme` no `<html>`; **toda classe de cor nova precisa do par
  `dark:`**, exceto as variáveis de tema (`var(--texto)` etc., ver "Identidade visual"). Preflight remove `cursor: pointer` (regra global em `base.html`).
- **htmx**: formulários com `hx-*` recebem fragmentos (`templates/partials/`); formulários sem htmx precisam de página completa
  (ex.: erro em `/danfse` renderiza `historico.html`). Redirecionamento após htmx: header `HX-Redirect`.
- **Ícones**: só [Tabler](https://tabler.io/icons) (outline), via `{{ icone('nome', 'classes') }}` (helper em `app.py`, SVG
  embutido, herda a cor do texto). Não use SVG inline nem glifos (✓, !, ←, ↗, 🌐). Ao usar um ícone novo, rode
  `uv run python scripts/icones_tabler.py` (baixa os usados da versão fixada, apaga os sem uso). O script só enxerga nomes
  em linhas que contêm `icone`: ao escolher o ícone por variável/dicionário, nomeie-a `icone_*`/`icones_*`.
  `test_icones_dos_templates_existem` confere os nomes literais.
- **Sem aviso de ambiente na home**: o selo do cabeçalho já mostra produção/produção restrita em toda página (e a
  folha da emissão leva o carimbo). Estado de certificado vai no card do template (e na página de emissão), nunca num
  alerta global.
- **Busca/filtro de listas** (home, Templates, Cadastros e Configurações): `[data-filtro]` com `[data-filtro-busca]`,
  selects `[data-filtro-por="campo"]`, `[data-filtro-contagem]`, `[data-filtro-vazio]` e itens `data-busca`/`data-<campo>`
  (vários valores separados por espaço; ex.: `data-filtro-por="tomador"` + `data-tomador="<id>"`). Filtro em chips: rádios do mesmo
  grupo com `data-filtro-por` (só o marcado conta), como em Cadastros. A busca ignora acentos;
  `option[selected]` vinda do servidor já filtra ao abrir. Grade com `data-max-linhas="N"` mostra N linhas e rola: a altura é medida em `app.js`
  (depende das colunas e da altura dos cards), não fixe em CSS. Não combine com `auto-rows-fr`: com a altura limitada, as linhas `1fr` dividem
  essa altura e achatam os cards (o conteúdo vaza e é cortado).
- **Salvar sozinho** (campo fora de formulário com botão, ex.: opção de atualização no Sobre): `hx-post` + `hx-trigger="change"`
  + `data-salva-sozinho`; a rota responde a confirmação. Se a gravação falhar, `app.js` desfaz a mudança e avisa.
- **WKWebView (janela do app no macOS)** não recalcula a altura de um `<dialog>` em coluna flex (`max-h` + filho
  `flex-1`) quando o conteúdo é trocado depois de aberto (htmx): o diálogo de Notas ficava com a altura do "Carregando…".
  Diálogo com conteúdo dinâmico rolável precisa de **altura definida** (`h-[min(...,100dvh-...)]`). O WebKit do Playwright
  **não reproduz**; para conferir, abra uma janela pywebview (`uv run --group desktop`) e meça com `evaluate_js`.
- **Confirmações**: nunca use `confirm()`/`onclick`. Use `hx-confirm="texto"` (htmx) ou `data-confirm="texto"` (botão
  de formulário comum), com `data-confirm-titulo`, `data-confirm-acao` e `data-confirm-perigo` opcionais. O diálogo
  `#confirmar` fica em `base.html` e a lógica em `app.js`.
- **PDF**: rótulos e valores do DANFSe usam a mesma fonte; o parser casa **rótulos conhecidos** e atribui valores pela
  coluna/posição (`danfse_pdf._ler_grade`). Use `extract_words(x_tolerance=1)`. Páginas da Consulta Pública são lidas
  como lista rótulo→valor. Ligaduras "fi/fl" somem em alguns PDFs: `util.norm()` remove "fi"/"fl" dos dois lados.
- **API de DANFSe oficial foi suspensa (03/08/2026)**: o app gera o PDF localmente (`danfse.py`), página única, A4,
  com "NFS-e SEM VALIDADE JURÍDICA" quando `tpAmb=2`. É o **DANFSe v2.1** (NT 008 v1.03, texto em
  gov.br/nfse/.../rtc/nt-008-se-cgnfse-danfse-v1-03.pdf) para as duas versões do leiaute: o bloco IBS/CBS lê o grupo
  `IBSCBS` que a Sefin calcula na NFS-e (`infNFSe/IBSCBS`: valores, `totCIBS`) e o CST/cClassTrib da DPS (nos dois
  caminhos); o bloco Simples Nacional sai para todo optante, com "-" até a release 4 trazer `gTribSN`,
  `vReceitaBrutaSN`, `regApIBSCBSSN` e `cAtvSN`. Informações complementares em uma linha, separadas por " | ", na
  ordem da NT e com os totais aproximados por último; só o "Inf. Cont." é abreviado no limite de 2000 caracteres.
  A célula do título de cada bloco não leva o "-" de campo vazio (ele aparecia por cima do título). Rótulo novo no
  DANFSe → acrescente-o também em `importers/danfse_pdf.ROTULOS_GRADE`, senão a leitura do PDF o toma por valor.
- Endpoints da Sefin, por **(ambiente, versão do leiaute)** (`sefin.base_sefin`): Produção 1.01
  `https://sefin.nfse.gov.br/SefinNacional`, Produção 1.02 `https://sefin.nfse.gov.br/v2`, Produção restrita
  `https://sefin.producaorestrita.nfse.gov.br/SefinNacional` (base única, **só aceita 1.02**). Corpo:
  `{"dpsXmlGZipB64": ...}` com **mTLS**. `SefinClient` exige `versao=` (sem padrão). "Testar conexão" usa GET (HEAD
  não traz corpo) e aceita 400/E2400 como certificado aceito.

## Empacotamento e releases

- Pasta de dados (`storage._pasta_de_dados`): `$EASY_NFSE_DATA` > pasta do usuário se `sys.frozen` (app do PyInstaller)
  > `./data`. Não mude o padrão do código-fonte (`./data`): o dono usa assim no dia a dia.
- O `.spec` precisa de `collect_submodules("reportlab.graphics.barcode")`: o reportlab importa os módulos de código de
  barras via `exec()` e, sem isso, o app empacotado não inicia. Ao adicionar dependências com import dinâmico, rode o
  executável (`EASY_NFSE_NO_BROWSER=1 EASY_NFSE_PORT=47399 dist/easy-nfse.app/Contents/MacOS/easy-nfse`) e teste as
  páginas com `curl`; o workflow de release faz essa verificação nos dois sistemas.
- No Windows, o pywebview (WinForms) carrega o `Python.Runtime.dll` do pythonnet via .NET Framework, que **recusa DLLs
  com a marca "baixado da internet"** (Zone.Identifier, herdada ao extrair o .zip pelo Explorer) → "Failed to resolve
  Python.Runtime.Loader.Initialize". `desktop._desbloquear_dlls` remove a marca ao iniciar e, se a janela nativa falhar
  mesmo assim, o app abre no navegador (não deixe exceção do `webview.start()` escapar).
- **Atualização automática** (`atualizacao.py`): só o app empacotado se atualiza (código-fonte só avisa). Baixa sozinho,
  mas **instala só com clique** ("Reiniciar e atualizar") **ou ao abrir o app** (`desktop.main` → `ao_abrir`), nunca no
  meio de uma emissão (`app._emissao_em_andamento` bloqueia). Instalação: extrai ao lado da pasta do app (`.novo`, mesmo
  disco), um script (sh/PowerShell, saída em `<dados>/atualizacao/trocar.log`) espera o processo sair, troca com volta
  atrás (`.antigo`) e reabre. Tenta instalar na abertura **uma vez por versão** (evita laço se falhar). Depende dos nomes
  `easy-nfse-vX.Y.Z-<plataforma>.(dmg|zip)` e do `.zip` do Windows conter a pasta `easy-nfse/`: se mudar o empacotamento,
  ajuste `atualizacao.plataforma`/`_extrair`. O script sh limita a espera (~2 min): `kill -0` responde para processo zumbi.
  **Uma instalação por vez** (`_instalando`): o app fecha 1,5 s depois de `instalar()` e uma segunda chamada nesse
  intervalo apagava o `.novo` da primeira e era morta no meio da cópia, deixando o `.dmg` montado (a troca falhava e o
  app voltava à versão velha; a próxima tentativa dava "hdiutil: attach failed - Resource busy"). Por isso: a trava, os
  botões de instalar desabilitam todos juntos, `_extrair` desmonta montagens que sobraram do mesmo pacote e `ao_abrir`
  transforma o `trocar.log` de uma troca que falhou em erro visível ("não terminou", com "Tente de novo").
  O download roda em thread; enquanto `status()["baixando"]` (a `_trava` presa), `partials/atualizacao.html` consulta
  `GET /atualizacao/estado` a cada 2 s e se troca sozinho (baixada → "Reiniciar e atualizar"; falhou → erro + "Tentar de novo").
- **Menu ⋮ do cabeçalho** (`base.html`): Ajuda (README), Notas de atualização, Reportar um problema (issues) e, por último,
  Sobre (versão, "Verificar agora", a opção de checagem automática, que salva sozinha via `/atualizacao/automatica`, e
  o link do código-fonte; o item mostra a versão nova quando houver). Essa opção não fica no formulário de Configurações. As notas vêm de `atualizacao.notas()`, um leitor do formato do
  release-please que mostra só Funcionalidades/Correções/Desempenho: o `CHANGELOG.md` (versões até a instalada; vai no
  app pelo `.spec`) e o corpo da release nova (guardado em `estado.json`). Se mudar as seções do release-please
  (`release-please-config.json`), ajuste `SECOES_VISIVEIS`.
- `tzdata` é dependência só no Windows (não há base de fusos no sistema para `zoneinfo`).
- O repositório usa **releases imutáveis**: publicada, a release não aceita arquivos novos (HTTP 422). Por isso o
  release-please cria a release como **rascunho** (`draft` + `force-tag-creation`), os builds anexam os executáveis
  ao rascunho e o job `publicar` só publica depois que os dois terminaram. Tags no formato `easy-nfse-vX.Y.Z`
  (não mude: o release-please usa o formato para achar a release anterior); arquivos `easy-nfse-vX.Y.Z-<plataforma>`.
- O release-please atualiza a versão também no `uv.lock` (`extra-files`); a CI usa `uv sync --frozen`.
- Versão: única fonte é o `pyproject.toml` (`__version__` vem de `importlib.metadata`). O release-please atualiza o
  `pyproject.toml`, o `CHANGELOG.md` e o `.release-please-manifest.json`; não edite a versão à mão.
- Assinatura de código (Apple/Microsoft) está pendente por decisão do dono; não adicione passos que exijam secrets.

## Monitor da documentação oficial

- `monitor-nfse.yml` roda toda segunda-feira e compara gov.br/nfse (documentação atual, RTC, Produção restrita, notas
  técnicas, anúncios de implantação, cronograma da NT 009, notícias, APIs e o conteúdo dos XSDs 1.01 e 1.02) com
  `.github/nfse-monitor/estado.json`. Mudou → abre/atualiza uma issue com o rótulo `nfse-monitor`, contendo o relatório
  e o que revisar. Fonte fora do ar sai com código 2: a issue ainda é atualizada com as outras e a execução falha no fim.
- Formato do retrato: documentos por **título** → `{href, sha256}` (renomear com o mesmo conteúdo não é mudança;
  conteúdo novo com o mesmo nome é); tabelas (anúncios, cronograma) por **primeira coluna** → "Coluna: texto | …";
  `xsd-v1.01`/`xsd-v1.02` → hash de cada esquema (o 1.01 com o patch de `^`/`$`, para bater com a cópia local). O zip
  de cada versão é achado pela versão no endereço. Retrato no formato antigo (listas) é convertido ao comparar.
  Testes sem rede em `tests/test_monitor.py` (HTML e zips sintéticos, `httpx.MockTransport`).
- Ao resolver uma issue dessas: ajuste o código, rode `uv run python scripts/monitor_nfse.py --atualizar` e commite o
  retrato (`chore(monitor): ...`). Não atualize o retrato sem revisar: ele é o registro do que o código já cobre.
- **NT 009** (leiaute 1.02): em Produção desde 08/12/2026 num endpoint próprio (`https://sefin.nfse.gov.br/v2`, só
  1.02), em paralelo com `/SefinNacional` (só 1.01, sem data de desligamento). A **Produção restrita aceita só 1.02**
  desde 07/12/2026. O app **emite em 1.02** (Fase A de `docs/leiaute-102/plano.md`, #27). **Conferido na Produção
  restrita em 14/12/2026:** DPS 1.02 de exportação (ME/EPP, `cNaoNIF`) com `IBSCBS` CST 410 / cClassTrib 410004
  aceita; a chave devolvida tem letras no código aleatório; importação pela chave e "Testar conexão" funcionam. Uma
  operação interna tributável do Simples (ME/EPP, sem tomador, competência 12/2026) **sem** `IBSCBS` também foi
  aceita: a E0855 do Anexo I 1.02 não está sendo aplicada a esse caso, e o app só manda o grupo na exportação até a
  obrigação de 01/01/2027 (R-IBS-1 do plano). Feitas: IBS/CBS no template (Fase B) e DANFSe v2.1 (Fase E); a
  release 4 do Simples (Fase C) espera o XSD oficial. O app não emite `vDedRed`/`gReeRepRes` →
  `vAjusteBC` nem códigos 99.02–99.04; só **lê** notas de outros emissores, aceitando os dois nomes
  (`vDedRed`/`vAjusteBC`, `vCalcDR`/`vCalcAjusteBCISSQN`).
- **CNPJ alfanumérico** (NFS-e desde 10/08/2026; `TSCNPJ = [0-9A-Z]{14}` no 1.02, só números no 1.01): documentos e
  chaves passam por `util.doc` (nunca `util.digits`, que apaga as letras); `util.cnpj_valido` calcula o DV com
  `ord(c) - 48`. A chave de acesso do 1.02 também pode ter letras (`util.chave_valida`, `util.documento_da_chave`).
  O certificado lê o CNPJ do OtherName ICP-Brasil decodificando a string DER (`certificado._texto_der`): os bytes
  brutos têm tag e tamanho na frente, e limpar com `\D` apagaria as letras.

## Planos em andamento (`docs/`)

- `docs/leiaute-102/plano.md` (#27): leiaute 1.02, IBS/CBS, CNPJ alfanumérico, DANFSe v2.1, monitor e issue #26.
- `docs/eventos/plano.md` (#28): situação da nota, cancelamento, substituição e sincronização pelo ADN. Depende da
  Fase A do plano do leiaute 1.02.
- Antes de implementar uma fase, leia o plano inteiro: as regras têm identificador (`R-…`, `L…`, `D…`) e cada uma
  precisa de teste que o cite. O texto literal das fontes oficiais está em `pesquisa/` ao lado de cada plano.
- Ao concluir uma fase, no mesmo PR: atualize a tabela "Situação" do plano (com o número do PR) e traga para este
  arquivo o que for durável (regra da Sefin, armadilha técnica). Com o plano inteiro concluído, mova-o para
  `docs/arquivo/` (as pesquisas podem ficar como referência).

## Convenções de código

- Português para UI, mensagens, docstrings e nomes de domínio (`prestador`, `tomador`, `competencia`); siga o estilo existente.
- Mensagens de erro ao usuário devem dizer **o que fazer** e citar o código da Sefin quando houver (ex.: "(E0590)").
- Regra de negócio nova → `dps.validar_template` + teste em `tests/test_core.py`.
- Campo novo do prestador/tomador → `models.py`, `_prestador_campos.html`/`_tomador_campos.html`, `app._normalizar_*`,
  `dps.validar_prestador`/`validar_tomador`, `dps.montar`, `importers/nfse_xml.py` (e `storage.ROTULOS_CAMPOS`) e teste.
- Campo novo no template → `models.py`, `template_form.html`, `app.salvar`, `dps.montar`, `importers/nfse_xml.py`
  (e `danfse_pdf`/`importers/__init__.py` se aparecer no PDF), `danfse.py` se for impresso, e teste.
- Não adicione dependências sem necessidade; prefira a biblioteca padrão. Use `uv add` (nunca pip).
- **Sempre** passe `encoding="utf-8"` ao ler/gravar texto (`read_text`, `write_text`, `open`, `logging.basicConfig`):
  no Windows o padrão é cp1252 e acentos quebram (foi o que derrubou o primeiro build de Windows). A CI roda com
  `PYTHONWARNDEFAULTENCODING=1` e o pytest transforma `EncodingWarning` do pacote em erro.
- Antes de concluir: `uv run pytest -q` verde. Para mudanças de UI, suba um servidor isolado e confira (Playwright via
  `uv run --with playwright ...` funciona) nos temas claro e escuro e em 390 px de largura (sem scroll horizontal).

## Commits: Conventional Commits (obrigatório)

Todas as mensagens de commit seguem [Conventional Commits 1.0](https://www.conventionalcommits.org/pt-br/v1.0.0/):

```
<tipo>(<escopo opcional>): <descrição no imperativo, minúscula, sem ponto final>

[corpo opcional: o porquê da mudança, quebrado em ~72 colunas]

[rodapé opcional: BREAKING CHANGE: ..., Refs: #123]
```

**Tipos:** `feat` (funcionalidade), `fix` (correção), `docs`, `style` (formatação, sem mudar lógica), `refactor`,
`perf`, `test`, `build` (dependências/uv), `ci`, `chore`, `revert`.

**Escopos sugeridos:** `dps`, `assinatura`, `sefin`, `importador`, `danfse`, `ui`, `tema`, `exportacao`, `ptax`,
`config`, `storage`, `xsd`, `deps`, `agents`.

Exemplos:
```
feat(exportacao): suportar tomador do exterior com NIF e endExt
fix(assinatura): canonicalizar cópia isolada para evitar xmlns="" (E0714)
feat(danfse): gerar PDF DANFSe v2.0 conforme NT 008/2026
docs: adicionar instruções para agentes em AGENTS.md
build(deps): adicionar reportlab
feat(dps)!: enviar leiaute v1.01

BREAKING CHANGE: templates antigos precisam do campo com_ext
```

Regras:
- Um commit por mudança lógica; não misture refatoração com funcionalidade.
- `!` após o tipo/escopo ou rodapé `BREAKING CHANGE:` quando quebrar compatibilidade (ex.: formato dos JSON em `data/`).
- Só faça commit/push quando o usuário pedir. Nunca inclua `data/`, `samples/`, certificados ou PDFs/XMLs de notas reais.
