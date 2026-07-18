import * as cdk from 'aws-cdk-lib';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import { basicAuthFunctionCode } from './basic-auth-function';

interface FrontendStackProps extends cdk.StackProps {
  prefix: string;
  alb: elbv2.ApplicationLoadBalancer;
}

export class FrontendStack extends cdk.Stack {
  public readonly distribution: cloudfront.Distribution;
  public readonly frontendBucket: s3.Bucket;

  constructor(scope: Construct, id: string, props: FrontendStackProps) {
    super(scope, id, props);

    this.frontendBucket = new s3.Bucket(this, 'FrontendBucket', {
      bucketName: `${props.prefix}-frontend-${this.account}-${this.region}`,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });

    // Basic-auth gate: reads username + passcode from cdk context.
    //   cdk deploy -c authUser=trade -c authPass=hunter2
    // Both must be set together; setting only one is a misconfiguration.
    // To disable, pass -c authDisabled=true.
    const authDisabled = this.node.tryGetContext('authDisabled') === true
      || this.node.tryGetContext('authDisabled') === 'true';
    const authUser = this.node.tryGetContext('authUser') as string | undefined;
    const authPass = this.node.tryGetContext('authPass') as string | undefined;

    let viewerFunction: cloudfront.Function | undefined;
    if (!authDisabled) {
      if (!authUser || !authPass) {
        throw new Error(
          'FrontendStack requires -c authUser=<u> -c authPass=<p> (or -c authDisabled=true)',
        );
      }
      const expectedB64 = Buffer.from(`${authUser}:${authPass}`).toString('base64');
      viewerFunction = new cloudfront.Function(this, 'BasicAuthFn', {
        functionName: `${props.prefix}-basic-auth`,
        code: cloudfront.FunctionCode.fromInline(basicAuthFunctionCode(expectedB64)),
        runtime: cloudfront.FunctionRuntime.JS_2_0,
        comment: 'HTTP basic-auth gate; rotate via redeploy with new -c authPass',
      });
    }

    // CloudFront caps readTimeout at 180s. SSE streams run 10+ min, but the
    // 15s keepalive pings in router_analysis.py:40 keep the connection live
    // so each chunk arrives well under the read window.
    const albOrigin = new origins.LoadBalancerV2Origin(props.alb, {
      protocolPolicy: cloudfront.OriginProtocolPolicy.HTTP_ONLY,
      readTimeout: cdk.Duration.seconds(60),
      keepaliveTimeout: cdk.Duration.seconds(60),
    });

    // CloudFront forces Authorization through CachePolicy.headerBehavior (it
    // refuses it in OriginRequestPolicy). It also rejects header allowLists on
    // policies with caching fully disabled (all TTLs = 0). 1-second TTLs
    // satisfy "caching enabled" without practically caching anything: SSE
    // streams are unique per connection and POSTs skip the cache entirely.
    const apiCachePolicy = new cloudfront.CachePolicy(this, 'ApiNoCache', {
      cachePolicyName: `${props.prefix}-api-no-cache`,
      defaultTtl: cdk.Duration.seconds(1),
      minTtl: cdk.Duration.seconds(1),
      maxTtl: cdk.Duration.seconds(1),
      cookieBehavior: cloudfront.CacheCookieBehavior.allowList('TA_STICKY', 'AWSALB', 'AWSALBCORS'),
      headerBehavior: cloudfront.CacheHeaderBehavior.allowList('Authorization', 'Content-Type'),
      queryStringBehavior: cloudfront.CacheQueryStringBehavior.all(),
      enableAcceptEncodingGzip: false,
      enableAcceptEncodingBrotli: false,
    });

    const apiOriginRequestPolicy = new cloudfront.OriginRequestPolicy(this, 'ApiOrigReq', {
      originRequestPolicyName: `${props.prefix}-api-origin-req`,
      cookieBehavior: cloudfront.OriginRequestCookieBehavior.all(),
      headerBehavior: cloudfront.OriginRequestHeaderBehavior.allowList(
        'Accept',
        'Content-Type',
        'Origin',
        'Referer',
        'User-Agent',
      ),
      queryStringBehavior: cloudfront.OriginRequestQueryStringBehavior.all(),
    });

    const fnAssoc = viewerFunction
      ? [{
          function: viewerFunction,
          eventType: cloudfront.FunctionEventType.VIEWER_REQUEST,
        }]
      : undefined;

    this.distribution = new cloudfront.Distribution(this, 'Distribution', {
      comment: `${props.prefix} frontend + API`,
      defaultBehavior: {
        origin: origins.S3BucketOrigin.withOriginAccessControl(this.frontendBucket),
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
        cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
        compress: true,
        functionAssociations: fnAssoc,
      },
      additionalBehaviors: {
        'api/*': {
          origin: albOrigin,
          viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
          allowedMethods: cloudfront.AllowedMethods.ALLOW_ALL,
          cachedMethods: cloudfront.CachedMethods.CACHE_GET_HEAD,
          cachePolicy: apiCachePolicy,
          originRequestPolicy: apiOriginRequestPolicy,
          compress: false,
          functionAssociations: fnAssoc,
        },
      },
      defaultRootObject: 'index.html',
      errorResponses: [
        {
          httpStatus: 403,
          responseHttpStatus: 200,
          responsePagePath: '/index.html',
          ttl: cdk.Duration.seconds(0),
        },
        {
          httpStatus: 404,
          responseHttpStatus: 200,
          responsePagePath: '/index.html',
          ttl: cdk.Duration.seconds(0),
        },
      ],
      priceClass: cloudfront.PriceClass.PRICE_CLASS_100,
    });

    new cdk.CfnOutput(this, 'DistributionDomain', { value: this.distribution.distributionDomainName });
    new cdk.CfnOutput(this, 'DistributionId', { value: this.distribution.distributionId });
    new cdk.CfnOutput(this, 'FrontendBucketName', { value: this.frontendBucket.bucketName });
  }
}
