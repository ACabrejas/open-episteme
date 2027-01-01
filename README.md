# Open Episteme

**Frontier-lab autonomous research loops (`Wake -> Dream -> Tournament`), compounding verified Knowledge-Wikis, and periodic red-teaming—generalized for any discipline, any scale, and any model/CLI stack.**

Frontier AI labs have converged on cyclic autonomous research architectures (parallel extraction, offline consolidation/"dreaming," competitive hypothesis tournaments, deterministic provenance checks, and adversarial evaluation) initially demonstrated in code and mathematics. **Open Episteme** translates those mechanics to **non-numerical and mixed-methods sciences**—policy, macro-strategy, economics, law, history, institutional analysis, life sciences, and technical trade studies—where there is no compiler or unit test to catch citation widening, circular echo chambers, publication lag, corpus runaway, or epistemic paralysis.

---

## Current Status

- **Implemented & Battle-Tested (Stages 0–3 — `36` passing unit tests):** Interactive scoping & readiness gate (`tools/check_readiness.py`), content-addressed primary ingestion (`tools/ingest_source.py`, `tools/ingest_x.py`, plus pluggable external/queryable news-feed contract), mechanical WIP/hub backstops (`tools/batch_manifest.py`), zero-token citation verification (`tools/verify_citations.py`), zero-token portfolio health & drift telemetry (`tools/corpus_health.py`), empirical rolling quota burn-rate & reset-confirmation tracking (`tools/check_quotas.py --record-history`), mandatory post-Wake `W6` mechanical hygiene, periodic + prospective pre-pivot stateless red-teaming, scheduled zero-discovery consolidation dreams, saturation checkpoints, and bounded pre-drafting refinement (Thematic / Scenario / Feasibility views + quarantined backstage speculative stress-testing).
- **Intentionally Pending (Stage 4 — Drafting Layer):** Multi-tier flagship report drafting, derivative brief distillation, and interactive lens-explorer generation hooks are not yet implemented; they will be distilled and added after live end-to-end flagship drafting validation.

---

## How It Works (4-Stage Lifecycle)

0. **Interactive Scoping & Contour-Condition Compilation (`.agents/skills/project-scoping/SKILL.md`):**
   Clone or instantiate this template repository and open a chat in **any** coding/research CLI (`Codex`, `Antigravity`, `Claude Code`, `OpenCode`, etc.). Instead of rushing into shallow web searches and burning tokens on slop, the onboarding agent leads an adaptive, option-driven scoping dialogue to nail down:
   - Your mandate, decision-maker criteria (`notes/GATEKEEPER_PERSONA.md`), and **Anti-Neuroticism Adjudication Filter**.
   - Core research questions, deliverable architecture, hard constraints (`LOCKED`), and testable starting premises (`OWNER_HYPOTHESIS`).
   - Hyperparameters (`config/project.json`): scale & mechanical backstop caps, active epistemic bands (`Band 1` hard baseline / `Band 2` fast signals / `Band 3` conditioned forecasts) with explicit **fast-signal channel floors**, optional **quarantined backstage speculative stress-testing** (`notes/backstage-*.md`), domain hub taxonomy, orthogonal `Open-Within-Category` discovery tracks, lifecycle check-in/consolidation cadences, and a concrete **Negative Anti-Drift Filter (`TIER C` reject list)**.
   - Model-agnostic runtime & transport routing (`config/runtime.json`): auto-probes installed CLIs and live quota headroom (`tools/check_quotas.py`) and maps abstract execution roles to whatever models/subscriptions/APIs you actually have—running **standalone** out of the box, with optional `msgboard` / workspace adapters auto-enabled only if present.
   - Compiles the project workspace to **whatever depth your problem demands** and enforces a deterministic pre-flight check (`tools/check_readiness.py`) + explicit **User Sign-Off** before Wave 1 can launch.

1. **Stage 1 — Broad Autonomous `Wake -> Dream -> Tournament` Discovery (`.agents/skills/research-loop/SKILL.md`):**
   - **Immutable Primary Archive (`raw/`):** Content-addressed (`SHA-256` + normalized URL) PDF, HTML, `<5 MB` plot CSV/JSON, and isolated fast-signal channels (X, Substacks, practitioner posts, pluggable queryable news feeds) with pre-ingestion existing-KB screening and a strict **1-hop upstream primary rule**.
   - **Mechanical Backstops & Portfolio Health Telemetry (`tools/batch_manifest.py`, `tools/corpus_health.py`, `tools/check_quotas.py`):** Enforces configurable WIP/hub/backlog ceilings (`[BACKSTOP: DISCOVERY LOCKED]`), quarantines `TIER C` noise before deep extraction, detects silent Band-2/3 starvation, single-host path-of-least-resistance drift, control-doc staleness, hub/map bloat, and legacy schema drift at `0` LLM tokens, and logs empirical `pp / Wake` quota burn + reset confirmation.
   - **Compounding Synthesis Hierarchy & Mandatory `W6` Hygiene (`kb/` + `notes/`):** Per-source extracts (`kb/sources/`, `kb/metrics/`) $\rightarrow$ capped canonical hubs $\rightarrow$ post-Wake mechanical `W6` hygiene audit $\rightarrow$ scheduled zero-discovery Structural Consolidation Dreams (`every 10–12 Dreams`) $\rightarrow$ competitive `kb/hypotheses.md` $\rightarrow$ `notes/LANDSCAPE_MAP.md` $\rightarrow$ `notes/CURRENT_SYNTHESIS.md`.
   - **Deterministic `0`-Token Verification (`tools/verify_citations.py`):** Verifies every `[SRC-xxxx, p. N]` ID, page range, non-empty text layer, and verbatim quoted substring across `kb/` and living synthesis documents across all three epistemic bands.
   - **Single Chief + Periodic Stateless Red-Teamer:** One Chief Coordinator owns loop coherence, challenged every $N$-th Dream by a fresh stateless critic embodying `notes/GATEKEEPER_PERSONA.md` (1 rival thesis, `<= 2` concrete objections, 1 blind spot), adjudicated once under the Anti-Neuroticism Filter.

2. **Stage 2 — Saturation & Pivot Gate (Scheduled Strategic Check-Ins):**
   Every `6–9` Dreams, the Chief emits a **Strategic-POV Check-In** (*intelligence, not an entry list*): marginal novelty of the last 3 waves, Band 1/2/3 balance (`corpus_health.py`), empirical quota runway, and top blind spots. When broad sweeping hits diminishing returns, the loop raises an Owner pivot checkpoint (*Continue Broad* | *Consolidate Only* | *Transition to Bounded Pre-Drafting Refinement*).

3. **Stage 3 — Bounded Pre-Drafting Refinement (Finite Contract -> Hard Stop):**
   Replaces open-ended sweeping with a strictly bounded closing contract: zero-discovery KB debt cleanup $\rightarrow$ **Prospective Pre-Campaign Adversarial Plan Review** (`stateless_red_teamer` checking existing `kb/` to prevent re-harvesting, catch false baseline premises, and expose missing stress-tests *before* spending worker tokens) $\rightarrow$ 2–3 bounded `Open-Within-Category` gap-closing Wakes building linked architecture rows incrementally (`THEMATIC_SYNTHESIS_MAP`, `SCENARIO_MATRIX`, `FEASIBILITY_MATRIX`, strictly separating elapsed vs. mandated vs. proposed clocks) $\rightarrow$ holistic Architecture Red-Team + manual leakage check $\rightarrow$ **HARD STOP (PAUSED)** for Owner review.

4. **Stage 4 — Owner-Gated Drafting Phase (`NO_PREMATURE_DRAFTING` — Pending Plug-In):**
   Autonomous research **never** self-declares victory or writes prose into `deliverables/`. Drafting unlocks strictly upon explicit Owner authorization after reviewing the Stage 3 architecture. *(Multi-tier Drafting & Explorer Engine plug-in pending live flagship validation.)*

---

## Quick Start

```powershell
# 1. Install local Basic Memory (and optional twitter-cli for fast-signal X research)
uv tool install basic-memory
# uv tool install twitter-cli   # optional

# 2. Create project virtual environment & install local Python tools ($0 API cost)
uv venv .local\venv
uv pip install --python .local\venv\Scripts\python.exe -r tools\requirements.txt
# uv pip install --python .local\venv\Scripts\python.exe -r tools\requirements-board.txt  # optional, for msgboard adapter

# 3. Verify local tooling
.local\venv\Scripts\python.exe -m unittest discover -s tools
.local\venv\Scripts\python.exe tools\check_quotas.py
.local\venv\Scripts\python.exe tools\corpus_health.py
```

Then open your preferred CLI agent in this repository and describe what you want to investigate—`AGENTS.md` automatically engages the interactive **Project Scoping** workflow (`project-scoping/SKILL.md`).

---

## License & Citation

Licensed under the **Apache License 2.0**—see [LICENSE](LICENSE) and [NOTICE](NOTICE). If you use Open Episteme or adapt its `Wake -> Dream -> Tournament` methodology in research, policy, or engineering work, please cite it via [CITATION.cff](CITATION.cff).
