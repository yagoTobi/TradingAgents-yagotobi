import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as ecs from 'aws-cdk-lib/aws-ecs';
import * as ecr from 'aws-cdk-lib/aws-ecr';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';

interface BackendStackProps extends cdk.StackProps {
  prefix: string;
  vpc: ec2.Vpc;
  reportsBucket: s3.Bucket;
  analysesTable: dynamodb.TableV2;
}

export class BackendStack extends cdk.Stack {
  public readonly alb: elbv2.ApplicationLoadBalancer;
  public readonly repository: ecr.IRepository;
  public readonly service: ecs.FargateService;
  public readonly taskRole: iam.Role;
  public readonly executionRole: iam.Role;

  constructor(scope: Construct, id: string, props: BackendStackProps) {
    super(scope, id, props);

    // IAM roles live with the service to avoid cross-stack cycles
    // (IAM grants on ECR repo → repo lives in Backend → would cycle).
    this.executionRole = new iam.Role(this, 'TaskExecutionRole', {
      roleName: `${props.prefix}-fargate-exec`,
      assumedBy: new iam.ServicePrincipal('ecs-tasks.amazonaws.com'),
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AmazonECSTaskExecutionRolePolicy'),
      ],
    });

    this.taskRole = new iam.Role(this, 'TaskRole', {
      roleName: `${props.prefix}-fargate-task`,
      assumedBy: new iam.ServicePrincipal('ecs-tasks.amazonaws.com'),
    });

    // Bedrock invoke — scoped to anthropic models. Covers all three id forms
    // the catalog can emit: bare (`anthropic.*`), us-cross-region inference
    // (`us.anthropic.*`), and global inference (`global.anthropic.*`), plus
    // the matching inference-profile ARNs in this account.
    this.taskRole.addToPolicy(
      new iam.PolicyStatement({
        sid: 'BedrockInvokeAnthropicOnly',
        effect: iam.Effect.ALLOW,
        actions: ['bedrock:InvokeModel', 'bedrock:InvokeModelWithResponseStream'],
        resources: [
          `arn:aws:bedrock:*::foundation-model/anthropic.*`,
          `arn:aws:bedrock:*::foundation-model/global.anthropic.*`,
          `arn:aws:bedrock:*::foundation-model/us.anthropic.*`,
          `arn:aws:bedrock:*:${this.account}:inference-profile/anthropic.*`,
          `arn:aws:bedrock:*:${this.account}:inference-profile/global.anthropic.*`,
          `arn:aws:bedrock:*:${this.account}:inference-profile/us.anthropic.*`,
        ],
      }),
    );

    props.analysesTable.grantReadWriteData(this.taskRole);
    props.reportsBucket.grantReadWrite(this.taskRole);

    // ECR repo is pre-created out-of-band so the image can be pushed before
    // the Fargate service starts (chicken/egg with `:latest` tag). Import by
    // name so CDK manages grants but not lifecycle.
    this.repository = ecr.Repository.fromRepositoryName(
      this,
      'BackendRepo',
      `${props.prefix}-backend`,
    );

    const cluster = new ecs.Cluster(this, 'Cluster', {
      vpc: props.vpc,
      clusterName: `${props.prefix}-cluster`,
      containerInsightsV2: ecs.ContainerInsights.ENABLED,
    });

    const logGroup = new logs.LogGroup(this, 'BackendLogs', {
      logGroupName: `/${props.prefix}/backend`,
      retention: logs.RetentionDays.ONE_MONTH,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    const taskDef = new ecs.FargateTaskDefinition(this, 'TaskDef', {
      cpu: 2048,
      memoryLimitMiB: 4096,
      executionRole: this.executionRole,
      taskRole: this.taskRole,
      runtimePlatform: {
        cpuArchitecture: ecs.CpuArchitecture.ARM64,
        operatingSystemFamily: ecs.OperatingSystemFamily.LINUX,
      },
    });

    taskDef.addContainer('backend', {
      image: ecs.ContainerImage.fromEcrRepository(this.repository, 'latest'),
      logging: ecs.LogDrivers.awsLogs({
        logGroup,
        streamPrefix: 'backend',
      }),
      environment: {
        TRADINGAGENTS_STORAGE: 'cloud',
        TRADINGAGENTS_DDB_TABLE: props.analysesTable.tableName,
        TRADINGAGENTS_S3_BUCKET: props.reportsBucket.bucketName,
        AWS_REGION: this.region,
        TRADINGAGENTS_WEB_RELOAD: '0',
      },
      portMappings: [{ containerPort: 8000, protocol: ecs.Protocol.TCP }],
      healthCheck: {
        command: ['CMD-SHELL', 'python -c "import urllib.request; urllib.request.urlopen(\'http://localhost:8000/api/health\').read()" || exit 1'],
        interval: cdk.Duration.seconds(30),
        timeout: cdk.Duration.seconds(5),
        retries: 3,
        startPeriod: cdk.Duration.seconds(60),
      },
    });

    this.service = new ecs.FargateService(this, 'Service', {
      cluster,
      taskDefinition: taskDef,
      desiredCount: 1,
      minHealthyPercent: 100,
      maxHealthyPercent: 200,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS },
      assignPublicIp: false,
      enableExecuteCommand: true,
      circuitBreaker: { rollback: true },
    });

    // ALB security group — closed by default, opened only to CloudFront edges.
    const albSg = new ec2.SecurityGroup(this, 'AlbSg', {
      vpc: props.vpc,
      description: 'ALB ingress restricted to CloudFront origin-facing edges',
      allowAllOutbound: true,
    });

    // AWS-managed prefix list of CloudFront origin-facing IPs. Per-region
    // ID baked in here; override via ``-c cfPrefixListId=pl-xxxx`` if the
    // managed list moves. Source: AWS CloudFront docs, "Restrict access to
    // your origin server to CloudFront".
    const cfPrefixListIdByRegion: Record<string, string> = {
      'us-east-1': 'pl-3b927c52',
      'us-east-2': 'pl-b6a144df',
      'us-west-1': 'pl-4ea04527',
      'us-west-2': 'pl-82a045eb',
      'eu-west-1': 'pl-4fa04526',
      'eu-west-2': 'pl-93a247fa',
      'eu-central-1': 'pl-a3a144ca',
      'ap-southeast-1': 'pl-31a34658',
      'ap-northeast-1': 'pl-58a04531',
    };
    const ctxOverride = this.node.tryGetContext('cfPrefixListId') as string | undefined;
    const cfPrefixListId = ctxOverride ?? cfPrefixListIdByRegion[this.region];
    if (!cfPrefixListId) {
      throw new Error(
        `No CloudFront prefix list ID known for region ${this.region}. ` +
        'Pass -c cfPrefixListId=pl-xxxx (look up "com.amazonaws.global.cloudfront.origin-facing").',
      );
    }

    albSg.addIngressRule(
      ec2.Peer.prefixList(cfPrefixListId),
      ec2.Port.tcp(80),
      'CloudFront origin-facing edges only',
    );

    this.alb = new elbv2.ApplicationLoadBalancer(this, 'Alb', {
      vpc: props.vpc,
      internetFacing: true,
      idleTimeout: cdk.Duration.minutes(30),
      securityGroup: albSg,
    });

    const listener = this.alb.addListener('HttpListener', {
      port: 80,
      open: false,
    });

    // Sticky-cookie target group — required for SSE pinning.
    listener.addTargets('FargateTargets', {
      port: 8000,
      protocol: elbv2.ApplicationProtocol.HTTP,
      targets: [this.service],
      stickinessCookieDuration: cdk.Duration.minutes(30),
      stickinessCookieName: 'TA_STICKY',
      healthCheck: {
        path: '/api/health',
        healthyHttpCodes: '200',
        interval: cdk.Duration.seconds(30),
        timeout: cdk.Duration.seconds(5),
        healthyThresholdCount: 2,
        unhealthyThresholdCount: 3,
      },
      deregistrationDelay: cdk.Duration.seconds(30),
    });

    new cdk.CfnOutput(this, 'AlbDnsName', { value: this.alb.loadBalancerDnsName });
    new cdk.CfnOutput(this, 'EcrRepoUri', { value: this.repository.repositoryUri });
  }
}
