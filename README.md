# Deploy Guardian

Catch risky infrastructure before the bill does. Deploy Guardian reviews a CloudFormation template (for example the output of `cdk synth`) with **fixed rules**, estimates the fixed monthly cost of what would stay running, and writes a pull-request comment. **Amazon Nova Lite** only explains the findings in plain language; it never decides severity or cost.

> Status: code core, local demo and CDK stack (work in progress for the AWS hackathon, Dec 2026). The GitHub Action is not part of this folder yet.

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

The local server serves `web/` and routes `POST /v1/analyze` to the same Lambda handler, with the AI turned off. To enable Amazon Bedrock later: `GUARDIAN_AI_MODE=bedrock` (needs `boto3` and AWS credentials).

## Deploy to AWS (CDK, TypeScript)

```bash
cd infra && npm install
npx cdk synth                                   # no credentials needed
npx cdk diff  -c budgetEmail=you@example.com    # review before deploying
npx cdk deploy -c budgetEmail=you@example.com   # needs `cdk bootstrap` once per account/region
npx cdk destroy                                 # tear everything down
```

One stack (`DeployGuardian`, region `us-east-2` by default, tagged `project=hackathon-aws`): the `guardian-analyze` Lambda (Python 3.13, arm64), a DynamoDB table for the daily AI quota, the `/guardian/ai-enabled` SSM kill switch, a throttled HTTP API (2 req/s, burst 5), the web demo on private S3 behind CloudFront (which also forwards `/v1/*` to the API, so the page needs no CORS), a monthly Budget, and the GitHub OIDC `guardian-ci` role that can only invoke the Lambda. Context options: `region`, `githubRepo`, `createOidcProvider=false` if the account already has the GitHub OIDC provider, `budgetUsd`, `dailyAiCap`.

## API

`POST /v1/analyze` (also `/v1/demo/analyze`), `GET /v1/health`, or a direct Lambda invocation with the same JSON body.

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
web/            static demo page (plain HTML/JS)
scripts/        local_server.py
```

## License

MIT
