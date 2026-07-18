import * as cdk from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';

interface DataStackProps extends cdk.StackProps {
  prefix: string;
}

export class DataStack extends cdk.Stack {
  public readonly analysesTable: dynamodb.TableV2;
  public readonly reportsBucket: s3.Bucket;

  constructor(scope: Construct, id: string, props: DataStackProps) {
    super(scope, id, props);

    this.analysesTable = new dynamodb.TableV2(this, 'AnalysesTable', {
      tableName: `${props.prefix}-analyses`,
      partitionKey: { name: 'run_id', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      pointInTimeRecoverySpecification: { pointInTimeRecoveryEnabled: true },
      removalPolicy: cdk.RemovalPolicy.RETAIN,
      globalSecondaryIndexes: [
        {
          indexName: 'gsi-ticker-started',
          partitionKey: { name: 'ticker', type: dynamodb.AttributeType.STRING },
          sortKey: { name: 'started_at', type: dynamodb.AttributeType.NUMBER },
        },
        {
          indexName: 'gsi-bucket-tradedate',
          partitionKey: { name: 'decision_bucket', type: dynamodb.AttributeType.STRING },
          sortKey: { name: 'trade_date', type: dynamodb.AttributeType.STRING },
        },
      ],
    });

    this.reportsBucket = new s3.Bucket(this, 'ReportsBucket', {
      bucketName: `${props.prefix}-reports-${this.account}-${this.region}`,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      versioned: false,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
      lifecycleRules: [
        {
          id: 'tier-then-archive',
          enabled: true,
          transitions: [
            {
              storageClass: s3.StorageClass.INFREQUENT_ACCESS,
              transitionAfter: cdk.Duration.days(90),
            },
            {
              storageClass: s3.StorageClass.GLACIER,
              transitionAfter: cdk.Duration.days(365),
            },
          ],
        },
      ],
      cors: [
        {
          allowedMethods: [s3.HttpMethods.GET],
          allowedOrigins: ['*'],
          allowedHeaders: ['*'],
          maxAge: 3600,
        },
      ],
    });

    new cdk.CfnOutput(this, 'AnalysesTableName', { value: this.analysesTable.tableName });
    new cdk.CfnOutput(this, 'ReportsBucketName', { value: this.reportsBucket.bucketName });
  }
}
