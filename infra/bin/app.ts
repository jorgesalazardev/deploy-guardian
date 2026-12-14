#!/usr/bin/env node
import * as cdk from 'aws-cdk-lib';
import { GuardianStack } from '../lib/guardian-stack';

const app = new cdk.App();
const region = app.node.tryGetContext('region') ?? 'us-east-2';

// The real account ID and the budget email are never stored in the repo:
// they come from the CLI profile and from `-c budgetEmail=...` at deploy time.
new GuardianStack(app, 'DeployGuardian', {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region },
  description: 'Deploy Guardian - AWS hackathon MVP (rules + Nova Lite explanation)',
});

cdk.Tags.of(app).add('project', 'hackathon-aws');

// Prueba del Action: stack con cambios riesgosos a propósito. Nunca se fusiona ni se despliega.
const risky = new cdk.Stack(app, 'RiskyDemo', { env: { region } });
new cdk.aws_s3.CfnBucket(risky, 'Uploads', {
  accessControl: 'PublicRead',
  publicAccessBlockConfiguration: {
    blockPublicAcls: false,
    blockPublicPolicy: false,
    ignorePublicAcls: false,
    restrictPublicBuckets: false,
  },
});
new cdk.aws_ec2.CfnSecurityGroup(risky, 'WebSg', {
  groupDescription: 'Open SSH',
  securityGroupIngress: [{ ipProtocol: 'tcp', fromPort: 22, toPort: 22, cidrIp: '0.0.0.0/0' }],
});
