---
name: project-scoping
description: Interactive, option-driven scoping interview and project-setup compiler for initializing a new Open Episteme research workspace in the user's chosen language before Wave 1.
---

# Project Scoping & Setup Compiler (`project-scoping`)

**Purpose:** Prevent unfocused searches and shallow outputs by ensuring the working language, research objective, audience criteria, epistemic bands, anti-drift boundaries, and model-agnostic execution stack are rigorously specified and explicitly approved by the user **before** autonomous discovery begins.

## Operating Discipline

- **NEVER start searching or archiving sources** while `config/project.json` is missing or `owner_signoff.approved` is `false`.
- **Adaptive interview, not a rigid questionnaire dump:** Read whatever brief the user supplies first. Diagnose what is already clear vs. ambiguous, challenge unexamined premises directly, and ask only the highest-leverage unresolved questions in structured groups (using concrete options with recommended defaults and trade-offs so the user never invents methodology from scratch).
- **Complexity-proportional depth (NO arbitrary length cap):** Never force a complex institutional investigation into a shallow 1-page summary, and never pad a short focused brief with unnecessary bureaucracy. Every specification artifact should be as detailed as required to eliminate ambiguity.
- **No silent assumptions:** If you propose a default hyperparameter, state its trade-off clearly and obtain explicit confirmation or modification.

---

## Stage 0 — Working Language Selection (ALWAYS FIRST QUESTION)

Before asking any substantive or technical questions:
1. Ask the user **which working language** they want to use for this onboarding dialogue, all knowledge-base notes and synthesis summaries, and downstream deliverables (if the user already opened in a specific language, respond in that language immediately and confirm it as the project's working language).
2. State clearly that **working language governs dialogue and written outputs only**—by default, source discovery searches across **all languages relevant to the topic** (`source_languages: ["all_relevant"]`, never dropping English for a Spanish/French user or non-English primary sources for an English user). Narrow `source_languages` to a specific subset *only* if the user explicitly requests a language-bounded corpus.
3. Explain one practical guardrail clearly: to keep automated quote verification (`tools/verify_citations.py`) exact across multilingual sources, verbatim quoted spans inside `"..."` remain in the original source language, paired immediately with analysis/paraphrase in the chosen working language (`keep_verbatim_quotes_in_source_language: true`).
4. Immediately conduct the entire remainder of Stages 1–4 in the user's chosen working language, persist `language` in `config/project.json`, and compile the persistent Working Language rule into `AGENTS.md`, `WORKFLOW_SPEC.md`, and `kb/DECISIONS.md` (`L-04`) so the operating agent and every delegated worker respect it throughout the entire lifecycle and across context rotations.

---

## Stage 1 — Environment Probe (Run Silently on First Turn)

Before discussing models or tooling, run the zero-token local environment probe to see what CLIs, subscriptions, and optional workspace adapters are actually present on this machine (never printing tokens or secrets):

```powershell
$py = '.local\venv\Scripts\python.exe'
if (-not (Test-Path $py)) { $py = 'python' }
& $py tools/check_quotas.py --json
```

---

## Stage 2 — Half A: Substantive Research & Audience Specification

Nail down four substantive pillars through iterative conversation (1–4 turns depending on brief complexity):

1. **Trigger, Mandate & Ultimate Decision-Maker(s):**
   - What triggered this investigation? Who actually reads or acts on the output? What must they be able to *do* after reading it?
   - How much intellectual/political latitude do we have to challenge prevailing orthodoxy?
   - *Target Artifact:* `notes/GATEKEEPER_PERSONA.md` — One distilled executive/evaluator persona synthesizing the real decision-maker(s)' durable mandates, technical/economic criteria, and non-negotiable constraints (grounded strictly in durable roles/mandates/standards, never superficial caricature), paired with an explicit **Anti-Neuroticism Adjudication Filter** defining what critiques *always* win vs. what perfectionist/micro-proxy drift gets auto-rejected.
2. **Core Questions, Success/Failure Criteria & Scope Boundaries:**
   - Formulate the central research question(s) and operational sub-questions; clarify what "winning" vs. "failure" looks like.
   - Define the time horizon (calendar or milestone-driven) and an explicit scope boundary table (*Central* | *Enabling Context* | *Explicitly Out of Scope*).
3. **Starting Premises vs. Hard Constraints (`kb/DECISIONS.md`):**
   - Extract immutable **`LOCKED`** rules: framing taboos, confidentiality/privacy/Git rules, budget boundaries (existing CLI subscriptions vs. metered API cap), and the mandatory **`NO_PREMATURE_DRAFTING`** gate (plus what conditions/signals should prompt asking the Owner whether to unlock Drafting).
   - Capture the user's own intuitions explicitly as **`OWNER_HYPOTHESIS`** entries—clearly flagged as *testable propositions to challenge against evidence*, never treated as dogma.
4. **Target Deliverable Architecture (Sets the Evidence Bar Upfront):**
   - Even though the Drafting phase unlocks only after research is gathered, confirm the target output family (e.g., concise decision memo, technical trade study, literature synthesis, or full-fat flagship report + interactive explorer + derived briefs) because this sets required evidence density, visual figure capture, and synthesis granularity.

---

## Stage 3 — Half B: Operational Hyperparameters & Model-Agnostic Runtime Binding

Present concrete options with recommended defaults tailored to Stage 2—automatically omitting irrelevant knobs (e.g., skip X/social-signal setup for a strictly peer-reviewed legal/medical study):

1. **Scale, Cadence & Mechanical Backstops (`config/project.json`):**
   - Present calibrated presets (or custom values) for:
     - *Focused Brief* (e.g., `~40–100` sources, 1–2 tracks, `max_unprocessed=20`, `max_primary_hubs=15`, light Dream pass, optional red-team).
     - *Standard Investigation* (e.g., `~150–400` sources, 2–3 tracks, `max_unprocessed=30`, `max_primary_hubs=35`, every-2nd/3rd-Dream red-team).
     - *Flagship Quarry* (e.g., `1,000+` sources, 4 tracks, `max_unprocessed=40`, `max_primary_hubs=60`, every-3rd-Dream composite red-team, 2-sprint TTL quarantine).
     - *Custom* (user sets exact caps and cadence).
2. **Epistemic Bands & Source Channels (`epistemic_bands` & `ingest_policy`):**
   - Confirm active bands:
     - **Band 1 (`[OBSERVED: SRC-xxxx, p. N]`):** Always on (hard empirical/primary baselines).
     - **Band 2 (`[INFERENCE: SIGNAL] ... [SRC-xxxx, p. N]`):** Optional fast-signal layer (practitioner blogs, Substacks, technical threads, early unreviewed breakthroughs accepted without waiting for second institutional confirmation; echo-collapsed via `cites_same_primary_as`).
     - **Band 3 (`[INFERENCE: FORECAST] ... [SRC-xxxx, p. N]`):** Optional conditioned scenario/forecast layer stress-tested against Band 1 baselines.
   - Confirm active channels (web/PDF/HTML, `<5 MB` plot CSV/JSON, visual PDF chart slices, optional X/HN/Substack, optional bounded news/feed back-query, local `inbox/` uploads), **explicit fast-signal channel floors** (`channel_floors.min_t3_fast_signal_pct`, `max_single_host_recent_pct`) so workers do not default exclusively to clean academic PDFs, optional **quarantined backstage speculative stress-testing** (`notes/backstage-*.md` for unprecedented future-facing domains), and gated/paywalled primary handling (non-blocking escalation to `inbox/OWNER_TASKS.md` or `msgboard` `Tasks` vs. skip).
   - **Optional Bounded News & Feed Back-Query (`news_backquery` — Strictly OFF by Default):**
     - Ask explicitly whether the topic benefits from bounded historical lookback sweeps of timely news, institutional pressrooms, specialist feeds, and recent literature (`enabled: true` vs. `false`, recommending **OFF** for static historical/archival studies).
     - If opted **IN**:
       1. Select a discipline-calibrated lookback preset: `fast_moving_60_120d` (tech/markets/breakthroughs), `policy_industrial_180_365d` (regulatory/industrial cycles), or `custom` (`default_lookback_days`).
       2. Build a balanced, **multilingual 4-layer Channel Matrix** (never over-indexing on Google News): (i) official/institutional RSS, (ii) specialist/practitioner/regional trade RSS across all topic-relevant languages (using `tools/news_backquery.py --discover-feed <url>` to find working feeds), (iii) structured literature (`openalex`), and (iv) headline/community radars (`gnews` tagged `radar_only` across topic-relevant locales; **`hn` opt-in ONLY for tech/science topics**, OFF by default elsewhere; **`x` opt-in ONLY if `.env` cookies exist & user explicitly agrees**). Skip blocked Reddit endpoints.
       3. Run live feed validation (`tools/news_backquery.py --config config/news_feeds.json --validate-feeds --update-status`) to prune dead, 403-blocked, paywalled, or stale URLs, then present the clean `config/news_feeds.json` to the user to add/remove outlets before sign-off.
   - **Day-1 Social Radar Profile (`config/social_radar.json` — Offer Alongside News Roster):**
     - Whenever fast-signal or current-events channels apply, offer and generate **both** the RSS/news roster (`config/news_feeds.json`) **and** a domain-specific **Social Radar Profile (`config/social_radar.json`)** during setup, containing:
       1. **Colloquial social search terms** distinct from formal/academic queries (slang, acronyms, tool names, and practitioner phrasing people actually post).
       2. **Seed handles** (researchers, builders, regulators, critics, and trade analysts) for grouped `--from` sweeps.
       3. **Two-tier subreddit lists** split explicitly into **Frontier/Enthusiast** vs **Practitioner/Shop-Floor** tiers (queried later as unbundled 1-subreddit-per-query web searches, never `OR`-bundled).
       4. **Short-horizon weekly defaults** (`~90d` lookback, `7d` weekly slices, noise-calibrated `--min-likes` engagement floor, and `daily` vs `weekly` feed cadence isolation tags where paired with RSS/news).
     - Present `config/social_radar.json` alongside `config/news_feeds.json` for Owner review before sign-off (skip cleanly if the topic is strictly historical/static archival).
   - Confirm **lifecycle governance cadence** (`lifecycle`: post-Wake `W6` mechanical hygiene audit, Strategic-POV Check-In cadence every `6–9` Dreams, Zero-Discovery Structural Consolidation cadence every `10–12` Dreams, and prospective Pre-Pivot Adversarial Plan Review before entering Bounded Pre-Drafting Refinement).
3. **Domain Hub Taxonomy, Discovery Tracks & Negative Anti-Drift Filter:**
   - Choose `kb/` hub directories matching the discipline (e.g., `kb/mechanisms`, `kb/baselines`, `kb/proposals`, `kb/entities` for policy/strategy; `kb/literature`, `kb/benchmarks`, `kb/architectures`, `kb/tradeoffs`, `kb/entities` for engineering/science; `kb/findings`, `kb/actors`, `kb/risks`, `kb/counterevidence` for due diligence).
   - Define `1–4` orthogonal `discovery_tracks` using the **`Open-Within-Category` standard** (specify causal mechanism, falsifiable question, or transfer test—never prescriptive fixed author reading lists or irrelevant geographic filters; strongly recommend one unconstrained *Open-Horizon / Contrarian / Historical-Rhyme* track and dedicated isolation for fast-signal non-academic tracks so they are not crowded out by academic PDFs). Specify per track whether an immediate domain-relevance hook is required.
   - **Mandatory Negative Anti-Drift Filter + `TIER A / B / C` Triage Rubric:** Explicitly draft at least 2–4 concrete examples of low-altitude proxies, obsolete benchmarks, generic commentary, or off-topic noise (`anti_drift_reject_examples`) that `Triage-Before-Extract` must auto-mark `triaged_skip`.
4. **Model-Agnostic Capability & Transport Binding (`config/runtime.json`):**
   - Share what `tools/check_quotas.py --json` detected on this machine and ask what CLI subscriptions, providers, or API budgets the user wants to use.
   - Using your up-to-date knowledge of available model strengths + live quota headroom, propose a concrete mapping for the **4 abstract roles** (`chief_coordinator`, `mechanical_workhorse`, `discovery_multimodal_workhorse`, `stateless_red_teamer`) plus fallback routing and execution transport:
     - **`standalone_cli` (default):** Native CLI subagents/headless workers + filesystem blackboard (`notes/CURRENT_SYNTHESIS.md`, `.local/batches.json`, `inbox/OWNER_TASKS.md`). Works with zero external server/workspace tooling.
     - **`mrmak_board` / `hybrid` (only if detected & user opts in):** Managed `MRMAK_*_CLI` delegation + `msgboard` channel/task routing (`.agents/skills/board-adapter/SKILL.md`).

---

## Stage 4 — Compile Workspace, Mechanical Readiness Gate & User Sign-Off

1. Populate `config/project.json` (with `owner_signoff.approved: false` initially) and `config/runtime.json`.
2. Compile all project files from `templates/` into the repository root, `kb/`, and `notes/` (eliminating all `{{...}}` placeholders and tailoring every section cleanly to the agreed depth):
   - `WORKFLOW_SPEC.md`
   - `kb/_schema.md`, `kb/DECISIONS.md`, `kb/_index.md`, `kb/escalations.md`, `kb/hypotheses.md`, `kb/SKILL.md`, `kb/open_questions/_backlog.md`
   - `notes/GATEKEEPER_PERSONA.md` (if `red_team.enabled`), `notes/LANDSCAPE_MAP.md`, `notes/CURRENT_SYNTHESIS.md`
   - Compiled `AGENTS.md` (replacing the uninitialized scoping starter once approved!)
3. Run the dry-run mechanical readiness validator:
   ```powershell
   & $py tools/check_readiness.py --allow-unsigned
   ```
   Fix every reported error before presenting to the user.
4. Present the compiled project architecture in the user's chosen working language (linking all generated spec files so the user can audit every detail) and ask for **explicit sign-off** to lock scoping and unlock Wave 1.
5. **Upon explicit user sign-off:**
   - Set `owner_signoff.approved = true` and `owner_signoff.approved_at` (ISO-8601 UTC) in `config/project.json`, set `status = "ready_for_wave_1"`, and write the compiled `AGENTS.md` (from `templates/AGENTS.tmpl.md`).
   - Run project initialization and final mechanical gate:
     ```powershell
     & $py tools/init_project.py --from-config config/project.json
     & $py tools/check_readiness.py
     ```
   - Confirm exit code `0`, then either start Wave 1 directly or provide a clean Wave-1 Chief Coordinator launch prompt (if the user prefers launching in a fresh session/tab).
