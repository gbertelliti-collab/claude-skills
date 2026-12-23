# Fundamentos do orquestrador

De onde saiu cada regra do SKILL.md. Levantado por operarios Haiku/Sonnet e conferido por amostra pelo chefe. Marca: **[MEDIDO]** tem numero de execucao real; **[OFICIAL]** recomendacao da Anthropic; **[USO REAL]** relato de quem usou; **[OPINIAO]** juizo de engenharia sem medicao. "Conferido" = o chefe abriu a fonte e bateu o numero.

Leia so pra mudar uma regra ou um limiar. Nao e pra carregar em todo trabalho.

## 1. Quando delegar

| regra no SKILL.md | evidencia | fonte |
|---|---|---|
| Delegar custa caro; nao delegar tarefa pequena | Agentes gastam ~4x os tokens de um chat; sistema multiagente ~15x **[MEDIDO, conferido]** | anthropic.com/engineering/multi-agent-research-system |
| Delegar busca/leitura/pesquisa; cuidado com codigo acoplado | Multiagente ganhou 90,2% do Opus 4 sozinho em pesquisa em largura; a maior parte do trabalho de codigo tem menos partes paralelizaveis **[MEDIDO/OFICIAL, conferido]** | idem |
| Nao delegar o que depende de contexto compartilhado ou vai-e-vem | Docs do Claude Code: trabalho iterativo e mudanca rapida e direcionada nao vao pra subagente **[OFICIAL]** | code.claude.com/docs/en/sub-agents |
| Operario nao deixa a resposta mais inteligente | Subagente da paralelismo e olhar novo, nao resposta melhor por si so **[OFICIAL]** | code.claude.com/docs/en/best-practices |
| Papeis sob demanda, nao esteira | Em projeto Laravel de producao a delegacao ficou ansiosa demais: tarefa simples virava explorador -> executor -> testador -> revisor; apertar o contrato reduziu o vai-e-vem **[USO REAL, conferido]** | github.com/donvito/codex-astra-luna-orchestrator/issues/5 |
| Decisoes acopladas ficam com o chefe | Subagentes em paralelo tomam decisoes implicitas conflitantes; agente linear unico e o padrao seguro **[OPINIAO]** | cognition.com/blog/dont-build-multi-agents |
| Falhas vem mais do desenho que do modelo | MAST: 14 modos de falha em 3 categorias (desenho do sistema, desalinhamento entre agentes, verificacao), 1600+ execucoes anotadas **[MEDIDO, conferido no resumo]**; proporcoes por modo (repeticao de passo 15,7%, verificacao incorreta 9,1%) lidas pelo operario, nao conferidas | arxiv.org/abs/2503.13657 |

## 2. Brief

| regra | evidencia | fonte |
|---|---|---|
| OBJETIVO, ENTREGA, FONTES, ESCOPO | A Anthropic pede 4 coisas ao delegar: objetivo, formato de saida, orientacao de ferramentas e fontes, limites claros. Brief curto gerou trabalho duplicado e mal interpretado **[OFICIAL, conferido]** | anthropic.com/engineering/multi-agent-research-system |
| ACEITE executavel no brief | Nao esta na Anthropic; vem do sous-chef (bloco de verificacao que o chefe roda) e do Superpowers **[USO REAL]** | github.com/tomascupr/sous-chef, obra/superpowers |
| Resumo de ate 15 linhas; saida grande em arquivo | Subagente explora com dezenas de milhares de tokens e devolve 1.000-2.000; saida grande vai pra armazenamento externo com referencia leve **[OFICIAL]** | anthropic.com/engineering/effective-context-engineering-for-ai-agents |
| No maximo 3 avisos por brief | Reflexion limita a memoria a 1-3 experiencias **[MEDIDO, conferido]**; o numero ideal pra brief e **[OPINIAO]** | arxiv.org/abs/2303.11366 |
| Exemplo de brief que funcionou | ExpeL: licao + exemplo recuperado foi melhor que so licao (HotpotQA 39% x 36%; ALFWorld 59% x 50%; ReAct puro 28% e 40%) **[MEDIDO, conferido]** | arxiv.org/abs/2308.10144 |
| Escala (1 leitor / 2-4 / mais) | Prompt do agente lider da Anthropic: fato simples = 1 agente com 3-10 chamadas; comparacao = 2-4 subagentes; 3-5 em paralelo **[OFICIAL]** (regra de pesquisa, adaptada pra codigo por juizo) | anthropic.com/engineering/multi-agent-research-system |

## 3. Rota de modelo e aprendizado

| regra | evidencia | fonte |
|---|---|---|
| Barato primeiro, sobe quando a conferencia falha | Cascata economiza muito (FrugalGPT ate 98% no cenario deles; AutoMix >50%) **[MEDIDO, nao conferido]** | arxiv.org/abs/2305.05176, arxiv.org/abs/2310.12963 |
| Sem ACEITE executavel nao desce de modelo | No AutoMix o ganho some quando o verificador e ruidoso **[MEDIDO, nao conferido]** | arxiv.org/abs/2310.12963 |
| Haiku em leitura, Sonnet em edicao (rota padrao) | Guia da Anthropic indica Haiku pra tarefa de subagente e menor custo; benchmarks citados dao Haiku bem abaixo do Sonnet em tarefa de terminal **[OFICIAL + citado]**. Nao existe medicao publica Haiku x Sonnet por tipo de tarefa de codigo: por isso a ficha mede aqui | platform.claude.com/docs/en/about-claude/models/choosing-a-model |
| Limiares (4 tarefas, 60%, 80%, 3 falhas seguidas, reteste em 30 dias) | **[OPINIAO]**: nenhum paper da limiar. Sao constantes no topo do `operarios.py`; ajuste com o historico real | - |
| Evidencia por nivel de brief | Achado de revisor: prova com brief 3 nao vale pra brief 2 (reproduzido) | registro local |
| Licao so de tarefa que passou; erro so de falha confirmada | ExpeL: extrair licao a partir de reflexoes piorou o resultado (29% x 39%), e extrator mais fraco tambem (32% x 39%) **[MEDIDO, conferido]** | arxiv.org/abs/2308.10144 |
| Avisos vencem sozinhos | So contam os ultimos 20 registros do par: erro que parou de acontecer sai da ficha (equivale a remover licao sem confirmacao, como no ExpeL) | - |
| `conferir` le o modelo real | Bug aberto de subagente ignorando o modelo, com relato de 1.149 de 1.371 subagentes rodando em Opus (espelho de terceiro, nao conferido); #43869 aberta **[conferido]** | github.com/anthropics/claude-code/issues/43869 |
| `model` sempre explicito | "Modelo mais capaz disponivel" foi resolvido errado com a sessao acima do Opus **[USO REAL, conferido]** | github.com/obra/superpowers/issues/2096 |

## 4. Conferir, corrigir, contexto

| regra | evidencia | fonte |
|---|---|---|
| O chefe roda o ACEITE; "feito" e alegacao | MAST tem categoria inteira de falha de verificacao; implementador reportou DONE com processo ainda vivo **[MEDIDO + USO REAL]** | arxiv.org/abs/2503.13657, obra/superpowers#2430 |
| Aceite tem que conseguir falhar | Reflexion: teste gerado pelo proprio agente deu falso positivo em 16,3% no MBPP x 1,4% no HumanEval **[MEDIDO, conferido]** | arxiv.org/abs/2303.11366 |
| Teto de 3 rodadas; sem progresso troca de operario | Repetir com o mesmo agente tende a repetir o erro (MAST, repeticao de passo); sous-chef para por arvore igual ou mesma falha; em teste local, 2 de 2 chefes sem a skill assumiram a tarefa apos 2 voltas iguais e 2 de 2 com a 1a versao da skill reenviaram pro mesmo operario **[MEDIDO local, n pequeno]**. A ordem exata da escada e **[OPINIAO]** | github.com/tomascupr/sous-chef, teste local |
| Teste direcionado por tarefa, suite no fim; resumo no contexto | Porte de 15 tarefas: 39 subagentes, contexto do coordenador em 830 mil tokens sem compactar, US$ 154,83, 53 execucoes da suite inteira **[USO REAL, conferido]** | github.com/obra/superpowers/issues/2612 |
| Revisor so pra julgamento | Revisor gastava 5 a 9 min em fato que o controlador resolve com 1 comando **[USO REAL]** | obra/superpowers#2054 |
| Sem escrita no git com executor vivo | Controlador commitou arquivos de um implementador em background **[USO REAL]** | obra/superpowers#2520 |
| Executor nao apaga por curinga | Subagente apagou temporarios de outros no scratchpad compartilhado **[USO REAL, so titulo lido]** | anthropics/claude-code#104804 |
| Arquivo de estado em trabalho longo | Queda no meio re-despachou trabalho ja commitado; sous-chef guarda o contador em arquivo e le o arquivo apos compactar **[USO REAL]** | obra/superpowers#2293, tomascupr/sous-chef |
| `retomar` e hook depois de compactar ou retomar a sessao | Superpowers reinjeta contexto por hook SessionStart com matcher `startup, clear, compact`; a doc do Claude Code lista `compact` e `resume` como origem da sessao e soma o stdout do hook ao contexto; em uso real, uma sessao reiniciada no meio da obra voltou sem saber quais operarios ja tinha despachado **[OFICIAL + USO REAL, conferido]** | github.com/obra/superpowers (hooks/hooks.json), code.claude.com/docs/en/hooks.md |
| Operario derrubado por limite de uso sobe de modelo e vira `anulado` | sous-chef usa Sonnet como reserva quando o worker principal estoura a cota no meio da tarefa **[USO REAL, so o README lido]** | github.com/tomascupr/sous-chef |
| Tabela de precos editavel e rotulo de estimativa no `custo.py` | ccusage deixa sobrescrever preco por modelo num arquivo de config; Claude-Code-Usage-Monitor separa numero oficial de estimativa local **[USO REAL, conferido no README]** | github.com/ryoppippi/ccusage, github.com/Maciek-roboblog/Claude-Code-Usage-Monitor |
| Achado menor vai pro relatorio | Achados adiados sumiram junto com a pasta de trabalho **[USO REAL]** | obra/superpowers#2253 |

## 5. Esforco, cache e versao

De duas fontes proprias, de dezembro de 2026: **uso real** (os transcripts que ainda estavam no disco em 22/12, uns 30 dias: 2.288 despachos, 1.123 executores; a parcela de custo por esforco sai dos 1.213 agentes desde 30/11) e **bancada** (81 execucoes isoladas da mesma tarefa em modelos e esforcos diferentes: 3 tarefas de codigo com teste escondido, 1 leitura de 14 perguntas com pegadinhas, 1 revisao de commit com 12 defeitos plantados e 4 iscas). Uso real nao e experimento: tarefa mais dificil tende a ir pro esforco maior. A bancada compara igual com igual, mas e pequena.

| regra no SKILL.md | evidencia | fonte |
|---|---|---|
| Todo despacho leva `effort` | Sem ninguem pedir (nenhum de 2.288 despachos), 73% do custo dos agentes saiu em Opus `xhigh` ou `max`, herdado da sessao **[MEDIDO, uso real]**. Ordem: variavel de ambiente, parametro da chamada, arquivo do papel, esforco de quem abriu, nivel da sessao se o modelo e o mesmo **[OFICIAL, conferido]** | transcripts do autor; code.claude.com/docs/en/sub-agents e /model-config |
| Teto em `high` | Mesma tarefa, Opus 5.5: `xhigh` gasta 2,5 a 3 vezes o `high` por 1,4 a 2,7 pontos; `high` gasta 1,4 a 1,6 vez o `medium` por 1,8 a 2,5 pontos **[OFICIAL, conferido]**. No uso real, tela de design passou de primeira 9 de 9 em `high`, 52 de 66 em `xhigh`, 8 de 9 em `max`; por resposta, em tarefas do mesmo tamanho, `xhigh` custou de 16% a 83% mais **[MEDIDO]** | platform.claude.com/docs (effort); transcripts |
| Haiku sai em `high` | Leitura: `high` acertou 14 de 14 nas 4 rodadas; `medium` errou 1 fato numa rodada e ignorou o formato pedido em outra, pelo mesmo preco. Codigo: 9 de 9 nos dois **[MEDIDO, bancada, n pequeno]** | bancada |
| Sonnet sai em `medium` | `low`, `medium` e `high` passaram tudo (9 de 9 no codigo, 14 de 14 na leitura); na revisao, `medium` achou 10 a 11 dos 12 e `high` 11. `high` custou de 9% a 36% mais **[MEDIDO, bancada]** | bancada |
| Opus em `high` so em design, coordenacao e revisao | Sao os tipos sem checagem executavel que pegue o erro. Na revisao, `medium` achou 11, `high` 11 a 12, `xhigh` 11 a 12 com 23% mais gasto que o `high`. Nenhum esforco mordeu isca **[MEDIDO, bancada]**. No uso real, revisor Opus em `high` confirmou 6,2 achados por revisao e em `xhigh` 7,2, com a mesma mediana (5), mas cada achado confirmado custou 1,4 vez mais em `xhigh`; o Sonnet confirmou 4,8 **[MEDIDO, 164 revisoes com placar]** | bancada; registro |
| Trocou o modelo da ficha, troca o `effort` junto | Num teste, o chefe subiu o revisor pra Opus e manteve o `medium` que a ficha dava ao Sonnet. A regra foi pro texto e pra linha `regra:` da ficha; nas 3 sessoes seguintes o revisor saiu em `high` **[MEDIDO, n pequeno]** | teste de comportamento |
| O texto muda o que o chefe faz | Mesma obra de 3 partes, sessao em `xhigh`. Texto antigo: 0 de 12 despachos com `effort`, revisor Opus em `xhigh` nas 3 sessoes. Texto novo: 20 de 20 com `effort`, e os 2 mestres despacharam a onda em primeiro plano (o do texto antigo, nao). As 8 passaram em todos os testes escondidos; as do chefe custaram em media 19% menos **[MEDIDO, 8 sessoes]** | teste de comportamento |
| Haiku na repeticao com brief 3 | Nas 3 tarefas de codigo e na leitura, acertou igual ao Sonnet por 1/6 a 1/10 do preco **[MEDIDO, bancada]** | bancada |
| Agente parado volta caro | 20% do custo dos agentes foi reescrever contexto com o cache frio (mais de 5 minutos parado), metade nos mestres, acordados uma vez por entrega **[MEDIDO, uso real]** | transcripts |
| Mestre despacha em onda, em primeiro plano | 3 agentes na mesma mensagem com `run_in_background: false` comecaram no mesmo segundo e o pai acordou uma vez **[MEDIDO, teste direto]**. O quanto isso economiza numa obra inteira ainda nao foi medido | teste local |
| Mestre e engenheiro compactam em 300 mil | Simulado sobre os transcripts: 16% a 17% menos custo nesses papeis; em 200 mil, 22%, com o triplo de compactacoes **[SIMULADO]**. Designer fica de fora: perder os prints da referencia sai mais caro | simulacao local |
| Cache de 1 hora nao compensa | Simulado: 2% menos no total, mas leitor 32% e revisor 11% mais caros; a opcao vale pra todos de uma vez **[SIMULADO]** | simulacao local |
| Reprovacao expira com a versao nova | Os niveis de esforco sao recalibrados a cada modelo e o Opus 5.6 em `medium` passou o 5.5 no melhor esforco dele **[OFICIAL]**: reprovar o novo pelo erro do velho custa dinheiro | anuncio e doc dos modelos 5.6 |
| Licao do projeto primeiro | 28 das 42 licoes da ficha vinham de um projeto so e apareciam em todos os outros **[MEDIDO]** | registro |
| O aviso de ACEITE le o arquivo citado | 43 de 69 avisos "brief sem ACEITE" eram falso alarme: o brief morava num arquivo e o prompt so apontava pra ele **[MEDIDO]** | transcripts |
| So a ultima mensagem vale | 5 de 1.123 executores e 1 das 81 execucoes da bancada entregaram o relatorio e depois responderam a um aviso de comando em segundo plano; o chefe recebeu so a segunda mensagem **[MEDIDO]** | transcripts; bancada |
| Cada linha do registro guarda so o trabalho da tarefa dela | 65 operarios receberam mais de uma tarefa (186 linhas): com o transcript inteiro em cada linha, a soma do custo saia 40% maior **[MEDIDO]** | registro |
| Uma copia de trabalho por executor no mesmo arquivo | 5 tarefas ao mesmo tempo num arquivo de 2.900 linhas, cada uma na sua worktree: nenhum conflito na juncao **[MEDIDO, 1 caso]** | obra desta skill |

## O que o uso real ensinou

- Em uso real medido, cerca de 80% do custo foi reler contexto a cada resposta (cache), nao o que se escreve: cortar respostas rende mais que cortar texto; brief e relatorio desenhados custam menos de 1%.
- Medido no registro do autor (267 tarefas em 9 dias, 129 de escrita, tamanho lido nos transcripts dos operarios): escrita que o operario fechou em menos de 30 respostas ate a PRIMEIRA entrega passou de primeira 62 de 79 vezes; com 30 ou mais, 20 de 44. So no modelo intermediario a diferenca e a mesma (58 de 74 contra 11 de 23), entao nao e efeito do modelo. A conta usa o tamanho ate a primeira entrega porque a correcao soma respostas no mesmo transcript (mediana de 56% a mais) e inflaria a tarefa que errou. Tamanho do brief, numero de passos numerados e numero de arquivos citados nao previram o erro; brief mais longo acertou mais (56% abaixo de 6 mil caracteres, 69% a 75% acima). Dai a regra "um objetivo por tarefa". Em dezembro, com mais tarefas, a diferenca encolheu e ficou so em edicao logica (118 de 135 abaixo de 30 respostas, 44 de 65 dali pra cima); em teste, debug e tela nao apareceu. Por isso a linha `tamanho:` da ficha passou a ser por tipo.
- No mesmo registro, o modelo maior como executor rodou 24 tarefas, passou 9 de primeira e respondeu por 53% de toda a saida; eram tarefas grandes com brief nivel 2. Dai "tarefa menor e brief nivel 3 antes de modelo maior" e a parte `opus em execucao` do `resumo`.
- 18 das 43 entregas que nao passaram de primeira voltaram por falta no brief, nao por erro do operario, e a ficha punia o modelo do mesmo jeito (mandava subir o effort). Dai a rodada registrada sem `--erro` e com `--licao` nao contar contra o modelo e aparecer em `faltou no brief:`.
- 29 de 35 erros foram registrados sem classe, e por isso so 1 aviso nasceu na ficha inteira. Regra escrita nao bastou: o `registrar` passou a recusar erro sem classe.
- Revisao registrada como "de primeira" 68 de 68 vezes nao diz se o revisor achou alguma coisa. Dai `--achados` e `--confirmados`: sem esse placar nao da pra saber se o revisor no modelo maior paga o que custa.
- Papeis de agente criados no meio de uma sessao so ficam disponiveis em sessao nova; o caminho alternativo (agente generico mais as regras coladas) funciona.
- Sem a definicao dos tipos de tarefa, o chefe classificou uma migracao grande como edicao simples e mandou pro modelo barato; dai a tabela de tipos e a regra "na duvida, logica".
- Revisor independente achou defeitos que os testes do executor nao pegavam, inclusive regressoes introduzidas pelas CORRECOES; desfazer a correcao e ver o teste cair pega teste que nao prova nada.
- Parte dos erros foi do brief do chefe, nao do operario (mensagem de erro que o outro lado nao tratava, teste nao exigido): confira quem consome o que o brief decidiu.
- No modo god, a planta fechada antes do despacho evita adendos caros e contradicoes, e o engenheiro presente demais vira o andar mais caro; premissa de fato na planta leva `arquivo:linha`, e o operario deve dizer "nao achei" em vez de confirmar.

Precos de API citados em qualquer lugar mudam: confira os precos atuais antes de usar os numeros.

- Medido em 24/11/2026: "de primeira" so vale o que o ACEITE mede. Num site inteiro, 14 de 16 tarefas de tela passaram de primeira (aceite de build, teste e script) e o dono reprovou o visual; a previa aprovada tinha sido refeita por 13 operarios Sonnet, um pedaco cada, sem skill de design. Por isso `design` e tipo proprio (um autor por tela, opus, prova por print, sem descida de modelo) e existe o comando `reprovar`, que leva o veredito do dono pro registro.

## 6. O que nao tem evidencia

- Ordem exata da escada de correcao e todos os limiares numericos.
- Se brief nivel 3 pro Haiku sai mais barato que Sonnet com brief 2 (o chefe gasta token caro pra escrever o brief). A ficha mostra os dois; decida pelo custo da leitura que o brief exige.
- Quanto a onda, o esforco no arquivo do papel e a compactacao dos mestres economizam JUNTOS numa obra de verdade: a conta e simulada ou medida em pedacos. A linha `esforco:` da ficha mostra o antes e o depois conforme as tarefas entram.
- O custo gravado no registro e a preco de tabela da API; quem usa plano paga de outro jeito. Serve pra comparar esforco e modelo, nao pra prever a fatura.
