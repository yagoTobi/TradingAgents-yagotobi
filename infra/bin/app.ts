#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import { NetworkStack } from '../lib/network-stack';
import { DataStack } from '../lib/data-stack';
import { BackendStack } from '../lib/backend-stack';
import { FrontendStack } from '../lib/frontend-stack';

const app = new cdk.App();

const env = {
  account: process.env.CDK_DEFAULT_ACCOUNT,
  region: process.env.CDK_DEFAULT_REGION ?? 'us-west-2',
};

const prefix = app.node.tryGetContext('prefix') ?? 'tradingagents';

const network = new NetworkStack(app, `${prefix}-network`, { env });

const data = new DataStack(app, `${prefix}-data`, { env, prefix });

const backend = new BackendStack(app, `${prefix}-backend`, {
  env,
  prefix,
  vpc: network.vpc,
  reportsBucket: data.reportsBucket,
  analysesTable: data.analysesTable,
});

new FrontendStack(app, `${prefix}-frontend`, {
  env,
  prefix,
  alb: backend.alb,
});
