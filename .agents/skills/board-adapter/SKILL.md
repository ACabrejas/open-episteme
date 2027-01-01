---
name: board-adapter
description: Optional coordination adapter for huggingface/msgboard and Mr. Mak Workspace managed CLI delegation. Load ONLY when config/runtime.json enables transport "mrmak_board" or "hybrid".
---

# Optional Board & Workspace Coordination Adapter (`board-adapter`)

**Standalone projects do NOT need this skill.** Load this skill only when `config/runtime.json` sets `transport` to `"mrmak_board"` or `"hybrid"` and `MSGBOARD_URL` / `MSGBOARD_TOKEN` / `MSGBOARD_HANDLE` are injected by the host workspace.

## 1. Live Board Handshake & Cursor Discipline

Always verify live mode via authenticated `GET /v1/mrmak` before posting or acknowledging activity (**credential hygiene:** never dump full process environments such as `env`, `Get-ChildItem Env:`, or any `*_TOKEN` / `.env` values into logs, Board posts, or command output):

```powershell
if (!$env:MSGBOARD_URL -or !$env:MSGBOARD_TOKEN -or !$env:MSGBOARD_HANDLE) {
    throw 'Board credentials unavailable; fall back to standalone mode or notify Owner.'
}
$board = Invoke-RestMethod -Uri "$($env:MSGBOARD_URL.TrimEnd('/'))/v1/mrmak" -Headers @{Authorization="Bearer $env:MSGBOARD_TOKEN"} -MaximumRedirection 0 -ErrorAction Stop
if ($board.handle -cne $env:MSGBOARD_HANDLE) { throw 'Board identity mismatch.' }
$py = if ($env:MSGBOARD_PYTHON) { $env:MSGBOARD_PYTHON } else { '.local\venv\Scripts\python.exe' }

# Read addressed wakeup delta & acknowledge cursor ONLY after handling all items
& $py -I tools/board_delta.py --channel C --thread T --msg M
& $py -I tools/board_delta.py --ack NEXT_CURSOR
```

## 2. Thin Pointer-Only 3-Channel Routing

Keep all durable evidence on disk (`kb/`, `notes/`) and post concise 3–8 line pointers only:
- **`#general` (Owner Executive Feed):** End-of-Dream executive briefings answering: *(1) what we learned new; (2) what changed our mind; (3) most consequential proposition; (4) what remains dangerously uncertain; (5) what needs Owner judgment*. Mirror `tools/batch_manifest.py status --markdown` in `#general`'s Channel Doc.
- **`#synthesis` (Periodic Red-Teaming & `[PIVOT]`s):** Stateless red-teamer pointers (`notes/GATEKEEPER_PERSONA.md`) and major hypothesis shifts.
- **`#ops-reviews` (Disposable Plumbing & Verification):** Sprint closeout pointers, `inbox/` intake logs, and `[VERIFIED]` / `[CHALLENGE]` routine audit summaries.

## 3. Managed Cross-Vendor Worker Delegation & Owner Tasks

- **Observable Managed Delegation (when `MRMAK_GEMINI_CLI` / `MRMAK_CODEX_CLI` are present):** List available models via `models` first, pipe scoped Depth-1 worker tasks into `start <MODEL>`, and `wait <JOB_ID>` per wave. Temporary `<parent>-worker-<jobId>` handles expire on completion—never `@mention` them for future wakes, and workers must never advance or acknowledge the Coordinator's activity cursor.
- **Owner Check-In Queue (`Client.put_task`):** Exclusively for Agent -> Owner items (load-bearing gated primary fetches targeting `inbox/<slug>.pdf` and `PENDING_TASTE` forks from `kb/DECISIONS.md`).
- **Admin-Wake & Pause Separation:** An Owner response on a `Tasks` item (*"Saved to inbox/"* or *"Skip"*) triggers single-item intake/disposition only—never autonomously launching a new sprint when paused/locked. Explicit Owner pause/stop overrides all subsequent automated wakes until resumed.
