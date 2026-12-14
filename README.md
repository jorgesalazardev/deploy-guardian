**English** | [Español](README.es.md)

# Deploy Guardian

Deploy Guardian reviews a CloudFormation template (for example the output of `cdk synth`) with **fixed rules**, estimates the fixed monthly cost of what would stay running, and writes a pull-request comment. **Amazon Nova Lite** explains the findings in plain language; it never decides severity or cost.

**Demo:** https://dkt7wqggbe0cy.cloudfront.net

## Purpose

Students and junior developers in Latin America often learn AWS with a free or low-budget account. A single template can cause two kinds of trouble:

- **Surprise bills.** Some resources charge every hour they exist, even if nobody uses them. A NAT Gateway, for example, costs about USD 33 a month.
- **Risky changes.** A bucket left public, a port open to the whole internet, an IAM policy with `"*"`, or a database that a deployment replaces and deletes.

These mistakes are easy to make and hard to notice in a long template. Deploy Guardian reports them before the deployment, in the pull request, in English or Spanish.

## Rules

| Rule | Detects | Severity |
|---|---|---|
| GD-001 | Exposed S3: Block Public Access off, public ACL, bucket policy open to everyone | critical |
| GD-002 | Port open to the internet (0.0.0.0/0, ::/0): sensitive ports critical, other ports high, 80/443 allowed | critical / high |
| GD-003 | Wildcard IAM: `Action "*"` on `Resource "*"` (critical); `Action "*"` or `iam:*`/`sts:*`/`organizations:*` on `*` (high) | critical / high |
| GD-004 | Resources that charge while running (NAT Gateway, load balancers, RDS, OpenSearch, EC2, Fargate, interface endpoints, ElastiCache) from `cost_table.json`: above USD 30 high, USD 10-30 medium, below low | high / medium / low |
| GD-005 | Remove or Replacement of stateful resources, from a `describe-change-set` document | critical / high / medium |

Non-literal values (`Ref`, `Fn::GetAtt`, ...) are not evaluated: they are counted as "unverifiable" instead of producing false positives. The monthly threshold (default USD 20) only adds a warning line to the report; it does not change severities.

The verdict is `block` if there is any critical finding, `warn` if there is a high or medium one, and `ok` otherwise. The rules decide the verdict; the AI only explains. The model receives only the structured findings, never the template.

## Architecture

```mermaid
flowchart LR
    User["Browser"] --> CF["CloudFront"]
    CF --> S3["S3 (web demo)"]
    CF -->|"/v1/*"| API["API Gateway HTTP API"]
    PR["GitHub pull request"] --> GHA["GitHub Actions"]
    GHA -->|"OIDC"| Role["IAM role guardian-ci"]
    Role -->|"lambda:InvokeFunction"| L["Lambda guardian-analyze"]
    API --> L
    L --> DDB["DynamoDB (daily AI quota)"]
    L --> SSM["SSM /guardian/ai-enabled"]
    L --> BR["Amazon Bedrock (Nova Lite)"]
```

The Lambda analyzes the template, applies the rules, asks Nova Lite for an explanation when the AI is enabled and within quota, and returns the report with the Markdown comment. The web demo and the GitHub Action use the same contract. Details are in the [design document](.sdd/specs/SPEC-001-deploy-guardian/design.md).

## Structure

```
src/guardian/   models, parsers, rules (GD-001..005), analyzer, render, explain, quota, handler
infra/          CDK stack (TypeScript)
web/            static demo page (plain HTML/CSS/JS, English and Spanish)
scripts/        local_server.py, guardian_pr.py and yaml_to_json.js (GitHub Action)
tests/          pytest unit, golden and contract tests
.github/        ci.yml and deploy-guardian.yml workflows, dependabot.yml
.sdd/specs/     specification: requirements, design, tasks
```

## Stack

| Component | Technology |
|---|---|
| Analysis core and Lambda | Python 3.13 (arm64), standard library only |
| Explanation | Amazon Bedrock, Amazon Nova Lite |
| API | Amazon API Gateway (HTTP API) |
| Daily AI quota | Amazon DynamoDB |
| AI switch | AWS Systems Manager Parameter Store |
| Web demo | Amazon S3 (private) and Amazon CloudFront |
| Cost alert | AWS Budgets (optional) |
| CI authentication | AWS IAM and GitHub OIDC |
| Infrastructure as code | AWS CDK (TypeScript) |
| CI/CD | GitHub Actions, ruff, Trivy, gitleaks |
| Tests | pytest, pytest-cov |

| AWS service | Role in the system |
|---|---|
| AWS Lambda | Runs the rules, the cost estimate and the comment. Nothing runs while nobody analyzes a template. |
| Amazon API Gateway (HTTP API) | Public entry point of the demo API, with a traffic limit (2 requests/s, burst 5). |
| Amazon Bedrock (Amazon Nova Lite) | Writes the plain-language explanation, with a limit on output tokens. |
| Amazon DynamoDB | Counts the AI explanations per day. |
| AWS Systems Manager Parameter Store | Holds the `/guardian/ai-enabled` switch, which turns the AI explanation off without a redeploy. |
| Amazon S3 and Amazon CloudFront | Host the web demo. The bucket is private and only CloudFront reads it; CloudFront also forwards `/v1/*` to the API. |
| AWS Budgets | Monthly budget with email alerts, created only when `-c budgetEmail=...` is passed. |
| AWS IAM and GitHub OIDC | The `guardian-ci` role gives GitHub Actions temporary credentials and can only invoke `guardian-analyze`. |
| Amazon CloudWatch Logs | Stores the Lambda logs (metadata only), kept for one week. |

## Prerequisites

- Python 3.11+ (developed on 3.13), for the tests and the local server. The `dev` extra installs pytest, pytest-cov and ruff.
- Node.js and npm, for the CDK app.
- AWS credentials configured in the AWS CLI, and `cdk bootstrap` once per account and Region, only to deploy.
- For the GitHub Action: a deployed stack and the repository variable `GUARDIAN_ROLE_ARN`.

## Installation

```bash
git clone https://github.com/jorgesalazardev/deploy-guardian.git
cd deploy-guardian
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
cd infra && npm install && cd ..
```

## Configuration

### CDK context options

Passed with `-c name=value`. Defaults are in `infra/cdk.json`.

| Option | Default | Purpose |
|---|---|---|
| `region` | `us-east-2` | Deployment Region |
| `githubRepo` | `jorgesalazardev/deploy-guardian` | Repository trusted by the `guardian-ci` role (`owner/repo`) |
| `githubOidcSubjectPrefix` | `repo:jorgesalazardev@15270720/deploy-guardian@1495678028` | Immutable OIDC subject prefix that GitHub issues for the repository; trusted in addition to `repo:<owner>/<repo>` |
| `createOidcProvider` | `true` | Set `false` if the account has the GitHub OIDC provider |
| `budgetEmail` | (none) | Email for budget alerts; the budget is created only when this is set |
| `budgetUsd` | `10` | Monthly budget amount in USD |
| `dailyAiCap` | `150` | Maximum AI explanations per day |
| `reservedConcurrency` | (none) | Reserved concurrency of the Lambda; not set by default |
| `domainName` | (none) | Custom domain of the web demo, for example `deployguardian.nextipro.com`; set together with `certificateArn` |
| `certificateArn` | (none) | ARN of an issued ACM certificate in `us-east-1` for `domainName`; set together with `domainName`. When both are set, the stack also outputs `CustomDomainUrl` |

Reserved concurrency is not set by default because new AWS accounts have a Lambda concurrency quota of 10, and Lambda requires 10 unreserved executions. The API traffic limit (2 requests/s, burst 5) is the cost cap for the public demo.

### Lambda environment variables

The CDK stack sets these. The local server uses the same names.

| Variable | Purpose |
|---|---|
| `GUARDIAN_AI_MODE` | `bedrock` enables Nova Lite; any other value turns the AI off |
| `QUOTA_TABLE` | DynamoDB table for the daily quota |
| `AI_ENABLED_PARAM` | SSM parameter of the AI switch |
| `AI_ENABLED` | AI switch when no SSM parameter is set |
| `MODEL_ID` | Bedrock model ID (default `amazon.nova-lite-v1:0`) |
| `BEDROCK_REGION` | Bedrock Region (default `us-east-2`) |
| `DAILY_AI_CAP` | Maximum AI explanations per day |
| `GUARDIAN_REPO_URL` | Link shown in the comment footer |

### GitHub repository variables

Set in **Settings → Secrets and variables → Actions → Variables**.

| Variable | Default | Purpose |
|---|---|---|
| `GUARDIAN_ROLE_ARN` | (required) | Role assumed with OIDC: `arn:aws:iam::<account-id>:role/guardian-ci` (stack output `CiRoleArn`) |
| `GUARDIAN_TEMPLATE_GLOB` | (none) | Extra template files, comma-separated globs, JSON or YAML, e.g. `templates/**/*.yaml` |
| `GUARDIAN_CHANGESET` | (none) | Path to a `describe-change-set` JSON file; enables GD-005 |
| `GUARDIAN_LANG` | `en` | Comment language, `en` or `es` |
| `GUARDIAN_FAIL_ON_BLOCK` | `true` | Set `false` to keep the check green when the verdict is `block` |

`GUARDIAN_ROLE_ARN` is a variable, not a secret. If it is missing, the job fails with a message that says to set it.

### Web demo

`web/config.js` sets `API_BASE`, the base URL of the API. An empty value uses the same origin, which works for the local server and for CloudFront, which forwards `/v1/*` to the API.

The page is available in English and Spanish. The language toggle in the header stores the choice in `localStorage`, and `?lang=es` selects Spanish. The selected language is sent to the API as `options.lang`, so the findings, the comment and the AI explanation use it too.

## Running

### Local server (no AWS account needed)

```bash
python scripts/local_server.py --port 8080
# open http://127.0.0.1:8080
```

The local server serves `web/` and routes `POST /v1/analyze` to the same Lambda handler, with the AI turned off. To enable Amazon Bedrock, set `GUARDIAN_AI_MODE=bedrock`; this needs `boto3` and AWS credentials.

### Deploy to AWS

```bash
cd infra
npx cdk synth                                   # no credentials needed
npx cdk diff  -c budgetEmail=you@example.com    # review before deploying
npx cdk deploy -c budgetEmail=you@example.com   # needs `cdk bootstrap` once per account/Region
npx cdk destroy                                 # remove all resources
```

The stack `DeployGuardian` is deployed in `us-east-2` by default and tagged `project=hackathon-aws`. Its outputs are `SiteUrl`, `ApiUrl`, `FunctionName` and `CiRoleArn`.

## Tests

```bash
python -m pytest
ruff check . && ruff format --check .
```

The suite covers each rule, the parsers, the verdict, the rendered comment (golden files), the explainer, the quota, the handler contract and the GitHub Action script.

## CI/CD

Two workflows run on pull requests. `ci.yml` also runs on pushes to `main`. Third-party actions are pinned by commit SHA, and `.github/dependabot.yml` updates the pip, npm (`infra/`) and GitHub Actions dependencies weekly.

`.github/workflows/ci.yml` has these jobs. Their names are the required status checks.

| Job | What it runs |
|---|---|
| `validate` | `ruff check` and `ruff format --check` for Python, and `tsc --noEmit` for the CDK app |
| `test` | `pytest` with coverage; uploads `coverage.xml` as an artifact |
| `infra` | `npm ci` and `cdk synth` in `infra/`, without AWS credentials |
| `security` | gitleaks over the full history, then a Trivy filesystem scan (vulnerabilities, secrets, misconfigurations) that reports HIGH and CRITICAL findings and fails on CRITICAL; uploads `trivy-fs.json` |
| `sbom` | CycloneDX SBOM generated with Trivy and uploaded as an artifact |

Trivy skips `web/samples/` and `tests/fixtures/`, which contain risky templates on purpose.

`.github/workflows/deploy-guardian.yml` has one job, **Analyze CloudFormation**. It runs on pull requests (`opened`, `synchronize`, `reopened`). When the pull request changes `infra/`, a `cdk.json`, a `*.template.*` or `*.cfn.*` file, or a file matched by `GUARDIAN_TEMPLATE_GLOB`, it:
  1. runs `cdk synth` in `infra/` if `infra/cdk.json` exists, and collects `infra/cdk.out/**/*.template.json`;
  2. adds the files matched by `GUARDIAN_TEMPLATE_GLOB`;
  3. assumes the `guardian-ci` role with GitHub OIDC and calls `guardian-analyze` directly with `aws lambda invoke` (`source.tool` is `github-action`);
  4. creates or updates one pull-request comment, found by the hidden marker `<!-- deploy-guardian:v1 -->`;
  5. fails the job if the verdict is `block`, unless `GUARDIAN_FAIL_ON_BLOCK` is `false`.

Deployment is manual with `cdk deploy`.

### Forks and the OIDC trust

The role trusts only the subject `repo:<owner>/<repo>:pull_request` with audience `sts.amazonaws.com`. Pull requests from forks do not get an OIDC token and get a read-only `GITHUB_TOKEN`, so the workflow skips them with a message. `pull_request_target` is not used. The Lambda is invoked directly, so the GitHub token is not sent to AWS.

To use the workflow in another repository, deploy the stack with `-c githubRepo=<owner>/<repo>` so the trust policy matches that repository.

## API

The deployed demo API exposes `POST /v1/demo/analyze` and `GET /v1/health`. The Lambda handler also accepts `POST /v1/analyze` (used by the local server) and a direct invocation with the same JSON body (used by the GitHub Action).

```json
{
  "schema_version": "1",
  "inputs": { "template": { "Resources": {} }, "changeset": { "Changes": [] } },
  "options": { "lang": "en", "explain": true, "monthly_threshold_usd": 20 }
}
```

- `inputs.template` and/or `inputs.changeset` are required; `options.lang` is `en` (default) or `es`.
- The response has `verdict` (`block` | `warn` | `ok`), `summary`, `findings`, `explanation` and `comment_markdown` (the pull-request comment, starting with `<!-- deploy-guardian:v1 -->`).
- Errors: `{"error": {"code", "message", "request_id"}}` with 400, 404, 413, 422 or 500.

## Documentation

- [Requirements](.sdd/specs/SPEC-001-deploy-guardian/requirements.md)
- [Design](.sdd/specs/SPEC-001-deploy-guardian/design.md)
- [Tasks](.sdd/specs/SPEC-001-deploy-guardian/tasks.md)
- [README en español](README.es.md)

## Security

- **No AWS keys in GitHub.** GitHub Actions authenticates to AWS with OIDC and temporary credentials.
- **Least privilege.** The `guardian-ci` role can only invoke `guardian-analyze`. The Lambda role can only call Bedrock for Nova Lite, update the quota table, read the AI switch parameter and write its logs.
- **Untrusted input.** The template is never sent to the model and never written to the logs. The logs contain metadata only.
- **Cost limits.** The public API is limited to 2 requests/s with burst 5, the demo request body to 100 KB, the AI explanations to a daily quota, and the model output to 500 tokens.
- **AI kill switch.** Setting the SSM parameter `/guardian/ai-enabled` to `false` turns off the AI explanation without a redeploy; the rules report is still returned.
- **Secret and dependency scanning.** gitleaks and Trivy run in CI, and `.gitignore` excludes `cdk.out/`, `.env*` and `*.pem`.
- **Private site.** The web bucket is private and is read only through CloudFront.

The demo is an educational tool. It does not replace a security review, and templates with sensitive data should not be pasted into the public demo.

## Contributing

1. Create a branch and make the change.
2. Run `python -m pytest`, `ruff check .` and `ruff format --check .` and, for infrastructure changes, `cd infra && npx tsc --noEmit && npx cdk synth`.
3. Open a pull request. The `ci.yml` jobs run and, for CloudFormation or CDK changes, so does the analysis.

Keep code identifiers, logs and this README in English. Do not commit credentials, account IDs or email addresses.

## License

[MIT](LICENSE)
