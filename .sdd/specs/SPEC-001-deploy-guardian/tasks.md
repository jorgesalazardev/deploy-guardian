# Tasks — SPEC-001 Deploy Guardian MVP

Source: `requirements.md`, `design.md`, `../analysis-v0.md` · Version 0.1.0 · Status: draft · Owner: jorgesalazardev · Depends on REQ-001 (requirements) and DES-001 (design).

All times are Guayaquil time (UTC-5). Estimates are PROPOSED.

**Rules for every task**
- Never run `cdk deploy`, `cdk bootstrap`, `aws ... create/delete` or `git push` without showing the plan and getting an explicit "yes" from Jorge.
- One task at a time, with its tests. The example `examples/risky-cdk` is only synthesized, never deployed.

---

## Schedule

| When | Block | Tasks |
|---|---|---|
| Before 11:00 (prep) | Budget, repo check, Bedrock smoke test | TASK-001 … TASK-003 |
| **Sun 13-Dec 11:00–12:00** | Core Python: parser, rules GD-001..GD-003 | TASK-004 … TASK-006 |
| Sun 13-Dec 12:00–14:00 | Class — no work | — |
| **Sun 13-Dec 14:30–18:00** | GD-004/GD-005, CDK (Lambda Python 3.13 arm64, DynamoDB quota, API Gateway HTTP, Budget), Nova Lite explainer with graceful degradation, first deploy | TASK-007 … TASK-013 |
| **Sun 13-Dec 18:30–21:00** | Web demo (S3 + CloudFront) and GitHub Action with OIDC | TASK-014 … TASK-016 |
| **Mon 14-Dec** (bank workday; submit before 21:00) | Polish, README, video, submit | TASK-017 … TASK-020 |

**Goal:** functional MVP (rules, API, deploy, web demo, PR comment) finished on Sunday 13-Dec by 21:00.

---

## Tasks in build order

### Prep — before Sun 11:00 (or first thing at 11:00 if not done)
#### TASK-001 — Budget and spending limit
- **What:** USD 5–10 budget with alerts at 50/80/100 % and forecast; USD 20 spending limit (Jorge, console).
- **Covers:** REQ-027 · **Estimate:** 15 min · **Done when:** screenshot saved outside the repo.

#### TASK-002 — Repo check
- **What:** confirm the local `deploy-guardian` repo, `git init` done, `LICENSE` (MIT), `.gitignore`, `gitleaks`, minimal README. First commit after 11-Dec 18:00.
- **Covers:** REQ-023, REQ-029 · **Estimate:** 15 min · **Done when:** `gitleaks detect` clean; repo state known (local / pushed / public).

#### TASK-003 — Bedrock and runtime smoke test
- **What:** ~20-line script calling Converse with Nova Lite in `us-east-2`, `maxTokens` 50; check `python3.13` runtime in Lambda.
- **Covers:** REQ-011, REQ-026 · **Estimate:** 15 min · **Done when:** response received; if it fails, alternative documented (inference profile or `us-east-1`); runtime decided (3.13 or 3.12).

### Block A — Sun 11:00–12:00 · Core Python (60 min)
#### TASK-004 — Models and parsers
- **What:** `models.py` (`Resource`, `Change`, `Finding`), `parsers/cfn_template.py` with intrinsic detection; fixtures.
- **Covers:** REQ-001, REQ-007 · **Estimate:** 20 min · **Done when:** tests parse 3 example templates; intrinsics are flagged.

#### TASK-005 — Rules GD-001, GD-002, GD-003
- **What:** `rules/gd001_s3.py`, `gd002_sg.py`, `gd003_iam.py`, rule registry.
- **Covers:** REQ-002, REQ-003, REQ-004, REQ-007 · **Estimate:** 30 min · **Done when:** one positive and one negative test per severity branch; intrinsics cause no false positives.

#### TASK-006 — Verdict and summary
- **What:** aggregate findings, compute `verdict` and `summary` counts and `unverifiable_values`.
- **Covers:** REQ-008, REQ-007 · **Estimate:** 10 min · **Done when:** one test per verdict (`block`, `warn`, `ok`); `pytest` green.

### Block B — Sun 14:30–18:00 · Rules GD-004/005, CDK, Nova Lite, first deploy (210 min)
#### TASK-007 — Cost table and GD-004
- **What:** `cost_table.json` + `rules/gd004_cost.py`.
- **Covers:** REQ-005 · **Estimate:** 30 min · **Done when:** each table type yields a finding with cost; unknown type shows "cost not estimated".

#### TASK-008 — Change set parser and GD-005
- **What:** `parsers/cfn_changeset.py`, `rules/gd005_stateful.py`.
- **Covers:** REQ-006 · **Estimate:** 30 min · **Done when:** `Remove` + `Delete` = critical; `Conditional` = high; `Retain` = medium; `pytest` green with 2 example change sets.

#### TASK-009 — Comment renderer
- **What:** `render.py`: `comment_markdown` per design 4.5, English by default.
- **Covers:** REQ-016, REQ-017 · **Estimate:** 20 min · **Done when:** golden test matches `tests/golden/*.md` (English).

#### TASK-010 — Handler, contract and errors
- **What:** `handler.py` with direct-invocation and API Gateway adapters, validation, limits, error mapping, metadata-only logging.
- **Covers:** REQ-009, REQ-010, REQ-024 · **Estimate:** 25 min · **Done when:** contract tests for 400, 413, 422 and 200 pass.

#### TASK-011 — Nova Lite explainer with graceful degradation
- **What:** `Explainer` port, `BedrockNovaExplainer`, `NullExplainer`, post-processing, `QuotaStore` (in-memory + DynamoDB), SSM kill switch.
- **Covers:** REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-017 · **Estimate:** 30 min · **Done when:** with AI down, out of quota, disabled or `explain: false`, the response is 200 with the right `explanation.status`.

#### TASK-012 — CDK stack
- **What:** Lambda (Python 3.13, arm64, 256 MB, 30 s; reserved concurrency optional via `-c reservedConcurrency=N`, because new accounts have a concurrency quota of 10; the API throttling of 2 req/s is the cost cap), DynamoDB quota table, SSM parameter, API Gateway HTTP with throttling, Budget, least-privilege Lambda role, tags `project=hackathon-aws`. S3 + CloudFront and OIDC role may be added here if quick, otherwise in block C.
- **Covers:** REQ-022, REQ-025, REQ-026, REQ-027, REQ-028 · **Estimate:** 40 min · **Done when:** `cdk synth` clean; `cdk diff` reviewed by Jorge; no `*` permissions unless justified.

#### TASK-013 — First deploy and smoke test
- **What:** `cdk deploy` (with Jorge's approval), `scripts/smoke_test.sh`.
- **Covers:** REQ-009, REQ-013 · **Estimate:** 15 min · **Done when:** `curl` to `/v1/health` and `/v1/demo/analyze` returns a real report.

**Block B checkpoint 17:45:** if the deploy is not working, drop the Nova Lite call from the deploy (keep `NullExplainer`, rules-only report) and finish it in block C.

### Block C — Sun 18:30–21:00 · Web demo and GitHub Action with OIDC (150 min)
#### TASK-014 — Web demo on S3 + CloudFront
- **What:** `web/` (index.html, app.js, styles, 3 examples, educational notice); S3 private + CloudFront (OAC) in CDK; deploy to the bucket (with approval).
- **Covers:** REQ-020, REQ-026 · **Estimate:** 60 min · **Done when:** CloudFront URL loads without signing in and shows the report.

#### TASK-015 — GitHub Action, OIDC and comment upsert
- **What:** print the real OIDC `sub` in a test job; OIDC provider and `guardian-ci` role in CDK; `action.yml` (composite), `scripts/post_comment.sh`, `.github/workflows/guardian.yml`.
- **Covers:** REQ-018, REQ-019, REQ-021 · **Estimate:** 60 min · **Done when:** a real PR gets one comment and a second push updates it.

#### TASK-016 — Demo examples
- **What:** `examples/risky-cdk` (`synth` only), `examples/fixtures/changeset-rds-replacement.json`.
- **Covers:** REQ-029 · **Estimate:** 30 min · **Done when:** the demo PR shows the 4 findings (public S3, port 22, NAT, RDS replacement).

**Sunday 21:00 checkpoint:** functional MVP done. Anything unfinished goes to the cut-if-late list or Monday morning; do not start roadmap items.

### Monday 14-Dec · Polish, README, video, submit before 21:00
#### TASK-017 — Polish and cost review
- **What:** fix bugs, `pytest`, `gitleaks`, Cost Explorer review and screenshots; reread the rules and hackathon page.
- **Covers:** REQ-023, REQ-027 · **Estimate:** 60 min · **Done when:** tests green, `gitleaks` clean, project spend known.

#### TASK-018 — README and docs
- **What:** complete English README (checklist in analysis section 13) + `docs/` (architecture, rules, API, costs, security).
- **Covers:** REQ-030 · **Estimate:** 90 min · **Done when:** a third party can deploy from the README.

#### TASK-019 — Video
- **What:** record (2 takes, 1080p), minimal edit, check ≤ 4:45, upload, check it plays without signing in.
- **Covers:** REQ-031 · **Estimate:** 90 min · **Done when:** video link works without signing in.

#### TASK-020 — Submit
- **What:** submission form: repo, demo and video links, members list; save the receipt. Target before 21:00; official deadline 15-Dec 00:59.
- **Covers:** REQ-031 · **Estimate:** 30 min · **Done when:** receipt saved.

---

## Cut if late (cut from the top down)
1. Spanish (`lang: es`) comment texts and `es` golden files — English output stays.
2. `fail-on` option in the Action (default is `none` anyway).
3. Web demo visual details (styling, extra examples beyond the 3 required).
4. DynamoDB quota adapter if it blocks the deploy: use the in-memory `QuotaStore` for the first deploy (the quota then resets per cold start) and add DynamoDB later.
5. SSM kill switch read at runtime (keep the environment variable default).
6. `scripts/destroy.sh` (use `cdk destroy` directly).
7. `docs/` subpages beyond the README.
8. Roadmap items are never started before the MVP: GD-006..008, real change set in the workflow, `POST /v1/analyze` with IAM, rename detection, `Notifier`/WhatsApp.

**Never cut:** GD-001..GD-005, the rules report with graceful degradation, the web demo, the single PR comment, the README, the video.

---

## Traceability

| Task | Requirements |
|---|---|
| TASK-001 | REQ-027 |
| TASK-002 | REQ-023, REQ-029 |
| TASK-003 | REQ-011, REQ-026 |
| TASK-004 | REQ-001, REQ-007 |
| TASK-005 | REQ-002, REQ-003, REQ-004, REQ-007 |
| TASK-006 | REQ-007, REQ-008 |
| TASK-007 | REQ-005 |
| TASK-008 | REQ-006 |
| TASK-009 | REQ-016, REQ-017 |
| TASK-010 | REQ-009, REQ-010, REQ-024 |
| TASK-011 | REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-017 |
| TASK-012 | REQ-022, REQ-025, REQ-026, REQ-027, REQ-028 |
| TASK-013 | REQ-009, REQ-013 |
| TASK-014 | REQ-020, REQ-026 |
| TASK-015 | REQ-018, REQ-019, REQ-021 |
| TASK-016 | REQ-029 |
| TASK-017 | REQ-023, REQ-027 |
| TASK-018 | REQ-030 |
| TASK-019 | REQ-031 |
| TASK-020 | REQ-031 |
