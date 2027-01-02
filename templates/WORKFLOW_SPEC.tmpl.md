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
  - **Technical Capture Failures (`scrape_failed`):** Mark empty JS/SPA shells, 404s, or broken downloads `--stage scrape_failed` separately from `TIER C` off-topic skips so genuine leads can be retried or escalated cleanly.
- **Value-Add Primary Rule, Automatic `T3 → T1/T2` Pairing & Existing-KB Pre-Screening:** Screen already-archived `kb/` hubs before ingesting so new waves build atop existing primaries rather than re-harvesting solved ground. Replace pure derivative press/aggregator/consultancy recaps 1–2 hops upstream whenever the linked primary (paper, legal/official text, dataset, filing, repo) is publicly reachable. By contrast, archive **original analytical essays, Substacks, technical interviews, practitioner blogs, and original-reporting fast news / breaking X threads** *directly as primaries* (`T3_FAST_SIGNAL` or `T2`, Band 2/3) whenever their thesis, forecast, critique, or original reporting is the signal. Pair every breaking `T3` item carrying a reachable primary link with a standard next-hop **upstream primary upgrade**—archiving the full preprint, statutory text, repo, or report *alongside* (never *instead*) and binding both via reciprocal `cites_same_primary_as` so each claim is counted once at its highest evidentiary tier.
- **Open-Within-Category Standard, Channel-Specific Parametrization & Two-Stage Radar → Drain:** Define discovery tracks by causal mechanism, falsifiable question, or transfer test (never prescriptive fixed reading lists or irrelevant geographic filters). Isolate fast-signal / non-academic channels from academic-PDF tracks so workers do not default exclusively to frictionless PDFs, and calibrate each channel to its native signal rhythm:
  - *Formal / academic archives:* Long lookbacks and precise technical or statutory terms.
  - *News / GNews / RSS (`tools/news_backquery.py`, when `news_backquery.enabled` is `true`):* Short sub-windows (`--slice-days 7` or `14`) and cadence isolation (`--isolate-cadence`: `daily` vs `weekly` feeds) to prevent recency crowding. Run strictly on its 3 bounded triggers (Stage 1 initial seed, mid-Stage 1 blind-spot/health-alert `--only-ids` backfill, Stage 3 `--since-last-run` refresh), triage under the Value-Add Primary Rule, resolve `radar_only` (`gnews`) headlines to direct publisher URLs before archiving, and evolve `config/news_feeds.json` via `--validate-feeds` + `evolution_log[]`.
  - *Twitter/X (`tools/social_radar.py`, when enabled via `config/social_radar.json`):* Short horizon (**~90 days / ~3 months**), **weekly granularity (`7d`)**, **native colloquial phrasing** (distinct from academic queries), noise-calibrated engagement floors (`--type top --min-likes`), grouped `--from` sweeps, `--has links` outbound-primary harvesting, full `tweet` reply-chain expansion, and `article` capture.
  - *Reddit (web search only):* **Unbundled 1-subreddit-per-query** web searches (never `OR`-bundled, never bypassing `403`/`404` endpoints), split into **Frontier/Enthusiast** vs **Practitioner/Shop-Floor** tiers, strictly 1-hop primary-anchored.
- **Two-Stage Radar → Drain & 3-Hop Social Snowballing:** Decouple uncapped wide discovery into pre-deduplicated `.local/` triage digests (**Stage 1: Radar**, collected deterministically by `tools/news_backquery.py` and `tools/social_radar.py` while LLM analysts focus on triage, snowballing, and synthesis) from backstop-safe extraction waves (**Stage 2: Drain**, `<= 36` sources/wave -> hygiene -> Dream folding) so high-signal leads are never dropped by per-track caps. For fast-signal channels, execute **3-hop snowballing**: *Hop 1* wide seed radar -> *Hop 2* snowball newly discovered authors, emergent terms, reply/quote rebuttals, X Articles, and **cross-channel triangulation** (testing viral social claims on practitioner forums and vice versa) -> *Hop 3* signal-driven multi-wave drain.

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
- **Single-Owner Synthesis Hierarchy (Lossless Evidence vs. Concise Navigation):**
  1. Per-source extracts (`kb/sources/`, `kb/metrics/` — verbatim ground truth, never compressed)
  2. Canonical hubs (`config/project.json -> hub_directories` — lossless thematic evidence layer; split oversized hubs `> max_hub_kb` cleanly with `100%` unique-SRC conservation via `tools/corpus_health.py --check-conservation` rather than compressing away caveats/metrics)
  3. Competitive hypothesis tournament (`kb/hypotheses.md` — separating *urgency/importance* from *Band 1 empirical support*)
  4. Full-landscape synthesis (`notes/LANDSCAPE_MAP.md` & downstream thematic/scenario/feasibility matrices — concise navigation layer pointing down into canonical hubs)
  5. Compact executive state & next-Wake agenda (`notes/CURRENT_SYNTHESIS.md`)
- **Verification & Portfolio Health Telemetry (`tools/verify_citations.py`, `tools/corpus_health.py`):** Run deterministic `W6` hygiene audits after every Wake (`mechanical_workhorse`), run `tools/verify_citations.py` across `kb/` plus every `synthesis_docs` file every Dream (`0` errors required), and run `tools/corpus_health.py --channel-audit` at Dream checkpoints to detect Band 2/3 starvation, `[CROWDING WARNING]` alerts, single-host concentration drift, `ORPHAN_ANALYZED_PRIMARY` unlinked sources, `HUB_CITES_SKIPPED` stale references, `STALE_SYNTHESIS_MATRIX` lag, and hub/map bloat (verifying `100%` SRC conservation via `--check-conservation` on every hub split).
- **Lifecycle Gates & Empirical Saturation Standard (Consolidation -> Saturation -> Bounded Refinement -> Hard Stop):** Run a zero-discovery Structural Consolidation Dream every `10–12` Dreams (or on `corpus_health.py` alert); emit Strategic-POV Check-Ins every `6–9` Dreams. **Subjective `SATURATED` declarations are banned:** claiming saturation requires measured **Hop-over-Hop Novelty Yield** (`net-new TIER A / inspected candidates`), explicit **unpulled-queue reporting**, zero unresolved `[CROWDING WARNING]` flags, and a clean `tools/corpus_health.py --channel-audit`. Upon empirically verified diminishing returns, transition via a **Prospective Pre-Pivot Adversarial Plan Review** into a finite **Bounded Pre-Drafting Refinement** contract (linked Thematic/Scenario/Feasibility views, strict separation of elapsed vs. mandated vs. proposed clocks, optional quarantined backstage speculative stress-testing in `notes/backstage-*.md` with zero citation leakage) ending in a **HARD STOP (PAUSED)** for Owner Drafting sign-off.

---

## 4. Model-Agnostic Execution, Quota Sync & Periodic Red-Teaming

- **Runtime & Transport (`config/runtime.json`):**
  {{RUNTIME_ROUTING_TABLE}}
- **Quota Rebalancing:** {{QUOTA_SYNC_RULES}}
- **Periodic Stateless Red-Teaming (`notes/GATEKEEPER_PERSONA.md`):**
  {{RED_TEAM_RULES}}
- **Context Rotation:** Sync durable state on disk (`kb/hypotheses.md`, `notes/LANDSCAPE_MAP.md`, `notes/CURRENT_SYNTHESIS.md`, `kb/_index.md`, `kb/DECISIONS.md`) and rotate/compact cleanly at Dream boundaries around `~55–60%` context usage.
