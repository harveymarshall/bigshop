#!/usr/bin/env node
import * as cdk from 'aws-cdk-lib';
import { QuickCaptureStack } from '../lib/quick-capture-stack';

const app = new cdk.App();

new QuickCaptureStack(app, 'BigshopQuickCapture', {
  description: 'Lambda + API Gateway endpoint that stores iPhone Shortcut notes in S3',
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION ?? process.env.AWS_REGION ?? 'us-east-1',
  },
  tags: {
    Project: 'bigshop',
    Component: 'quick-capture',
  },
});
