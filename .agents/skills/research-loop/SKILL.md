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

# 2. Check live CLI quota headroom (if quota_sync.enabled in config/runtime.json)
& $py tools/check_quotas.py --json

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

### Phase 1: `WAKE` Sprint (Discovery, Triage, Extraction & Hub Folding)
1. **Reserve manifest capacity** so parallel branches do not mid-wave-trip `max_unprocessed`.
2. **Dispatch parallel Depth-1 workers** according to `config/runtime.json`:
   - Route open-ended thread-pulling, hub folding, and visual PDF slices (`W4`) to `discovery_multimodal_workhorse`.
   - Route `Triage-Before-Extract`, clean text-layer `Extractor` batches, and routine hygiene sweeps to `mechanical_workhorse`.
   - Keep worker return payloads under `<15` lines of touched paths + headline findings (filesystem-direct pattern; never flood Chief context with raw PDFs).
3. **Apply Negative Anti-Drift Filter + `Triage-Before-Extract`:**
   - Reject `config/project.json -> anti_drift_reject_examples` before archiving whenever possible.
   - Screen every newly archived source (except Owner `inbox/` uploads, which enter automatically as `TIER A`) on title + first ~2 KB:
     - **`TIER A`:** Deep extraction into single-writer `kb/sources/<SRC-id>-<slug>.md` (extracted *blind* to proposals) + `kb/metrics/<SRC-id>.md` (5-column pipe rows, never merging different denominators).
     - **`TIER B`:** Fold 1–3 concise supporting rows into an existing canonical hub.
     - **`TIER C`:** Immediately mark `triaged_skip` via `tools/batch_manifest.py complete <SRC> --stage triaged_skip --reason "..."` (`raw/` stays immutable).
4. **Topic-Partitioned `Analyzer` Folding:** Assign strictly **1 worker per target canonical hub file** (`0%` overwrite loss) to fold verified extracts into existing hubs (`config/project.json -> hub_directories`), close superseded same-basis metrics with `valid_to`, and log genuine `CONFLICT:` pairs sharply with verbatim error bars.

### Phase 2: `DREAM` Consolidation & Living Synthesis
1. **Single-Writer `Organizer` (under `.local/organizer.lock`):**
   - Fold duplicate slugs via `MOVED TO [[canonical-slug]]` stubs -> repoint `[[wikilinks]]` -> `tools/batch_manifest.py sweep-stubs --apply`.
   - Quarantine `TIER C` notes, merged `TIER B` micro-files, and unreferenced loose exploratory micro-notes older than `ttl_sprints` into `kb/archive/`.
   - Collapse `cites_same_primary_as` echoes so each primary origin is counted strictly once.
   - Enforce `## Current picture` (`<= 30` lines) on all hub files `> 8,000` chars; cap `kb/_index.md` at `<= 200` lines and `kb/open_questions/_backlog.md` at `<= max_backlog_items` (no per-source open-question file sprawl).
   - Run `bm reindex`.
2. **Hypothesis Tournament & Living Maps (Owned by Chief Coordinator):**
   - Update `kb/hypotheses.md` (`Core Spine` / `Contender` / `Speculative` / `Falsified` / `Archived`), separating `Established Baseline Facts` from competing `Active Strategic Hypotheses` scored on: *(1) cross-domain explanatory reach, (2) novelty vs. prevailing orthodoxy, (3) empirical support + sharpest counterevidence, (4) strategic/decision leverage if true, (5) discriminative power against rivals*. Separate **urgency/importance** from **Band 1 empirical support** while keeping evidentiary band tags explicit.
   - Sync `notes/LANDSCAPE_MAP.md` and `notes/CURRENT_SYNTHESIS.md` with one shared Dream ID.
3. **Full Deterministic Citation Verification:**
   - Run `tools/verify_citations.py` across `kb/` **plus** every configured synthesis doc in `config/project.json -> synthesis_docs` (`0` errors required).

### Phase 3: Periodic Stateless Red-Teaming (Every `red_team.cadence_dreams` Dreams, When Enabled)
1. Invoke a **fresh stateless instance** of `config/runtime.json -> roles.stateless_red_teamer` armed with `notes/GATEKEEPER_PERSONA.md`.
2. **Strict Non-Circular Output Contract:** Red-teamer forms an independent rival hypothesis from recent evidence before reviewing latest `notes/LANDSCAPE_MAP.md` deltas, returning strictly:
   - **1 Rival Thesis**
   - **`<= 2` Concrete Objections** (`exact file + [SRC-xxxx, p. N]` or explicit gap + specific failure + concrete reversal/test condition)
   - **1 Blind Spot**
3. **Single-Pass Anti-Neuroticism Adjudication (Chief Coordinator):**
   - **Always retain:** Hard factual/arithmetic/locator/denominator/echo catches, genuine contradicting evidence, real legal/institutional/technical feasibility barriers, and true blind spots.
   - **Auto-reject:** Neurotic Band 2/3 suppression (rejecting enabled fast signals or conditioned forecasts solely for being early/noisy or lacking RCTs), steering back toward `anti_drift_reject_examples` micro-proxies, perfectionist paralysis, or unsupported diametric inversions.
   - Adjudicate **once** (adopt, narrow, or log dissent once—never enter circular rebuttal loops; red-teamer has zero Wake topic veto).

---

## 3. Context Hygiene, Escalations & Hard Phase Gate

- **Context Rotation (`~55–60%`):** Rotate/compact cleanly at Dream boundaries after syncing `kb/hypotheses.md`, `notes/LANDSCAPE_MAP.md`, `notes/CURRENT_SYNTHESIS.md`, `kb/_index.md`, and `kb/DECISIONS.md`.
- **Non-Blocking Escalations:** Log load-bearing gated primaries (`inbox/<slug>.pdf`) and `PENDING_TASTE` strategic forks to `inbox/OWNER_TASKS.md` (standalone) or via `Client.put_task` (if Board adapter active) and continue other fronts immediately.
- **HARD INVARIANT (`NO_PREMATURE_DRAFTING`):** Never declare research complete or create/write files in `deliverables/` until the Owner explicitly unlocks Drafting. If queues empty while the Owner is away, run a Dream Meta-Review over `kb/hypotheses.md` and `kb/open_questions/_backlog.md` to launch deeper high-value probes—or pause cleanly and report saturation for Owner review.
