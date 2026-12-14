import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as ssm from 'aws-cdk-lib/aws-ssm';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as apigw from 'aws-cdk-lib/aws-apigatewayv2';
import * as integrations from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as acm from 'aws-cdk-lib/aws-certificatemanager';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as budgets from 'aws-cdk-lib/aws-budgets';

const REPO_ROOT = path.join(__dirname, '..', '..');
const MODEL_ID = 'amazon.nova-lite-v1:0';
const AI_PARAM = '/guardian/ai-enabled';

export class GuardianStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    const ctx = (key: string, fallback?: string): string | undefined =>
      this.node.tryGetContext(key) ?? fallback;

    // --- Daily AI quota (REQ-014): one item per day, expired by TTL -------------
    const quotaTable = new dynamodb.Table(this, 'QuotaTable', {
      partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      timeToLiveAttribute: 'expires_at',
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // --- AI kill switch (REQ-015) -----------------------------------------------
    const aiSwitch = new ssm.StringParameter(this, 'AiEnabledParam', {
      parameterName: AI_PARAM,
      stringValue: 'true',
      description: 'Set to "false" to turn off the Nova Lite explanation without a redeploy',
    });

    // --- Lambda (REQ-009, REQ-025, REQ-026) ------------------------------------
    const logGroup = new logs.LogGroup(this, 'AnalyzeLogs', {
      logGroupName: '/aws/lambda/guardian-analyze',
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    const role = new iam.Role(this, 'AnalyzeRole', {
      assumedBy: new iam.ServicePrincipal('lambda.amazonaws.com'),
      description: 'Least-privilege role for guardian-analyze (REQ-022)',
    });
    logGroup.grantWrite(role);
    role.addToPolicy(new iam.PolicyStatement({
      actions: ['dynamodb:UpdateItem'],
      resources: [quotaTable.tableArn],
    }));
    role.addToPolicy(new iam.PolicyStatement({
      actions: ['ssm:GetParameter'],
      resources: [aiSwitch.parameterArn],
    }));
    role.addToPolicy(new iam.PolicyStatement({
      actions: ['bedrock:InvokeModel'],
      resources: [`arn:${cdk.Aws.PARTITION}:bedrock:${cdk.Aws.REGION}::foundation-model/${MODEL_ID}`],
    }));

    const fn = new lambda.Function(this, 'AnalyzeFunction', {
      functionName: 'guardian-analyze',
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      memorySize: 256,
      timeout: cdk.Duration.seconds(30),
      // Concurrencia reservada opcional: las cuentas nuevas solo tienen 10 de cuota
      // y Lambda exige dejar 10 sin reservar. El throttling de la API (2 req/s) ya acota el costo.
      reservedConcurrentExecutions: ctx('reservedConcurrency') ? Number(ctx('reservedConcurrency')) : undefined,
      handler: 'guardian.handler.lambda_handler',
      // Only the package itself; boto3 is already in the Lambda runtime.
      code: lambda.Code.fromAsset(path.join(REPO_ROOT, 'src'), {
        exclude: ['**/__pycache__', '**/*.pyc', '*.egg-info'],
      }),
      role,
      logGroup,
      environment: {
        GUARDIAN_AI_MODE: 'bedrock',
        QUOTA_TABLE: quotaTable.tableName,
        AI_ENABLED_PARAM: aiSwitch.parameterName,
        MODEL_ID,
        DAILY_AI_CAP: ctx('dailyAiCap', '150')!,
        GUARDIAN_REPO_URL: `https://github.com/${ctx('githubRepo')}`,
      },
    });

    // --- Public demo API (REQ-020, REQ-025): throttled HTTP API ----------------
    const integration = new integrations.HttpLambdaIntegration('AnalyzeIntegration', fn);
    const api = new apigw.HttpApi(this, 'DemoApi', {
      apiName: 'deploy-guardian-demo',
      createDefaultStage: false,
    });
    new apigw.HttpStage(this, 'DefaultStage', {
      httpApi: api,
      stageName: '$default',
      autoDeploy: true,
      throttle: { rateLimit: 2, burstLimit: 5 },
    });
    api.addRoutes({ path: '/v1/demo/analyze', methods: [apigw.HttpMethod.POST], integration });
    api.addRoutes({ path: '/v1/health', methods: [apigw.HttpMethod.GET], integration });

    // --- Static web demo: private S3 + CloudFront with OAC (REQ-020) -----------
    // /v1/* is forwarded to the API, so the page calls its own origin (no CORS).
    const siteBucket = new s3.Bucket(this, 'SiteBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });
    const apiDomain = cdk.Fn.select(2, cdk.Fn.split('/', api.apiEndpoint));

    // Optional custom domain: both context values are required together.
    const domainName = ctx('domainName') || undefined;
    const certificateArn = ctx('certificateArn') || undefined;
    if (Boolean(domainName) !== Boolean(certificateArn)) {
      throw new Error('Context domainName and certificateArn must be set together (-c domainName=... -c certificateArn=...)');
    }
    // The certificate is referenced by ARN, so it can live in us-east-1 as CloudFront requires.
    const customDomain = domainName && certificateArn
      ? {
          domainNames: [domainName],
          certificate: acm.Certificate.fromCertificateArn(this, 'SiteCertificate', certificateArn),
        }
      : {};

    const distribution = new cloudfront.Distribution(this, 'SiteDistribution', {
      comment: 'Deploy Guardian web demo',
      ...customDomain,
      defaultRootObject: 'index.html',
      priceClass: cloudfront.PriceClass.PRICE_CLASS_100,
      defaultBehavior: {
        origin: origins.S3BucketOrigin.withOriginAccessControl(siteBucket),
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
      },
      additionalBehaviors: {
        '/v1/*': {
          origin: new origins.HttpOrigin(apiDomain),
          viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.HTTPS_ONLY,
          allowedMethods: cloudfront.AllowedMethods.ALLOW_ALL,
          cachePolicy: cloudfront.CachePolicy.CACHING_DISABLED,
          originRequestPolicy: cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
        },
      },
    });
    new s3deploy.BucketDeployment(this, 'SiteDeployment', {
      sources: [s3deploy.Source.asset(path.join(REPO_ROOT, 'web'))],
      destinationBucket: siteBucket,
      distribution,
      distributionPaths: ['/*'],
    });

    // --- GitHub OIDC + guardian-ci role (REQ-021) -------------------------------
    const githubRepo = ctx('githubRepo')!;
    const subjectPrefix = ctx('githubOidcSubjectPrefix');
    const ciSubjects = [`repo:${githubRepo}:pull_request`];
    if (subjectPrefix) ciSubjects.push(`${subjectPrefix}:pull_request`);
    const providerArn = ctx('createOidcProvider', 'true') === 'true'
      ? new iam.OpenIdConnectProvider(this, 'GithubOidc', {
          url: 'https://token.actions.githubusercontent.com',
          clientIds: ['sts.amazonaws.com'],
        }).openIdConnectProviderArn
      : `arn:${cdk.Aws.PARTITION}:iam::${cdk.Aws.ACCOUNT_ID}:oidc-provider/token.actions.githubusercontent.com`;
    const ciRole = new iam.Role(this, 'GuardianCiRole', {
      roleName: 'guardian-ci',
      maxSessionDuration: cdk.Duration.hours(1),
      description: 'Assumed by the Deploy Guardian GitHub Action; can only invoke guardian-analyze',
      assumedBy: new iam.WebIdentityPrincipal(providerArn, {
        StringEquals: {
          'token.actions.githubusercontent.com:aud': 'sts.amazonaws.com',
          // GitHub puede emitir el sub con el formato inmutable (owner@id/repo@id); se aceptan ambos.
          'token.actions.githubusercontent.com:sub': ciSubjects,
        },
      }),
    });
    ciRole.addToPolicy(new iam.PolicyStatement({
      actions: ['lambda:InvokeFunction'],
      resources: [fn.functionArn],
    }));

    // --- Budget (REQ-027): email passed with -c budgetEmail=... ----------------
    const budgetEmail = ctx('budgetEmail');
    if (budgetEmail) {
      const subscribers = [{ subscriptionType: 'EMAIL', address: budgetEmail }];
      const notify = (threshold: number, notificationType: string) => ({
        notification: { comparisonOperator: 'GREATER_THAN', threshold, thresholdType: 'PERCENTAGE', notificationType },
        subscribers,
      });
      new budgets.CfnBudget(this, 'Budget', {
        budget: {
          budgetName: 'deploy-guardian-hackathon',
          budgetType: 'COST',
          timeUnit: 'MONTHLY',
          budgetLimit: { amount: Number(ctx('budgetUsd', '10')), unit: 'USD' },
        },
        notificationsWithSubscribers: [
          notify(50, 'ACTUAL'), notify(80, 'ACTUAL'), notify(100, 'ACTUAL'), notify(100, 'FORECASTED'),
        ],
      });
    }

    new cdk.CfnOutput(this, 'SiteUrl', { value: `https://${distribution.distributionDomainName}` });
    if (domainName) {
      new cdk.CfnOutput(this, 'CustomDomainUrl', { value: `https://${domainName}` });
    }
    new cdk.CfnOutput(this, 'ApiUrl', { value: api.apiEndpoint });
    new cdk.CfnOutput(this, 'FunctionName', { value: fn.functionName });
    new cdk.CfnOutput(this, 'CiRoleArn', { value: ciRole.roleArn });
  }
}
