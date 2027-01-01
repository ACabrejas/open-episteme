# Project Operational & Epistemic Specification (`WORKFLOW_SPEC.md`)

Status: **COMPILED & SIGNED OFF BY OWNER ({{SIGNOFF_DATE}})**
Engine Reference: [ENGINE.md](ENGINE.md) | Config: [config/project.json](config/project.json) & [config/runtime.json](config/runtime.json)

---

## 0. Mandate, Scope, Deliverable Horizon & Hard Phase Gate

- **Working Language & Source Languages (`config/project.json -> language`):**
  - *Working Language (dialogue, KB notes, synthesis & deliverables ONLY):* **{{WORKING_LANGUAGE}}**
  - *Source Discovery Languages:* {{SOURCE_LANGUAGES}} *(defaults to `all_relevant` — all languages relevant to the topic unless explicitly restricted)*
  - *Verbatim Quote Rule:* Keep verbatim quotes inside `"..."` in the original source language paired with {{WORKING_LANGUAGE}} commentary so `tools/verify_citations.py` verifies every excerpt deterministically.
- **Central Research Question(s):**
  {{CENTRAL_QUESTIONS}}
- **Trigger, Ultimate Audience & Decision Power:**
  {{AUDIENCE_AND_MANDATE}}
- **Time / Milestone Horizon:** {{TIME_HORIZON}}
- **Scope Boundary Matrix:**
  - *Central:* {{SCOPE_CENTRAL}}
  - *Enabling Context:* {{SCOPE_ENABLING}}
  - *Explicitly Out of Scope:* {{SCOPE_OUT}}
- **Deliverable Family (Downstream of Research Quarry):**
  {{DELIVERABLE_FAMILY}}
- **HARD INVARIANT (`NO_PREMATURE_DRAFTING`):** {{DRAFTING_UNLOCK_CONDITION}}.

---

## 1. Discovery Portfolio, Negative Anti-Drift Filter & Triage Rubric

- **Orthogonal Discovery Tracks (`config/project.json -> discovery_tracks`):**
  {{DISCOVERY_TRACKS_DETAIL}}
- **Negative Anti-Drift Filter (Reject Before Archiving & Auto-Skip at Triage):**
  {{ANTI_DRIFT_FILTER_DETAIL}}
- **`Triage-Before-Extract` Gate:**
  - **`TIER A` (Deep Extract & Analyze):** {{TIER_A_CRITERIA}}
  - **`TIER B` (Fold 1–3 Rows Into Existing Hub):** {{TIER_B_CRITERIA}}
  - **`TIER C` (Quarantine Immediately -> `triaged_skip`):** {{TIER_C_CRITERIA}}
- **Value-Add Primary Rule & Existing-KB Pre-Screening:** Screen already-archived `kb/` hubs before ingesting so new waves build atop existing primaries rather than re-harvesting solved ground. Replace pure derivative press/aggregator/consultancy recaps 1–2 hops upstream whenever the linked primary (paper, legal/official text, dataset, filing, repo) is publicly reachable. By contrast, archive **original analytical essays, Substacks, technical interviews, practitioner blogs, and original-reporting fast news** *directly as primaries* (`T3_FAST_SIGNAL` or `T2`, Band 2/3) whenever their thesis, forecast, critique, or original reporting is the signal; optionally archive any missing load-bearing upstream document *alongside* (never *instead*) and link both via `cites_same_primary_as` so each empirical claim is counted once.
- **Open-Within-Category Standard, Fast-Signal Isolation & Optional Bounded News Back-Query:** Define discovery tracks by causal mechanism, falsifiable question, or transfer test (never prescriptive fixed reading lists or irrelevant geographic filters). Isolate fast-signal / non-academic channels (Substacks, practitioner posts, X, optional bounded news back-queries) from academic-PDF tracks so workers do not default exclusively to frictionless PDFs. When `config/project.json -> news_backquery.enabled` is `true`, run `tools/news_backquery.py` strictly on its 3 bounded triggers (Stage 1 initial seed, mid-Stage 1 blind-spot/health-alert `--only-ids` backfill, Stage 3 `--since-last-run` refresh) into `.local/backquery-*.md`, triage under the Value-Add Primary Rule, resolve `radar_only` (`gnews`) headlines to direct publisher URLs before archiving, and evolve `config/news_feeds.json` via `--validate-feeds` + `evolution_log[]`.

---

## 2. Epistemic Calibration, Source Channels & Gated Escalations

- **Active Epistemic Bands:**
  - **Band 1 (`[OBSERVED: SRC-xxxx, p. N]`, `T1_OFFICIAL_EMPIRICAL` / accountable `T2`):** {{BAND1_RULES}}
  - **Band 2 (`[INFERENCE: SIGNAL] ... [SRC-xxxx, p. N]`, `T3_FAST_SIGNAL` / early `T2`):** {{BAND2_RULES}}
  - **Band 3 (`[INFERENCE: FORECAST] ... [SRC-xxxx, p. N]`):** {{BAND3_RULES}}
- **Active Channels & Ingestion Limits:** {{INGEST_CHANNELS_DETAIL}}
- **Blocked / Paywalled Primaries:** Never bypass CAPTCHAs, anti-bot challenges, or paywalls. Check once for a legal open copy; escalate irreplaceable load-bearing primaries via `{{ESCALATION_CHANNEL}}` targeting `inbox/<slug>.pdf` and tag interim secondary notes `[PRIMARY PENDING — UNVERIFIED SECONDARY]`.
- **Ban Global Absence Claims:** Record *"Not found in `[searched scope]`"*, never *"Nobody / no study does X."*

---

## 3. Knowledge-Wiki Layout, Backstops & `Wake -> Dream -> Tournament` Cadence

- **Scale Profile & Mechanical Backstops (`config/project.json -> backstops`):**
  - Profile: `{{SCALE_PROFILE}}` | `max_unprocessed`: `{{MAX_UNPROCESSED}}` | `max_primary_hubs` (`{{PRIMARY_HUB_DIR}}`): `{{MAX_PRIMARY_HUBS}}` | `max_open_question_files`: `{{MAX_OPEN_QUESTION_FILES}}` | `max_backlog_items`: `{{MAX_BACKLOG_ITEMS}}` | `lease_minutes`: `{{LEASE_MINUTES}}` | `ttl_sprints`: `{{TTL_SPRINTS}}`.
- **Domain Hub Taxonomy (`config/project.json -> hub_directories`):**
  {{HUB_TAXONOMY_DETAIL}}
- **Single-Owner Synthesis Hierarchy:**
  1. Per-source extracts (`kb/sources/`, `kb/metrics/`)
  2. Capped canonical hubs (`config/project.json -> hub_directories`)
  3. Competitive hypothesis tournament (`kb/hypotheses.md` — separating *urgency/importance* from *Band 1 empirical support*)
  4. Full-landscape synthesis (`notes/LANDSCAPE_MAP.md`)
  5. Compact executive state & next-Wake agenda (`notes/CURRENT_SYNTHESIS.md`)
- **Verification & Portfolio Health Telemetry (`tools/verify_citations.py`, `tools/corpus_health.py`):** Run deterministic `W6` hygiene audits after every Wake (`mechanical_workhorse`), run `tools/verify_citations.py` across `kb/` plus every `synthesis_docs` file every Dream (`0` errors required), and run `tools/corpus_health.py` periodically to detect Band 2/3 starvation, single-host concentration drift, control-doc staleness, and hub/map bloat.
- **Lifecycle Gates (Consolidation -> Saturation -> Bounded Refinement -> Hard Stop):** Run a zero-discovery Structural Consolidation Dream every `10–12` Dreams (or on `corpus_health.py` alert); emit Strategic-POV Check-Ins every `6–9` Dreams; and upon detecting diminishing returns on broad sweeping, transition via a **Prospective Pre-Pivot Adversarial Plan Review** into a finite **Bounded Pre-Drafting Refinement** contract (linked Thematic/Scenario/Feasibility views, strict separation of elapsed vs. mandated vs. proposed clocks, optional quarantined backstage speculative stress-testing in `notes/backstage-*.md` with zero citation leakage) ending in a **HARD STOP (PAUSED)** for Owner Drafting sign-off.

---

## 4. Model-Agnostic Execution, Quota Sync & Periodic Red-Teaming

- **Runtime & Transport (`config/runtime.json`):**
  {{RUNTIME_ROUTING_TABLE}}
- **Quota Rebalancing:** {{QUOTA_SYNC_RULES}}
- **Periodic Stateless Red-Teaming (`notes/GATEKEEPER_PERSONA.md`):**
  {{RED_TEAM_RULES}}
- **Context Rotation:** Sync durable state on disk (`kb/hypotheses.md`, `notes/LANDSCAPE_MAP.md`, `notes/CURRENT_SYNTHESIS.md`, `kb/_index.md`, `kb/DECISIONS.md`) and rotate/compact cleanly at Dream boundaries around `~55–60%` context usage.
