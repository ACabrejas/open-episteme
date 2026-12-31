# Project Operational & Epistemic Specification (`WORKFLOW_SPEC.md`)

Status: **COMPILED & SIGNED OFF BY OWNER ({{SIGNOFF_DATE}})**
Engine Reference: [ENGINE.md](ENGINE.md) | Config: [config/project.json](config/project.json) & [config/runtime.json](config/runtime.json)

---

## 0. Mandate, Scope, Deliverable Horizon & Hard Phase Gate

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
- **1-Hop Upstream Primary Rule:** Always follow outbound links 1–2 hops upstream to reachable primaries (papers, legal/official texts, datasets, filings, code repos) before calling `tools/ingest_source.py`.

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
- **Verification (`tools/verify_citations.py`):** Run at `0` LLM tokens across `kb/` plus every file in `config/project.json -> synthesis_docs` (`0` errors required every Dream).

---

## 4. Model-Agnostic Execution, Quota Sync & Periodic Red-Teaming

- **Runtime & Transport (`config/runtime.json`):**
  {{RUNTIME_ROUTING_TABLE}}
- **Quota Rebalancing:** {{QUOTA_SYNC_RULES}}
- **Periodic Stateless Red-Teaming (`notes/GATEKEEPER_PERSONA.md`):**
  {{RED_TEAM_RULES}}
- **Context Rotation:** Sync durable state on disk (`kb/hypotheses.md`, `notes/LANDSCAPE_MAP.md`, `notes/CURRENT_SYNTHESIS.md`, `kb/_index.md`, `kb/DECISIONS.md`) and rotate/compact cleanly at Dream boundaries around `~55–60%` context usage.
