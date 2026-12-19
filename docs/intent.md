# Credit News Agent: v0 Intent

> The smallest version that shows the whole idea working: a small loan book of real companies, a
> simulated news item with a hidden correct answer, and an LLM analyst that says whether the item is
> **positive, negative or neutral for the lender** and why, printed next to the right answer.

Status: v0 spec · Owner: Sean · Last updated: 2026-12-12 (products decided)
Full design for later versions: [`docs/future-work/intent.md`](future-work/intent.md) (referred to below as
"the full spec", with its section numbers).

## Contents

1. [The loop v0 has to prove](#1-the-loop-v0-has-to-prove)
2. [Scope](#2-scope)
3. [Three decisions that keep v0 small](#3-three-decisions-that-keep-v0-small)
4. [The book](#4-the-book)
5. [Simulated news and ground truth](#5-simulated-news-and-ground-truth)
6. [The analyst](#6-the-analyst)
7. [Protocols and adapters](#7-protocols-and-adapters)
8. [Running it](#8-running-it)
9. [Stack: what v0 keeps and what waits](#9-stack-what-v0-keeps-and-what-waits)
10. [Layout](#10-layout)
11. [Tests and CI](#11-tests-and-ci)
12. [Done when](#12-done-when)
13. [Deferred to later versions](#13-deferred-to-later-versions)
14. [Decisions made while building v0](#14-decisions-made-while-building-v0)

---

## 1. The loop v0 has to prove

```mermaid
flowchart LR
    gen["Simulated news generator<br/>(structured event first)"] -->|NewsItem text| analyst
    gen -->|hidden GroundTruth| score
    book[("Book<br/>seed YAML")] --> analyst
    book --> gen
    subgraph analyst["CreditAnalyst (LangGraph)"]
        direction LR
        find["find_exposed<br/>(deterministic)"] --> assess["assess<br/>(one LLM call)"] --> agg["aggregate<br/>(arithmetic)"]
    end
    analyst -->|Assessment| score["Print: analyst vs answer<br/>+ accuracy line"]
    analyst --> store[("runs/run_id/<br/>assessments.jsonl")]
```

One command generates a handful of news items about companies in the book, runs each through the
analyst, and prints the analyst's call and reason next to the hidden answer. The point the output has to
make visible is the one from the full spec §1: **good news for a company is not always good news for its
lenders.** v0 includes exactly the cases that show it:

| Item | Equity view | Lender view (ground truth) |
|---|---|---|
| Buyback funded by new bonds | Positive | **Negative**: leverage goes up |
| Same buyback funded from cash | Positive | Neutral |
| Debt-funded acquisition, deal larger than a year's EBITDA | Often positive | **Negative** for the acquirer |
| Asset sale, proceeds used to pay down debt | Mixed | **Positive** |
| Local currency falls 20% | n/a | **Positive** for an exporter with local costs, **negative** for a borrower with local revenue and hard-currency debt |
| News about a company we don't lend to | n/a | Neutral, nobody in the book affected |

A keyword baseline runs through the same seam, so the printout shows where a sentiment reading goes
wrong and the analyst doesn't.

## 2. Scope

**In v0**

1. A seeded book: 6 real companies, 6 countries, about 10 simulated facilities, in YAML. Products are
   core corporate lending only (§4.1).
2. A simulated news source: 5 event scenarios plus irrelevant noise, structured event first, rendered
   from templates, each item carrying a hidden ground truth computed by a few plain-Python rules.
3. A LangGraph analyst with three nodes: find the exposed borrowers from the text and the book, one LLM
   call that rates each one with a reason, then arithmetic for the overall label.
4. A keyword baseline analyst behind the same `CreditAnalyst` Protocol.
5. `credsim run`: prints every item with the analyst's call, the reasons and the right answer, ends with
   an accuracy line, and writes the assessments to a JSONL file.
6. Protocols at the four seams v0 has, pydantic-settings config and CLI, structlog JSON logs, pytest and
   pytest-bdd features with a fake chat model, so tests and CI need no API key.

**Not in v0** (each is in the full spec; §13 maps them): real news, the full event taxonomy, rules-first
analysis, severity, status and certainty weights, sovereign lending, derivatives, every product family
beyond core lending,
the linkage graph beyond country links, record and replay, Logfire and Langfuse tracing, Pydantic Evals,
the error taxonomy, the dashboard's chat panel and the chat graph. (A Streamlit dashboard without the
chat panel was added on top of v0; see §8.)

## 3. Three decisions that keep v0 small

Each of these has a sound alternative that fits the codebase; the recommendation is what v0 does.

**3.1 Who decides the direction: the LLM, not a rulebook.**

- *Option A, LLM judges (recommended):* the analyst reads the text plus book data and decides direction
  and reason itself. The rules exist only to produce the hidden answer. This is the full spec's
  `llm_judgement` mode.
- *Option B, rules first:* the LLM extracts a typed event and the same rulebook decides direction (the full
  spec's default, §4.3 and §7.2).
- **Recommendation: A.** It is one LLM call per item instead of an extractor plus rules plus an
  explanation step, and the score means something: in Option B the analyst runs the rules that made the
  answer, so a good score mostly proves extraction works (full spec §9.3a). B arrives with the full
  taxonomy, and A stays as its comparison arm.

**3.2 Orchestration: a three-node LangGraph graph, not a plain function.**

- *Option A, plain function:* `assess()` calls the model directly; LangGraph waits for v1.
- *Option B, minimal LangGraph (recommended):* `find_exposed → assess → aggregate`, typed state, one
  conditional edge (no exposed borrowers goes straight to aggregate with no LLM call).
- **Recommendation: B.** LangGraph is a fixed decision, the graph costs a few dozen lines, and
  `LangGraphAnalyst` keeps it behind `CreditAnalyst` from day one, so v1 grows the graph (fan-out per
  borrower, validate and retry, checkpoints) without changing a caller. No `Send`, `ToolNode`,
  checkpointer or interrupt in v0.

**3.3 Scoring: a printed accuracy line, not Pydantic Evals yet.**

- *Option A, Pydantic Evals now:* a `Dataset` of cases with `EqualsExpected` and a confusion matrix.
- *Option B, plain accuracy (recommended):* `credsim run` prints overall and per-borrower accuracy over
  the items it just generated.
- **Recommendation: B.** With about ten items there is nothing for datasets, LLM judges, span checks or
  reports to add, and the span checks need Logfire configured. Pydantic Evals comes in with a frozen
  golden set (full spec §9); the scoring function is small enough to replace then.

## 4. The book

Pydantic models in `domain/models.py`, loaded from `seed/*.yaml` by `YamlPortfolio`. No SQLite.

The companies and countries are real. **Everything about the bank's relationship with them is
simulated**, and so are the currency mixes below: they are the book's view, set to make the scenarios
work, and the analyst is told the book is the source of truth (full spec §6). The README says so.

```
Country        iso3, name, currency, aliases            # "BRA", "Brazil", "BRL", ["Brasil"]
Counterparty   id, name, aliases (names, tickers), domicile (iso3),
               operations [{country, revenue_share}],
               revenue_currency_mix, cost_currency_mix, debt_currency_mix,
               internal_rating 1..10
Facility       id, obligor_id, product (§4.1), currency, committed, drawn   # amounts are the bank's own share
               EAD = drawn + CCF × (committed − drawn)    # CCF from §4.1, set in config
```

| Counterparty | Domicile | What the scenarios need from it (book data, simulated) |
|---|---|---|
| Vale | BRA | ~85% USD revenue, mostly BRL costs: an exporter, helped when BRL falls |
| AB InBev | BEL | ~25% of revenue from Brazil in BRL, debt in USD and EUR: hurt when BRL falls |
| Toyota | JPN | Large USD revenue, JPY costs: helped when JPY falls |
| Apple | USA | Buyback scenarios, cash-funded and debt-funded |
| Siemens | DEU | Debt-funded acquisition scenario |
| Shell | GBR | Asset sale to pay down debt |

Countries: Brazil, Belgium, Japan, United States, Germany, United Kingdom. One or two facilities per
company, about ten in all, with every v0 product used at least once (Siemens' acquisition fits the bridge
loan). Set AB InBev's EAD above Vale's so the BRL item nets negative overall, as in §5.4.

### 4.1 Products: core corporate lending only

**Decided (Sean, 2026-12-12):** v0 uses only the core corporate lending family, full spec Appendix A.1. No
specialised lending, trade finance, sovereign, cash management, capital markets or derivatives.

Within that family, v0 takes the products whose exposure is just `drawn + CCF × undrawn`, so the book
needs no new fields beyond `product`. The others in A.1 each need a mechanic of their own, and the news
events that would move them aren't in v0 either.

| Product (`product` value) | In v0 | CCF on undrawn | Note |
|---|---|---|---|
| Bilateral term loan (`term_loan`) | Yes | 40% | Usually fully drawn, so the CCF rarely matters |
| Revolving credit facility (`revolver`) | Yes | 40% | The undrawn part is real exposure: clients draw when stressed |
| Syndicated loan, participant share (`syndicated_participation`) | Yes | 40% | Amounts are the bank's share only |
| Delayed-draw term loan (`delayed_draw_term_loan`) | Yes | 40% | Undrawn until drawn, then funded |
| Bridge loan (`bridge_loan`) | Yes | 40% | Full commitment until the bond or equity takeout |
| Overdraft / uncommitted line (`overdraft`) | Yes | 10% | The bank can cancel the undrawn part at any time |
| CP backstop, swingline | Later | | Need stress-draw behaviour when CP markets shut |
| Syndicated loan, arranger / underwriter | Later | | Needs the underwrite and the sell-down to a target hold |
| Acquisition / leveraged finance (TLA, TLB) | Later | | Needs covenants and pro-forma leverage |
| Sustainability-linked loan | Later | | Same exposure as a term loan; ESG news events aren't in v0 |
| Asset-based lending, reserve-based lending | Later | | Need a borrowing base that moves with collateral or oil prices |
| Holdco / share-backed loan | Later | | Needs a collateral value that moves with the share price |

The CCFs are the Basel III standardised values the full spec uses (Appendix A.0, BCBS CRE20.95 to
CRE20.100): 40% for commitments, 10% for commitments the bank can cancel unconditionally. They live in
config, not code.

## 5. Simulated news and ground truth

### 5.1 Structure first, text second

The generator builds a structured `CreditEvent` first, computes the ground truth from it and the book,
then renders text from a template. The analyst only ever sees the text. This is what keeps the score
honest (full spec §4.2). The schema is a strict subset of the full spec's, so v1 extends it rather than
replacing it:

```
CreditEvent   event_id, family, type, subject_id, attributes     # attributes: discriminated union on type
NewsItem      item_id, published_at, headline, body, source="SimWire", is_simulated=True
GroundTruth   overall: positive | negative | neutral
              impacts: [{obligor_id, direction, rule_code}]
```

All v0 events are announced facts: no rumours, no status field. Every attribute a rule reads is stated
in the text.

### 5.2 Scenarios

| Scenario | `family / type` | Attributes | Who the rule looks at |
|---|---|---|---|
| Buyback | `capital_structure / share_buyback` | `funding: cash \| debt`, `size_usd_bn` | The issuer |
| Acquisition | `m_and_a / acquisition` | `funding: cash \| debt \| stock`, `deal_to_ebitda` | The acquirer |
| Asset sale | `m_and_a / divestiture` | `proceeds_use: debt_paydown`, `size_usd_bn` | The seller |
| Currency fall | `macro_markets / fx_move` | `currency`, `pct_vs_usd` (−10 to −25) | Every book company with operations, revenue or costs in that currency |
| Noise | `other / irrelevant` | none | A real company not in the book; no impacts |

### 5.3 Rules (ground truth only)

Plain functions in `domain/rules.py`, one per type, each returning impacts with a rule code. They read
book data only. They never import the analyst, and the analyst never imports them (CLAUDE.md rule 6).

| Rule code | Condition | Direction |
|---|---|---|
| `BUYBACK_DEBT_FUNDED` | `funding == debt` | negative |
| `BUYBACK_CASH_FUNDED` | `funding == cash` | neutral |
| `ACQ_DEBT_FUNDED_LEVERAGE_UP` | `funding == debt` and `deal_to_ebitda ≥ 1` | negative |
| `ACQ_NO_NEW_DEBT` | stock-funded, or cash with `deal_to_ebitda < 1` | neutral |
| `DIVEST_DEBT_PAYDOWN` | proceeds pay down debt | positive |
| `FX_DEVAL_HARD_CCY_DEBT` | revenue share in the currency ≥ 0.2 and debt share in it below revenue share | negative |
| `FX_DEVAL_EXPORTER_MARGIN_UP` | cost share in the currency ≥ 0.3 and revenue share in it < 0.2 | positive |
| `FX_NO_MISMATCH` | any other company exposed to the currency | neutral |

**Overall label** (`domain/aggregate.py`, shared by ground truth and analyst because it's arithmetic, not
judgement): net = Σ sign(direction) × EAD of each impacted borrower. Neutral if |net| is under the
neutral band (config, default 10%) of their total EAD, or if nobody is impacted; otherwise the sign of net.

### 5.4 Randomisation and rendering

- Seeded (`--seed 42`), so the same seed gives the same items.
- The first six items are one of each of: cash buyback, debt buyback, debt-funded acquisition, asset sale,
  currency fall, noise, in a seeded order. Items after that are drawn at random. That guarantees the
  divergence pair is in every run.
- One or two templates per type. Every headline starts with `[SIMULATED]`, the source is `SimWire`, and
  text never names a real person ("the chief executive") or states the effect on lenders (full spec §4.6).

Example: *"[SIMULATED] Brazil's real fell 20% against the dollar after the central bank stopped defending
the currency."* Ground truth: Vale positive (`FX_DEVAL_EXPORTER_MARGIN_UP`), AB InBev negative
(`FX_DEVAL_HARD_CCY_DEBT`), overall negative because AB InBev's EAD is larger. The keyword baseline sees
"fell" and calls both negative.

## 6. The analyst

`LangGraphAnalyst` (in `adapters/analysts/`) calls `agents.analyst_graph.build_analyst_graph(deps)` and
keeps the compiled graph behind `CreditAnalyst`. Nothing outside `agents/` imports LangGraph.

```python
class AnalystState(BaseModel):
    news: NewsItem
    candidates: list[Candidate] = []        # obligor_id, link: direct | country, why_linked
    impacts: list[ObligorImpact] = []       # obligor_id, direction, reason
    assessment: Assessment | None = None
```

| Node | Kind | What it does |
|---|---|---|
| `find_exposed` | Deterministic | Matches company names, tickers and country names from the book's aliases in the text (`domain/linking.py`). Named companies are `direct` candidates; a named country adds every company with domicile or operations there as a `country` candidate. No candidates: skip to `aggregate`. |
| `assess` | One LLM call | Structured output (`llm.with_structured_output(AssessmentDraft)`) with the news text and, for each candidate, the book data it needs: profile, currency mixes, facilities and EAD. Returns direction and a one or two sentence reason per candidate, from the lender's side. Ids not in the candidate list are dropped with a warning log; a candidate the model skipped becomes neutral with "not assessed". |
| `aggregate` | Arithmetic | Overall label with the §5.3 function; builds the `Assessment`. |

The system prompt says: answer as the lender (does this change the chance or size of loss on our book?);
the book is the source of truth even where it differs from what you know about the real company; items
marked simulated are hypothetical; every number in a reason must come from the book data given.

`KeywordBaselineAnalyst` matches a small word list on the headline ("buy back", "acquire", "record" →
positive; "fell", "cut", "loss" → negative) and gives that label to every candidate. It uses the same
`find_exposed` linking function, so the two analysts differ only in judgement.

The model is `claude-sonnet-5-5` through `langchain-anthropic`, set in settings. The analyst receives an
`LlmClient` (`ports.py`) in its constructor and never builds one (CLAUDE.md rule 7). Requests and responses are
the frozen dataclasses in `credsim.contracts`, so tests script a `FakeLlmClient` with real-looking
`LlmResponse` objects; `LangChainLlmClient` is the one adapter that wraps a `BaseChatModel`.

`CreditAnalyst.assess` is synchronous in v0: the CLI handles one item at a time. It becomes async when
there is a service to call it (the full spec's FastAPI idea, §15); v0 has no API and makes no HTTP calls
of its own, only the model calls inside `langchain-anthropic`.

## 7. Protocols and adapters

All in `src/credsim/ports.py`. v0 has four seams; the full spec's others (Clock, EntityGraph,
EntityResolver, EventExtractor, ImpactRules, NewsRenderer, NewsStore, Telemetry, RunRecorder, RunArchive,
EvalRunner) come in when the parts that need them do.

```python
class NewsSource(Protocol):
    name: str
    def fetch(self, limit: int) -> Iterable[NewsItem]: ...

@runtime_checkable
class LabeledNewsSource(NewsSource, Protocol):
    def ground_truth(self, item_id: str) -> GroundTruth | None: ...

class PortfolioRepository(Protocol):
    def counterparties(self) -> list[Counterparty]: ...
    def countries(self) -> list[Country]: ...
    def facilities(self, obligor_id: str) -> list[Facility]: ...

class CreditAnalyst(Protocol):
    name: str
    def assess(self, item: NewsItem) -> Assessment: ...

class AssessmentStore(Protocol):
    def save(self, a: Assessment, truth: GroundTruth | None) -> None: ...
```

| Protocol | v0 adapter | Test fake (`credsim/tests/fakes.py`) |
|---|---|---|
| `NewsSource` / `LabeledNewsSource` | `SimulatedNewsSource` | `ListNewsSource` (fixed items and answers) |
| `PortfolioRepository` | `YamlPortfolio` | `InMemoryPortfolio` |
| `CreditAnalyst` | `LangGraphAnalyst`, `KeywordBaselineAnalyst` | the real `LangGraphAnalyst` over a fake chat model |
| `AssessmentStore` | `JsonlAssessmentStore` (`runs/<run_id>/assessments.jsonl`) | `InMemoryAssessmentStore` |

`app.py` is the composition root: it reads `Settings`, builds one adapter per seam and hands them to the
run loop. It is the only module that imports from `adapters/` (CLAUDE.md rule 2).

## 8. Running it

```bash
uv sync
uv run credsim run --analyst-is-keyword true                 # no API key needed
export ANTHROPIC_API_KEY=...                          # or put it in .env
uv run credsim run --n 10 --seed 42                   # the LLM analyst (default)
```

What `credsim run` prints for each item:

```
[SIMULATED] Brazil's real fell 20% against the dollar after the central bank ...
  Vale       analyst: positive  answer: positive  ✓  Exporter: most revenue in USD, costs in BRL.
  AB InBev   analyst: negative  answer: negative  ✓  A quarter of revenue in BRL against USD and EUR debt.
  overall    analyst: negative  answer: negative  ✓
...
Overall direction: 9/10 correct · per borrower: 12/13 correct · analyst=langgraph model=claude-sonnet-5-5
```

**Config** (pydantic-settings, the only source, full spec §12.1 trimmed): one `Settings` model in
`settings.py`, `CREDSIM_` prefix. Fields: `n` (10), `seed` (42), `analyst_is_keyword` (false; true picks the keyword baseline),
`model` (`claude-sonnet-5-5`), `book_dir` (`seed/`), `runs_dir` (`runs/`), `log_file`
(`logs/credsim.jsonl`), `ccf_committed` (0.40), `ccf_cancellable` (0.10), `neutral_band` (0.10), and `anthropic_api_key` as a
`SecretStr` read from `ANTHROPIC_API_KEY`. Precedence: CLI flags, then environment, then `.env`, then
defaults. No `credsim.toml` in v0. The existing ruff `TID251` rule already bans `os.environ` outside
`settings.py` and `app.py`.

**CLI:** pydantic-settings `CliApp` with one subcommand model, `run`, so later commands slot in beside
it. A `langgraph` run with no key fails at startup with a message naming `ANTHROPIC_API_KEY`.

**Dashboard** (added after v0, 2026-12-13): `uv run credsim ui` starts a Streamlit page with four tabs:
a box to assess a pasted or example story (no answer key, so no score), the simulated run scored
against the answers, the book, and settings (items, seed, model). It runs in the same process and calls `app.simulate`, `app.assess_story` and
`app.book_view`; it imports no adapter. Streamlit is the optional `ui` extra, pulled in by the `dev`
group. [`running-locally.md`](running-locally.md) is the how-to.

**Fake model** (added after v0, 2026-12-13): `--model-is-fake true` (or `CREDSIM_MODEL_IS_FAKE=true`, or the
dashboard's "LLM analyst, FAKE model") runs the LangGraph analyst with `adapters/llm/fake_model.py`
answering the forced tool call from the prompt text with fixed rules of thumb. It needs no key, costs
nothing, is deterministic, and labels every reason `[fake model]`. It exists to demo the flow; its score
on simulated news says nothing about an LLM.

**Logs:** structlog, configured once in `app.py`. JSON lines to `logs/credsim.jsonl`; `run_id`,
`item_id` and `analyst` bound with `structlog.contextvars`. INFO `run_started`, `item_assessed`
(one-line outcome) and `run_finished` (counts); WARNING for dropped or missing ids; ERROR when an item
fails, with the exception, and the run carries on. No prompt bodies above DEBUG; the key is never logged.

## 9. Stack: what v0 keeps and what waits

Versions are the latest on PyPI, checked 2026-12-12. Pin them when the first code adds dependencies.

| Package | Version | v0? | Why |
|---|---|---|---|
| Python | 3.12 | Kept | Already set in `pyproject.toml` |
| uv | 0.13.15 | Kept | Env, lockfile, running |
| hatchling | 1.33.0 | Kept | Build backend, already set |
| hatch | (via `uvx`) | Kept, idle | Version bumps only; nothing to bump until there's a release |
| pydantic | 2.14.4 | Kept | All models |
| pydantic-settings | 2.16.4 | Kept | Config and `CliApp` CLI |
| langgraph | 1.3.3 | Kept | Three-node analyst graph (§3.2) |
| langchain-core | 1.9.4 | Kept | `BaseChatModel`, wrapped by the one `LlmClient` adapter; fake chat model for that adapter's test |
| langchain-anthropic | 1.9.1 | Kept | The LLM call |
| PyYAML | 6.0.4 | Kept | Seed files |
| structlog | 26.1.0 | Kept, trimmed | JSON logs with run and item context; no error taxonomy or trace ids yet |
| pytest | 9.2.0 | Kept | All tests |
| ty | 1.4.0 | Kept (replaces pyright) | Every rule an error, first-party code only; checks adapters against Protocols, which is the architecture's point |
| ruff | 0.17.7 | Kept | Already in CI |
| gitleaks 8.30.1, zizmor 1.33.1 | | Kept | Already in CI (gitleaks replaced git-secrets) |
| pydantic-evals | 2.81.0 | **Deferred** | Needs a frozen golden set to earn its place (§3.3) |
| logfire | 6.2.0 | **Deferred** | Tracing matters once runs have many steps and a replay story; v0 has three nodes and JSON logs |
| Langfuse | | **Deferred** | Alternative tracing backend, same reason |
| pytest-bdd | 9.0.1 | Kept | Readable rule and workflow scenarios, next to the code they test |
| SQLite, feedparser | | **Deferred** | JSONL output, no real news |
| Streamlit | 1.68.0 | Added after v0 | The `ui` extra; the dashboard in `credsim ui`, with no chat panel |

## 10. Layout

Paths follow the full spec's layout (§12.5) so nothing moves later; v0 creates only these.

```
src/credsim/
├── __about__.py           # exists
├── settings.py            # Settings + run subcommand model
├── ports.py               # the four Protocols (§7)
├── domain/                # pure Python, no I/O, imports only domain
│   ├── models.py          # Country, Counterparty, Facility, NewsItem, GroundTruth, ObligorImpact, Assessment
│   ├── exposure.py        # EAD
│   ├── taxonomy.py        # CreditEvent and the five v0 attribute schemas
│   ├── rules.py           # ground-truth rules (§5.3); becomes rules/ in v1
│   ├── linking.py         # alias matching and country links, used by both analysts
│   └── aggregate.py       # overall label
├── adapters/
│   ├── news/simulated.py  # generator, templates, ground truth
│   ├── portfolio/yaml_repo.py
│   ├── analysts/langgraph_analyst.py  keyword_baseline.py
│   └── storage/jsonl_store.py
├── agents/                # the only LangGraph code
│   ├── state.py  prompts.py  analyst_graph.py
│   └── nodes/             # find_exposed.py, assess.py, aggregate.py
├── contracts/             # frozen dataclasses for every live request/response (see its README)
├── observability/logging.py
├── app.py                 # composition root and run loop
├── cli.py                 # CliApp entry point (credsim = "credsim.cli:main")
└── tests/                 # shared test support: fakes.py, builders.py, paths.py, bdd/ (architecture, settings, run, cli)
seed/                      # countries.yaml, counterparties.yaml, facilities.yaml
```

Tests live next to the code they test, in a `tests/` package under each package (`domain/tests/`,
`adapters/news/tests/`, ...); pytest-bdd tests sit in `tests/bdd/` with `features/` and `steps/` beside
them. `testpaths = ["src"]` discovers all of it. Every import is `from credsim...`; the package is installed
editable by `uv sync` and tests are left out of the wheel and sdist.

The CLAUDE.md import checks (LangGraph only in `agents/`, adapters only in `app.py`, the analyst never
touching ground truth, `domain/` importing only `domain/`) apply from the first commit.

## 11. Tests and CI

- **Unit:** EAD; each rule, as pytest-bdd scenarios plus table-driven boundary tests (both buyback
  branches, both FX branches, the thresholds and their order); linking
  (ticker, alias, country link, the noise item linking to nobody); aggregation and the neutral band;
  generator determinism (same seed, same items) and coverage of the six scenarios in the first six items;
  the analyst never receiving ground truth.
- **Graph and end to end:** the real `LangGraphAnalyst` over a fake chat model, through `app.py` with the
  in-memory store and a `FakeLlmClient`: the printed lines, the JSONL output and the log events (`structlog.testing.capture_logs`).
- **Fake chat model (LangChain adapter test only):** `GenericFakeChatModel` from langchain-core 1.9.4 doesn't implement
  `with_structured_output`. A five-line subclass in `credsim/tests/fakes.py` that overrides `bind_tools` to return
  itself, fed `AIMessage`s whose `tool_calls` hold the `AssessmentDraft` arguments, makes the
  structured-output path work (checked against langchain-core 1.9.4).
- **No test calls a live model.** A live run is `credsim run` by hand.
- **CI:** the ruff, gitleaks and zizmor jobs stay as they are. Add one job with the first code:
  `astral-sh/setup-uv` pinned by SHA, `uv sync --locked`, `uv run ty check`, `uv run pytest`, no API key,
  `permissions: contents: read`, `persist-credentials: false`, checked with `uvx zizmor@1.33.1 .`.

## 12. Done when

1. From a fresh clone, `uv sync && uv run credsim run --analyst-is-keyword true` prints ten items with answers and
   an accuracy line, with no API key.
2. With a key, `uv run credsim run --n 10 --seed 42` does the same with the LLM analyst, writes
   `runs/<run_id>/assessments.jsonl` and logs to `logs/credsim.jsonl`.
3. Every run includes the debt and cash buyback pair, the debt-funded acquisition, the asset sale, a
   currency fall with one borrower helped and one hurt, and a noise item.
4. The LLM analyst beats the keyword baseline on overall direction for seed 42, and gets the debt-funded
   buyback and the exporter in the currency fall right. (A target to revisit after the first run.)
5. The same seed gives the same items.
6. `uv run ruff check . && uv run ruff format --check . && uv run ty check && uv run pytest` passes with no
   network or key, CLAUDE.md's import checks print nothing, and CI is green.
7. The README shows one example run and says plainly that the news and the bank's book are simulated.

## 13. Deferred to later versions

Everything here is designed in [`docs/future-work/intent.md`](future-work/intent.md). Rough order for v1:
the golden set and Pydantic Evals, then the fuller taxonomy with rules-first mode, then record and replay.

| Deferred | Full spec |
|---|---|
| ~30 companies, ~12 countries, sovereign lending, 50+ facilities, limits | §3 |
| The rest of core lending (§4.1 "Later" rows) and the other product families, derivatives included | Appendix A |
| Supplier, customer, competitor and parent links (`EntityGraph`) | §3.6 |
| Full event taxonomy: 7 channels, 12 families, ~60 types, ISDA and rating-agency anchors | §4.3, Appendix C |
| Status and certainty weights, severity 1 to 5, channel effects with PD/LGD/EAD | §4.3.4, §7.1 |
| Unstated attributes, paraphrase rendering, clustered shocks | §4.2, §4.4, §4.5 |
| Real news over RSS (`RssNewsSource`), replay news source | §4.1, §4.7 |
| Rules-first analyst: LLM extractor, `ImpactRules`, `needs_judgement`, rule cards | §4.3.6, §7.2 |
| Per-borrower fan-out with `Send`, ReAct tools, validate and retry, human review, checkpoints | §7 |
| Chat graph and the dashboard's chat panel | §7.4, §8.2 |
| Pydantic Evals: datasets, evaluators, trajectory checks, prior-conflict slice, name masking | §9 |
| Error taxonomy, actionable error lines with `trace_id` and `replay_cmd` | §10 |
| Logfire, Langfuse and the `Telemetry` seam | §11.1 |
| Recording, strict replay, the demo recording, fork and diff | §11.2 to §11.4 |
| `credsim.toml`, `credsim config show`, the full `Settings` tree | §12.1 |
| More pytest-bdd features (evals, replay) | §12.3 |
| Open questions (v0 event types, facility-aware rules, a fourth "mixed" label, RSS feeds) | §16 |

## 14. Decisions made while building v0

The sections above say what v0 is. These are the points the spec left open, as they were settled in the
code and tests. Change one here and in the code together.

**Scoring**

- A borrower the analyst linked that the answer key does not list is scored against `neutral`. A borrower
  the answer key lists that the analyst never linked is printed as `missing` and counts as wrong.
- An item whose assessment fails (the model did not call `record_assessment`, an error from the model)
  counts as wrong in both totals, is not written to the JSONL file, and the accuracy line says how many
  failed. The run carries on; the exit code is 1.
- The keyword baseline reads the headline only. A headline with no word from its list, or the same number
  of positive and negative words, is `neutral`, and the reason says so.

**Ground truth**

- An overall net of exactly zero is `neutral`, even with a neutral band of 0. Zero has no sign.
- Facility amounts are USD millions whatever the facility's `currency` says; v0 does no conversion.
- The generator never draws, and the rules refuse (`ValueError`), an acquisition with no rule: debt-funded
  under 1x EBITDA, or cash-funded at 1x or over. Stock-funded deals are always neutral.
- The FX thresholds (revenue 0.2, cost 0.3, exporter revenue ceiling 0.2) are constants in
  `domain/rules.py`, because v0 has no `credsim.toml`. They are a rule, not a tuning knob: never change
  one to make a run score better.
- A company with debt in the falling currency but no revenue, cost or operations in it is not judged.

**Interface**

- `credsim run` exit codes: 0 all items assessed, 1 some items failed, 2 usage or configuration error
  (bad flag or value, missing `ANTHROPIC_API_KEY` for the `langgraph` analyst, unreadable book).
- Two true/false switches pick the analyst (2026-12-14, the boolean naming rule): `--analyst-is-keyword`
  (keyword baseline) and `--model-is-fake` (the LangGraph analyst with a rule-based `LlmClient` in place
  of Claude; the accuracy line shows `model=fake-model`). Both default to `false`, the paid LangGraph
  analyst; `--model-is-fake` is ignored when `--analyst-is-keyword` is `true`.
- The results file path is printed on stderr, so stdout holds only the report.
- A pasted story in the dashboard becomes a `NewsItem` with the first non-empty line as headline, the
  rest as body, `source="Pasted"` and `is_simulated=False`. It is assessed and logged, never scored or
  written to `runs/`.
- The API key is read from the environment or `.env` only; `--anthropic-api-key` is refused so a key
  never lands in shell history. pydantic-settings turns the one-letter field `n` into `-n`, so
  `cli.main` rewrites `--n` and `--n=` to `-n`.
- `DEFAULT_MODEL` (`claude-sonnet-5-5`) is defined in `credsim.contracts` and `Settings.model` defaults to it.
- The analyst takes an `LlmClient` (`ports.py`), not a LangChain chat model, as CLAUDE.md rule 7 says;
  only `adapters/llm/langchain_client.py` and `app.py` import LangChain.

**Tooling**

- On Windows, `rg` prints backslash paths, so the CLAUDE.md import checks that filter with
  `rg -v '^src/credsim/...'` need `| tr '\\' '/'` before the filter, or they list every file.
