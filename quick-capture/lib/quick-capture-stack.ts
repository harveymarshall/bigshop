import * as cdk from 'aws-cdk-lib';
import { HttpApi, HttpMethod } from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import { NodejsFunction, OutputFormat } from 'aws-cdk-lib/aws-lambda-nodejs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import { Construct } from 'constructs';
import * as path from 'node:path';

export class QuickCaptureStack extends cdk.Stack {
  public readonly apiUrl: cdk.CfnOutput;
  public readonly bucketName: cdk.CfnOutput;
  public readonly apiKeySecretArn: cdk.CfnOutput;

  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    const notesBucket = new s3.Bucket(this, 'NotesBucket', {
      encryption: s3.BucketEncryption.S3_MANAGED,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      versioned: true,
      lifecycleRules: [
        {
          id: 'AbortIncompleteMultipartUploads',
          abortIncompleteMultipartUploadAfter: cdk.Duration.days(7),
        },
      ],
      removalPolicy: cdk.RemovalPolicy.RETAIN,
      autoDeleteObjects: false,
    });

    const apiKeySecret = new secretsmanager.Secret(this, 'ApiKeySecret', {
      description: 'API key for Bigshop quick-capture Shortcuts endpoint',
      generateSecretString: {
        passwordLength: 32,
        excludePunctuation: true,
      },
    });

    const captureFn = new NodejsFunction(this, 'CaptureNoteFunction', {
      entry: path.join(__dirname, '../lambda/capture-note/index.ts'),
      handler: 'handler',
      runtime: lambda.Runtime.NODEJS_22_X,
      memorySize: 256,
      timeout: cdk.Duration.seconds(10),
      tracing: lambda.Tracing.ACTIVE,
      environment: {
        NOTES_BUCKET_NAME: notesBucket.bucketName,
        API_KEY_SECRET_ARN: apiKeySecret.secretArn,
        NODE_OPTIONS: '--enable-source-maps',
      },
      bundling: {
        minify: true,
        sourceMap: true,
        target: 'node22',
        format: OutputFormat.CJS,
        externalModules: [],
      },
      description: 'Accepts quick-capture notes from iPhone Shortcuts and stores them in S3',
    });

    notesBucket.grantPut(captureFn);
    apiKeySecret.grantRead(captureFn);

    const api = new HttpApi(this, 'QuickCaptureApi', {
      apiName: 'bigshop-quick-capture',
      description: 'Quick capture notes endpoint for iPhone Shortcuts',
      createDefaultStage: true,
    });

    const integration = new HttpLambdaIntegration(
      'CaptureNoteIntegration',
      captureFn,
    );

    api.addRoutes({
      path: '/notes',
      methods: [HttpMethod.POST],
      integration,
    });

    api.addRoutes({
      path: '/health',
      methods: [HttpMethod.GET],
      integration,
    });

    this.apiUrl = new cdk.CfnOutput(this, 'CaptureUrl', {
      description: 'POST notes here from the iPhone Shortcuts app',
      value: `${api.apiEndpoint}/notes`,
    });

    this.bucketName = new cdk.CfnOutput(this, 'NotesBucketName', {
      description: 'S3 bucket where captured notes are stored',
      value: notesBucket.bucketName,
    });

    this.apiKeySecretArn = new cdk.CfnOutput(this, 'ApiKeySecretArn', {
      description: 'Secrets Manager ARN for the x-api-key value',
      value: apiKeySecret.secretArn,
    });

    new cdk.CfnOutput(this, 'HealthUrl', {
      description: 'Unauthenticated health check',
      value: `${api.apiEndpoint}/health`,
    });
  }
}
