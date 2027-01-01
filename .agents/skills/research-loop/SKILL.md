---
name: research-loop
description: Execute the Open Episteme Wake -> Dream -> Tournament autonomous research loop, Basic Memory Knowledge-Wiki maintenance, triage, verification, and periodic red-teaming.
---

# Autonomous Research Loop & Knowledge-Wiki Operations (`research-loop`)

Read `WORKFLOW_SPEC.md`, `kb/_schema.md`, `config/project.json`, and `config/runtime.json` before executing a sprint.
**Pre-condition:** Never run a research wave unless `tools/check_readiness.py` exits `0`.

---

## 1. Local Tooling & Zero-Token Guardrails

Chief Coordinator may use `basic-memory` MCP tools interactively (always pass `project="open-episteme-template"`, automatically updated by `tools/init_project.py --from-config config/project.json`).
**Parallel leaf workers MUST use direct disk writes and short-lived `bm.exe tool` CLI calls—never spawn persistent stdio MCP/ONNX servers and never touch board/cursor state.**

```powershell
$py = '.local\venv\Scripts\python.exe'
$bm = "$HOME\.local\bin\bm.exe"

# 1. Check backstops & batch status BEFORE every Wake sprint
& $py tools/batch_manifest.py status
& $py tools/batch_manifest.py status --markdown

# 2. Check live CLI quota headroom & log empirical burn history (if quota_sync.enabled)
& $py tools/check_quotas.py --json --record-history --wave-id wake-N

# 2b. Check zero-token portfolio health, channel balance, crowding warnings & doc staleness
& $py tools/corpus_health.py --channel-audit --json

# 3. Atomic batch claiming, triage skipping & verified completion
& $py tools/batch_manifest.py sync
& $py tools/batch_manifest.py next --claim --owner chief
& $py tools/batch_manifest.py complete SRC-0001 --stage extracted --owner chief
& $py tools/batch_manifest.py complete SRC-0002 --stage triaged_skip --reason "TIER C: off-topic proxy"

# 4. Deterministic 0-token citation & verbatim quote check (kb/ + config synthesis_docs)
& $py tools/verify_citations.py

# 5. Single-writer Organizer stub sweep & Basic Memory reindex (ONLY under .local/organizer.lock)
& $py tools/batch_manifest.py sweep-stubs --apply
& $bm reindex -p open-episteme-template
```

---

## 2. The Cyclic Loop: `WAKE` -> `DREAM` -> `TOURNAMENT`

### Backstop Lock Rule (Always Checked First)
Run `tools/batch_manifest.py status`. Whenever **`[BACKSTOP: DISCOVERY LOCKED]`** is active (`pending+extracted > max_unprocessed`, `active primary hubs > max_primary_hubs`, or `active open_question files > max_open_question_files`):
- **STOP external web/social discovery immediately** (Owner `inbox/` uploads always bypass the lock as `TIER A`).
- Run **`Triage + Dream` consolidation** until all counters clear below cap.

### Phase 1: `WAKE` Sprint (Discovery, Triage, Extraction, Hub Folding & `W6` Hygiene)
1. **Reserve manifest capacity & screen existing KB first:** Cap new intake globally at `max(0, max_unprocessed - 2 - pending - extracted - leased)`. Brief every worker on already-archived `kb/` coverage in its topic so waves build *on top of* existing `SRC-xxxx` records instead of re-harvesting solved ground.
2. **Dispatch parallel Depth-1 workers (`Open-Within-Category` Standard):**
   - Define each track by **causal mechanism, falsifiable question, or transfer test**—never fixed author reading lists or irrelevant geographic filters (list known works strictly as optional starting seeds).
   - **Working-Language Continuity & Multilingual Source Completeness:** Include `config/project.json -> language.working_language` (governs written notes/synthesis/outputs ONLY) and `language.source_languages` (defaults to `["all_relevant"]` so workers search across every topic-relevant language unless explicitly restricted) in every worker brief, keeping verbatim quoted spans inside `"..."` in the original source language paired with working-language commentary when `keep_verbatim_quotes_in_source_language` is enabled so `verify_citations.py` passes deterministically.
   - **Isolate fast-signal / non-academic (`T3`) channels** (practitioner blogs, Substacks, optional bounded news back-queries, technical threads) into dedicated tracks or explicit channel floors so workers never default exclusively to clean academic PDFs, applying the Value-Add Primary Rule (`source-ingest/SKILL.md`) so original essays and original-reporting fast news are retained as primaries rather than replaced.
   - **Two-Stage Radar → Drain (Decoupled Collection vs. Extraction):** Decouple uncapped wide discovery into pre-deduplicated `.local/` triage digests (**Stage 1: Radar**, collected deterministically by `tools/news_backquery.py` and `tools/social_radar.py` so rate limits are handled in Python while LLM analysts focus on triage, snowballing, and synthesis) from backstop-safe extraction waves (**Stage 2: Drain**, capped at `<= 36` sources/wave -> `W6` hygiene -> Dream folding). Never let per-track intake caps silently drop high-signal radar leads—park unpulled winners in the triage queue and drain them across consecutive waves.
   - **3-Hop Social Snowballing & Cross-Channel Triangulation (for active social/fast-signal tracks):**
     - *Hop 1 (Wide Seed Radar):* Run `tools/social_radar.py` (~90d horizon, weekly `7d` windows, colloquial terms, `--type top --min-likes`, grouped `--from`, `--has links`) plus unbundled 1-subreddit-per-query web searches across Frontier/Enthusiast and Practitioner/Shop-Floor tiers, and sliced/cadence-isolated news back-queries.
     - *Hop 2 (Snowball & Cross-Channel Triangulation):* Expand newly discovered authors, emergent colloquial terms, reply/quote rebuttals (`tweet` reply-chain expansion), and X Articles; cross-check viral social claims on practitioner forums and test shop-floor reports back against social/news/primary sources.
     - *Hop 3 (Signal-Driven Multi-Wave Drain):* Pull top-ranked winners in backstop-safe `<= 36`-source drain waves, upgrading breaking `T3` items to reachable upstream `T1`/`T2` primaries linked via reciprocal `cites_same_primary_as`.
   - **Bounded Autonomous News Back-Query Triggers (Only When `news_backquery.enabled: true` — NEVER Every Wake):** Run `tools/news_backquery.py` (using `--slice-days 7` or `14` and `--isolate-cadence` to prevent recency crowding) strictly on 3 bounded triggers (tracking state in `.local/backquery_state.json`, capped by `max_runs_per_stage`):
     1. *Initial Seed (Stage 1, Wake 1–2):* One sweep over `[today - default_lookback_days, today]` (`--trigger initial_seed`).
     2. *Blind-Spot / Health-Alert Backfill (Mid-Stage 1):* Only when `tools/corpus_health.py` flags Band-2 starvation / host concentration OR a Dream/Red-Team uncovers a genuinely new domain/region/actor—append newly discovered, `--validate-feeds`-verified feeds/queries to `config/news_feeds.json` (logging 1 line in `evolution_log[]`) and run `--only-ids <new-ids> --trigger blind_spot_backfill` so old queries are not redundantly re-swept.
     3. *Pre-Drafting Recency Refresh (Stage 3):* One `--since-last-run --trigger pre_drafting_refresh` delta (`[last_to_date - 2d, today]`) before locking the final pre-drafting views.
     Always triage `.local/backquery-*.md` before passing winners to `tools/ingest_source.py`, resolving `radar_only` (`gnews`) headlines to direct publisher URLs via web search.
   - Route open-ended thread-pulling, hub folding, and visual PDF slices (`W4`) to `discovery_multimodal_workhorse`; route `Triage-Before-Extract`, clean text-layer `Extractor` batches, and `W6` hygiene sweeps to `mechanical_workhorse`.
   - Keep worker return payloads under `<15` lines of touched paths + headline findings (filesystem-direct pattern; never flood Chief context with raw PDFs).
3. **Apply Negative Anti-Drift Filter + `Triage-Before-Extract`:**
   - Reject `config/project.json -> anti_drift_reject_examples` before archiving whenever possible.
   - Screen every newly archived source (except Owner `inbox/` uploads, which enter automatically as `TIER A`) on title + first ~2 KB:
     - **`TIER A`:** Deep extraction into single-writer `kb/sources/<SRC-id>-<slug>.md` (extracted *blind* to proposals) + `kb/metrics/<SRC-id>.md` (5-column pipe rows, never merging different denominators).
     - **`TIER B`:** Fold 1–3 concise supporting rows into an existing canonical hub.
     - **`TIER C`:** Immediately mark `triaged_skip` via `tools/batch_manifest.py complete <SRC> --stage triaged_skip --reason "..."` (`raw/` stays immutable).
4. **Topic-Partitioned `Analyzer` Folding:** Assign strictly **1 worker per target canonical hub file** (`0%` overwrite loss) to fold verified extracts into existing hubs (`config/project.json -> hub_directories`), close superseded same-basis metrics with `valid_to`, and log genuine `CONFLICT:` pairs sharply with verbatim error bars.
5. **Mandatory Post-Wake Mechanical `W6` Hygiene Audit (`mechanical_workhorse`):**
   - Before integrating a Wake into Dream synthesis, run a read-only `W6` pass auditing ONLY that Wake's new source/metrics notes, track memos, and modified hubs: deterministic `verify_citations.py`, `yaml.safe_load` + `maturity_tier`/`type: metrics-table` schema check, cross-wake URL/SHA-256/same-document echo scan, and 20–30 headline figure spot-checks directly against `raw/md/`.
   - Chief fixes 100% of `[HIGH]` and fixable `[MEDIUM]` catches before Dream integration.

### Phase 2: `DREAM` Consolidation, Health Telemetry & Living Synthesis
1. **Single-Writer `Organizer` (under `.local/organizer.lock`):**
   - Fold duplicate slugs via `MOVED TO [[canonical-slug]]` stubs -> repoint `[[wikilinks]]` -> `tools/batch_manifest.py sweep-stubs --apply`.
   - Quarantine `TIER C` notes, merged `TIER B` micro-files, and unreferenced loose exploratory micro-notes older than `ttl_sprints` into `kb/archive/`.
   - Collapse `cites_same_primary_as` echoes reciprocally so each primary origin is counted strictly once.
   - Enforce `## Current picture` (`<= 30` lines) on all hub files `> 8,000` chars; cap `kb/_index.md` at `<= 200` lines and `kb/open_questions/_backlog.md` at `<= max_backlog_items` (no per-source open-question file sprawl).
   - Run `bm reindex`.
2. **Hypothesis Tournament, Living Maps & Clock Hygiene (Owned by Chief Coordinator):**
   - Update `kb/hypotheses.md` (`Core Spine` / `Contender` / `Speculative` / `Falsified` / `Archived`), separating `Established Baseline Facts` from competing `Active Strategic Hypotheses` scored on: *(1) cross-domain explanatory reach, (2) novelty vs. prevailing orthodoxy, (3) empirical support + sharpest counterevidence, (4) strategic/decision leverage if true, (5) discriminative power against rivals*. Separate **urgency/importance** from **Band 1 empirical support** while keeping evidentiary band tags explicit.
   - Never collapse distinct clock types (elapsed historical intervals vs. mandated statutory deadlines vs. proposed draft transitions) into one composite range.
   - Sync `notes/LANDSCAPE_MAP.md` and `notes/CURRENT_SYNTHESIS.md` with one shared Dream ID.
3. **Full Deterministic Citation Verification & Portfolio Health Audit:**
   - Run `tools/verify_citations.py` across `kb/` **plus** every configured synthesis doc in `config/project.json -> synthesis_docs` (`0` errors required).
   - Run `tools/corpus_health.py --channel-audit` at Dream checkpoints (mandatory at every Red-Team Dream, every 3 Dreams, and before any saturation claim) to surface Band 2/3 starvation, `[CROWDING WARNING]` alerts, host concentration, and stale control docs.
4. **Scheduled Zero-Discovery Structural Consolidation Dream (`Every ~10–12 Dreams` or on `corpus_health.py` Alert):**
   - Pause external discovery for 1 Dream to clear synthesis debt: rewrite changed inline `kb/hypotheses.md` cards (preserving archived/frozen entries), refresh `kb/open_questions/_backlog.md` & `kb/escalations.md`, normalize schema drift (`tier:` -> `maturity_tier:`), split oversized hubs (`> max_hub_kb`), and distill bloated chronological `notes/LANDSCAPE_MAP.md` deltas into thematic pillars.

### Phase 3: Periodic & Pre-Pivot Stateless Red-Teaming
1. **Periodic Retrospective Red-Team (Every `red_team.cadence_dreams` Dreams, When Enabled):**
   - Invoke a **fresh stateless instance** of `config/runtime.json -> roles.stateless_red_teamer` armed with `notes/GATEKEEPER_PERSONA.md`.
   - **Strict Non-Circular Output Contract:** Red-teamer forms an independent rival hypothesis from recent evidence before reviewing latest `notes/LANDSCAPE_MAP.md` deltas, returning strictly: **1 Rival Thesis**, **`<= 2` Concrete Objections** (`exact file + [SRC-xxxx, p. N]` or explicit gap + specific failure + concrete reversal/test condition), and **1 Blind Spot**.
   - **Single-Pass Anti-Neuroticism Adjudication (Chief Coordinator):** Always retain hard factual/arithmetic/locator/denominator/echo catches, genuine counterevidence, real feasibility barriers, and true blind spots; auto-reject neurotic Band 2/3 suppression, micro-proxy drift, or unsupported diametric inversions. Adjudicate **once** (never enter circular rebuttal loops; red-teamer has zero Wake topic veto).
2. **Prospective Pre-Pivot / Pre-Campaign Adversarial Plan Review:**
   - Whenever transitioning from Stage 1 (Broad Discovery) -> Stage 3 (Bounded Pre-Drafting Refinement) or Stage 3 -> Stage 4 (Drafting), run one stateless `stateless_red_teamer` review on the proposed campaign plan *before* launching workers—auditing for re-harvesting of existing `kb/` ground, false baseline premises, parallel sequencing bugs, and missing stress-test mechanisms.

### Phase 4: Strategic Check-Ins, Saturation Detection & Bounded Pre-Drafting Refinement
1. **Scheduled Strategic-POV Check-In (`Every 6–9 Dreams`):** Produce a compact executive intelligence assessment (*never an entry list*): emerging strategic pillars, **Hop-over-Hop Novelty Yield** (`net-new TIER A / inspected candidates`) over the last 3 waves, **unpulled-queue count**, active `[CROWDING WARNING]` flags, Band 1/2/3 balance (`corpus_health.py --channel-audit`), empirical quota runway (`check_quotas.py`), top remaining blind spots, and whether broad sweeping is hitting diminishing returns.
2. **Empirical Saturation & Pivot Gate (No Subjective `SATURATED` Declarations):** **Never declare a topic or channel `SATURATED` by impression alone.** Saturation claims require: (a) measured Hop-over-Hop Novelty Yield (`net-new TIER A / inspected candidates`) across consecutive waves, (b) explicit reporting of any unpulled triage-digest queue (so untouched leads cannot masquerade as exhaustion), (c) zero unresolved `[CROWDING WARNING]` flags, and (d) a clean `tools/corpus_health.py --channel-audit`. Only when these gates confirm diminishing returns, raise an Owner checkpoint (`inbox/OWNER_TASKS.md` or `Client.put_task`) offering: *Continue Broad* | *Zero-Discovery Consolidation* | *Pivot to Bounded Pre-Drafting Refinement*.
3. **Bounded Pre-Drafting Refinement Contract (Finite Phases -> HARD STOP):**
   - **Zero-discovery KB debt cleanup** -> **Prospective Adversarial Plan Review** -> **2–3 bounded open-within-category closing Wakes** (building architecture rows incrementally at each Dream) -> **Three Linked Pre-Drafting Views** (`notes/THEMATIC_SYNTHESIS_MAP.md`, `notes/ACCELERATION_SCENARIO_MATRIX.md` [with cross-regime shocks + No-Regrets vs. Trigger-Gated levers], `notes/POLICY_FEASIBILITY_MATRIX.md` [deep-costing top priority choices + explicit steelman of current rules]) -> **Holistic Architecture Red-Team** -> full `verify_citations.py` + manual leakage check -> **HARD STOP (PAUSED)** for Owner Drafting sign-off.
4. **Optional Backstage Speculative Stress-Test (`notes/backstage-*.md`):** If enabled for unprecedented future-facing domains, keep speculative/fictional thought experiments strictly quarantined in `notes/backstage-*.md` (*Fictional Premise -> Broken Assumption -> Observable Test*); promote **only independently anchored conditional mechanisms** into scenario matrices and run a manual zero-leakage check confirming no speculative plots, quotes, or backlinks appear in institutional prose or `kb/`.

---

## 3. Context Hygiene, Escalations & Hard Phase Gate

- **Context Rotation (`~55–60%`):** Rotate/compact cleanly at Dream boundaries after syncing `kb/hypotheses.md`, `notes/LANDSCAPE_MAP.md`, `notes/CURRENT_SYNTHESIS.md`, `kb/_index.md`, and `kb/DECISIONS.md`.
- **Non-Blocking Escalations:** Log load-bearing gated primaries (`inbox/<slug>.pdf`) and `PENDING_TASTE` strategic forks to `inbox/OWNER_TASKS.md` (standalone) or via `Client.put_task` (if Board adapter active) and continue other fronts immediately.
- **HARD INVARIANT (`NO_PREMATURE_DRAFTING`):** Never declare research complete or create/write files in `deliverables/` until the Owner explicitly unlocks Drafting. If queues empty while the Owner is away, run a Dream Meta-Review over `kb/hypotheses.md` and `kb/open_questions/_backlog.md` to launch deeper high-value probes—or pause cleanly and report saturation for Owner review.
