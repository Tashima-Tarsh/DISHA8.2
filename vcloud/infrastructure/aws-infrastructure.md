DISHA vCloud Mobile OS — AWS Infrastructure Design
==================================================

Region: ap-southeast-2 (Sydney, Australia)
Provider: AWS only (no other cloud providers)

Infrastructure Components
-------------------------
1. EC2 Instances (ARM64 Graviton or x86-64)
   - Purpose: Cloud Android runtime (QEMU/KVM or Waydroid)
   - Encrypted EBS volumes for persistent Android userdata
   - No public ADB access
   - Systems Manager for fleet operations
   - Nested virtualization verification required before selection

2. VPC Networking
   - Private VPC with public and private subnets
   - Internet Gateway for public subnet
   - NAT Gateway for private subnet outbound
   - Security groups restricting access to required ports only

3. Load Balancers (ALB)
   - Internet-facing ALB for backend API
   - Target groups for checkout, agentic, workflow services
   - Health checks on /healthz endpoint

4. RDS (PostgreSQL)
   - db.t4g.micro instance class
   - Single AZ (production decision)
   - TLS certificate verification enforced
   - CA certificate preserved at /opt/disha/rds-ca.pem

5. S3 Buckets
   - disha8-2-official-website (website hosting)
   - disha8-2-production-backupbucket (backups)
   - disha8-2-dev-uat-build-sourcebucket (build artifacts)

6. CloudFront
   - Distribution EU4MI1375P7CE
   - Origin: disha8-2-official-website S3 bucket
   - Custom domain: disha8-2.thenitishkr.in

7. CloudWatch
   - Alarms for Database CPU, Edge Error Rate, Edge Latency
   - Log groups for Android host agent
   - Metrics for Android boot, observer status, heartbeat

8. Secrets Management
   - AWS Secrets Manager or equivalent
   - No credentials committed to repository
   - OIDC-based AWS authentication via GitHub Actions

Deployment Constraints
----------------------
- AWS PROD is the persistent environment (no Dev, UAT, staging, Railway)
- AWS deployment authority belongs only to DISHA8.2 main
- All CI jobs must pass before publishing
- Release must use tested images and immutable digests
- Preserve runtime configuration and verify ECS task stability
- Never commit production credentials, payment contents, or signing keys
- No Railway, local-machine dependencies, or undocumented external infrastructure
