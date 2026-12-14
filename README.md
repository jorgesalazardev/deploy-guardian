**English** | [Español](README.es.md)

# Deploy Guardian

Catch risky infrastructure before the bill does. Deploy Guardian reviews a CloudFormation template (for example the output of `cdk synth`) with **fixed rules**, estimates the fixed monthly cost of what would stay running, and writes a pull-request comment. **Amazon Nova Lite** only explains the findings in plain language; it never decides severity or cost.

> **Status:** MVP live on AWS. The web demo is at https://dkt7wqggbe0cy.cloudfront.net, the API runs on AWS Lambda behind Amazon API Gateway, and Amazon Nova Lite writes the explanations. The GitHub Action with OIDC is included in this repository. Built for the AWS hackathon (Código Facilito, December 2026).

**Live demo:** https://dkt7wqggbe0cy.cloudfront.net

## The problem

Students and junior developers in Latin America often learn AWS with a free or low-budget account. A single template can still cause two kinds of trouble:

- **Surprise bills.** Some resources charge every hour they exist, even if nobody uses them. A NAT Gateway, for example, costs about USD 33 a month.
- **Risky changes.** A bucket left public, a port open to the whole internet, an IAM policy with `"*"`, or a database that a deployment replaces and deletes.

These mistakes are easy to make and hard to notice in a long template. Deploy Guardian points them out **before** the deploy, in the pull request, in plain language and in English or Spanish.

## How it works

1. The template (JSON, as produced by `cdk synth`) is parsed into a list of resources.
2. Five fixed rules (GD-001 to GD-005) produce the findings, their severity and the cost estimate.
3. The verdict is computed from the findings: `block` if there is any critical finding, `warn` if there is a high or medium one, `ok` otherwise.
4. Amazon Nova Lite explains the findings in plain language. If the AI is off, out of quota or failing, the rules report is still returned.
5. The result is shown on the web page or posted as one comment on the pull request.

**The rules decide; the AI only explains.** The model receives only the structured findings, never the template, and it cannot change a severity, a verdict or a cost.

## AWS services used

| Service | Why it is used |
|---|---|
| AWS Lambda | Runs the rules, the cost estimate and the comment. It is serverless: nothing runs or costs money while nobody analyzes a template. |
| Amazon API Gateway (HTTP API) | Public entry point of the demo API. It limits the traffic (2 requests/s, burst 5), which caps the cost. |
| Amazon Bedrock (Amazon Nova Lite) | Writes the plain-language explanation of the findings, with a limit on output tokens. |
| Amazon DynamoDB | Counts the AI explanations per day, so the AI cost has a daily cap. |
| AWS Systems Manager Parameter Store | Holds the `/guardian/ai-enabled` switch, which turns the AI explanation off without a redeploy. |
| Amazon S3 + Amazon CloudFront | Host the static web demo. The bucket is private and only CloudFront can read it; CloudFront also forwards `/v1/*` to the API. |
| AWS Budgets | Optional monthly budget with email alerts. It is created only when `-c budgetEmail=...` is passed. |
| AWS IAM + GitHub OIDC | The `guardian-ci` role lets GitHub Actions call the Lambda with temporary credentials. No AWS access keys are stored in GitHub, and the role can only invoke `guardian-analyze`. |
| AWS CDK (TypeScript) | Defines all of the above as code in `infra/`. |
| Amazon CloudWatch Logs | Stores the Lambda logs (metadata only, never the template), kept for one week. |

## What it checks

| Rule | Detects | Severity |
|---|---|---|
| GD-001 | Exposed S3: Block Public Access off, public ACL, bucket policy open to everyone | critical |
| GD-002 | Port open to the internet (0.0.0.0/0, ::/0): sensitive ports critical, other ports high, 80/443 allowed | critical / high |
| GD-003 | Wildcard IAM: `Action "*"` on `Resource "*"` (critical); `Action "*"` or `iam:*`/`sts:*`/`organizations:*` on `*` (high) | critical / high |
| GD-004 | Resources that charge while running (NAT Gateway, load balancers, RDS, OpenSearch, EC2, Fargate, interface endpoints, ElastiCache) from `cost_table.json`: above USD 30 high, USD 10-30 medium, below low | high / medium / low |
| GD-005 | Remove or Replacement of stateful resources, from a `describe-change-set` document | critical / high / medium |

Non-literal values (`Ref`, `Fn::GetAtt`, ...) are never evaluated: they are counted as "unverifiable" instead of producing false positives. The monthly threshold (default USD 20) only adds a warning line to the report; it does not change severities.

## Run the tests

Python 3.11+ (developed on 3.13). The core has no third-party dependencies; `boto3` is only needed for the optional AWS adapters.

```bash
python -m venv .venv && . .venv/bin/activate
pip install pytest
python -m pytest
```

## Try it locally (no AWS account needed)

```bash
python scripts/local_server.py --port 8080
# open http://127.0.0.1:8080
```

The local server serves `web/` and routes `POST /v1/analyze` to the same Lambda handler, with the AI turned off. To enable Amazon Bedrock in the local server, set `GUARDIAN_AI_MODE=bedrock` (needs `boto3` and AWS credentials).

## Deploy to AWS (CDK, TypeScript)

```bash
cd infra && npm install
npx cdk synth                                   # no credentials needed
npx cdk diff  -c budgetEmail=you@example.com    # review before deploying
npx cdk deploy -c budgetEmail=you@example.com   # needs `cdk bootstrap` once per account/region
npx cdk destroy                                 # tear everything down
```

One stack (`DeployGuardian`, region `us-east-2` by default, tagged `project=hackathon-aws`): the `guardian-analyze` Lambda (Python 3.13, arm64), a DynamoDB table for the daily AI quota, the `/guardian/ai-enabled` SSM switch, a throttled HTTP API (2 req/s, burst 5), the web demo on private S3 behind CloudFront (which also forwards `/v1/*` to the API, so the page needs no CORS), an optional monthly Budget, and the GitHub OIDC `guardian-ci` role that can only invoke the Lambda. Context options: `region`, `githubRepo`, `createOidcProvider=false` if the account already has the GitHub OIDC provider, `budgetUsd`, `dailyAiCap`.

**Reserved concurrency is optional.** New AWS accounts have a Lambda concurrency quota of 10, and Lambda requires 10 unreserved executions, so a reservation is rejected there. The stack sets `reservedConcurrentExecutions` only when you pass `-c reservedConcurrency=N`. The API throttling (2 requests/s, burst 5) is the cost cap for the public demo.

## GitHub Action (pull request comment)

`.github/workflows/deploy-guardian.yml` runs on pull requests (`opened`, `synchronize`, `reopened`). When the PR changes `infra/`, a `cdk.json`, or a `*.template.*` / `*.cfn.*` file, it:

1. runs `cdk synth` in `infra/` if `infra/cdk.json` exists, and collects `infra/cdk.out/**/*.template.json`;
2. adds the files matched by the repository variable `GUARDIAN_TEMPLATE_GLOB` (comma-separated globs, JSON or YAML);
3. assumes the `guardian-ci` role with GitHub OIDC (no AWS keys) and calls `guardian-analyze` directly with `aws lambda invoke` (`source.tool` is `github-action`);
4. creates or updates **one** PR comment, found by the hidden marker `<!-- deploy-guardian:v1 -->`;
5. fails the job if the verdict is `block`.

A `gitleaks` job scans the repository history for secrets on pull requests and on pushes to `main`.

### Setup

1. Deploy the stack (it creates the OIDC provider and the `guardian-ci` role).
2. In GitHub: **Settings → Secrets and variables → Actions → Variables → New repository variable**. Name: `GUARDIAN_ROLE_ARN`. Value: the `CiRoleArn` stack output, `arn:aws:iam::<ACCOUNT_ID>:role/guardian-ci`. It is a variable, not a secret, and no AWS access keys are stored in GitHub.
3. Open a pull request that changes a template or `infra/`.

If `GUARDIAN_ROLE_ARN` is missing, the job fails with a message telling you to set it.

### Optional repository variables

| Variable | Default | Purpose |
|---|---|---|
| `GUARDIAN_ROLE_ARN` | (required) | Role assumed with OIDC |
| `GUARDIAN_TEMPLATE_GLOB` | (none) | Extra template files, e.g. `templates/**/*.yaml` |
| `GUARDIAN_CHANGESET` | (none) | Path to a `describe-change-set` JSON file, enables GD-005 |
| `GUARDIAN_LANG` | `en` | Comment language, `en` or `es` |
| `GUARDIAN_FAIL_ON_BLOCK` | `true` | Set `false` to keep the check green when the verdict is `block` |

### Forks and the OIDC trust

The role trusts only the subject `repo:<owner>/<repo>:pull_request` with audience `sts.amazonaws.com`. Pull requests from forks do not get an OIDC token (and get a read-only `GITHUB_TOKEN`), so the workflow skips them with a message. `pull_request_target` is not used. The Lambda is invoked directly, so the GitHub token never goes to AWS.

To reuse the workflow in another repository, deploy the stack with `-c githubRepo=<owner>/<repo>` so the trust policy matches that repository.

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
- The response has `verdict` (`block` | `warn` | `ok`), `summary`, `findings`, `explanation` and `comment_markdown` (the PR comment, starting with `<!-- deploy-guardian:v1 -->`).
- Errors: `{"error": {"code", "message", "request_id"}}` with 400, 404, 413, 422 or 500.

## Layout

```
src/guardian/   models, parsers, rules (GD-001..005), analyzer, render, explain, quota, handler
tests/          pytest unit, golden and contract tests
infra/          CDK stack (TypeScript)
web/            static demo page (plain HTML/JS)
scripts/        local_server.py, guardian_pr.py and yaml_to_json.js (GitHub Action)
.github/        deploy-guardian.yml workflow
```

## Roadmap

Not part of the MVP: Terraform plan support, an IAM-protected `POST /v1/analyze` route for other clients, and notifications.

## License

MIT
