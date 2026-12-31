# Open Episteme — Core Autonomous Research Engine (`ENGINE.md`)

Immutable architectural reference for Open Episteme's topic- and model-agnostic research methodology. Project-specific instances compile concrete parameters into `config/project.json`, `config/runtime.json`, `WORKFLOW_SPEC.md`, `kb/_schema.md`, `kb/DECISIONS.md`, and `notes/GATEKEEPER_PERSONA.md` during onboarding.

---

## 1. Core Design Principles

1. **Verifiable Provenance Without a Compiler:** Non-numerical sciences lack unit tests. Every factual claim must carry a deterministic `[SRC-xxxx, p. N]` locator checked at `0` LLM tokens by `tools/verify_citations.py` against an immutable, content-addressed archive (`raw/sources.jsonl`, `raw/md/`).
2. **Volume Is Not Progress (Mechanical Backstops):** Unbounded discovery creates retrieval rot. `tools/batch_manifest.py` enforces project-configured WIP, hub-count, and open-question ceilings; crossing any ceiling triggers `[BACKSTOP: DISCOVERY LOCKED]` and forces consolidation (`Triage` + `Dream`) before external discovery resumes.
3. **One-Hop Upstream Primary Rule & Echo Collapse:** Never archive secondary press/blog recaps when the linked primary document, dataset, filing, or repository is publicly reachable. Tag unavoidable secondary citations with `cites_same_primary_as` so one primary origin is counted strictly once.
4. **Verifiable Three-Band Epistemic Discipline (Configurable per Project):**
   - **Band 1 — Hard Baseline (`[OBSERVED: SRC-xxxx, p. N]`, `T1`/`T2`):** Official statistics, legal/primary texts, audited filings, peer-reviewed/reproducible measurements, experimental telemetry.
   - **Band 2 — Fast / Frontier Signal (`[INFERENCE: SIGNAL] ... [SRC-xxxx, p. N]`, `T3` / early `T2`, optional):** Practitioner post-mortems, lab technical blogs, Substacks, technical threads, and early breakthroughs gaining credible traction—accepted immediately without waiting for second institutional confirmation while keeping evidentiary maturity transparent.
   - **Band 3 — Conditioned Scenarios & Forecasts (`[INFERENCE: FORECAST] ... [SRC-xxxx, p. N]`, optional):** Forward-looking trajectories explicitly stress-tested against Band 1 baselines.
5. **Single Chief Coordinator + Periodic Stateless Red-Teaming:** One Chief owns loop continuity, hub organization, and synthesis (`kb/hypotheses.md`, `notes/LANDSCAPE_MAP.md`, `notes/CURRENT_SYNTHESIS.md`), delegating heavy parallel work to Depth-1 leaf workers writing directly to disk. Every $N$-th Dream (when enabled), a fresh stateless red-teamer critiques the latest synthesis through `notes/GATEKEEPER_PERSONA.md`, adjudicated **once** by the Chief under the **Anti-Neuroticism Adjudication Filter**.
6. **Hard Phase Separation (`NO_PREMATURE_DRAFTING`):** Calendar dates or empty queues never trigger drafting. Agents are forbidden from declaring research complete or writing into `deliverables/` until the Owner explicitly unlocks Drafting.

---

## 2. Cyclic State Machine (`Wake -> Dream -> Tournament`)

```text
[SCOPING MODE] --(tools/check_readiness.py PASS + Owner Sign-Off)--> [WAKE SPRINT]
                                                                          │
   ┌──────────────────────────────────────────────────────────────────────┘
   ▼
[WAKE SPRINT]
  1. Check `tools/batch_manifest.py status` (if BACKSTOP LOCKED -> jump to DREAM)
  2. Check `tools/check_quotas.py` (if quota_sync enabled -> rebalance worker routing)
  3. Fan out parallel Depth-1 discovery across configured orthogonal tracks
     - Apply Negative Anti-Drift Filter before archiving
     - Apply 1-hop upstream primary rule; escalate load-bearing gated primaries
  4. Run `Triage-Before-Extract` (`TIER A` extract | `TIER B` fold | `TIER C` -> `triaged_skip`)
  5. Parallel `Extractors` (single-writer `kb/sources/` + `kb/metrics/`) -> `verify_citations.py`
  6. Topic-partitioned `Analyzers` (1 writer/hub file) -> update canonical hubs
   │
   ▼
[DREAM CONSOLIDATION]
  1. Single-writer `Organizer` (under `.local/organizer.lock`):
     - Fold micro-notes into canonical hubs (respecting `max_primary_hubs`)
     - Quarantine expired unreferenced loose notes (`ttl_sprints`) & `TIER C` to `kb/archive/`
     - Collapse `cites_same_primary_as` echoes; enforce `## Current picture` on >8 KB hubs
     - Maintain single ranked `kb/open_questions/_backlog.md` (<= `max_backlog_items`)
     - Update `kb/_index.md` (<= 200 lines) and run `bm reindex`
  2. Update `kb/hypotheses.md` (tournament rubric: explanatory reach, novelty, empirical support
     + counterevidence, leverage/importance, discriminative power; urgency separated from Band 1 support)
  3. Sync `notes/LANDSCAPE_MAP.md` & `notes/CURRENT_SYNTHESIS.md` with shared Dream ID
  4. Run `tools/verify_citations.py` across `kb/` + all configured `synthesis_docs` (`0` errors)
  5. Every `red_team.cadence_dreams` Dreams: invoke stateless Red-Teamer (`GATEKEEPER_PERSONA.md`)
     -> returns 1 rival thesis, <= 2 concrete objections (locator + failure + reversal), 1 blind spot
     -> Chief adjudicates ONCE via Anti-Neuroticism Filter (zero circular spirals)
   │
   ├──(Owner explicitly unlocks Drafting)--> [DRAFTING PHASE (Layer 3 Hook)]
   └──(Otherwise)--------------------------> [NEXT WAKE SPRINT] (or clean context rotation at ~55-60%)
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
