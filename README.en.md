<!-- uso-real:img-banner:inicio -->

<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/img/en/banner-escuro-estreito.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/en/banner-escuro.svg">
  <source media="(max-width: 600px)" srcset="docs/img/en/banner-claro-estreito.svg">
  <img alt="orquestrador: Claude Code plugin with a lead, Haiku and Sonnet workers and a scorecard that learns" src="docs/img/en/banner-claro.svg" width="100%">
</picture>

<!-- uso-real:img-banner:fim -->

<p align="center"><a href="README.md">Português</a> · <b>English</b></p>

<p align="center">
  <img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude%20Code-plugin-D97757">
  <img alt="Python 3, no dependencies" src="https://img.shields.io/badge/Python%203-no%20dependencies-3776AB">
  <a href="https://github.com/gbertelliti-collab/claude-skills/actions/workflows/testes.yml"><img alt="Tests" src="https://github.com/gbertelliti-collab/claude-skills/actions/workflows/testes.yml/badge.svg"></a>
  <img alt="MIT license" src="https://img.shields.io/badge/license-MIT-blue">
  <img alt="Last commit" src="https://img.shields.io/github/last-commit/gbertelliti-collab/claude-skills?label=last%20commit">
</p>

<p align="center">
  <a href="#real-usage-numbers">Real usage</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#install">Install</a> ·
  <a href="#getting-updates">Updates</a> ·
  <a href="#how-to-use">How to use</a> ·
  <a href="#whats-in-the-plugin">What's inside</a>
</p>

A long Claude Code session on a large model gets expensive because it rereads the whole context on every reply. The **orquestrador** (orchestrator) makes the session work as a lead: it splits the job into independent parts, hands each part to a cheap worker (Haiku or Sonnet) with a designed brief, checks the delivery by running the acceptance check itself, and logs the result. From that log comes a scorecard that says, per task type, which model gets the next one and how much detail the brief needs.

```bash
claude plugin marketplace add gbertelliti-collab/claude-skills
claude plugin install orquestrador@gbertelli-skills
```

Then just ask for work with 2 or more parts ("usa os operários" (use the workers), "divide o trabalho" (split the work), "faz em paralelo" (do it in parallel)). The skill files are written in Portuguese; Claude reads them as is, and you can ask in English.

## Real usage numbers

<!-- uso-real:periodo:inicio -->

Everything below comes from the engine's own log and from Claude Code transcripts, in real work between Nov 15, 2026 and Dec 23, 2026. None of it is an estimate: these are counts. The aggregate snapshot is in [`docs/uso-real.json`](docs/uso-real.json) and the charts are generated from it by [`docs/graficos.py`](docs/graficos.py).

<!-- uso-real:periodo:fim -->

<!-- uso-real:img-numeros:inicio -->

<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/img/en/numeros-escuro-estreito.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/en/numeros-escuro.svg">
  <source media="(max-width: 600px)" srcset="docs/img/en/numeros-claro-estreito.svg">
  <img alt="2,072 tasks delegated, 84% passed first try, 25 went back to the lead, 11% of the cost on Haiku and Sonnet agents" src="docs/img/en/numeros-claro.svg" width="100%">
</picture>

<!-- uso-real:img-numeros:fim -->

### What workers get right and where they slip

<!-- uso-real:img-tipos:inicio -->

<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/img/en/tipos-escuro-estreito.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/en/tipos-escuro.svg">
  <source media="(max-width: 600px)" srcset="docs/img/en/tipos-claro-estreito.svg">
  <img alt="Result by task type: logic edit 352 of 478 first try; review 307 of 308 first try; web research 274 of 283 first try; reading 196 of 208 first try; tests 144 of 186 first try; front end 124 of 160 first try; coordination 106 of 137 first try; design 69 of 93 first try; debug 58 of 71 first try; search 21 of 22 first try; mechanical edit 15 of 16 first try; writing 12 of 15 first try; data and SQL 9 of 9 first try; one other type 59 of 86 first try" src="docs/img/en/tipos-claro.svg" width="100%">
</picture>

<!-- uso-real:img-tipos:fim -->

<!-- uso-real:tipos-texto:inicio -->

- **Reading, research and review:** 798 of 821 tasks passed on the first check; Haiku got 109 of them and passed 102 first time.
- **Writing code (logic edits and front end):** 476 of 638 passed on the first check; of the other 162, the worker itself fixed 157, 1 went to a bigger model and the lead finished 4.
- **Overall:** of the 326 that did not pass first time, the worker itself fixed 298 within 6 correction rounds, 3 went to a bigger model and the lead finished 25.

<!-- uso-real:tipos-texto:fim -->

Reading, researching and reviewing are what is most worth delegating. Writing code is where checking pays off: what does not pass on the first check only closes because the lead runs the acceptance check, sees it fail and sends it back for correction, instead of accepting the worker's "done".

<!-- uso-real:modelos:inicio -->

| model | tasks | first try | replies per task | output per task | peak context |
|---|---:|---:|---:|---:|---:|
| Haiku | 146 | 132 (90%) | 8 | 14k tokens | 102k |
| Sonnet | 1,421 | 1,192 (84%) | 15 | 16k tokens | 117k |
| Opus | 466 | 392 (84%) | 79 | 108k tokens | 360k |
| Fable | 32 | 24 (75%) | 29 | 74k tokens | 256k |

<!-- uso-real:modelos:fim -->

The last three columns are medians. The overall rate misleads when models did different work: more than half of the Opus tasks were review and coordination, and review almost always counts as "first check". Writing code (logic edits and front end) it passed the first check less often than Sonnet, on much larger tasks, as the replies and output columns show. The full table below splits it by type.

<details>
<summary>Full table: task type by model</summary>

<br>

Each cell is "passed on the first check / tasks".

<!-- uso-real:tipo-modelo:inicio -->

| type | Haiku | Sonnet | Opus | Fable |
|---|---:|---:|---:|---:|
| logic edit | 12 / 14 | 326 / 436 | 14 / 28 | |
| review | | 145 / 145 | 161 / 162 | 1 / 1 |
| web research | 27 / 29 | 246 / 253 | 1 / 1 | |
| reading | 68 / 72 | 127 / 135 | 1 / 1 | |
| tests | 3 / 5 | 139 / 173 | 0 / 6 | |
| front end | 7 / 9 | 83 / 110 | 32 / 39 | |
| coordination | | | 92 / 122 | 14 / 15 |
| design | | 0 / 9 | 69 / 84 | |
| other | | 44 / 62 | 6 / 7 | 9 / 16 |
| debug | | 46 / 59 | 12 / 12 | |
| search | 7 / 8 | 14 / 14 | | |
| mechanical edit | 8 / 9 | 5 / 5 | | |
| writing | | 8 / 11 | 4 / 4 | |
| data and SQL | | 9 / 9 | | |

<!-- uso-real:tipo-modelo:fim -->

</details>

### Where the cost goes

<!-- uso-real:img-custo:inicio -->

<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/img/en/custo-escuro-estreito.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/en/custo-escuro.svg">
  <source media="(max-width: 600px)" srcset="docs/img/en/custo-claro-estreito.svg">
  <img alt="Share of agents and share of cost by model: Opus 30.5% of agents and 79.8% of cost; Sonnet 60.0% of agents and 10.5% of cost; Fable 1.6% of agents and 9.6% of cost; Haiku 7.8% of agents and 0.1% of cost" src="docs/img/en/custo-claro.svg" width="100%">
</picture>

<!-- uso-real:img-custo:fim -->

<!-- uso-real:custo-texto:inicio -->

Measured by `custo.py` over the same 24 sessions, whole: 2,250 agents (the 24 session leads are counted) and 147,244 replies.

- **Haiku and Sonnet on the bill:** the 1,527 Haiku and Sonnet agents are 68% of the agents and 11% of the cost.
- **Rereading vs. writing:** 78% of the cost is rereading context on every reply (40% cache reads, 38% cache writes); what the models write is 22%.
- **By role:** session leads take 32%; generic agents (`general-purpose`), 7.8%; `orq-executor` executors, 19%; `orq-designer` screen authors, 16%; `orq-revisor` reviewers, 4.5%; `orq-mestre` foremen, 15%; `orq-engenheiro` engineers, 2.0%; `orq-leitor` readers, 0.7%; workflow agents, 2.9%; agents from outside the plugin, 0.4%.
- **Simulation:** 20% fewer replies cuts 20% of the cost; shrinking each agent's starting context by 20k tokens cuts 4.4%.

<!-- uso-real:custo-texto:fim -->

Among the workers, what weighs most is effort. Cost per task relative to the median Sonnet task:

<!-- uso-real:esforco:inicio -->

| model and effort | tasks | first try | replies per task | cost per task | share of cost |
|---|---:|---:|---:|---:|---:|
| Opus at `xhigh` | 344 | 83% | 81 | 16x | 54% |
| Sonnet at `medium` | 1,337 | 84% | 15 | 1x | 18% |
| Opus at `max` | 53 | 79% | 142 | 34x | 17% |
| Fable at `high` | 25 | 76% | 27 | 15x | 5.5% |
| Opus at `high` | 62 | 94% | 49 | 7.4x | 4.0% |
| Sonnet at `high` | 23 | 96% | 15 | 1.1x | 0.3% |
| Haiku at `medium` | 144 | 90% | 8 | 0.07x | 0.1% |

`xhigh` and `max` alone: 397 of 1,990 tasks (20%) and 71% of the workers' cost.

<!-- uso-real:esforco:fim -->

Real use is not an experiment: harder tasks tend to go to the bigger model. But nobody chose the effort: in 2,288 dispatches read from the transcripts, none asked for `xhigh` or `max`. An agent with no `effort`, on the same model as the session, inherits the session's level, and the session was on `xhigh` or `max`.

A cheap model at work barely shows up in the bill, and what costs money is rereading, not writing. That is why the skill tells the lead to batch calls and write a well-designed brief, instead of saving on the brief text.

### What the scorecard learned on its own

Lessons the log kept from tasks that passed on the first check and that now go into the following briefs:

| task type | lesson |
|---|---|
| reading | Closed questions, each with a letter, and the order to answer "does not say" when the material does not say. The answer comes back checkable line by line. |
| web research | Ask for the copied excerpt, not a paraphrase, and read the documentation through the page's `.md`: the automatic summary swaps words. |
| logic edit | List in the brief all occurrences of the pattern (a grep), not just the one from the finding. The worker fixes one and leaves its sibling. |
| front end | The worker's CSS goes in its own file, with a mandatory prefix on every selector. It does not leak into the rest and is checked with 1 grep. |
| tests | Environment ready from the lead and a numbered script: 9 checks on the first try in 3.5 minutes. |
| review | Ask for proof by execution. In one engine review, 15 findings and all 15 confirmed. |
| coordination | Blueprint with the facts already measured and a numeric acceptance check: a whole workstream in 16 replies from the foreman. |

### What nine days of use changed in the plugin

The analysis was done on 2026-11-23, with the log at 267 tasks across 12 projects (the numbers above come from a snapshot taken later, which already includes the tasks of this very change). It turned up five weak spots, and each one became a change in the engine or a rule in the skill:

| what the log showed | what changed |
|---|---|
| A writing task the worker closed in fewer than 30 replies before its first delivery passed the first check 62 times out of 79 (78%). With 30 or more, 20 out of 44 (45%). | Rule "one goal per task". The engine records the size up to the first delivery, the scorecard shows a `tamanho:` line with the numbers from your own log, and `registrar` warns when a large task needed a fix. |
| Opus as an executor ran 24 tasks, passed 9 on the first check and produced 53% of all output. Those were large tasks with a less detailed brief. | Rule "smaller task and a more detailed brief before a bigger model". The closing line shows `opus em execucao: ...`. |
| 18 of the 43 deliveries that did not pass the first check came back because the lead's brief was missing something, and the scorecard penalised the model anyway. | A round logged as a gap in the brief does not count against the model and shows up in the scorecard under `faltou no brief:`. |
| 29 of 35 errors were logged without a class, so the scorecard produced almost no warnings. | `registrar` refuses an error without a class and lists the classes. The `reclassificar` command fixes old ones. |
| Reviews logged as "first check" 68 times out of 68 say nothing about whether the reviewer found anything. | A review is logged with `--achados` (findings) and `--confirmados` (confirmed), and the scorecard shows the score per reviewer model. |

Size is counted up to the first delivery because a fix adds replies to the same transcript and would make the task that failed look bigger. Brief length did not predict errors: longer briefs passed more often.

### Design is the exception

On 2026-11-24 the log said screens were going well (14 of 16 screen tasks passed on the first check in the previous 24 hours) and the owner found the look of a whole site poor. Both were right, because they measured different things: "first check" meant passing the acceptance check, and that check was build, tests and scripted measurements. The preview the owner had approved was rebuilt by 13 Sonnet workers, one piece each, from a text brief, with no design skill loaded. The plugin now treats design like this:

| what use showed | what the plugin does now |
|---|---|
| A screen the owner judges by eye was logged as `front`, and the scorecard routed Sonnet (and was already proposing a Haiku trial). | Its own type, `design`: Opus route, no promotion to a smaller model and no experiment. The scorecard shows a `regra:` (rule) line. |
| The look of one screen was split among several workers, and none of them held the whole screen. | One author per screen: the lead designs the first one with the design skill loaded; once the direction is approved, one `orq-designer` per screen. Sonnet workers only wire data after the look is approved. |
| The approved preview was ported "for content and tone only". | The preview is the contract: porting means copying the look and proving it side by side with screenshots on desktop and phone. |
| The site only improved once the owner said to use their other projects as reference. | Before designing, the lead looks for what the owner already approved in earlier projects (`DESIGN.md`, tokens, finished screens) and puts the path in the brief. A new project does not start from a blank look. |
| The log had no way to know the owner rejected it after "done". | `operarios.py reprovar` removes the "first check" from the task and stores the error with its class; three rejections of the same kind become a scorecard warning. |
| The lead only found the routing mistake afterwards. | The dispatch hook warns on the spot: design on Sonnet or Haiku, design sent to `orq-executor`, a design brief with no screenshot or no reference, and a `front` task that looks like design. |

### What one more week showed

On 2026-11-30 the log had 862 tasks. Of the 412 new ones, almost all came from one large god-mode job with several foremen at once. The analysis read the log and that job's transcripts. The snapshot at the top of this section is newer, from 2026-12-23, and leaves out voided tasks.

| what use showed | what the plugin does now |
|---|---|
| In a single day, 91 dispatches were refused by Claude Code's limit of 20 agents per session. One foreman retried 26 times and more than 20 tasks had to be voided. | `operarios.py vivos` counts the agents still running and the dispatch hook warns when 2 slots are left. A refused dispatch is not retried: wait for a delivery to come back. |
| 8 of the week's errors were the shared folder left not compiling (up to 17 minutes, blocking everyone else's checks) or a revert-to-prove test leaking into another front. | In a shared folder, the proof that a test fails without the change uses a switch that turns the change off, asked for in the brief, or a copy. A large change is born in a new file and swapped in at the end. |
| In the measured job, agents with more than 120 replies were 14% of the agents and took 60% of the agents' cost: every reply re-reads a context that only grows. Two screen tasks stopped at 133 and 98 replies when the session dropped. | A long task gets a notes file in the brief, and the continuation goes to a new worker that reads the notes. `registrar` warns when a task closed with 200 replies or more. |
| In the same job, Opus and Fable as executors added up to 17% of the cost, and the larger-model warning fired only once per task type in the whole session, which lasted weeks. | The warning fires once a day and carries each model's first-check rate and output from your own log. |
| The cost report lumped 138 workflow agents into "others" and only took the full session id. | `custo.py` has its own row for workflow agents and accepts an id prefix. |

One warning from the previous round worked: reviews logged with a score went from 3 of 8 to 34 of 42, with 185 findings and 156 confirmed by the lead. The size rule, on the other hand, stopped showing in the first-check rate (72% under 30 replies, 77% above) and the scorecard dropped its `tamanho:` line by itself; size still weighs on cost.

### What the model change showed

Opus 5.6 and Sonnet 5.6 came out on 2026-12-21. Instead of just swapping names, the skill was measured again in three ways: the whole log, five weeks of it; a bench of 81 runs with known answers (three coding tasks with hidden tests, one 14-question reading with traps, and one review with 12 planted defects); and the same small job handed to leads running the old and the new skill.

| what was measured | what the plugin does now |
|---|---|
| Opus on `xhigh` and `max` took most of the workers' cost and did not pass the first check more often than on `high` (table above). | Every dispatch carries `model` and `effort`, both from the scorecard, capped at `high`. The roles carry their effort in the file, and the hook warns when a worker is about to run on `xhigh` or `max`. |
| The scorecard knew neither the effort nor the cost of each task. | The log stores the model version, the effort that really ran and the cost, and the scorecard shows an `esforco:` (effort) line with the first-check rate and cost of each one. `operarios.py completar` fills in old tasks while the transcript still exists (Claude Code deletes them after about 30 days). |
| With a detailed brief, Haiku tied with Sonnet on the bench (9 of 9 in code, 14 of 14 in reading) for 1/6 to 1/10 of the cost. | Haiku runs on `high`, which cost the same as `medium` and followed the requested format better. The scorecard keeps proposing the experiment, type by type. |
| In the review with planted defects, Opus on `high` found 11 to 12 of the 12, the same as `xhigh`, which cost 23% more. Sonnet found 10 to 11. | An Opus reviewer on `high` only for money, access, security and migrations. For the rest, Sonnet on `medium`. |
| A new model came out and the scorecard punished it for the old one's mistakes. | A rejection only counts for the version that failed. With 4 tasks on the new version, only those count. |
| 20% of the workers' cost was rewriting context that had gone cold (more than 5 minutes idle), half of it in the foremen, woken up once per delivery. | The foreman dispatches the whole wave in the foreground and wakes up once. Each engineer visit is a new engineer reading the blueprint. A large idle agent gives way to a new one that reads the notes. |
| A worker that got more than one task counted the full cost on every line, and the sum came out 40% too high. | Each line stores only the work of its own task. |
| 5 of 1,123 executors lost their report: a background command finished after the final answer, and the lead only gets the last message. | A rule in every role: nothing left running in the background at delivery time. |
| Claude Code raised the limit of agents per session from 20 to 64. | `operarios.py vivos` and the hook warn 2 slots before the new limit. |

In the small job (three parts, session on `xhigh`), the two leads with the old skill passed no effort in any of the 8 dispatches, and the Opus reviewer ran on `xhigh`. The three with the new one passed it in all 12, delivered the same result (every hidden test) and cost 19% less on average. In the foreman role, both runs with the new text dispatched the wave in the foreground; the one with the old text did not. These are few runs: they show the behaviour, they do not guarantee the savings. How much the wave and the compaction save in a large job has not been measured yet.

> [!NOTE]
> Read the numbers at the size they have: one user and a few weeks of use. "First check" means it passed the lead's first check, and the lead runs the acceptance check itself. Cost is tokens weighted by each model's API price, not an invoice. Your scorecard starts empty and will reach your own numbers.

## How it works

<!-- uso-real:img-ciclo:inicio -->

<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/img/en/ciclo-escuro-estreito.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/en/ciclo-escuro.svg">
  <source media="(max-width: 600px)" srcset="docs/img/en/ciclo-claro-estreito.svg">
  <img alt="Lead's cycle: scorecard, split, brief, dispatch, check (if it did not pass, correct in up to 3 rounds) and log; the log feeds the scorecard, which learns" src="docs/img/en/ciclo-claro.svg" width="100%">
</picture>

<!-- uso-real:img-ciclo:fim -->

- **The lead decides, the worker executes.** Architecture, business rules, deploy and the verdict of "done" stay with the session. The worker receives the goal, scope, sources, constraints, delivery format and the acceptance check that will be run.
- **"Done" without proof is not done.** The lead runs the acceptance check itself, and an acceptance check that cannot fail is worthless: for money, access and security, undo the change, see the test fail and restore.
- **Whoever errs gets a better brief before a bigger model.** The ladder is a more designed brief, then more effort, then a model one level up. On the third round without a fix, the lead does it.
- **The route is measured, not opinion.** A cheaper model only becomes the route for a task type after proving it can handle it, and the scorecard proposes the experiment where there is no proof yet.
- **The model and effort that ran are checked.** `operarios.py conferir` reads each worker's real model and effort from the transcript and flags anyone that came out different from what was requested.

### The roles

| role | model and effort | does | does not do |
|---|---|---|---|
| `orq-leitor` | Haiku on `high` | search, reading, research with sources | edit files |
| `orq-executor` | Sonnet on `medium` | code, tests, data scripts, screens, writing, only in the files of the scope | decide design, leave the scope |
| `orq-designer` | Opus on `high` | one whole screen the owner judges by eye: loads the design skill and proves it with screenshots | split the screen, invent a visual direction with no reference |
| `orq-revisor` | Sonnet on `medium` (Opus on `high` for money and security) | review another's delivery and give a verdict | fix |
| `orq-mestre` | Opus on `high` | run a whole workstream in god mode | change the contract between workstreams |
| `orq-engenheiro` | Fable on `high` | the 3 visits of god mode | dispatch workers, edit code |

### God mode, for big jobs

When the job splits into 2 workstreams that do not touch and goes past about 8 tasks, the lead becomes an engineer and leaves the job site: it makes 3 visits (the analysis that becomes the blueprint, the consultation when a foreman gets stuck, the final inspection) and leaves 2 foremen running the workers.

<!-- uso-real:img-modo-god:inicio -->

<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/img/en/modo-god-escuro-estreito.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/en/modo-god-escuro.svg">
  <source media="(max-width: 600px)" srcset="docs/img/en/modo-god-claro-estreito.svg">
  <img alt="God mode: an engineer on Fable makes 3 visits; 2 foremen on Opus each run one workstream, each with a Haiku reader, a Sonnet executor and a Sonnet reviewer" src="docs/img/en/modo-god-claro.svg" width="100%">
</picture>

<!-- uso-real:img-modo-god:fim -->

<!-- uso-real:modo-god-texto:inicio -->

In real use, 705 of the 2,250 agents ran this way, on the second floor (a worker opened by a foreman), and cost 18% of the total; the 99 foremen added up to 15%.

<!-- uso-real:modo-god-texto:fim -->

The expensive floor is the engineer, which is why it only makes visits. Details in [`modo-god.md`](plugins/orquestrador/skills/orquestrador/modo-god.md).

## Install

In the terminal:

```bash
claude plugin marketplace add gbertelliti-collab/claude-skills
claude plugin install orquestrador@gbertelli-skills
```

Inside a session, the equivalent is `/plugin marketplace add gbertelliti-collab/claude-skills` and `/plugin install orquestrador@gbertelli-skills`. Check with `claude plugin list` and open a new session: roles installed in the middle of a session only show up in the next one.

**Requirements**

- Claude Code with support for plugins and marketplaces.
- Python 3 on the PATH (`python`, `python3` or `py -3`). The engine uses only the standard library.
- The models `haiku`, `sonnet` and `opus` available on your account (and `fable`, if you will use the god mode engineer).
- Optional, for the `provar-na-tela` skill: the `playwright-cli` CLI, or the built-in browser of the Claude Code desktop app, or Chrome, Chromium or Edge with the Python package `websocket-client`.

## Getting updates

Claude Code only turns on auto-update by itself for official marketplaces. For a third-party marketplace like this one, it comes turned off and the publisher cannot turn it on for you. It is a one-time setting, and the plugin helps you do it:

**The plugin asks.** In the first session after installing, it notices that auto-update is off and asks Claude to tell you and ask whether you want it on. If you say yes, Claude runs an engine command that adds `autoUpdate: true` to the marketplace entry in your `settings.json` (and keeps a copy of the file next to it). If you say no, it does not ask again. With no answer, it reminds you at most once a week, three times in total. It never turns it on by itself.

**The desktop app needs one more key.** The desktop app opens every session with background updates turned off (`DISABLE_AUTOUPDATER=1`), and with that the plugin update pass does not run either, even when it is on for the marketplace. When the plugin detects this case, the same "yes" also writes `FORCE_AUTOUPDATE_PLUGINS=1` to the `env` block of `settings.json`, which is Claude Code's variable for keeping only plugin updates on.

**Or through the menu**, in the terminal:

1. In a session, run `/plugin` and open the **Marketplaces** tab.
2. Select `gbertelli-skills` and choose **Enable auto-update**.

To check at any time: `operarios.py atualizacao` says whether it is on and why; `operarios.py atualizacao --ligar` turns it on; `--nao-perguntar` silences the notice (so does the variable `ORQ_SEM_AVISO_ATUALIZACAO=1`).

From then on every change in this repository arrives by itself. Claude Code checks in the background in the first minutes of each session, shows `Plugin updated: orquestrador · Run /reload-plugins to apply` and, even if you ignore the notice, the new version already applies in the next session.

The plugin does not pin a version number on purpose: this way each commit counts as a new version and no improvement stays stuck waiting for someone to remember to bump the number.

To update by hand, without turning anything on:

```bash
claude plugin marketplace update gbertelli-skills
claude plugin update orquestrador@gbertelli-skills
```

<details>
<summary>For a team: turn on auto-update through configuration</summary>

<br>

In `settings.json` (user, project or organization-managed), the marketplace entry accepts `autoUpdate`:

```json
{
  "extraKnownMarketplaces": {
    "gbertelli-skills": {
      "source": { "source": "github", "repo": "gbertelliti-collab/claude-skills" },
      "autoUpdate": true
    }
  }
}
```

The variables `DISABLE_AUTOUPDATER=1` and `DISABLE_UPDATES=1` also turn off plugin updates; `FORCE_AUTOUPDATE_PLUGINS=1` keeps plugin updates on anyway.

</details>

## How to use

Ask for work with 2 or more independent parts and the skill opens by itself. You can also call it by name: `/orquestrador:orquestrador`. An example of how the conversation goes, in a fictional project:

```text
you    add the stock limit to the cart and show the error on screen. use the workers

lead   Scorecard read. 3 parts:
         [haiku:leitura]         map who calls adicionarItem
         [sonnet:edicao-logica]  limit rule + tests (2 files)
         [sonnet:front]          error message on the cart screen
       Dispatched the reading and the rule. Meanwhile I write the brief for the screen.

lead   Reading is back: 3 callers, all go through the same function.
       Rule is back: I ran the tests, they passed; I undid the check and the 2 error
       cases failed, so the test proves it. Screen dispatched. Only it is left.

lead   Done. operarios: 3 tarefas, 3 de primeira | haiku fez 1 de 3
```

The brief the executor received in this example is in full at [`exemplos/brief-nivel3-edicao.md`](plugins/orquestrador/skills/orquestrador/exemplos/brief-nivel3-edicao.md): current excerpt pasted in, literal decision, case table and an acceptance check that can fail.

### If you already have your own flow

The skill opens by itself on work with several parts, and that does not change in an ordinary project. Only when your project already hands a kind of task to someone (a specialist writing agent, a rule in `CLAUDE.md` saying who does it) does it yield on that part: the task goes to your agent, and the orchestrator handles the rest.

To tighten it further, from lightest to firmest:

| You want | Do this |
|---|---|
| It to open only when you ask | One line in the project's `CLAUDE.md` (or in `~/.claude/CLAUDE.md`, to apply everywhere): `Use the orquestrador skill only when I ask for it by name.` |
| Claude to be unable to open it on its own | A deny rule in `permissions.deny` of `settings.json`: `Skill(orquestrador:orquestrador)`. Typing `/orquestrador:orquestrador` still opens it. |
| To turn everything off for a while | `/plugin` and disable `orquestrador` |

Claude Code's `skillOverrides` setting does not apply to plugin skills, so it is not an option here.

### The engine

```bash
python <skill folder>/operarios.py <status|ficha|registrar|reclassificar|reprovar|conferir|retomar|vivos|despacho|resumo|completar|atualizar|atualizacao>
python <skill folder>/custo.py [--do-registro] [--precos tabela.json] [--mostrar-precos]
```

Claude Code reports the skill folder when it loads, and the lead itself runs these commands day to day. To get an idea of the output, this is an excerpt of the real scorecard on Nov 23, 2026 (lessons shortened). The engine prints in Portuguese:

```text
tamanho: escrita que o operario fecha em menos de 30 respostas passa de primeira 66/79; com 30 ou mais, 23/47 -> um objetivo por tarefa; a que nao cabe vira duas
leitura -> haiku brief 2 (rota padrao)
  licao: perguntas com letra e arquivo:linha; as amostras conferidas por grep bateram
  stats: haiku b1 1a 1/1 ok 1/1; b2 1a 19/19 ok 19/19 ~11k | sonnet b2 1a 8/9 ok 8/9 ~22k
edicao-logica -> sonnet brief 3 (rota padrao)
  no tipo: 8 de 11 entregas com erro foram de estado, somando os modelos -> no brief: a ordem dos eventos e o que acontece ao repetir, cancelar, recarregar
  faltou no brief: desenhar o caso do lote fechado com valor diferente; a prova tem que cair sem cada ramo
  experimento: haiku brief 3 (sonnet acerta 19/20 de primeira (todos os briefs): testar haiku na tarefa mais mecanica do tipo; feitos 0 de 4)
  stats: sonnet b3 1a 19/20 ok 20/20 ~13k | opus b2 1a 0/5 ok 5/5 ~272k; b3 1a 6/8 ok 8/8 ~185k
revisao -> sonnet brief 2 (rota padrao)
  stats: sonnet b2 1a 20/20 ok 20/20 ~9k achados 8 confirmados 8 em 1 revisoes | opus b2 1a 20/20 ok 20/20 ~40k
```

How to read it: `b2 1a 19/19` means "with a level 2 brief, 19 of 19 passed on the first try" (`1a` = first try); `ok` (closed) also counts those that closed after a correction; `licao` is the lesson; `~11k` is the median output in tokens; `tamanho:` (size) compares small and large tasks in your own log; `no tipo:` is the most common error class for that task type, with what to reinforce in the brief; `faltou no brief:` is what the lead left out of the brief the last few times; `achados` and `confirmados` are the reviewer's score (findings and confirmed). The scorecard looks at the last 20 log entries of each pair, so an error that stopped happening drops out by itself.

Since 2026-12-23 the route carries the effort (`edicao-logica -> sonnet brief 3 effort medium`), lessons from the open project come first, and each type has an `esforco:` line with model version, effort, first-check rate and median cost per task. With example numbers:

```text
  esforco: 5.6 medium 12/14 ~US$ 0,50 | 5.5 medium 40/47 ~US$ 0,60
```

And the line that closes a job, also real, from the same day (all sessions, 30 days):

```text
operarios: 276 tarefas, 231 de primeira, 41 corrigidas, 0 escaladas, 4 falharam, 4 anuladas | haiku 42/43 de primeira; sonnet 133/165 de primeira; opus 53/65 de primeira; fable 3/3 de primeira | saida: haiku 0,54M · sonnet 2,4M · opus 7,1M · fable 0,23M | haiku fez 43 de 276 | opus em execucao: 24 tarefas, 4,6M de saida, 12 de primeira | grandes: 47 de 126 de escrita, 23 de primeira
```

### Configuration (all optional)

| variable | what it is for | default |
|---|---|---|
| `ORQ_REGISTRO` | task log file | `~/.claude/orquestrador/registro.jsonl` |
| `ORQ_FICHA` | `.md` file where `operarios.py atualizar` writes the scorecard | without it, `atualizar` only warns and exits with code 0 |
| `ORQ_PROJECTS` | folder of the Claude Code transcripts | `~/.claude/projects` |
| `ORQ_PRECOS` | JSON file that overrides prices in the `custo.py` table (same as `--precos`; `--mostrar-precos` prints the current table for you to save and edit) | built-in table, with the date it was read |
| `ORQ_SEM_AVISO_ATUALIZACAO` | `1` silences the notice that auto-update is off | notifies (at most 3 times) |
| `ORQ_SEM_AVISO_DESPACHO` | `1` silences the dispatch-time notice | notifies, never blocks |

- **Agent names:** a plugin agent carries the plugin prefix, so the `subagent_type` is `orquestrador:orq-leitor`, `orquestrador:orq-executor` and so on. If your version of Claude Code shows the agents without a prefix, use the plain name.
- **`PROJETOS.md`:** `provar-na-tela` and `bater-valores` read an optional `PROJETOS.md` in each skill's folder (how to start, log in and check each of your projects). Copy `PROJETOS.exemplo.md` and fill it in; without it, the skills use the project's README.

## What's in the plugin

| skill | when it opens | what it does |
|---|---|---|
| [`orquestrador`](plugins/orquestrador/skills/orquestrador/SKILL.md) | work with 2 or more independent parts | the full cycle: scorecard, split, brief, dispatch, check, correction and log, plus god mode |
| [`auditoria-adversarial`](plugins/orquestrador/skills/auditoria-adversarial/SKILL.md) | "varredura" (sweep), "auditoria do projeto" (project audit), "análise adversarial" (adversarial analysis) | sweeps the whole project with several agents, proves each finding and fixes it the same day |
| [`provar-na-tela`](plugins/orquestrador/skills/provar-na-tela/SKILL.md) | before saying "done" on a visual change | opens the screen for real, takes the screenshot and compares it with the request |
| [`bater-valores`](plugins/orquestrador/skills/bater-valores/SKILL.md) | "não bate" (doesn't match), "faltando" (missing), "pagou 2x" (paid twice) | script for value mismatches, with the common causes and the proof |
| [`placar`](plugins/orquestrador/skills/placar/SKILL.md) | only when you type `/orquestrador:placar` | shows what the session dispatched and has not logged yet, who gets it right first time per model, and where the tokens went |

**Automatic resume.** The plugin ships a session-start hook that only acts after the context compacts or the session is resumed: if the session had already dispatched workers, it hands the lead the list of those not logged yet (the same as `operarios.py retomar`). With no workers it prints nothing. It only reads local transcripts and needs Python 3 and `sh` (on Windows, Git Bash).

**Dispatch-time notice.** Another hook looks at every worker of the skill at the moment the lead opens the agent and returns a short notice when the dispatch breaks the rules: no `model`, a description without `[model:type]`, a tag that says one model while `model` says another, a writing task handed to the reader or the reviewer, a brief with no ACEITE (acceptance check), effort `xhigh` or `max` (requested, or inherited from the session by a generic agent on Opus or Fable), Opus or Fable doing execution when the scorecard routes a smaller model, and an open experiment for that task type. The notice reaches the lead together with that call's response and **never blocks**: the worker runs anyway and the fix applies to the next dispatch. The last three are not repeated on every dispatch. An agent that is not part of the skill (`Explore`, an untagged `general-purpose`, agents from other plugins) passes untouched: the script does not even start Python. To check a dispatch by hand: `operarios.py despacho` with the call's JSON on standard input.

```text
.claude-plugin/marketplace.json     the marketplace (gbertelli-skills)
plugins/orquestrador/
  .claude-plugin/plugin.json        the plugin (no version number: each commit is a version)
  agents/                           the 6 orq-* roles, each with its own color in the task list
  hooks/                            resume after the context compacts; notice when auto-update is off; dispatch-time notice
  skills/
    orquestrador/
      SKILL.md                      the lead's cycle
      modo-god.md                   engineer, foremen and workers
      fundamentos.md                where each rule came from, with source and a measured-or-opinion mark
      operarios.py                  log, scorecard, model check, summary
      custo.py                      where the tokens went
      exemplos/                     briefs and blueprint ready to copy
      tests/                        the engine tests
    auditoria-adversarial/
    provar-na-tela/
    bater-valores/
    placar/                         the /orquestrador:placar command
docs/
  uso-real.json                     the aggregated numbers of this README
  graficos.py                       generates the charts from them
  readme_blocos.py                  fills in the numeric parts of this README
  tests/                            tests of the generator and of the plugin structure
```

To run the tests:

```bash
cd plugins/orquestrador/skills/orquestrador
python -m unittest discover -s tests
```

The tests of the plugin structure and of the README generator run from the root:

```bash
python -m unittest discover -s docs/tests
```

To generate the same snapshot with your own usage (reads your log and your transcripts, writes only aggregated numbers):

```bash
python docs/graficos.py --coletar
```

And `python docs/graficos.py --conferir` flags if the README or any image drifted out of sync with the JSON; it is what runs on every push.

What changed on each date is in the [CHANGELOG](CHANGELOG.md). To contribute, see [CONTRIBUTING](CONTRIBUTING.md); to report a security issue, [SECURITY](SECURITY.md).

## Privacy

The repository carries only aggregated usage numbers: no real brief, no project name and no project table. The scorecard of whoever installs starts empty and learns from their own use. The log, the scorecard and the `PROJETOS.md` you fill in stay only on your machine (they are in `.gitignore`).

The plugin's three hooks only read local files and do not use the network. The dispatch hook reads the log and the agent call (the brief is not stored anywhere) and keeps, next to the log, which notices it has already given in the session. The update hook reads Claude Code's plugin configuration to know whether auto-update is on and stores the date of the last notice; your `settings.json` is only changed when you accept, through the `atualizacao --ligar` command.

## License

[MIT](LICENSE). You can use, copy, change and redistribute, keeping the copyright notice.
