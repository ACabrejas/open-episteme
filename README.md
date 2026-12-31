# Open Episteme

**Frontier-lab autonomous research loops (`Wake -> Dream -> Tournament`), compounding verified Knowledge-Wikis, and periodic red-teaming—generalized for any discipline, any scale, and any model/CLI stack.**

Frontier AI labs have converged on cyclic autonomous research architectures (parallel extraction, offline consolidation/"dreaming," competitive hypothesis tournaments, deterministic provenance checks, and adversarial evaluation) initially demonstrated in code and mathematics. **Open Episteme** translates those mechanics to **non-numerical and mixed-methods sciences**—policy, macro-strategy, economics, law, history, institutional analysis, life sciences, and technical trade studies—where there is no compiler or unit test to catch citation widening, circular echo chambers, publication lag, corpus runaway, or epistemic paralysis.

---

## How It Works (3-Stage Lifecycle)

1. **Interactive Scoping & Contour-Condition Compilation (`.agents/skills/project-scoping/SKILL.md`):**
   Clone or instantiate this template repository and open a chat in **any** coding/research CLI (`Codex`, `Antigravity`, `Claude Code`, `OpenCode`, etc.). Instead of rushing into shallow web searches and burning tokens on slop, the onboarding agent leads an adaptive, option-driven scoping dialogue to nail down:
   - Your mandate, decision-maker criteria (`notes/GATEKEEPER_PERSONA.md`), and **Anti-Neuroticism Adjudication Filter**.
   - Core research questions, deliverable architecture, hard constraints (`LOCKED`), and testable starting premises (`OWNER_HYPOTHESIS`).
   - Hyperparameters (`config/project.json`): scale & mechanical backstop caps, active epistemic bands (`Band 1` hard baseline / `Band 2` fast signals / `Band 3` conditioned forecasts), domain hub taxonomy, orthogonal discovery tracks, and a concrete **Negative Anti-Drift Filter (`TIER C` reject list)**.
   - Model-agnostic runtime & transport routing (`config/runtime.json`): auto-probes installed CLIs and live quota headroom (`tools/check_quotas.py`) and maps abstract execution roles to whatever models/subscriptions/APIs you actually have—running **standalone** out of the box, with optional `msgboard` / workspace adapters auto-enabled only if present.
   - Compiles the project workspace to **whatever depth your problem demands** and enforces a deterministic pre-flight check (`tools/check_readiness.py`) + explicit **User Sign-Off** before Wave 1 can launch.

2. **Autonomous `Wake -> Dream -> Tournament` Research Loop (`.agents/skills/research-loop/SKILL.md`):**
   - **Immutable Primary Archive (`raw/`):** Content-addressed (`SHA-256` + normalized URL) PDF, HTML, `<5 MB` plot CSV/JSON, and optional fast-signal X/web archiving with a strict **1-hop upstream primary rule**.
   - **Mechanical Backstops & `Triage-Before-Extract` (`tools/batch_manifest.py`):** Prevents corpus runaway and fragmentation bloat by enforcing configurable WIP/hub/backlog ceilings (`[BACKSTOP: DISCOVERY LOCKED]`), quarantining `TIER C` noise before deep extraction (`triaged_skip` / `kb/archive/`), and auto-recovering stale worker leases.
   - **Compounding Synthesis Hierarchy (`kb/` + `notes/`):** Per-source extracts (`kb/sources/`, `kb/metrics/`) $\rightarrow$ capped canonical hubs $\rightarrow$ competitive `kb/hypotheses.md` (separating *urgency/importance* from *empirical support*) $\rightarrow$ `notes/LANDSCAPE_MAP.md` $\rightarrow$ `notes/CURRENT_SYNTHESIS.md`.
   - **Deterministic `0`-Token Verification (`tools/verify_citations.py`):** Verifies every `[SRC-xxxx, p. N]` ID, page range, non-empty text layer, and verbatim quoted substring across `kb/` and living synthesis documents across all three epistemic bands.
   - **Single Chief + Periodic Stateless Red-Teamer:** One Chief Coordinator owns loop coherence, challenged every $N$-th Dream by a fresh stateless critic embodying `notes/GATEKEEPER_PERSONA.md` (1 rival thesis, `<= 2` concrete objections, 1 blind spot), adjudicated once under the Anti-Neuroticism Filter.

3. **Owner-Gated Drafting Phase (`NO_PREMATURE_DRAFTING`):**
   Autonomous research **never** self-declares victory or writes prose into `deliverables/`. Drafting unlocks strictly upon explicit Owner authorization after reviewing compiled synthesis and saturation. *(A dedicated multi-tier Drafting Engine plug-in will be integrated in a future release after live flagship validation.)*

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
```

Then open your preferred CLI agent in this repository and describe what you want to investigate—`AGENTS.md` automatically engages the interactive **Project Scoping** workflow (`project-scoping/SKILL.md`).

---

## License & Citation

Licensed under the **Apache License 2.0**—see [LICENSE](LICENSE) and [NOTICE](NOTICE). If you use Open Episteme or adapt its `Wake -> Dream -> Tournament` methodology in research, policy, or engineering work, please cite it via [CITATION.cff](CITATION.cff).
