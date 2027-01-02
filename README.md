# Open Episteme

**A structured research workspace that turns AI coding and research assistants into a careful, source-verified investigation team—in any language and on any topic.**

When AI writes software, a compiler or test suite immediately tells it when something is broken. In policy, economics, law, history, medicine, or industrial strategy, there is no compiler. Left to run on its own, an AI researcher can misquote a PDF, count the same underlying study five times through news coverage, drift into trivia, or quietly hide contradicting evidence.

**Open Episteme** supplies the missing guardrails. You open this folder with whichever AI assistant CLI you already use, answer a short setup conversation starting with your preferred language, and let the system run structured, multi-session research rounds. Every source is saved untouched in a local archive, every quote and page number is verified automatically by a local script, disagreements stay visible instead of being smoothed over, and **nothing is drafted until you review the evidence and say go.**

---

## How a Project Runs

Whether you are a policy analyst, researcher, scientist, or strategist with no AI background, the process follows five straightforward steps:

1. **Choose your language & set the boundaries**
   The very first question asks which **working language** you want to use for our conversation, your research notes, and your final report. By default, evidence gathering stays open to **all languages relevant to the topic**—so working in Spanish or French still pulls key English papers, and working in English still pulls relevant German, French, Chinese, or Japanese primary sources—unless you explicitly ask to restrict source languages. Next, the assistant interviews you in plain language about your goal, who will read the result, what counts as out of scope, and what assumptions you want tested rather than taken for granted. No searching starts until you review and approve the setup.

2. **Gather & verify evidence from multiple angles**
   Research runs in focused rounds across distinct tracks so the team does not get tunnel vision. Depending on your topic, it can combine hard baseline documents (official statistics, laws, audited filings, peer-reviewed papers) with timely current reporting, technical essays, and forward-looking scenarios—clearly labeling what is observed fact, what is an emerging signal, and what is a forecast.
   - Pure press summaries or consultancy recaps are traced back to the original document whenever it is publicly available.
   - Original analytical essays, specialist newsletters, interviews, and investigative news reporting are kept in their own right when their insight or reporting *is* the primary evidence, while linked back to any underlying study so the same finding is never counted twice.
   - For fast-moving or current-events topics, you can optionally turn on **short-horizon news and social radars** during setup (off by default, with no background monitor or database). Think of them as early-warning pointers rather than final proof: instead of treating headlines or viral posts as finished answers, they scan recent specialist feeds, weekly slices of public discussion, and practitioner forums to spot emerging claims quickly, then point the team straight back to the complete, verifiable primary document, dataset, or official text before anything counts as solid evidence.

3. **Organize, clean up & challenge the conclusions**
   Whenever unread sources build up, new searching pauses automatically so existing notes are cleaned up and folded into readable topic summaries. At regular intervals, a **fresh independent reviewer**—briefed on your target reader's perspective and carrying no memory of prior debates—challenges the emerging conclusions with one rival explanation, at most two concrete evidence-backed objections, and one blind spot.

4. **Check progress & narrow down**
   Every few rounds, the lead assistant gives you a concise strategic briefing on what has actually changed and what is still missing. Once broad searching stops turning up genuinely new insights, you can switch into a short, bounded wrap-up round to close the remaining gaps, map competing scenarios, and test the practical feasibility of candidate options—ending in an automatic pause.

5. **Human-gated drafting**
   The system never declares research finished and never writes prose into `deliverables/` on its own. Drafting begins only when you inspect the compiled evidence map and explicitly unlock it.

---

## Behind the Curtains: How the Engine Actually Works

If you want to know what this repository actually executes mechanically underneath those five steps—and where the main design ideas come from—here is the plain-English breakdown:

1. **Setup compiled into checked config files (`config/project.json`, `config/runtime.json`, `WORKFLOW_SPEC.md`)**
   Instead of relying on chat history that fades over long sessions, your onboarding answers—including your working language, scope boundaries, explicit off-topic reject examples, and available AI tools—are written into structured files. A local validation script (`tools/check_readiness.py`) blocks the start of research until every required setting is filled in and you have given explicit sign-off.

2. **Immutable local archive & automated quote verification (`raw/`, `tools/ingest_source.py`, `tools/verify_citations.py`, optional `tools/news_backquery.py` & `tools/social_radar.py`)**
   Every downloaded PDF, web page, small chart table, or news/social post is deduplicated by URL and cryptographic hash (`SHA-256`), saved permanently in `raw/` (never edited or deleted), and converted to page-marked Markdown. When optional fast-signal radars are enabled in `config/`, `tools/news_backquery.py` and `tools/social_radar.py` collect bounded, cadence-separated digests of validated RSS/Atom feeds, OpenAlex, localized headlines, and recent public social discussions into temporary triage files (never writing directly to `raw/` or `kb/`). Those digests act purely as early-warning pointers: the team filters them, follows links upstream to complete primary documents, and archives paired originals so nothing is counted twice. Every claim in the knowledge base must point to an exact document and page (such as `[SRC-0042, p. 14]`). A plain local Python script checks every citation ID, page number, and verbatim quote directly against the archived text—without calling an AI model. *(Inspired by the inspectable provenance goals of [OpenAI Deep Research](https://openai.com/index/introducing-deep-research/), enforced locally.)*

3. **Parallel specialists writing to a shared Markdown knowledge base (`kb/`, indexed by `Basic Memory`)**
   Rather than stuffing hundreds of documents into one conversation, a single lead coordinator fans work out to short-lived parallel helpers that write straight to disk and return brief summaries. Work is split into four focused roles—**Extractor** (records source observations blind to policy pitches), **Resolver** (chases specific evidence gaps), **Analyzer** (compares findings across sources inside capped topic hubs), and **Organizer** (maintains links and tidies bloat)—all indexed locally for fast semantic search via [Basic Memory](https://github.com/basicmachines-co/basic-memory). *(Adapted from [Anthropic's Knowledge Wiki](https://github.com/anthropics/claude-quickstarts/tree/main/managed-agents/knowledge-wiki) and [Multi-Agent Research System](https://www.anthropic.com/engineering/multi-agent-research-system), building directly on `multi-agent-research-kb`.)*

4. **Search-then-Consolidation rhythm with overload brakes (`tools/batch_manifest.py`, `tools/corpus_health.py`)**
   Work alternates between active discovery rounds (*Wake*) and quiet synthesis/cleanup rounds (*Dream*), inspired by offline memory consolidation. A shared batch ledger enforces configurable ceilings on unprocessed sources and topic-file counts—locking discovery automatically until consolidation catches up—while keeping broken downloads (`scrape_failed`) separate from off-topic rejections (`triaged_skip`). Every search round closes with a lightweight quality audit, while a local portfolio health script flags silent drift (over-relying on one website, letting timely signals drop to zero, leaving analyzed sources unlinked from topic files, or letting downstream synthesis matrices fall behind) and verifies that splitting an oversized topic file preserves **100%** of its underlying source citations rather than flattening detail away.

5. **Competing hypotheses & balanced independent review (`kb/hypotheses.md`, `notes/GATEKEEPER_PERSONA.md`)**
   Findings are organized around competing propositions that are promoted, narrowed, or retired as evidence arrives rather than defending a single initial story *(drawing on [Google DeepMind's AI Co-Scientist](https://deepmind.google/blog/co-scientist-a-multi-agent-ai-partner-to-accelerate-research/))*. Every few rounds—and before major pivots—a fresh stateless reviewer (ideally from a different model family when available) evaluates the emerging synthesis through a single composite persona representing your real decision-makers. The coordinator evaluates the critique **once** under explicit filtering rules that keep concrete factual, logical, or feasibility catches while ignoring perfectionist nitpicking or circular back-and-forth debates.

6. **Model- and workspace-agnostic routing (`tools/check_quotas.py`)**
   The framework never hardcodes a single AI vendor. During setup, it detects whichever assistant CLIs you have installed, maps four abstract jobs (lead coordinator, structured workhorse, open-ended/visual researcher, independent reviewer) to the tools you actually have, tracks observed usage rates across rounds, and runs standalone on your local machine—with optional workspace/board plugins enabled only if you opt in.

---

## Current Status

- **Ready & Tested (Stages 0–3, automated test suite passing):** Interactive multilingual project setup and readiness gate, local content-addressed archiving and automated quote verification, search/consolidation loops with overload brakes, portfolio health and drift checks, usage-rate tracking, post-round quality audits, periodic and pre-pivot independent reviews, saturation check-ins, and bounded pre-drafting synthesis (thematic, scenario, and feasibility maps).
- **In Progress (Stage 4 — Drafting & Viewer Layer):** Automated multi-tier report drafting, shorter derived briefs, and an interactive browser-based evidence explorer are intentionally not finalized here yet; they will be added after full end-to-end validation on a live flagship report.

---

## How the Pieces Fit Together

```text
                        Project Owner (You)
                                |
                    Lead Research Coordinator
                    /                       \
         Parallel Research Helpers    Fresh Independent Reviewer
                    \                       /
                       Shared Local Workspace
          raw/            kb/            notes/        deliverables/
     untouched archive  verified wiki  living maps   authorized drafts
                          |
                 Local Python Tools & Basic Memory
```

| Role / Component | What It Does |
| :--- | :--- |
| **You (Project Owner)** | Choose the language, define the question and audience, resolve major strategic trade-offs, and unlock drafting when ready. |
| **Lead Coordinator** | Guides the investigation across sessions, assigns parallel work, reconciles disagreements, and delivers concise briefings. |
| **Research Helpers** | Short-lived workers that fetch, triage, extract, compare, or verify assigned sources directly on disk (they never spawn nested sub-workers). |
| **Independent Reviewer** | Starts fresh with no prior chat bias, challenges emerging conclusions from your audience's perspective, and states what evidence would resolve each objection. |
| **Local Python Tools** | Archive sources, manage work queues, check every citation and verbatim quote against `raw/`, and flag corpus drift locally without calling an AI model. |

Runs **standalone** out of the box with any coding/research CLI (`Codex`, `Antigravity`, `Claude Code`, `OpenCode`, etc.). Optional multi-agent workspace and message-board integrations activate only if detected and selected during setup.

---

## Lineage, Inspirations & Further Reading

Open Episteme evolved directly out of **[multi-agent-research-kb](https://github.com/ACabrejas/multi-agent-research-kb)**, folding its local archive, verification scripts, and Markdown wiki into a general, standalone, multilingual workflow. Several core patterns adapt or build on public research designs:

| Source / Project | Idea Adapted or Used |
| :--- | :--- |
| **[multi-agent-research-kb](https://github.com/ACabrejas/multi-agent-research-kb)** | Predecessor backbone supplying the immutable local archive, batch ledger, citation verifier, and Markdown wiki layout. |
| **[Anthropic — Knowledge Wiki quickstart](https://github.com/anthropics/claude-quickstarts/tree/main/managed-agents/knowledge-wiki)** | Splitting knowledge-base work into four focused roles (*Extractor*, *Resolver*, *Analyzer*, *Organizer*). |
| **[Anthropic — Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)** | Fanning independent searches across parallel workers that write findings to disk and return brief summaries to a lead coordinator. |
| **[OpenAI — Deep Research](https://openai.com/index/introducing-deep-research/)** | Making multi-step conclusions inspectable and traceable back to exact primary documents. |
| **[Google DeepMind — AI Co-Scientist](https://deepmind.google/blog/co-scientist-a-multi-agent-ai-partner-to-accelerate-research/)** | Generating, critiquing, and evolving competing hypotheses rather than confirming a single narrative. |
| **[Basic Memory](https://github.com/basicmachines-co/basic-memory)** | Local Markdown knowledge-graph indexing and semantic search across `kb/`. |
| **[uv](https://docs.astral.sh/uv/)** | Fast local Python environment and tool installer. |
| **[Mr. Mak Workspace](https://github.com/witnesstodark/mr-mak-workspace) & [Hugging Face msgboard](https://github.com/huggingface/msgboard)** | Optional orchestration and coordination adapters for visible multi-agent workspaces (not required for standalone use). |

---

## Quick Start

Requires Python 3.12+ (managed via [uv](https://docs.astral.sh/uv/)) and whichever AI assistant CLI you prefer. The local tools run directly on your machine; AI research steps use the assistant CLI you open in this repository.

```powershell
# 1. Install local Basic Memory (and optionally twitter-cli if your topic uses social signals)
uv tool install basic-memory
# uv tool install twitter-cli   # optional

# 2. Create the local Python environment and install verification & archive tools
uv venv .local\venv
uv pip install --python .local\venv\Scripts\python.exe -r tools\requirements.txt
# uv pip install --python .local\venv\Scripts\python.exe -r tools\requirements-board.txt  # optional board adapter

# 3. Verify that the local tools work
.local\venv\Scripts\python.exe -m unittest discover -s tools
```

Then open your preferred AI assistant CLI in this folder and say hello (in whichever language you want to work in). `AGENTS.md` automatically begins the guided setup interview, starting by confirming your working language before configuring the project.

---

## License & Citation

Licensed under the **Apache License 2.0**—see [LICENSE](LICENSE) and [NOTICE](NOTICE). If you use or adapt Open Episteme in research, policy, or engineering work, please cite it via [CITATION.cff](CITATION.cff).
