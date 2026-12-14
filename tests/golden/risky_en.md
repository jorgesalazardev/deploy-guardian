<!-- deploy-guardian:v1 -->

## 🛡️ Deploy Guardian — ⛔ Critical risks found

| 🔴 Critical | 🟠 High | 🟡 Medium | 🔵 Low |
|:--:|:--:|:--:|:--:|
| 3 | 1 | 1 | 0 |

**Approximate fixed monthly cost of what would be left running: ~USD 45** _(reference estimate, not your bill)_

⚠️ The estimate is above your monthly threshold of USD 20.

### What I found
| | Rule | Resource | What happens | How to fix it |
|---|---|---|---|---|
| 🔴 | GD-001 | `Uploads` (S3) | The bucket allows public access (Block Public Access is off) | Enable all 4 Block Public Access options |
| 🔴 | GD-002 | `WebSg` (EC2) | Port 22 (tcp) accepts traffic from 0.0.0.0/0 | Restrict the source to your own IP or to another security group |
| 🔴 | GD-005 | `Db` (RDS) | **It will be replaced and its data will be deleted** | Change the property that forces the replacement, or use `RETAIN` and a snapshot |
| 🟠 | GD-004 | `NatGw` (EC2) | Charges ~USD 33/month even if nobody uses it | Use a gateway endpoint for S3/DynamoDB or move the function out of the VPC. If you don't need outbound internet access, remove it. |
| 🟡 | GD-004 | `Db` (RDS) | Charges ~USD 12/month even if nobody uses it | Use a serverless option such as DynamoDB, or delete the instance when you are not testing. |

<details><summary>💬 Plain-language explanation (generated with Amazon Nova Lite)</summary>

Fixed example explanation.

</details>

<sub>The rules are fixed and decide the severity; the AI only explains. Values I could not verify: 0. Version 1 · [How it works](https://example.com/deploy-guardian)</sub>
