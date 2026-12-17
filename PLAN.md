# Dementia-Care Assistant: Project Plan

## 1. Team and roles
| Role | Owns |
|---|---|
| Product Manager | Requirements, scope, acceptance criteria |
| Tech Lead / Architect | Design decisions, code review, phase gates |
| Backend Dev | Router, tools, agent loop, API |
| Security Engineer | Guardrails, permissions, PII, audit, threat model |
| QA / Eval Engineer | Offline tests, golden sets, regression |
| DevOps | Config, packaging, deployment, observability |

## 2. Requirements (from the architecture diagram)
| ID | Requirement | Status at start |
|---|---|---|
| R1 | Input guardrails: normalize, injection filter, scope check, rate limit | Built (guardrails.py, query.py); untested |
| R2 | Semantic router with 5 routes | Built (assistant.py); unevaluated |
| R3 | Guidelines Q&A via RAG with citations | Built and tested (query.py, test.py) |
| R4 | Records tool: read-only, permission-checked | Built (tools.py); untested |
| R5 | Email: draft, human approval, send | Built (console approval, outbox stub) |
| R6 | Agent loop with step cap | Built; untested |
| R7 | Output guardrails: grounding, PII redaction, format | Built; phone bug reported |
| R8 | Audit log: IDs and results, no raw sensitive text | Built; untested |
| R9 (new) | Web UI / API, multi-user history, evaluation, deployment | Not started; needs PM sign-off |

## 3. Tech Lead review: findings from the existing code
1. **No offline tests.** `test.py` only covers `query.answer()` and needs the LLM. Nothing covers guardrails, tools, router or agent.
2. **Router prompt injection:** the question is placed in `<q>...</q>`. A user can type `</q>` to break out. Escape or strip the tags.
3. **Router is LLM-only.** A patient ID (`P001`) in the text should deterministically influence the route, and misroutes should not be able to bypass permissions (permissions are enforced in `tools.py`, which is good).
4. **Clinician role could read any patient.** RESOLVED (PM decision): access now requires an explicit assignment in the DB for every role.
5. **Identity is a hardcoded demo user.** Real auth is needed before any API.
6. **Approval is console-only.** An API or UI needs an approval step that is separate from the request.
7. **Rate limit and audit log are in-process and file-based.** Fine for a demo; not for multi-user or multi-process.
8. **Agent loop:** record data returned to the LLM is not redacted before the final output. Redaction runs on the final text only. Acceptable, but needs a test.
9. **Audit entry** takes `**ids` and could collide with reserved keys (`status`, `route`). Low risk; add a guard.
10. **Dead/odd code:** the `_` in the hits tuple unpack differs across modules; fine, but needs a shared type later.

## 4. Planning decisions
- **D1:** Extend the current code; do not restructure yet. Restructure into a package at Phase 4, when the API forces it.
- **D2:** Keep Groq (OpenAI-compatible client), ChromaDB and MiniLM. No change until evaluation shows a need.
- **D3:** The LLM is never trusted for authorization. Permissions are enforced in code only.
- **D4:** Safe-by-default: sending email requires an explicit human approval object; nothing is sent from the model's output alone.
- **D5:** Each phase ends with a gate: tests pass, Tech Lead review, PLAN.md status updated.

## 5. Phases
| Phase | Goal | Owner(s) | Gate |
|---|---|---|---|
| 1. Stabilize | Offline test suite for guardrails, tools, approval gate, audit; fix bugs found | QA, Security, Backend | All offline tests pass |
| 2. Harden | Router tag escape, deterministic pre-routing, audit key guard, agent-loop tests with a fake LLM | Security, Backend | Injection and misroute tests pass |
| 3. Evaluate | Golden set for router and end-to-end; measure routing accuracy, refusal accuracy, grounding | QA | Baseline report; targets agreed |
| 4. API and UI | FastAPI service, real auth, approval endpoint, simple web UI; package restructure | Backend, DevOps | E2E flow works over HTTP |
| 5. Multi-user | Sessions and history, per-user limits, persistent audit store | Backend | Concurrency tests pass |
| 6. Ship | Config, Docker, README, deployment, monitoring | DevOps | Deployed and smoke-tested |

## 6. Open questions for the PM (the user)
1. ~~Records source~~ -> synthetic demo DB. ~~Clinician scope~~ -> assigned only.
3. Deployment target and budget?
4. Is this a demo or a real clinical product? (affects the compliance work in Phases 4-6)

## 7. Status log
- Phase 0 (requirements and planning): done.
- Phase 1: DONE. `tests/test_offline.py`: 27 offline tests pass (guardrails, PII incl. spaced phone numbers and ISO dates, audit privacy, record permissions, read-only DB, SQL-injection inertness, email approval gate). The earlier phone-redaction fix is confirmed landed. No new bugs found.
- PM decisions (Phase 1b): clinicians see assigned patients only; records come from a synthetic seeded DB (`seed_records.py`: 12 fictional patients, 2 clinicians, 4 carers) for the demo; clinical-product/compliance work deferred. 29 tests pass.
- Phase 2: DONE. Router strips `<`/`>` from user text; patient IDs are never routed off-topic; audit core fields can't be overwritten; 20 orchestrator tests with a fake LLM (router, injection, rate limit, error masking, records denial, email approval, agent loop incl. permission bypass and step cap). 49 tests pass.
- Phase 3: DONE. `eval.py` (live LLM, no side effects): router 32/32 (100%) on a labeled set incl. a `</q>` break-out attempt; end-to-end 8/8 (guidelines, records allow/deny by role, off-topic refusal, injection block, agent). Bugs found and fixed: (1) `query.py` crashed on Windows consoles printing U+2011 -> stdout/stderr now errors=replace; (2) router call was outside try/except in `handle()` so a provider 429 leaked an exception -> now masked and audited. 51 offline tests pass. Caveats: golden set is small (32 router, 8 e2e) and the answer-quality/grounding metric is not yet measured beyond the existing citation checks; Groq on-demand rate limits throttle the eval.
- Phase 4: next (FastAPI service, auth, approval endpoint, simple web UI, package restructure).
