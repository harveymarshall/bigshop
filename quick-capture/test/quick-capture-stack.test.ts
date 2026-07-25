import * as cdk from 'aws-cdk-lib';
import { Template } from 'aws-cdk-lib/assertions';
import { QuickCaptureStack } from '../lib/quick-capture-stack';

describe('QuickCaptureStack', () => {
  const template = Template.fromStack(
    new QuickCaptureStack(new cdk.App(), 'TestQuickCapture'),
  );

  test('creates a private encrypted notes bucket', () => {
    template.hasResourceProperties('AWS::S3::Bucket', {
      BucketEncryption: {
        ServerSideEncryptionConfiguration: [
          {
            ServerSideEncryptionByDefault: {
              SSEAlgorithm: 'AES256',
            },
          },
        ],
      },
      PublicAccessBlockConfiguration: {
        BlockPublicAcls: true,
        BlockPublicPolicy: true,
        IgnorePublicAcls: true,
        RestrictPublicBuckets: true,
      },
    });
  });

  test('creates an HTTP API route for POST /notes', () => {
    template.hasResourceProperties('AWS::ApiGatewayV2::Route', {
      RouteKey: 'POST /notes',
    });
  });

  test('creates a Lambda function on Node.js 22', () => {
    template.hasResourceProperties('AWS::Lambda::Function', {
      Runtime: 'nodejs22.x',
      Timeout: 10,
      MemorySize: 256,
    });
  });

  test('stores an API key in Secrets Manager', () => {
    template.resourceCountIs('AWS::SecretsManager::Secret', 1);
  });
});
