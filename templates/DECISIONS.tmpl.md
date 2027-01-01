---
title: Decision, Taste & Hypothesis Register — {{PROJECT_TITLE}}
type: decisions
date: '{{CREATED_DATE}}'
---

# Project Decisions, Starting Premises & Taste Register (`kb/DECISIONS.md`)

Agents must NEVER override `LOCKED` items, MUST empirically test and challenge `OWNER_HYPOTHESIS` items when evidence contradicts them, must log autonomous operational calls under `AGENT_ASSUMED`, and must mirror `PENDING_TASTE` items to `{{ESCALATION_CHANNEL}}`.

## 1. `LOCKED` (Confirmed Owner Rules & Mandate — Immutable to Agents)
- **L-01 (`NO_PREMATURE_DRAFTING`):** {{DRAFTING_UNLOCK_CONDITION}}. Dates are soft milestones, never autonomous drafting triggers. Never create or write prose in `deliverables/` until explicitly unlocked by the Owner.
- **L-02 (Owner Scoping Sign-Off):** Compiled project specification (`WORKFLOW_SPEC.md`, `config/project.json`, `config/runtime.json`, `notes/GATEKEEPER_PERSONA.md`) approved by Owner on `{{SIGNOFF_DATE}}`.
- **L-03 (Security, Budget, Immutability & Value-Add Primary Rule):** Budget mode `{{BUDGET_MODE}}`. Never bypass CAPTCHAs, anti-bot gates, or paywalls. Never edit/delete `raw/` files or echo credentials/tokens. Replace pure derivative press/aggregator recaps 1 hop upstream when the primary is reachable; archive original essays, Substacks, interviews, practitioner blogs, and original-reporting fast news directly as primaries (`cites_same_primary_as` when paired with an upstream release).
- **L-04 (Working Language):** Operate consistently in **{{WORKING_LANGUAGE}}** across dialogue, notes, synthesis, worker outputs, and deliverables (sources allowed in: {{SOURCE_LANGUAGES}}; preserve verbatim quoted spans in original source text for deterministic verification).
{{EXTRA_LOCKED_ITEMS}}

## 2. `OWNER_HYPOTHESIS` (Provisional Starting Premises — Test Empirically & Challenge Freely)
{{OWNER_HYPOTHESES_LIST}}

## 3. `AGENT_ASSUMED` (Non-Blocking Operational Calls Logged for Owner Audit)
- *(Logged autonomously mid-run for Owner check-in review)*

## 4. `PENDING_TASTE` (High-Leverage Strategic Forks Escalated to Owner)
- *(Mirrored to `{{ESCALATION_CHANNEL}}` as genuine value/framing trade-offs emerge)*
