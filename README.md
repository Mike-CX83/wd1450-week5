# WD1450 Week 5 | Cloud Lab
Mike Hankins · Atlas School

Cloud Lab is a small React application with an Express API and three sample records in PostgreSQL. Refresh data calls the API again. If the database is unavailable, the page shows the connection error. The application uses the Week 5 starter routes.

## Architecture

The browser opens one HTTPS CloudFront address. Static requests go to the React build in S3. Requests under `/api/` go to the Docker container on EC2. The container queries RDS over verified TLS. Local development uses the same frontend and API with PostgreSQL in Docker Compose.

| Service | Purpose |
| --- | --- |
| S3 and CloudFront | S3 stores the static site. The bucket has website configuration, versioning, and CORS. CloudFront uses the regional S3 endpoint with signed origin requests so the bucket stays private. |
| EC2 and Docker | Ubuntu 20.04 runs the Express container on port 8080. Docker starts on boot. The local frontend image runs on port 3000. |
| RDS | PostgreSQL runs in private subnets spanning two availability zones. The app pool allows five connections per process. |
| GitHub Actions | Builds both images, verifies the local stack, publishes the frontend and releases the backend to EC2. |
| CloudWatch and SNS | Application logs, request metrics, host metrics, database monitoring, alarms and deployment failure notifications. |

## Run on your computer

Install Docker with Compose, then run these commands from the project root.

```bash
export LOCAL_DB_PASSWORD="$(openssl rand -hex 24)"
docker compose up --build -d --wait
curl -fsS http://localhost:3000/api/data
```

Open [the local app](http://localhost:3000). The browser should show “Hello from the backend!”, “Connected”, and three PostgreSQL records. To stop the local app, run `docker compose down`.

## Deploy from Mike’s Mac

Extract the complete project ZIP if needed, then open Terminal in the project folder and run:

```bash
bash ./Deploy_Week5.command
```

The launcher uses the `mike-atlas` AWS profile in Ohio and the `Mike-CX83` GitHub login. It installs missing tools through Homebrew, publishes the public repository, provisions the stack, seeds PostgreSQL and waits for the specific Actions deployment to finish. AWS may charge for resources while they are running. Browser sign-in and the macOS installer may need your input. On success it prints the repository, live site and workflow links and saves both PNG screenshots under `evidence/`.

If interrupted, run the same command on the same Mac. The launcher keeps its Pulumi state, stack passphrase, SSH deployment key and workflow ID in `~/.local/share/wd1450-week5/`. Keep that directory private and backed up. If it detects Week 5 resources owned by a different stack, resume the deployment on the computer holding that stack. For manual inspection of the launcher's stack, run `export PULUMI_BACKEND_URL="file://$HOME/.local/share/wd1450-week5/pulumi-state" PULUMI_CONFIG_PASSPHRASE_FILE="$HOME/.local/share/wd1450-week5/passphrase"` before using Pulumi in `infra/`.

## Provision AWS

Use Pulumi 3, Python 3.10+, AWS CLI v2, the Session Manager plugin, GitHub CLI, OpenSSH, jq, and PostgreSQL client 15 or newer. Select the Ohio Region in AWS Settings → View all projects → Overview → Additional Info → Region. The stack checks the project ID and Region before creating resources. EC2, public IPv4, RDS, storage, CloudWatch and other resources may incur charges while provisioned.

1. Authenticate and confirm the project. Check your plan in AWS Settings → Billing.
2. Create a dedicated deployment SSH key outside the repository. Keep the operator private key in the operator environment and supply its public half to Pulumi. Actions generates its own temporary key for each run.
3. Select a Pulumi state backend. The example below uses your local encrypted stack with a passphrase stored separately. Retain its state and passphrase for future updates or teardown.

```bash
export AWS_PROFILE=mike-atlas AWS_REGION=us-east-2
aws sts get-caller-identity --profile mike-atlas
aws freetier get-account-plan-state --profile mike-atlas --region us-east-1
ssh-keygen -t ed25519 -f ~/.ssh/wd1450-week5 -C wd1450-week5
cd infra
pulumi login --local
pulumi stack init dev
pulumi config set aws:profile mike-atlas
pulumi config set aws:region us-east-2
pulumi config set repository Mike-CX83/wd1450-week5
pulumi config set repositoryOwnerId 216079163
pulumi config set repositoryId 1492967337
pulumi config set sshPublicKey "$(cat ~/.ssh/wd1450-week5.pub)"
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

If the project has an existing GitHub OIDC provider, set `oidcProviderArn` to its ARN before creating the stack. For email alerts set `alertEmail` to the intended recipient and confirm the SNS subscription. Preview changes before applying.

```bash
pulumi preview
pulumi up
pulumi stack output site
cd ..
scripts/seed-db.sh
```

The seed script opens an SSM tunnel, verifies the RDS certificate, creates the sample records, and grants a separate runtime login SELECT permission on the sample table. It is safe to run again. EC2 needs to register with Systems Manager before the tunnel is available.

## Configure GitHub Actions

In the repo’s **Settings → Secrets and variables → Actions**, set the following. Obtain stack outputs from the `infra` directory. The provisioner role and runtime database administrator credentials belong outside GitHub.

| Type | GitHub name | Value |
| --- | --- | --- |
| Secret | DEPLOY_ROLE_ARN | Pulumi output `role` |
| Secret | SSH_KNOWN_HOSTS | The EC2 instance ID, a space, and the verified SSH public host key |
| Variable | INSTANCE_ID | Output `instance` |
| Variable | SITE_BUCKET | Output `bucket` |
| Variable | CLOUDFRONT_ID | Output `distribution` |
| Variable | SITE_URL | Output `site` (no trailing slash) |
| Variable | ALERT_TOPIC | Output `alerts` |
| Variable | DEPLOY_ENABLED | `true` after seeding RDS and configuring Actions |

To obtain the host key through the authenticated operator session, run `aws ssm start-session --target INSTANCE_ID --profile mike-atlas --region us-east-2`. Inside the session, run `cat /etc/ssh/ssh_host_ed25519_key.pub`. Use the instance ID instead of an IP as the hostname in SSH_KNOWN_HOSTS. Replace the pin if Pulumi replaces the host.

Push to main or run **Actions → Week 5 build and deploy → Run workflow**. Pull requests only run the build and tests. The workflow authenticates to AWS with GitHub OIDC and short-lived credentials, transfers the tested Docker image through SSH over SSM, checks the database query, uploads content-hashed assets, and publishes the index last. It waits for CloudFront invalidation before checking the public site and database endpoint. On a failed release check it restores the previous container and index. On an initial failed release it removes the newly published entry points. Earlier content-hashed assets stay available for rollback.

## Security and monitoring

* The EC2 security group accepts port 8080 only from CloudFront origin-facing addresses. The application checks a per-stack secret origin header. SSH uses Session Manager with host key verification and no public port 22.
* The viewer connection uses HTTPS. The CloudFront to EC2 origin hop uses HTTP in this assignment configuration. Use a trusted origin certificate and an HTTPS-only origin before using sensitive data.
* RDS has no public endpoint access or internet route. Its security group admits PostgreSQL only from the backend security group. The database and instance volumes are encrypted.
* The EC2 instance profile reads two named SecureString parameters, writes to the application log group and host metric namespace, and registers with Session Manager. RDS manages the administrator credential in Secrets Manager. Files containing runtime credentials are root-readable only.
* The deploy role trusts the named repo on main. It has access to the site bucket, one CloudFront distribution, the instance’s SSH session document, and the alert topic. The runner authorizes its temporary SSH key using EC2 Instance Connect on this instance for the ubuntu user. Protect main and access to Actions secrets.
* CloudWatch Logs stores API request status and latency, plus frontend load success or failure events, for 14 days. RDS exports PostgreSQL logs. In **Metrics → WD1450/Week5**, graph the sum of Requests for throughput and average or p95 Latency for response time.
* Alarms cover 5% API errors, EC2 status check failures, CPU at 80%, memory and disk at 85%, RDS CPU at 80%, and 20 database connections. Failed pipelines publish a separate SNS notification. A private SQS queue retains alerts for seven days. Its URL is available with `pulumi stack output alertInbox`. Email delivery requires a confirmed subscription.

## Verification and screenshots

1. Open the URL from `pulumi stack output site`. Refresh the data and confirm the three rows. Open `/api/health`, `/api/message`, and `/api/data` on the same hostname.
2. In the Actions run summary, download **Week5-local-screenshot** and **Week5-hosted-screenshot**. Chrome captures each after the rendered page confirms connectivity and seeded PostgreSQL data. The hosted screenshot becomes available after a successful deployment.
3. Open the RDS instance and confirm **Publicly accessible = No**. Confirm the database security group references the API group and that the API group has no port 22 ingress. An anonymous direct read of the S3 index should return AccessDenied. The same index through CloudFront should return HTTP 200.
4. Refresh the site several times, then inspect the runtime log group and metric graphs. To test SNS delivery without disrupting the app, select a coursework alarm and use the operator CLI command below with its actual alarm name. Confirm alarm history and notification receipt. CloudWatch reevaluates the alarm on its next metric interval. This checks notification wiring. Check metric datapoints separately to verify collection.

```bash
aws cloudwatch set-alarm-state --alarm-name 'YOUR_STACK_ALARM_NAME' --state-value ALARM \
  --state-reason 'WD1450 controlled notification test' --profile mike-atlas --region us-east-2
```

The site URL, workflow run and screenshots are generated by the deployed stack. This repository contains source and deployment instructions. Keep the stack running until grading is finished if the reviewer needs the live URL. For cleanup, empty all versions and delete markers in the dedicated site bucket, then review `pulumi destroy` from the correct stack. The coursework configuration skips the final RDS snapshot.
