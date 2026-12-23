---
name: orquestrador
description: Usa em TODO trabalho com 2 ou mais partes independentes, ANTES de comecar a fazer sozinho - feature em varios arquivos, tela nova mais servidor, auditoria ou revisao ampla, migracao, bug que cruza componentes, lote de tarefas parecidas, pesquisa com varias fontes - e pra revisar codigo nao trivial que voce mesmo escreveu antes de subir. Tambem quando o usuario falar "orquestra", "orquestrar", "use a skill orquestrar", "usa os operarios", "joga pros agentes", "modo chefe", "modo god", "engenheiro", "mestre de obras", "manda o haiku/sonnet fazer", "divide o trabalho", "faz em paralelo", "como os operarios estao indo", "ficha dos modelos". Tarefa que o proprio projeto ja entrega a alguem (agente especialista do projeto ou regra no CLAUDE.md dizendo quem faz, ex.: redacao vai pro agente redator) continua com ele: nao abra esta skill por cima, salvo se o usuario pedir pelo nome. NAO usa pra edicao de 1 ou 2 arquivos, pergunta rapida ou tarefa de 1 a 3 chamadas de ferramenta.
---

# Orquestrador: chefe + operarios que aprendem

A sessao e o chefe: pensa, decide, confere e integra. Operarios Haiku e Sonnet leem e digitam. Cada tarefa delegada vira 1 linha no registro, e a ficha que sai dele diz o modelo, o esforco (effort) e o detalhe de brief da proxima tarefa daquele tipo.

- Motor: `python "${CLAUDE_SKILL_DIR}/operarios.py" <comando>` (sem `python`, use `python3` ou `py -3`; `--help` em cada comando). Daqui pra baixo, so `operarios.py`.
- Registro em `~/.claude/orquestrador/registro.jsonl` (`ORQ_REGISTRO` muda). A ficha em arquivo so e gravada se `ORQ_FICHA` apontar pra um `.md`.
- Os papeis `orq-*` vem no plugin: o `subagent_type` leva o prefixo (`orquestrador:orq-leitor`), omitido daqui pra baixo.
- Obra grande em duas frentes: `modo-god.md`. Numero e fonte de cada regra: `fundamentos.md` (so pra mudar regra). `operarios.py atualizacao` diz se o plugin recebe versao nova sozinho; `--ligar` so depois de o usuario aceitar.

## Regra de uso

- Fluxo do projeto vence, e so na parte dele. Se o CLAUDE.md ou um agente do PROPRIO projeto ja diz quem faz um tipo de tarefa (ex.: toda redacao vai pro agente redator do projeto), essa parte vai pra ele, com o agente e o modelo que o projeto manda: nao troque por `orq-*`. O resto do trabalho segue este ciclo, e isso vale tambem quando o usuario pediu a skill pelo nome. Projeto sem dono definido pra tarefa (a maioria) = regra normal, a skill abre sozinha.
- O usuario pediu a skill: o primeiro despacho sai NESSA resposta.
- Trabalho com 2 ou mais partes independentes: `ficha` e quebra ANTES de editar qualquer arquivo.
- Ao despachar, 1 linha pro usuario: quem foi (modelo) pra que, e o que VOCE faz enquanto isso. Durante o trabalho, toda resposta diz quem esta vivo e o que falta.
- Nunca espere parado: com operario rodando, faca a parte que e so sua ou prepare o proximo brief; ninguem trabalhando e ainda falta coisa = puxe a proxima etapa na hora.
- Operario e burro de proposito (modelo barato, sem o contexto da conversa): recebe tudo DESENHADO (passo 4). Brief vago e erro do chefe.
- Operario e revisor sao agentes Claude; outra ferramenta ou outro revisor so se o usuario ou o projeto pedir.

| pensamento | realidade |
|---|---|
| "ja estou com tudo na cabeca, faco mais rapido sozinho" | leitura e revisao rodam em paralelo enquanto voce faz a parte acoplada |
| "as partes dependem uma da outra" | a decisao depende de voce; leitura, tela em arquivo proprio, teste e revisao quase nunca |
| "explicar da mais trabalho que fazer" | o brief e o que te obriga a decidir; e o operario rende sem encher o seu contexto |
| "termino isto e depois divido" | divida agora: o que voce esta fazendo e uma das partes |

## Delegar ou fazer direto

Operario nao deixa a resposta mais inteligente: ele da paralelismo, olhar novo e contexto limpo no chefe. Papel e sob demanda, nao esteira: nao rode leitor -> executor -> testador -> revisor por reflexo.

| delega | o chefe faz |
|---|---|
| busca, leitura e pesquisa com saida grande (repo, logs, docs, web) | 1 a 3 chamadas de ferramenta; ou junta varias pequenas num operario so |
| implementacao estreita, independente, em arquivos proprios | partes acopladas entre si, ou que dependem do vai-e-vem da conversa |
| a REPETICAO: aplicar em N arquivos o padrao que ja ficou pronto no 1o | decisao de arquitetura, API, schema, dependencia, regra de negocio |
| revisao independente (quem nao viu o raciocinio acha mais) | o que fazer com cada achado; integracao; veredito de pronto |
| lote de tarefas parecidas | deploy, push, delete, migracao em producao, mensagem pra terceiro |

## Pra onde vai o dinheiro

| alavanca | regra |
|---|---|
| esforco | todo despacho leva `model` E `effort`, os dois da ficha. Acima de `high` so por ordem do usuario ou do projeto: `xhigh` custa 2,5 a 3 vezes o `high` por 1 a 3 pontos de acerto |
| heranca | agente sem `effort` no mesmo modelo da sessao roda no nivel da sessao: sessao em `xhigh`, operario em `xhigh` sem ninguem pedir. Os papeis `orq-*` trazem o deles no arquivo; agente generico nao |
| modelo | execucao e dos papeis `orq-*` em Haiku ou Sonnet, nunca em `general-purpose` ou `claude`. Opus em executor so com motivo escrito; mestre e Opus, nao Fable |
| respostas | o que custa e reler o contexto a cada resposta, nao escrever. Chamadas independentes na MESMA mensagem, so o trecho, sem reabrir arquivo, operario devolve uma vez. Nao economize no brief nem no relatorio |
| agente parado | subagente parado ha mais de 5 minutos volta com o cache frio e paga o contexto inteiro de novo. Opus ou Fable parado com mais de 200 mil tokens: abra um NOVO com o arquivo de notas em vez de retomar |
| contexto do chefe | resumo de operario, saida grande em arquivo (so `orq-executor` grava), nada de colar diff ou log; nao acorde so pra olhar status; fechou uma obra, compacte ou abra sessao nova |

Nao compensa: cache de 1 hora em subagente; tirar o arquivo de instrucoes do projeto dos operarios. Onde foi o dinheiro desta sessao: `python "${CLAUDE_SKILL_DIR}/custo.py"` (`--do-registro` pra todas).

## Design: a excecao ao "delega tudo"

Passar no ACEITE nao e ficar bonito, e visual fatiado nao tem autor.

- Tela que o dono julga pelo OLHO e tipo `design`, nao `front`: pagina ou tela nova, redesenho, acabamento, portar uma previa aprovada pro codigo.
- Uma tela inteira tem UM autor. Quem desenha e o chefe, com a skill de design que o usuario usa aberta (ex.: `frontend-design`) e a referencia na mao. Varias telas com a direcao ja aprovada: um `orq-designer` (`opus`) por tela, em paralelo, com a frase `Make visuals look better.` no brief. Nunca sonnet, haiku ou `orq-executor`.
- Antes de desenhar, procure o que o dono ja aprovou: `DESIGN.md`, tokens e telas prontas de um projeto anterior parecido, notas de gosto (memoria, `CLAUDE.md`). A busca pode ir pra um `orq-leitor`; a leitura final e de quem desenha, e o brief do `orq-designer` leva os caminhos.
- A previa aprovada e o contrato: portar e COPIAR o visual (medidas, espacamento, tipografia, cor, ordem, peso de cada bloco), nao "o conteudo e o tom". Largura fixa vira responsivo pelas mesmas proporcoes.
- ACEITE e print de desktop e celular, pagina inteira, visto pelo chefe ao lado da referencia. Portao de acabamento da skill de design reprovou: volta pro autor.
- A 1a tela vai pro dono ANTES de replicar. So depois do "gostei" entram as outras telas e os operarios sonnet (tipo `front`: dado, estado, repeticao do padrao pronto).
- O dono reprovou depois do "pronto" (qualquer tipo): `operarios.py reprovar --agente "<descricao do despacho>" --erro "visual: <o que ele disse>"`. Tela antiga registrada como `front` que era design: antes, `reclassificar --id <id> --tipo design`.
- Continua delegado: pesquisa de referencia, fotos e licencas, servidor e dados, painel interno sem exigencia visual, teste, revisao.

## Ciclo

**1. Ficha.** `operarios.py ficha` uma vez no comeco (`--tipo <tipo>` pra um so). Por tipo: modelo, brief, effort, avisos, licoes (as deste projeto primeiro), o que faltou no brief, exemplo de brief que funcionou, `esforco:` (acerto e custo em US$ por versao e esforco do modelo da rota) e experimento sugerido.

**2. Quebrar.** Cada tarefa tem um tipo, arquivos donos e um ACEITE que o chefe roda sozinho. Um escritor por arquivo; duas tarefas no mesmo arquivo ao mesmo tempo = uma copia de trabalho (`git worktree add`) por executor, e o chefe junta. Primeiro o dominio; so o codigo que nao e tela, teste nem banco se divide em mecanica x logica:

| tipo | e isto |
|---|---|
| `busca` | achar onde esta: arquivo, simbolo, uso. A resposta sao ponteiros |
| `leitura` | ler e resumir material dado: codigo, log, doc, issue |
| `pesquisa-web` | fato de fora da maquina, com fonte |
| `front` | ligar tela que ja tem visual definido: componente, estado, dado, comportamento |
| `design` | tela que o dono julga pelo olho (secao Design) |
| `teste` | escrever ou ajustar teste |
| `dados-sql` | query, migration, script de dados |
| `edicao-logica` | resto do codigo que exige entender: funcao + chamadas, refactor, feature |
| `edicao-mecanica` | resto do codigo especificado por inteiro: trocar valor, renomear, repetir um padrao |
| `debug` | achar a causa de um erro |
| `texto` | redacao: doc, mensagem, texto de tela |
| `revisao` | revisar a entrega de outro |
| `coordenacao` | mestre de obras e engenheiro do modo god |
| `outro` | o que nao couber acima |

Na duvida entre mecanica e logica: logica. Entre front e design: se o dono vai dizer "ficou bonito" ou "ficou feio", e design.

- Um OBJETIVO por tarefa de escrita. Sinais de que sao duas: titulo com "e" ou com lista, mais de um ACEITE, conserto de varios achados sem relacao, investigar E consertar. O que depende do anterior vai em sequencia, no mesmo dono de arquivo.
- Tarefa comprida de proposito (uma tela inteira, um debug sem causa a vista): o brief da o caminho de um arquivo de NOTAS (feito, falta, decisoes, o que ja tentou), atualizado a cada bloco fechado. Passou de umas 150 respostas, ou a sessao caiu: a continuacao vai pra operario NOVO que le as notas e o diff.
- Escala: fato simples = 1 leitor; comparacao ou mapa de repo = 2 a 4 leitores; codigo = 1 leitor pra mapear, o chefe decide, 1 a 3 executores. Teto padrao de 4 ao mesmo tempo; o usuario ou o projeto podem dar outro (o que limita e o recurso: memoria, um emulador, um banco). Passou do teto: segure a revisao e o que depende de outra tarefa.
- Mais de 5 tarefas: arquivo de estado (1 linha por tarefa), escrito so pelo chefe. Depois de compactar ou retomar a sessao, leia o arquivo e rode `operarios.py retomar`. Duas frentes que nao se tocam e 8 ou mais tarefas: `modo-god.md`.

**3. Rota.** Use modelo, brief e effort da ficha; pode divergir com motivo de 1 linha.

- O que o usuario disse na sessao sobre modelo, esforco ou quantidade de agentes vence a ficha na hora, e a regra do projeto tambem. Registre do mesmo jeito.
- Tarefa que so da pra conferir por opiniao (texto, design, decisao) nao vai pro modelo mais barato: descer so compensa quando a conferencia pega o erro.
- Tarefa dificil pede, nesta ordem: brief mais desenhado e tarefa menor; effort `high`, se estava em `medium`; so entao modelo maior.
- Saiu versao nova do modelo: a reprovacao da versao velha deixa de valer sozinha, e com 4 tarefas na nova so elas contam. Siga a ficha, nao a memoria de como o modelo antigo ia.
- `experimento:` na ficha = ela ainda nao sabe se o modelo mais barato aguenta aquele tipo. Aceite nas tarefas mais mecanicas, com ACEITE executavel, ate fechar os 4, e registre com `--experimento`.

**4. Brief.** E o contrato, nesta ordem:

```
OBJETIVO: 1 resultado concreto
ESCOPO: arquivos/pasta/pergunta exatos (executor edita so estes)
FONTES: onde olhar e com que comando ou ferramenta
CONTEXTO: o minimo - caminho, linha, padrao existente pra copiar, decisoes ja tomadas
RESTRICOES: o que nao pode mudar + gotchas do projeto que valem aqui
AVISOS: os avisos da ficha pra este modelo+tipo, literais (no maximo 3)
ENTREGA: formato e tamanho maximo (resumo de ate 15 linhas; saida grande vai pra arquivo e volta o caminho)
ACEITE: o comando ou checagem que o chefe vai rodar
```

O operario nao conhece a conversa, o projeto nem a sua decisao: tudo que ele precisa esta escrito, nada de "entenda e resolva". Moldes prontos: `exemplos/` nesta pasta, e a linha `exemplo:` da ficha (um brief real que passou de primeira).

- Nivel 2 (busca, leitura, pesquisa e revisao): todos os campos, com caminho e linha em CONTEXTO, o comando pronto em FONTES e o formato exato da ENTREGA.
- Nivel 3 (tudo que ESCREVE): nivel 2 + o trecho atual colado + passo a passo numerado + tabela de casos esperados (entrada -> saida) + o que NAO fazer + "pare e devolva FALTA_CONTEXTO se <condicao>".
- Nivel 1 (so OBJETIVO, ESCOPO, FONTES, ENTREGA, ACEITE): so quando a ficha provar que o tipo aguenta.
- Decisao sua (ou da planta) entra LITERAL: assinatura, nome de campo, mensagem, valor. Premissa de fato leva `arquivo:linha`. Campo, status ou mensagem que voce decidiu: confira antes quem CONSOME do outro lado.
- Aviso da ficha (`cuidado: ... -> no brief: <reforco>`): cumpra o reforco.

**5. Despachar.**

| tipo | papel (`subagent_type`) |
|---|---|
| busca, leitura, pesquisa-web; debug que so le log e codigo | `orquestrador:orq-leitor` |
| edicao-*, teste, dados-sql, front, texto, outro; debug que mexe | `orquestrador:orq-executor` |
| design | o chefe faz; com a direcao aprovada, `orquestrador:orq-designer` (um por tela, `opus`) |
| revisao | `orquestrador:orq-revisor` |
| coordenacao (so no modo god) | `orquestrador:orq-mestre`, `orquestrador:orq-engenheiro` |

- Em TODA chamada: `model` e `effort` da ficha, e `description` = `[modelo:tipo] resumo`, unica na sessao (o `registrar --agente` e o `conferir` usam). Trocou o modelo da ficha, troque o `effort` junto: Haiku e Fable `high`; Sonnet `medium`; Opus `high` em design, coordenacao e revisao, `medium` no resto. A ferramenta nao aceita `effort`? Siga sem: o papel traz o dele.
- Independentes na mesma mensagem, em background; espere a notificacao, nao leia o arquivo de saida. (Mestre do modo god despacha em primeiro plano: `modo-god.md`.)
- O plugin confere cada despacho na hora e, se algo faltar, chega uma linha `orquestrador: aviso sobre o despacho`. Nao bloqueia: o operario ja esta rodando. Aplique no proximo e, se o aviso muda a entrega (brief sem ACEITE), mande o que faltou por SendMessage. `ORQ_SEM_AVISO_DESPACHO=1` desliga.
- Papel `orq-*` nao existe na sessao? `general-purpose` com o mesmo `model` e `effort` e a ordem de ler `agents/orq-<papel>.md` do plugin.
- Enquanto um executor esta vivo, o chefe nao escreve no git da pasta dele (add, commit, stash, checkout) nem edita os arquivos dele.
- Nao rodou por culpa de fora = registre `anulado` UMA vez. Barrado pelo classificador de seguranca: reescreva o enquadramento ou faca voce. Derrubado por limite de uso ou erro de API: redespache no modelo seguinte da escada. `Concurrent subagent limit reached`: nao re-tente em seguida, espere uma entrega voltar (`operarios.py vivos` conta quantos rodam).

**6. Conferir** (o chefe, nunca a palavra do operario):

- Rode o ACEITE voce mesmo: o direcionado por tarefa, a suite inteira uma vez no fim. "Feito" sem saida real colada = nao feito.
- Aceite que nao consegue falhar nao e aceite: teste novo tem que cair sem a mudanca. Em dinheiro, acesso ou seguranca, prove voce mesmo: desfaca a mudanca, veja cair e restaure o arquivo.
- Pasta dividida com outros operarios vivos: a prova de queda NAO edita o arquivo comum. Use uma chave que desliga a mudanca (argumento, variavel, flag) ou uma copia (worktree). Mudanca grande nasce em arquivo novo e troca no fim, compilando antes de largar.
- Tudo que tranca acesso ou mexe em valor sai do executor COM teste que exercita o caminho real; se o brief nao pediu, o erro e do brief.
- Sem como executar no ambiente: conferencia estatica (grep por item, leitura do trecho, tipos) + revisor independente + UM teste no fim feito por voce.
- Arquivos tocados x ESCOPO (`git diff --name-only`); fora do escopo e revertido ou explicado.
- FEITO_COM_RESSALVA, TRAVADO e PARCIAL = nao passou (passo 7). FALTA_CONTEXTO = o chefe decide e reenvia; nao conta como rodada.
- Tela: print em desktop e celular visto por voce. Pesquisa e leitura: confira por amostra 1 ou 2 afirmacoes que pesam na decisao. Fato mecanico (existe? compila? quantas?): 1 comando seu, nao um revisor.
- Revisor independente quando ha JULGAMENTO em jogo: codigo nao trivial, ou dinheiro/folha/acesso/seguranca/migracao (ai `opus` em `high`). Nunca o proprio executor. Ele revisa tambem as CORRECOES.
- Cada achado do revisor voce reproduz ou le no codigo (CONFIRMADO/REFUTADO) antes de mandar corrigir. Revisao sem linha `VEREDITO:` falhou. Achado menor nao corrigido vai pro relatorio final.

**7. Corrigir** (teto de 3 rodadas por tarefa):

| rodada | quando | o que o chefe faz |
|---|---|---|
| 1 | a entrega nao passou | SendMessage pro MESMO operario: achado exato (arquivo:linha, esperado x obtido) + saida real do ACEITE |
| 2 | houve progresso (falha diferente ou menor) | mesmo operario, brief mais desenhado |
| 2 | sem progresso (mesma falha, diff igual, ou "feito" com o ACEITE falhando) | operario NOVO, um modelo acima, brief nivel 3, com "a tentativa anterior falhou em X" |
| 3 | ainda falha | o chefe faz |

Atalho: se, pra escrever o proximo brief, voce ja achou a causa e o conserto cabe em ate 3 chamadas de ferramenta, faca agora e registre `falhou` pro operario.

**8. Registrar** cada tarefa ao fechar, a que deu certo E a que deu errado, antes de seguir:

```
operarios.py registrar --agente "[haiku:front] cartao na lista" --resultado escalado --rodadas 2 --brief 3 --experimento --erro "escopo: nao trocou o cartao no celular" --erro "borda: lista vazia quebrava" --projeto meu-app
operarios.py registrar --agente "[sonnet:front] cartao na lista, 2a vez" --resultado de_primeira --rodadas 0 --brief 3 --licao "colar o cartao pronto e listar os 2 arquivos" --projeto meu-app
operarios.py registrar --agente "[sonnet:revisao] revisao do cartao" --resultado de_primeira --rodadas 0 --brief 2 --achados 4 --confirmados 3 --projeto meu-app
operarios.py registrar --tipo leitura --modelo sonnet --resultado anulado --rodadas 0 --brief 2 --projeto meu-app --tarefa "servicos exportados (barrado)"
```

- `--agente` = a `description` do despacho: o script le no transcript o modelo, a versao, o esforco e o custo DE VERDADE. Sem transcript: `--tipo` e `--modelo` na mao.
- `--resultado`: `de_primeira`, `corrigido` (passou depois de N rodadas no mesmo modelo), `escalado` (subiu de modelo; registre tambem quem pegou), `falhou` (o chefe fez), `anulado` (nao rodou; fora da ficha).
- `--erro "classe: detalhe"`: so falha do OPERARIO confirmada por checagem, UM por flag. Classes: `escopo`, `contrato`, `borda`, `estado`, `desempenho`, `teste`, `alegacao`, `leitura`, `visual`, `seguranca`, `outro` (sem classe o comando recusa).
- `--brief`: o nivel que voce usou no despacho.
- `--licao`: so em tarefa que passou: o ajuste de brief ou de rota que funcionou. Rodada causada por brief incompleto: `corrigido` com a `--licao` do que faltou e SEM `--erro` (nao conta contra o modelo).
- `--achados N --confirmados M`: so em revisao; e isso que decide Sonnet ou Opus como revisor.
- Linha `AVISO:` na resposta (esforco caro, tarefa grande, candidata ao experimento): aplique na PROXIMA tarefa.

**9. Fechar.**

- `operarios.py conferir`: modelo pedido x real e o esforco de cada operario. Exit 3 = problema (modelo divergiu, neto sem modelo, andar a mais): diga no relatorio.
- `operarios.py atualizar`: completa os registros antigos e regrava a ficha no arquivo de `ORQ_FICHA`. `operarios.py resumo`: as linhas de acerto e custo do relatorio.
- Relatorio: o que foi feito, como foi conferido, o que nao foi verificado, achados menores em aberto.

## Modo god (resumo; antes de usar leia `modo-god.md` inteiro)

O ENGENHEIRO (Fable) faz 3 visitas e sai: a analise que vira a planta com o contrato entre duas frentes, a consulta quando um mestre trava, a vistoria no fim. 2 MESTRES DE OBRAS (`orq-mestre`, Opus) rodam este ciclo cada um na sua frente, com os OPERARIOS Haiku e Sonnet. So quando o usuario pedir, ou com 2 frentes de arquivos separados que andam em paralelo e umas 8 tarefas ou mais. Tela que o dono julga pelo olho nao passa pela planta como texto: a referencia aprovada e o contrato, e a 1a tela vai pro dono antes de os mestres replicarem.

## Limites

- Subagente abre subagente ate 3 andares abaixo da sessao; aqui so o `orq-mestre` abre, e so um andar. O Claude Code recusa despacho acima de 64 subagentes ao mesmo tempo na sessao (`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` muda; versoes antigas, 20).
- Ordem do modelo: `model` da chamada > frontmatter do papel > `CLAUDE_CODE_SUBAGENT_MODEL` > modelo de quem abriu. Ordem do esforco: `CLAUDE_CODE_EFFORT_LEVEL` no ambiente (vence tudo) > `effort` da chamada > frontmatter do papel > quem abriu ou a sessao.
- A skill nao troca o modelo nem o esforco da sessao: o chefe e a sessao, e isso e escolha do usuario.
