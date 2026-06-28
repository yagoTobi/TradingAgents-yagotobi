# TradingAgents — Cloud Architecture

How the web app is deployed on AWS. Companion to [`ARCHITECTURE.md`](ARCHITECTURE.md) (which covers the agent/data subsystems). Read this when you need to ship a change to production, debug a deploy, or onboard onto the cloud side.

## TL;DR

- **Stack manager:** AWS CDK (TypeScript). Source under `infra/`.
- **Account/region:** `256773975029` / `us-east-1` (note: Bedrock model invocation may target `us-west-2` — see [Region notes](#region-notes)).
- **Public URL:** `https://d3pzl30wtwoc0w.cloudfront.net`
- **Auth:** HTTP Basic via CloudFront Function (rotates on redeploy).
- **Compute:** single Fargate task (ARM64, 2 vCPU / 4 GB) behind an internal ALB; ALB only reachable from CloudFront origin-facing IPs.
- **State:** DynamoDB (analyses) + S3 (rendered reports). Both in `tradingagents-data` stack and retained on stack delete.

## Stack topology

Four CloudFormation stacks, one per concern. CDK app entry: `infra/bin/app.ts`.

```
┌─────────────────────────────────────────────────────────────────────┐
│ tradingagents-network          (no deps)                            │
│   VPC, 2 AZ, NAT×1, public + private subnets                        │
│   Gateway endpoints: S3, DynamoDB                                   │
└─────────────────────────────────────────────────────────────────────┘
        │ vpc
        ▼
┌─────────────────────────────────────────────────────────────────────┐
│ tradingagents-data             (no deps)                            │
│   DynamoDB table  : tradingagents-analyses (on-demand, PITR, GSI×2) │
│   S3 bucket       : tradingagents-reports-<acct>-<region>           │
│                     90d → IA, 365d → Glacier, blocked public, CORS  │
└─────────────────────────────────────────────────────────────────────┘
        │ analysesTable, reportsBucket
        ▼
┌─────────────────────────────────────────────────────────────────────┐
│ tradingagents-backend          (deps: network, data)                │
│   ECR repo (out-of-band)  : tradingagents-backend                   │
│   ECS Fargate (ARM64)     : 1 task, port 8000, /api/health probe    │
│   ALB (internal-restricted): SG ingress = CloudFront prefix list    │
│   Sticky cookie TA_STICKY (30 min) for SSE pinning                  │
│   IAM TaskRole grants     : Bedrock (anthropic.* only), DDB, S3     │
└─────────────────────────────────────────────────────────────────────┘
        │ alb
        ▼
┌─────────────────────────────────────────────────────────────────────┐
│ tradingagents-frontend         (deps: backend)                      │
│   S3 bucket : tradingagents-frontend-<acct>-<region> (private)      │
│   CloudFront distribution + Origin Access Control                   │
│     default behavior   → S3 bucket origin (SPA)                     │
│     api/*  behavior    → ALB origin (HTTP), no caching, sticky      │
│   CloudFront Function (basic-auth) bound to all behaviors           │
│   SPA fallback: 403/404 → /index.html (200)                         │
└─────────────────────────────────────────────────────────────────────┘
```

## Stack details

### `tradingagents-network` — `infra/lib/network-stack.ts`

| Resource | Notes |
|---|---|
| `Vpc` | 2 AZs, 1 NAT gateway, public + `PRIVATE_WITH_EGRESS` subnets, /24 each |
| `S3Endpoint` | Gateway endpoint — free, no ENI, routed via prefix list |
| `DynamoEndpoint` | Gateway endpoint — same. Originally an Interface endpoint but DynamoDB Interface endpoints have no private DNS, so CFN rejects them on create |

**Why Gateway endpoints:** S3 and DynamoDB are the only AWS services that offer Gateway-type VPC endpoints. They cost nothing, route via a prefix list attached to the route table, and need no security group. Interface endpoints (the default for everything else) require ENIs in subnets, security-group rules, and AWS-managed private DNS.

### `tradingagents-data` — `infra/lib/data-stack.ts`

| Resource | Configuration |
|---|---|
| `AnalysesTable` (DynamoDB) | Table V2, on-demand billing, PITR enabled, `RETAIN` on stack delete |
| GSI `gsi-ticker-started` | PK=`ticker`, SK=`started_at` (number) — for "recent runs by ticker" |
| GSI `gsi-bucket-tradedate` | PK=`decision_bucket`, SK=`trade_date` — for filtered listings |
| `ReportsBucket` (S3) | SSE-S3, BlockAllPublic, enforce SSL, versioning off |
| Lifecycle | 90d → IA, 365d → Glacier |
| CORS | `GET *` (allows direct browser fetch of report assets if ever made signed-URL accessible) |

**Note:** retention policy is `RETAIN` for both. Stack delete leaves the data; manual cleanup if you mean it.

### `tradingagents-backend` — `infra/lib/backend-stack.ts`

**Roles & policies**
- `TaskExecutionRole` (`tradingagents-fargate-exec`): pulls images, writes logs. AWS-managed `AmazonECSTaskExecutionRolePolicy`.
- `TaskRole` (`tradingagents-fargate-task`): the runtime identity. Inline policies:
  - Bedrock `InvokeModel` + `InvokeModelWithResponseStream` scoped to `arn:aws:bedrock:*::foundation-model/global.anthropic.*`, `us.anthropic.*`, plus the matching inference-profile ARNs in this account. **No `eu.*` access** — see [Region notes](#region-notes).
  - DDB read/write on `AnalysesTable` (incl. all GSIs) — granted via `grantReadWriteData`.
  - S3 read/write on `ReportsBucket` — granted via `grantReadWrite`.

**Container**
- ECR repo `tradingagents-backend` is **created out-of-band**, not by CDK. Backend stack imports it via `Repository.fromRepositoryName`. Reason: the Fargate service can't start until an image with the `:latest` tag exists, and CFN won't create the repo, push the image, and start the service in one transaction. See [Initial deploy](#initial-deploy).
- Image: ARM64, Python 3.11-slim base, app installed via uv, runs FastAPI on port 8000. Dockerfile at repo root.
- Env at runtime: `TRADINGAGENTS_STORAGE=cloud`, `TRADINGAGENTS_DDB_TABLE=<table>`, `TRADINGAGENTS_S3_BUCKET=<bucket>`, `AWS_REGION=<stack region>`, `TRADINGAGENTS_WEB_RELOAD=0`.
- Container health check: `curl http://localhost:8000/api/health` every 30 s, 60 s start grace.
- ECS Service: `desiredCount=1`, circuit breaker enabled (auto-rollback on failed deployments), `enableExecuteCommand=true` (`aws ecs execute-command` lets you exec into the running task for live debugging).

**Networking**
- Tasks live in `PRIVATE_WITH_EGRESS` subnets, no public IP. Egress goes via the single NAT gateway.
- ALB is internet-facing **but** its security group ingress is restricted to the AWS-managed CloudFront origin-facing prefix list (`pl-3b927c52` in `us-east-1`). So the ALB DNS name is unreachable from the public internet — only CloudFront can hit it.
- Listener on port 80 (HTTP). TLS terminates at CloudFront; ALB-to-task is plaintext over the VPC.
- Target group sticky cookie `TA_STICKY` (30 min TTL) to pin SSE clients to the same task replica. Health check `/api/health`.

### `tradingagents-frontend` — `infra/lib/frontend-stack.ts`

**S3 origin**
- `FrontendBucket`: private (BlockAllPublic), SSE-S3, `enforceSSL`. CloudFront reads via Origin Access Control.

**Basic-auth gate**
- `BasicAuthFn` is a CloudFront Function (JS_2_0 runtime, runs at every viewer request, sub-millisecond, free up to 10M req/mo).
- It compares the incoming `Authorization` header against `Basic <b64(authUser:authPass)>` baked in at synth time.
- Credentials come from `cdk.context.json` (gitignored) keys `authUser` / `authPass`. Pass `-c authDisabled=true` to bypass entirely, or `-c authUser=… -c authPass=…` to override per-deploy.
- Bound to **both** behaviors — the SPA *and* `/api/*` are gated. Rotation = redeploy `tradingagents-frontend` only.

**Distribution**
- Default behavior: serves SPA from S3, `CACHING_OPTIMIZED` policy, redirect HTTP→HTTPS, `index.html` as root, errors 403/404 fall back to `/index.html` so React Router routes work.
- `api/*` behavior: routes to ALB (HTTP-only origin, 60 s read/keepalive timeouts). Custom cache policy `tradingagents-api-no-cache` with TTLs of 1 second (1 s, not 0 — see [Why 1 s TTL](#why-1-s-ttl)) and an allowList of `Authorization` + `Content-Type`. Cookies `TA_STICKY`, `AWSALB`, `AWSALBCORS` forward in cache key + origin request so SSE pins. All HTTP methods allowed. Compression off (compresses SSE chunks would buffer them).
- Price class 100 (NA + EU edges only).

## Data flow at runtime

```
Browser ──HTTPS──▶ CloudFront edge ──HTTPS──▶ ALB (HTTP, CF-only SG)
                       │
                       │ (Basic-auth check via CF Function)
                       │
                       ├── /                  → S3 (SPA assets)
                       └── /api/*             → ALB → Fargate task :8000
                                                       │
                                                       ├──▶ Bedrock (Anthropic models)
                                                       ├──▶ DynamoDB AnalysesTable
                                                       └──▶ S3 ReportsBucket
```

- **POST /api/analysis** → backend submits a worker to a process-wide ThreadPoolExecutor and returns a `job_id` immediately.
- **GET /api/analysis/{job_id}/stream** → server-sent events tail of the worker's event queue. Sticky cookie ensures reconnects hit the same Fargate replica that owns the in-memory queue.
- See [`docs/subsystems/WEB-BACKEND.md`](subsystems/WEB-BACKEND.md) for the FastAPI internals and `docs/subsystems/ANALYSIS-WORKER.md` for the worker lifecycle.

## Initial deploy

The repo never had this written down — recording here so the next person doesn't replay our adventure.

```bash
# 0. One-time bootstrap (per account/region)
cd infra
cdk bootstrap aws://256773975029/us-east-1

# 1. Pre-create the ECR repo (decoupled from backend stack)
aws ecr create-repository \
  --repository-name tradingagents-backend \
  --region us-east-1 \
  --image-scanning-configuration scanOnPush=true

# 2. Build + push the container image (ARM64)
#    On Apple Silicon with Finch (Docker Desktop blocked by org policy):
finch vm init && finch vm start         # one-time
aws ecr get-login-password --region us-east-1 \
  | finch login --username AWS --password-stdin 256773975029.dkr.ecr.us-east-1.amazonaws.com
finch build --platform linux/arm64 \
  -t 256773975029.dkr.ecr.us-east-1.amazonaws.com/tradingagents-backend:latest .
finch push 256773975029.dkr.ecr.us-east-1.amazonaws.com/tradingagents-backend:latest

# 3. Set basic-auth credentials in infra/cdk.context.json (gitignored)
#    {
#      "authUser": "<user>",
#      "authPass": "<pass>"
#    }

# 4. Deploy stacks in dependency order
cd infra
cdk deploy tradingagents-network
cdk deploy tradingagents-data
cdk deploy tradingagents-backend
cdk deploy tradingagents-frontend

# 5. Build frontend assets and ship to S3
cd ../web/frontend
npm ci
npm run build
aws s3 sync ./dist s3://tradingagents-frontend-256773975029-us-east-1/ \
  --delete --region us-east-1
aws cloudfront create-invalidation \
  --distribution-id <DistributionId from frontend outputs> --paths '/*'
```

Steps 1–2 must happen **before** step 4 of `tradingagents-backend`, otherwise the Fargate service can't pull `:latest`, the deploy circuit breaker trips, and the stack rolls back.

## Subsequent deploys

Frontend-only change:
```bash
cd web/frontend && npm run build
aws s3 sync ./dist s3://tradingagents-frontend-256773975029-us-east-1/ --delete --region us-east-1
aws cloudfront create-invalidation --distribution-id <id> --paths '/*'
```

Backend-only change (code, no infra):
```bash
finch build --platform linux/arm64 \
  -t 256773975029.dkr.ecr.us-east-1.amazonaws.com/tradingagents-backend:latest .
finch push 256773975029.dkr.ecr.us-east-1.amazonaws.com/tradingagents-backend:latest

# Force ECS to pull the new :latest
aws ecs update-service \
  --cluster tradingagents-cluster \
  --service <ServiceName from console> \
  --force-new-deployment \
  --region us-east-1
```

Infra change: edit `infra/lib/*.ts` then `cdk deploy <stack>`.

Rotate basic-auth password: edit `infra/cdk.context.json`, then `cdk deploy tradingagents-frontend`.

## Outputs you'll need

After `cdk deploy --all`:

| Stack | Output | Used for |
|---|---|---|
| `tradingagents-data` | `AnalysesTableName` | env on Fargate (auto-wired) |
| `tradingagents-data` | `ReportsBucketName` | env on Fargate (auto-wired) |
| `tradingagents-backend` | `AlbDnsName` | wired into `tradingagents-frontend` (auto) |
| `tradingagents-backend` | `EcrRepoUri` | docker push target |
| `tradingagents-frontend` | `DistributionDomain` | the public URL |
| `tradingagents-frontend` | `DistributionId` | `aws cloudfront create-invalidation` |
| `tradingagents-frontend` | `FrontendBucketName` | `aws s3 sync` target |

## Operational runbook

**Tail backend logs**
```bash
aws logs tail /tradingagents/backend --region us-east-1 --since 30m --follow
```

**Exec into the running task**
```bash
TASK=$(aws ecs list-tasks --cluster tradingagents-cluster --region us-east-1 --query 'taskArns[0]' --output text)
aws ecs execute-command --cluster tradingagents-cluster \
  --task "$TASK" --container backend --interactive --command /bin/bash --region us-east-1
```

**Check ALB target health**
```bash
TG=$(aws elbv2 describe-target-groups --region us-east-1 \
  --query 'TargetGroups[?contains(TargetGroupName, `Fargate`)].TargetGroupArn' --output text)
aws elbv2 describe-target-health --target-group-arn "$TG" --region us-east-1
```

**Check stopped task reasons (deploy debugging)**
```bash
aws ecs list-tasks --cluster tradingagents-cluster --region us-east-1 --desired-status STOPPED \
  --query 'taskArns[0:3]' --output text \
  | xargs -n1 -I{} aws ecs describe-tasks --cluster tradingagents-cluster --region us-east-1 \
      --tasks {} --query 'tasks[*].{stopped:stoppedReason}' --output json
```

**Force a CloudFront cache flush after frontend deploy**
```bash
aws cloudfront create-invalidation --distribution-id <id> --paths '/*'
```

## Region notes

The CDK app defaults to `us-west-2` (`bin/app.ts:13`) but the live deployment is in `us-east-1` because `CDK_DEFAULT_REGION` is set to `us-east-1` in the deployer's shell.

Bedrock note from `project_bedrock_region.md` memory: model invocation has historically targeted `us-west-2`. The Fargate task currently sets `AWS_REGION=us-east-1` (`backend-stack.ts:102`). If model calls fail with region/access errors, this is the first place to look — either:
1. Add an explicit `AWS_BEDROCK_REGION=us-west-2` env on the task and have the Bedrock client read it, or
2. Move the whole deployment to `us-west-2` (cleaner; one region for everything).

Bedrock IAM also only allows `global.*` and `us.*` model ID prefixes — `eu.*` is denied.

## Why 1-s TTL

CloudFront has two coupled rules that bit us during initial deploy:

1. **CDK SDK rule:** `Authorization` and `Accept-Encoding` may only appear in `CachePolicy.headerBehavior`, never in `OriginRequestPolicy.headerBehavior`. The CDK throws synth-time.
2. **CloudFront runtime rule:** when *all* TTLs are 0, CloudFront treats the cache policy as "caching disabled" and rejects `headerBehavior` allowLists at deploy time.

So we need `Authorization` in the cache policy header allowList, *and* a non-zero TTL. We use 1 second — short enough that SSE chunks (unique per connection) and POST responses (never cached anyway) effectively don't get cached, while satisfying both rules.

## Inventory of what's deployed

```
Region: us-east-1
Account: 256773975029

tradingagents-network
  └─ VPC, 2 NAT-routed private subnets, 2 public subnets
     + Gateway endpoints (S3, DynamoDB)

tradingagents-data
  ├─ DynamoDB:  tradingagents-analyses    (PITR, on-demand, 2 GSIs)
  └─ S3:        tradingagents-reports-256773975029-us-east-1

tradingagents-backend
  ├─ ECR:       tradingagents-backend     (out-of-band, RETAIN on stack delete)
  ├─ ECS:       tradingagents-cluster
  │   └─ Service (1 task, ARM64 Fargate, 2 vCPU/4 GB)
  ├─ ALB:       internet-facing, CF-only SG, sticky TA_STICKY
  ├─ Logs:      /tradingagents/backend    (30-day retention)
  └─ IAM:       tradingagents-fargate-exec, tradingagents-fargate-task

tradingagents-frontend
  ├─ S3:        tradingagents-frontend-256773975029-us-east-1
  ├─ CF Func:   tradingagents-basic-auth
  └─ CloudFront distribution  (E15KUS5CKG0QVV → d3pzl30wtwoc0w.cloudfront.net)
```

## Future work

- **Resilience:** today the Fargate task is `desiredCount=1`. Tab-close survives in-replica (worker decoupled from request lifetime), but task replacement loses in-progress analyses. Persist job state + event log to DynamoDB; SSE handler reads from a DDB stream and replays from `Last-Event-ID`. Effort ~M.
- **TLS to origin:** ALB-to-CloudFront is HTTPS, but ALB-to-Fargate is HTTP. Acceptable since traffic is intra-VPC, but worth revisiting once compliance asks.
- **Custom domain + ACM cert:** CloudFront alias + Route 53 record. Trivial when ready.
- **WAF:** add `AWSManagedRulesCommonRuleSet` in front of CloudFront. Cheap insurance.
- **Observability:** Container Insights v2 is on; no dashboards yet. Add CloudWatch dashboard + alarms for 5xx rate, target unhealthy, CPU/mem.
- **Multi-region Bedrock:** decide whether to consolidate (move stacks to `us-west-2`) or split (Bedrock client targets a different region). Documented above.
