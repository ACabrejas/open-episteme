# Open Episteme — Core Autonomous Research Engine (`ENGINE.md`)

Immutable architectural reference for Open Episteme's topic- and model-agnostic research methodology. Project-specific instances compile concrete parameters into `config/project.json`, `config/runtime.json`, `WORKFLOW_SPEC.md`, `kb/_schema.md`, `kb/DECISIONS.md`, and `notes/GATEKEEPER_PERSONA.md` during onboarding.

---

## 1. Core Design Principles

1. **Verifiable Provenance Without a Compiler:** Non-numerical sciences lack unit tests. Every factual claim must carry a deterministic `[SRC-xxxx, p. N]` locator checked at `0` LLM tokens by `tools/verify_citations.py` against an immutable, content-addressed archive (`raw/sources.jsonl`, `raw/md/`).
2. **Volume Is Not Progress (Mechanical Backstops, Lossless Evidence vs. Concise Navigation & Portfolio Health Telemetry):** Unbounded discovery creates retrieval rot and silent channel/band drift. `tools/batch_manifest.py` enforces WIP, configurable hub-count, and open-question ceilings (`[BACKSTOP: DISCOVERY LOCKED]` forces consolidation) while separating editorial `triaged_skip` (`TIER C` off-topic) from technical `scrape_failed` (empty JS/SPA shells, 404s, broken captures). **Lossless Evidence vs. Concise Navigation Contract:** `kb/sources/` + `kb/metrics/` hold verbatim ground truth, and canonical topic hubs (`hub_directories`) form the **lossless thematic evidence layer**—never let a hub-count ceiling force lossy prose compression of dense multi-topic hubs; raise `max_primary_hubs` intentionally if needed and split oversized hubs (`> max_hub_kb`) losslessly while verifying `100%` unique-SRC conservation via `tools/corpus_health.py --check-conservation`. Reserve concise compression strictly for the **navigation layer** (`notes/LANDSCAPE_MAP.md` & downstream matrices), which always points down into canonical hubs. `tools/corpus_health.py` runs at `0` LLM tokens to catch silent epistemic starvation, single-host drift, control-doc and downstream synthesis-matrix staleness (`STALE_SYNTHESIS_MATRIX`), unlinked analyzed sources (`ORPHAN_ANALYZED_PRIMARY`), stale skipped-ID hub citations (`HUB_CITES_SKIPPED`), oversized hubs, and metadata schema drift.
3. **Value-Add Primary Rule (1-Hop Replacement vs. Parallel Archival), Existing-KB Screening & Echo Collapse:** Screen existing `kb/` hubs before ingesting so new waves build atop archived primaries instead of re-harvesting solved ground. Replace pure derivative press/aggregator/consultancy recaps 1–2 hops upstream whenever the linked primary document, dataset, filing, or repository is publicly reachable. By contrast, archive **original analytical essays, Substacks, technical interviews, practitioner blogs, and original-reporting fast news** *directly as primaries* (`T3_FAST_SIGNAL` or `T2`, Band 2/3) whenever their synthesis, forecast, critique, or original reporting is the signal; optionally archive any missing load-bearing upstream document *alongside* (never *instead*) and link both via reciprocal `cites_same_primary_as` so each primary empirical claim is counted strictly once.
4. **Verifiable Three-Band Epistemic Discipline + Optional Backstage Speculative Quarantine:**
   - **Band 1 — Hard Baseline (`[OBSERVED: SRC-xxxx, p. N]`, `T1`/`T2`):** Official statistics, legal/primary texts, audited filings, peer-reviewed/reproducible measurements, experimental telemetry.
   - **Band 2 — Fast / Frontier Signal (`[INFERENCE: SIGNAL] ... [SRC-xxxx, p. N]`, `T3` / early `T2`, optional):** Practitioner post-mortems, lab technical blogs, Substacks, optional bounded news/social radars (`tools/news_backquery.py`, `tools/social_radar.py`, strictly OFF by default unless opted in at scoping), technical threads, and early breakthroughs gaining credible traction—accepted immediately without waiting for second institutional confirmation while keeping evidentiary maturity transparent. Short-horizon social and news radars act strictly as **early-warning pointers into complete, verifiable primary sources**: they surface emergent terminology, practitioner friction, and breaking announcements quickly, then route every reachable linked paper, filing, statutory text, or repository into the archive paired via reciprocal `cites_same_primary_as`. Isolate non-academic fast-signal channels into dedicated tracks or channel floors so workers do not default exclusively to clean academic PDFs.
   - **Band 3 — Conditioned Scenarios & Forecasts (`[INFERENCE: FORECAST] ... [SRC-xxxx, p. N]`, optional):** Forward-looking trajectories explicitly stress-tested against Band 1 baselines.
   - **Optional Backstage Speculative Stress-Test (`notes/backstage-*.md`):** On unprecedented future-facing domains, conceptual/speculative or hard-SF thought experiments may be run strictly backstage (*Explicitly Fictional Premise -> Broken Assumption -> Observable Test*) to surface non-linear failure modes; **only independently empirically/legally anchored conditional mechanisms** cross into scenario matrices (zero speculative plots, quotes, or backlinks in institutional evidence or deliverables).
5. **Single Chief Coordinator + Mandatory Mechanical `W6` Hygiene + Periodic & Pre-Pivot Stateless Red-Teaming:** One Chief owns loop continuity, hub organization, and synthesis (`kb/hypotheses.md`, `notes/LANDSCAPE_MAP.md`, `notes/CURRENT_SYNTHESIS.md`), delegating heavy parallel work to Depth-1 leaf workers writing directly to disk. Every Wake closes with a cheap `mechanical_workhorse` `W6` hygiene audit (citations, YAML, cross-wake echoes, raw-text spot-checks). Every $N$-th Dream—**and prospectively before any major lifecycle pivot or bounded refinement campaign**—a fresh stateless red-teamer critiques synthesis or campaign plans through `notes/GATEKEEPER_PERSONA.md`, adjudicated **once** by the Chief under the **Anti-Neuroticism Adjudication Filter**.
6. **Open-Within-Category Discovery, Channel-Specific Parametrization, Two-Stage Radar → Drain & Hard Phase Separation (`NO_PREMATURE_DRAFTING`):** Define discovery tracks by **causal mechanism, falsifiable question, or transfer test**—never fixed author reading lists or irrelevant geographic filters. Persist the Owner's chosen `language.working_language` in `config/project.json` and compiled `AGENTS.md` to govern dialogue, notes, synthesis, and deliverables ONLY, while defaulting `language.source_languages` to `["all_relevant"]` so evidence is gathered across every language relevant to the topic unless the user explicitly narrows it (preserving verbatim quoted spans inside `"..."` in the original source language alongside a working-language summary so deterministic `verify_citations.py` checks pass at 100%). Calibrate each channel to its native signal rhythm: formal/academic archives use long lookbacks and precise terms; news/GNews/RSS (`tools/news_backquery.py`) use short sub-windows (`--slice-days 7` or `14`) and cadence isolation (`--isolate-cadence`: `daily` vs `weekly`) on strictly bounded triggers (initial seed, blind-spot/health-alert backfill, Stage 3 `--since-last-run` refresh); Twitter/X (`tools/social_radar.py`) uses a ~90-day horizon, weekly (`7d`) slices, colloquial phrasing, engagement floors (`--type top --min-likes`), grouped `--from` sweeps, `--has links`, `tweet` reply-chain expansion, and `article` capture; Reddit uses unbundled 1-subreddit-per-query web searches split into Frontier/Enthusiast vs Practitioner/Shop-Floor tiers (never `OR`-bundled, never bypassing `403`/`404`, strictly 1-hop primary-anchored). Decouple uncapped wide **Stage 1 Radar** collection (deterministic Python scripts writing pre-deduplicated `.local/` triage digests) from backstop-safe **Stage 2 Drain** extraction waves (`<= 36` sources/wave -> hygiene -> Dream folding) so high-signal leads are never dropped by per-track caps. Calendar dates or empty queues never trigger drafting; agents are forbidden from declaring research complete or writing into `deliverables/` until the Owner explicitly unlocks Drafting.

---

## 2. Four-Stage Lifecycle & Cyclic State Machine (`Wake -> Dream -> Saturation -> Bounded Refinement`)

```text
[SCOPING MODE] --(tools/check_readiness.py PASS + Owner Sign-Off)--> [STAGE 1: BROAD DISCOVERY]
                                                                          │
   ┌──────────────────────────────────────────────────────────────────────┘
   ▼
[WAKE SPRINT]
  1. Check `tools/batch_manifest.py status` (if BACKSTOP LOCKED -> jump to DREAM)
  2. Check `tools/check_quotas.py --record-history` (empirical pp/wave burn & reset confirmation)
  3. Screen existing `kb/` before fanning out Depth-1 workers across orthogonal open-within-category tracks
     - Isolate fast-signal / non-academic channels from academic PDF sweeps
     - Apply Negative Anti-Drift Filter + Value-Add Primary Rule (replace derivative recaps 1-hop; keep original essays/news); escalate gated primaries
  4. Run `Triage-Before-Extract` (`TIER A` extract | `TIER B` fold | `TIER C` -> `triaged_skip` | empty SPA/404/broken capture -> `scrape_failed`)
  5. Parallel `Extractors` (single-writer `kb/sources/` + `kb/metrics/`) -> `verify_citations.py`
  6. Topic-partitioned `Analyzers` (strictly 1 writer/hub file) -> update canonical hubs
  7. Mandatory `mechanical_workhorse` `W6` Hygiene Audit (citations, YAML, cross-wake echoes, spot-checks)
   │
   ▼
[DREAM CONSOLIDATION]
  1. Fix all `W6` `[HIGH]` and fixable `[MEDIUM]` catches; run single-writer `Organizer` (`.local/organizer.lock`)
  2. Every `consolidation_every_dreams` (default 10–12) OR on `tools/corpus_health.py` bloat/orphan/staleness alert:
     run a **Zero-Discovery Structural Consolidation Dream** (refresh inline `hypotheses.md` cards & downstream
     synthesis matrices, resolve `ORPHAN_ANALYZED_PRIMARY` / `HUB_CITES_SKIPPED`, prune `_backlog.md` & `escalations.md`,
     losslessly split hubs > `max_hub_kb` with `100%` SRC conservation via `--check-conservation`, distill chronological `LANDSCAPE_MAP.md`)
  3. Run `tools/verify_citations.py` (`kb/` + all `synthesis_docs`, `0` errors) + `tools/corpus_health.py`
  4. Every `red_team.cadence_dreams` Dreams: invoke stateless Red-Teamer (`GATEKEEPER_PERSONA.md`)
     -> returns 1 rival thesis, <= 2 concrete objections (locator + failure + reversal), 1 blind spot
     -> Chief adjudicates ONCE via Anti-Neuroticism Filter (zero circular spirals)
  5. Every `strategic_checkin_every_dreams` (default 6–9) Dreams: emit a **Strategic-POV Check-In**
     (intelligence, not an entry list: marginal novelty of last 3 waves, Band 1/2/3 balance, top gaps)
   │
   ├──(Diminishing returns detected -> STAGE 2 SATURATION GATE: Owner review/pivot checkpoint)
   │       │
   │       ▼
   │  [STAGE 3: BOUNDED PRE-DRAFTING REFINEMENT (Finite N-Phase Contract -> HARD STOP)]
   │    a) Zero-discovery KB debt & synthesis catch-up
   │    b) Prospective Pre-Campaign Adversarial Plan Review (`stateless_red_teamer` at max effort)
   │    c) 2–3 strictly bounded, open-within-category gap-closing Wakes (incremental architecture rows)
   │    d) Linked Architecture Package (`THEMATIC_SYNTHESIS_MAP`, `SCENARIO_MATRIX`, `FEASIBILITY_MATRIX`)
   │    e) Holistic Architecture Red-Team -> single adjudication -> `verify_citations.py` -> HARD STOP (PAUSED)
   │       │
   │       └──(Owner explicitly unlocks Drafting)--> [STAGE 4: DRAFTING PHASE (Layer 3 Hook)]
   │
   └──(Otherwise)--------------------------> [NEXT WAKE SPRINT] (clean context rotation at ~55–60%)
```

---

## 3. Model-Agnostic Role Abstraction (`config/runtime.json`)

Open Episteme never hardcodes vendor names into its loop. Every project maps **4 abstract roles** dynamically at onboarding time based on installed CLIs, user subscriptions/APIs, and current model strengths:

| Abstract Role | Responsibility | Selection Principle |
| :--- | :--- | :--- |
| `chief_coordinator` | Persistent loop steering, Dream synthesis, hypothesis tournament, single-pass red-team adjudication | Strongest long-horizon planning & synthesis model with sustainable quota |
| `mechanical_workhorse` | `Triage-Before-Extract`, clean text `Extractor` batches, routine citation/encoding audits, `Organizer` chores | Fast, high-quota / low-cost structured model (deterministically guarded by `verify_citations.py`) |
| `discovery_multimodal_workhorse` | Open-ended thread-pulling, multi-source hub `Analyzer` folding, visual PDF chart/table slices (`W4`) | Strong open-ended reasoning + multimodal vision model |
| `stateless_red_teamer` | Periodic `GATEKEEPER_PERSONA.md` challenge & targeted audits of pivotal flagship numbers | Strongest independent reasoning model (cross-family if 2+ providers exist; clean-slate stateless instance if single-provider) |

---

## 4. Transport Agnosticism (Standalone Default + Optional Board Adapter)

- **Standalone Mode (`transport: "standalone_cli"`, default):** Uses the active CLI's native Depth-1 subagent/headless worker mechanism and disk-only coordination (`notes/CURRENT_SYNTHESIS.md`, `.local/batches.json`, and `inbox/OWNER_TASKS.md` for non-blocking gated-source or `PENDING_TASTE` escalations). Zero external server or workspace dependency.
- **Optional Workspace/Board Adapter (`transport: "mrmak_board"` or `"hybrid"`):** Activated only when `MSGBOARD_URL`/`MRMAK_*_CLI` are detected and chosen during onboarding (`.agents/skills/board-adapter/SKILL.md`), routing executive summaries, red-team pointers, and Owner `put_task` escalations through `msgboard`.
