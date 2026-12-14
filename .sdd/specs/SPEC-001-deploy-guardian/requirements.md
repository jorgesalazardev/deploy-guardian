# Requirements — SPEC-001 Deploy Guardian MVP

Source: `../analysis-v0.md` (analysis v0.1) · Version 0.1.0 · Status: draft · Owner: jorgesalazardev · Drafted Sun 13-Dec-2026 (Guayaquil time, UTC-5).

**Scope rule:** this document specifies the **MVP** (analysis section 3.1). Roadmap items (analysis sections 3.2 and 3.3) are listed at the end without MVP requirements, so they are not built by mistake.

**Status tags**
- **CONFIRMED**: stated in the hackathon rules or an official/cited source (analysis sections 2 and 14).
- **PROPOSED**: design decision from the analysis, not yet approved by Jorge.
- **PENDING**: needs a decision or a verification by Jorge.
- **REPORTED** items from the analysis (said by Jorge, not verified in files) are listed as PENDING here until verified.

**Language rule:** code identifiers, logs, README and docs are in English; only inline code comments and docstrings may be in Spanish. User-facing output (PR comment, Nova Lite explanation, web) is English by default; Spanish is optional via `lang: es`.

EARS keywords: WHEN / IF / WHILE … THE SYSTEM SHALL … . "THE ACTION" is the GitHub Action; "THE DEPLOYMENT" is the CDK app.

---

## 1. Functional requirements (MVP)

### REQ-001 — Analyze a CloudFormation template
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis I-1, I-2, R1
- WHEN a valid CloudFormation template in JSON (as produced by `cdk synth`) is received, THE SYSTEM SHALL evaluate rules GD-001 to GD-004 and return every finding with `rule_id`, `severity` and `resource` (`logical_id`, `type`).
- **Acceptance criteria**
  - AC-1: A request with `inputs.template` and no change set returns 200 with `findings`, `summary` and `verdict`.
  - AC-2: Tests run on 3 example templates in `tests/fixtures/`.
  - AC-3: The rule engine is pure Python with no third-party dependencies.

### REQ-002 — Rule GD-001: exposed S3
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 5
- WHEN an `AWS::S3::Bucket` or `AWS::S3::BucketPolicy` is publicly exposed, THE SYSTEM SHALL emit GD-001 with severity CRITICAL.
- **Acceptance criteria**
  - AC-1: `PublicAccessBlockConfiguration` with any of its 4 flags `false` → finding.
  - AC-2: `AccessControl: PublicRead` or `PublicReadWrite` → finding.
  - AC-3: `BucketPolicy` with `Effect: Allow` and `Principal: "*"` (or `{"AWS":"*"}`) without `Condition` → finding.
  - AC-4: A private bucket produces no finding.

### REQ-003 — Rule GD-002: port open to the internet
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 5
- WHEN an `AWS::EC2::SecurityGroup` (`SecurityGroupIngress`) or `AWS::EC2::SecurityGroupIngress` allows ingress from `0.0.0.0/0` or `::/0`, THE SYSTEM SHALL emit GD-002.
- **Acceptance criteria**
  - AC-1: Port 22, 3389, 3306, 5432, 1433, 27017 or 6379, or protocol `-1` (all) → CRITICAL.
  - AC-2: Any other port except 80 and 443 → HIGH.
  - AC-3: Ports 80 and 443 open to the internet → no finding.

### REQ-004 — Rule GD-003: wildcard IAM
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 5
- WHEN an `AWS::IAM::Policy`, `ManagedPolicy` or `Role` (inline policies) grants wildcard permissions, THE SYSTEM SHALL emit GD-003.
- **Acceptance criteria**
  - AC-1: `Effect: Allow` with `Action: "*"` **and** `Resource: "*"` → CRITICAL.
  - AC-2: `Action: "*"` with scoped resources, or `iam:*` / `sts:*` / `organizations:*` on `*` → HIGH.
  - AC-3: Least-privilege policies produce no finding.

### REQ-005 — Rule GD-004: resources that charge while running
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 5
- WHEN the template contains a resource that has a fixed monthly cost while running, THE SYSTEM SHALL emit GD-004 with `estimated_monthly_usd` taken from `cost_table.json`, and SHALL add the costs to `summary.estimated_fixed_monthly_usd`.
- **Acceptance criteria**
  - AC-1: Covered types: NAT Gateway, ALB/NLB, `RDS::DBInstance` and `DBCluster`, `OpenSearchService::Domain`, `OpenSearchServerless::Collection`, `EC2::Instance`, `ECS::Service` (Fargate), `EC2::VPCEndpoint` (interface type), `ElastiCache`.
  - AC-2: Severity HIGH if the resource costs more than USD 30/month, MEDIUM between USD 10 and 30, LOW below. `monthly_threshold_usd` is configurable (default 20) as in the analysis.
  - AC-3: A type not in the table is reported as "cost not estimated", never as zero.
  - AC-4: `cost_table.json` records date, region `us-east-2` and the note "reference list prices". Prices are PENDING verification in the AWS Pricing Calculator (NAT Gateway ≈ USD 33/month, ALB/NLB ≈ USD 16/month, interface endpoint ≈ USD 7/month per AZ, `db.t4g.micro` ≈ USD 12/month, `t3.micro` ≈ USD 8/month, Fargate 0.25 vCPU/0.5 GB ≈ USD 9/month, OpenSearch Serverless ≈ USD 175–350/month minimum, ElastiCache `cache.t4g.micro` ≈ USD 12/month).

### REQ-006 — Rule GD-005: Remove/Replacement of stateful resources
- **Scope:** MVP (with an example change set file) · **Status:** PROPOSED · **Source:** analysis I-2, section 5, R2
- WHEN `inputs.changeset` marks `Action = Remove` or `Replacement = True` on a stateful resource, THE SYSTEM SHALL emit GD-005 with the severity defined in analysis section 5.
- **Acceptance criteria**
  - AC-1: `PolicyAction` `Delete` or `ReplaceAndDelete`, or missing → CRITICAL.
  - AC-2: `Replacement = Conditional` → HIGH.
  - AC-3: `PolicyAction` `Retain` or `Snapshot` → MEDIUM.
  - AC-4: Stateful types: `RDS::DBInstance`, `RDS::DBCluster`, `DynamoDB::Table`, `S3::Bucket`, `EFS::FileSystem`, `Cognito::UserPool`, `OpenSearchService::Domain`, `ElastiCache::*`, `KMS::Key`, `SQS::Queue`.
  - AC-5: Tests cover the combinations of `Action` / `Replacement` / `PolicyAction`, with 2 example change sets.
  - Note: the real change set path in the workflow is ROADMAP (see R-2).

### REQ-007 — No false positives from intrinsic values
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 4.5
- IF a property checked by a rule is not a literal value (for example `Ref`, `Fn::GetAtt`, `Fn::Join`), THEN THE SYSTEM SHALL not evaluate that property and SHALL count it in `summary.unverifiable_values`.
- **Acceptance criteria**
  - AC-1: A template whose sensitive properties are intrinsics produces no finding for those properties.
  - AC-2: `unverifiable_values` equals the number of skipped properties, and the comment shows it.

### REQ-008 — Verdict and report summary
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 5
- WHEN the findings are computed, THE SYSTEM SHALL set `verdict` to `block` if any finding is CRITICAL, `warn` if any is HIGH or MEDIUM, and `ok` otherwise, and SHALL fill `summary` with counts per severity.
- **Acceptance criteria**
  - AC-1: One test per verdict value.
  - AC-2: The verdict never blocks the PR by itself (see REQ-018).

### REQ-009 — One Lambda, two entry points, one contract
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis I-3, section 6
- THE SYSTEM SHALL expose the same JSON contract (schema version `"1"`) through direct Lambda invocation (for CI, function `guardian-analyze`) and through API Gateway HTTP (`POST /v1/demo/analyze`, `GET /v1/health`).
- **Acceptance criteria**
  - AC-1: The same payload gives the same `findings` and `verdict` through both entry points.
  - AC-2: `GET /v1/health` returns `{"status":"ok","version":"1"}`.
  - AC-3: Direct invocation accepts a body up to 1 MB; the demo route accepts up to 100 KB.

### REQ-010 — Contract errors
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 6.4
- IF a request is invalid, THEN THE SYSTEM SHALL return `{"error":{"code","message","request_id"}}` with the matching HTTP status.
- **Acceptance criteria**
  - AC-1: Broken JSON → 400 `invalid_json`; neither template nor change set → 400 `missing_inputs`.
  - AC-2: Body over the route limit → 413 `payload_too_large`.
  - AC-3: `inputs.terraform_plan` or unknown `schema_version` → 422 `unsupported_input` / `unsupported_schema_version`.
  - AC-4: Unexpected error → 500 `internal_error`, and the message contains no template data.
  - AC-5: The AI quota never produces 429; API Gateway throttling may return 429 `throttled`.

### REQ-011 — Explanation with Amazon Nova Lite
- **Scope:** MVP · **Status:** PROPOSED (model access PENDING, see PENDING-5) · **Source:** analysis I-4, section 6.6
- WHEN `options.explain` is true and the AI is available, THE SYSTEM SHALL ask Amazon Nova Lite (Bedrock Converse API, `us-east-2`) for a plain-language explanation of the findings and return it in `explanation.text_md` with `explanation.status = "ok"`.
- **Acceptance criteria**
  - AC-1: Call uses `maxTokens` 500, `temperature` 0.2, timeout 15 s.
  - AC-2: The explanation is at most ~250 words and in the language selected by `options.lang`.
  - AC-3: The model output is discarded if it contains `http`, `<` or `](`, and truncated to 1,500 characters.

### REQ-012 — The rules decide, the AI only explains
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 0 item 3, R4
- THE SYSTEM SHALL NOT send to the model any part of the template other than structured fields of computed findings, and THE SYSTEM SHALL NOT take any severity, verdict or cost from the model.
- **Acceptance criteria**
  - AC-1: The prompt contains only the findings list (logical ids cleaned to `[A-Za-z0-9]`) and the language.
  - AC-2: Findings, severities and costs are identical with the AI on and off.

### REQ-013 — Graceful degradation
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis I-4, R3
- IF the AI fails, the daily quota is exhausted, the AI is turned off, or `options.explain` is false, THEN THE SYSTEM SHALL still return 200 with the full rules report and `explanation.status` set to `error`, `quota_exceeded`, `disabled` or `skipped` respectively.
- **Acceptance criteria**
  - AC-1: One test per status: `ok | skipped | quota_exceeded | disabled | error`.
  - AC-2: With Bedrock unreachable, the demo and the PR comment still show the rules table.

### REQ-014 — Daily AI quota
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis I-8, section 7.3
- WHILE the number of explanations for the current day has reached `DAILY_AI_CAP` (proposed: 150), THE SYSTEM SHALL skip the model call and set `explanation.status = "quota_exceeded"`.
- **Acceptance criteria**
  - AC-1: The counter is stored per day in DynamoDB on-demand and incremented only when the model is called.
  - AC-2: An in-memory `QuotaStore` is used in tests.

### REQ-015 — AI kill switch
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis I-8
- WHEN the SSM parameter `/guardian/ai-enabled` is `false`, THE SYSTEM SHALL skip the model call without redeploying and set `explanation.status = "disabled"`.
- **Acceptance criteria**
  - AC-1: Changing the parameter takes effect on the next invocation.

### REQ-016 — PR comment in Markdown
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 6.5
- WHEN an analysis finishes, THE SYSTEM SHALL return `comment_markdown` starting with the hidden marker `<!-- deploy-guardian:v1 -->`, with the title and verdict, the severity counts table, the approximate fixed monthly cost, the findings table (rule, resource, what happens, how to fix it), the explanation in a collapsible block, and the footer with the unverifiable values count.
- **Acceptance criteria**
  - AC-1: Golden test: output matches `tests/golden/*.md`.
  - AC-2: Verdict `ok` produces the title `## 🛡️ Deploy Guardian — ✅ No risks with the current rules`.
  - AC-3: No links generated by the model appear in the comment.

### REQ-017 — Output language
- **Scope:** MVP · **Status:** PROPOSED (decision by Jorge, 12-Dec) · **Source:** analysis v0.1
- THE SYSTEM SHALL produce user-facing output in English by default, and WHEN `options.lang` is `es`, THE SYSTEM SHALL produce the PR comment and the explanation in Spanish.
- **Acceptance criteria**
  - AC-1: Missing `lang` behaves as `en`.
  - AC-2: Golden files exist for `en`; `es` golden files are produced only if time allows (see cut-if-late list in tasks.md).

### REQ-018 — Single, updated comment per PR
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis I-5, R5
- WHEN the workflow runs on a pull request, THE ACTION SHALL post one comment with the report, and WHEN a new push is made to the same PR, THE ACTION SHALL update the existing comment found by the marker `<!-- deploy-guardian:v1 -->` instead of creating a new one.
- **Acceptance criteria**
  - AC-1: A real PR receives one comment; a second push updates it (still one comment).
  - AC-2: The comment is posted with `gh api` and the job's `GITHUB_TOKEN`; AWS never receives a GitHub token.
  - AC-3: The job fails when the verdict is `block`, unless `GUARDIAN_FAIL_ON_BLOCK` is set to `false` (repository variable; default `true`). Changed Sun 13-Dec evening per the implementation request.

### REQ-019 — CI input without AWS credentials
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 4.2
- WHEN the workflow runs, THE ACTION SHALL obtain the template with `cdk synth` (no AWS credentials needed) and SHALL optionally include a change set file for GD-005.
- **Acceptance criteria**
  - AC-1: The workflow works in a repo whose only AWS access is the OIDC role for `lambda:InvokeFunction`.

### REQ-020 — Demo web page
- **Scope:** MVP · **Status:** CONFIRMED that the online demo must be a working web page (rules §9d); page design PROPOSED; "web, API or both" still PENDING-1 · **Source:** analysis I-6
- WHEN a user pastes a template or picks one of the 3 preloaded examples, THE SYSTEM SHALL call `POST /v1/demo/analyze` and show the report on a static page (HTML + JS, no framework) hosted on S3 + CloudFront with HTTPS.
- **Acceptance criteria**
  - AC-1: The CloudFront URL loads without signing in and shows the report.
  - AC-2: The S3 bucket is private and read only through CloudFront (OAC).
  - AC-3: The page shows the notice "Educational tool. It does not replace a security review. Do not paste templates with sensitive data into the public demo".

---

## 2. Security requirements (MVP)

### REQ-021 — GitHub authenticates to AWS only with OIDC
- **Scope:** MVP · **Status:** CONFIRMED (OIDC requirements from GitHub docs); role design PROPOSED; real `sub` PENDING-7 · **Source:** analysis section 7.1, R6
- THE SYSTEM SHALL authenticate GitHub to AWS only with OIDC and the role `guardian-ci`, whose only permission is `lambda:InvokeFunction` on `guardian-analyze`.
- **Acceptance criteria**
  - AC-1: Trust policy requires `aud = sts.amazonaws.com` and the exact `sub` (`StringEquals`) of the repo and `pull_request` event.
  - AC-2: The job sets `permissions: id-token: write` only where needed; third-party actions are pinned by SHA; no AWS secrets are stored in GitHub.
  - AC-3: `pull_request_target` is not used; fork PRs get no comment and the README explains why.

### REQ-022 — Least privilege for the Lambda role
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 7.2
- THE SYSTEM SHALL grant the Lambda role only `bedrock:InvokeModel` on the Nova Lite model ARN in `us-east-2` (and the inference profile if Bedrock requires it), `dynamodb:UpdateItem` on the quota table, `ssm:GetParameter` on `/guardian/ai-enabled`, and log writing, with no `*` permissions.
- **Acceptance criteria**
  - AC-1: CDK synth output shows resource-scoped policies.

### REQ-023 — No secrets in the public repo
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 0 item 2, section 7.3
- THE SYSTEM SHALL keep secrets, access keys, the real account ID and email addresses out of the repo, using placeholders and CDK context or environment variables at deploy time.
- **Acceptance criteria**
  - AC-1: `gitleaks detect` reports no findings before the first push and in CI.
  - AC-2: `.gitignore` excludes `cdk.out/`, `.env*`, `*.pem`.

### REQ-024 — Do not log template content
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 7.3, R7
- THE SYSTEM SHALL log only metadata (`request_id`, size, number of findings) and SHALL NOT log the template content.
- **Acceptance criteria**
  - AC-1: A test or log inspection with a template containing a marker string shows the marker is absent from the logs.

### REQ-025 — Abuse protection for the public demo
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis section 7.3
- THE SYSTEM SHALL limit the public demo route to 2 requests/s with burst 5, the demo body to 100 KB, and model output to `maxTokens` 500. Reserved concurrency for the Lambda is OPTIONAL (set only with `-c reservedConcurrency=N`): new AWS accounts have a Lambda concurrency quota of 10, and Lambda requires 10 unreserved executions, so reserved concurrency 5 is rejected. The API throttling (2 req/s, burst 5) is the cost cap.
- **Acceptance criteria**
  - AC-1: CDK synth shows the throttling settings (2 req/s, burst 5), and reserved concurrency only when `-c reservedConcurrency=N` is passed.

---

## 3. Infrastructure, cost and delivery requirements (MVP)

### REQ-026 — Infrastructure as code with CDK
- **Scope:** MVP · **Status:** PROPOSED; CDK language PENDING-9 · **Source:** analysis I-7
- THE DEPLOYMENT SHALL create the Lambda (Python 3.13, arm64, 256 MB, 30 s), DynamoDB quota table, SSM parameter, API Gateway HTTP API, S3 + CloudFront site, Budget, OIDC provider (or import the existing one) and `guardian-ci` role, tagged `project=hackathon-aws`, in `us-east-2`.
- **Acceptance criteria**
  - AC-1: `cdk synth` is clean; Jorge reviews `cdk diff` before any deploy.
  - AC-2: No always-on services (NAT Gateway, ALB, RDS/Aurora, OpenSearch, Fargate/EC2), Secrets Manager, Route 53, Bedrock Knowledge Bases, Provisioned Throughput or Marketplace.

### REQ-027 — Cost controls
- **Scope:** MVP · **Status:** CONFIRMED as a class 2 practice (budget = alarm, spending limit = brake, minimum USD 20); amounts PROPOSED · **Source:** analysis I-8, section 8
- THE DEPLOYMENT SHALL include an AWS Budget (USD 5–10) with alerts at 50/80/100 % and on forecast, and Jorge SHALL configure a spending limit of USD 20 in the console.
- **Acceptance criteria**
  - AC-1: Screenshot of the Budget saved outside the repo.
  - AC-2: Expected cost ≈ USD 0.1–0.3/month; ceiling ≈ USD 1–2/month (PENDING verification of prices).

### REQ-028 — One-command teardown
- **Scope:** MVP · **Status:** PROPOSED · **Source:** analysis R8
- THE DEPLOYMENT SHALL be destroyable with a single command (`cdk destroy`) without leaving resources that incur cost, except the CDK bootstrap stack.
- **Acceptance criteria**
  - AC-1: `scripts/destroy.sh` runs `cdk destroy` and the stack is removed.

### REQ-029 — Public repo and deliverables
- **Scope:** MVP · **Status:** CONFIRMED (rules §7, §7.5, §9d) · **Source:** analysis I-9
- THE SYSTEM SHALL be delivered as a public GitHub repo with README, license, examples and tests, created with its first commit after Fri 11-Dec 18:00 Guayaquil.
- **Acceptance criteria**
  - AC-1: The repo opens without signing in; `gitleaks` is clean.
  - AC-2: `examples/risky-cdk` is only synthesized, never deployed; `examples/fixtures/changeset-rds-replacement.json` exists.
  - AC-3: The demo PR produces the 4 findings of the video script (public S3, port 22, NAT, RDS replacement).

### REQ-030 — README
- **Scope:** MVP · **Status:** CONFIRMED that a README is a deliverable; checklist PROPOSED · **Source:** analysis section 13
- THE SYSTEM SHALL include a README in English covering the README checklist in analysis section 13 (links, problem, diagram, AWS services used, quick start, rules table, API, security, costs, limitations, roadmap, tests, license).
- **Acceptance criteria**
  - AC-1: A third party can deploy following the written steps.
  - AC-2: No claim that Bedrock does not store data until the Bedrock data policy is reviewed (PENDING-12).

### REQ-031 — Video and submission
- **Scope:** MVP · **Status:** CONFIRMED (rules §7, §9d; deadline 14-Dec 23:59 UTC-6 = 15-Dec 00:59 Guayaquil) · **Source:** analysis sections 2 and 11
- THE SYSTEM SHALL be presented in one video of at most 5 min (target 4:30) that shows objectives, main components, a working demo and how AWS services were used, and submitted through the form on Monday 14-Dec before 21:00 Guayaquil.
- **Acceptance criteria**
  - AC-1: Video ≤ 4:45 in rehearsal, 1080p, plays without signing in.
  - AC-2: Receipt of the submission saved.

---

## 4. Roadmap (not part of the MVP; do not build unless the MVP is done)

| ID | Item | Status |
|---|---|---|
| R-1 | Rules GD-006 (stateful without protection), GD-007 (database exposed or unencrypted), GD-008 (logs without retention) | PROPOSED |
| R-2 | Real change set path in the workflow (read-only CloudFormation role) | PROPOSED |
| R-3 | `POST /v1/analyze` with IAM (SigV4) for clients that do not use the action | PROPOSED |
| R-4 | Detection of logical resource renames (`Remove` + `Add` of the same type) | PROPOSED |
| R-5 | WhatsApp alert for critical findings behind the `Notifier` port | PROPOSED |
| R-6 | Terraform plan input (`terraform show -json`) | PROPOSED |
| R-7 | Java 21 + SnapStart version of the Lambda implementing the same contract (for Rutix) | PROPOSED |

---

## 5. Confirmed, proposed and pending

### Confirmed
- Development period 11–14 Dec 2026; submission deadline 15-Dec 00:59 Guayaquil (REQ-029, REQ-031).
- Deliverables: public repo with README, online demo that is a working web page, one video ≤ 5 min that explains AWS usage (REQ-020, REQ-030, REQ-031).
- Original work only (REQ-029). No hackathon credits.
- GitHub OIDC requirements with AWS: `id-token`, provider, `sub` condition, forks get no token (REQ-021).
- Change set fields `Action`, `Replacement`, `PolicyAction` (REQ-006).
- Budget = alarm; spending limit = brake, minimum USD 20 (REQ-027).

### Proposed
- All architecture, rules, severities, contract, caps, quotas and cost estimates (REQ-001 to REQ-028 unless marked otherwise).

### Pending (Jorge)
1. **PENDING-1:** Web, API or both? Design includes both.
2. **PENDING-2:** Time the Monday form opens and where the video is uploaded.
3. **PENDING-3:** Where the team "Individual K570" is declared; whether anything else is needed to submit solo.
4. **PENDING-4:** Billing → Credits balance.
5. **PENDING-5:** Nova Lite responds with Converse in `us-east-2` (or needs an inference profile / `us-east-1`).
6. **PENDING-6:** `python3.13` runtime available in Lambda; otherwise `python3.12`.
7. **PENDING-7:** Real OIDC `sub` of the new repo.
8. **PENDING-8:** `cost_table.json` prices and CloudFront/Budgets free tiers.
9. **PENDING-9:** CDK in TypeScript or Python.
10. **PENDING-10:** Jorge's real availability on Sunday and Monday.
11. **PENDING-11:** WhatsApp WABA and Meta fee for Ecuador (roadmap only).
12. **PENDING-12:** Bedrock data policy before stating it in the README.
13. **PENDING-13:** Reread the rules on Monday before submitting.
