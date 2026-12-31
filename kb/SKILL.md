---
title: Knowledge-Wiki Reader Guide
type: guide
date: '2026-12-31'
---

# How to Read `kb/` (`kb/SKILL.md`)

1. Start at `notes/CURRENT_SYNTHESIS.md`, `notes/LANDSCAPE_MAP.md`, `kb/_index.md`, and `kb/hypotheses.md`—never scan `kb/sources/` linearly.
2. Check `kb/DECISIONS.md` so `LOCKED` rules hold and `OWNER_HYPOTHESIS` items are actively tested.
3. On any hub node `> 8 KB`, read `## Current picture` first (`<= 30` lines) before loading deeper sections.
4. Respect evidentiary bands strictly: `[OBSERVED: SRC-xxxx, p. N]` (Band 1), `[INFERENCE: SIGNAL] ... [SRC-xxxx, p. N]` (Band 2), `[INFERENCE: FORECAST] ... [SRC-xxxx, p. N]` (Band 3), `[PROPOSAL vN]`, and `[PRIMARY PENDING — UNVERIFIED SECONDARY]`.
5. Never average across a `CONFLICT:` marker or merge `kb/metrics/` rows computed on different denominators.
6. Verify verbatim quotes and page bounds in `raw/md/SRC-xxxx.md` (or `raw/pdf/SRC-xxxx.pdf` for charts) via `tools/verify_citations.py`.
