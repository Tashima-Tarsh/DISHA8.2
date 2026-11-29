# DISHA 8.2 — Production Architecture & Topology

**Document:** `docs/PRODUCTION_ARCHITECTURE.md`  
**System:** DISHA 8.2 Enterprise Payment Orchestration & Agentic Pay  
**Cloud Region:** AWS `ap-southeast-2` (Sydney)  
**Deployment Policy:** Single Environment: `PRODUCTION — PROD`. No Dev/UAT/Staging.  

---

## 1. Global Infrastructure Topology

The production infrastructure operates across two primary tiers:
1. **Cloudflare Edge Canopy:** Global Anycast DNS, SSL/TLS 1.3 termination, WAF managed rules, and DDoS protection for `*.disha8-2.thenitishkr.in`.
2. **AWS Sydney Infrastructure (`ap-southeast-2`):**
   - **Amazon CloudFront (`EU4MI1375P7CE`):** Edge distribution routing client requests to S3 frontend bucket `disha8-2-official-website-602322433189`.
   - **Amazon ECS (Fargate & EC2):** Containerized runtime hosting the FastAPI backend (`checkout.server:app`), n8n automation, and ReDroid Android 15 container.
   - **Amazon RDS (PostgreSQL 16):** Highly available relational storage for double-entry financial journals, tenant configurations, and cryptographic event logs.
   - **AWS Secrets Manager & KMS:** Envelope encryption for OAuth refresh tokens, IMAP credentials, and the master transaction reference key (`TR_KEY`).

---

## 2. Canonical Production URL Registry & Boundaries

| Service | Canonical URL | Hosting Layer | Tenant Boundary & Policy |
| :--- | :--- | :--- | :--- |
| **Official Website** | `https://disha8-2.thenitishkr.in/` | CloudFront + S3 | Public marketing & payment savings calculator. Never displays Super Admin. |
| **Super Admin Intelligence** | `https://superadmin.disha8-2.thenitishkr.in/` | CloudFront + S3 / ECS | Restricted platform owner gateway. Clerk RS256 role verification. |
| **Merchant Portal** | `https://merchant.disha8-2.thenitishkr.in/` | CloudFront + S3 / ECS | Tenant-isolated merchant workspace. Direct bank-to-bank settlement tracking. |
| **Agentic Pay Portal** | `https://agenticpay.disha8-2.thenitishkr.in/` | CloudFront + S3 / ECS | Autonomous worker orchestration center. |
| **Support Portal** | `https://support.disha8-2.thenitishkr.in/` | CloudFront + S3 | Documentation, compliance disclosure, and tenant support channels. |
| **Payment Checkout** | `https://checkout.disha8-2.thenitishkr.in/` | CloudFront + ECS API | Single-page responsive ₹1 live demonstration checkout. |
| **Transaction Receipt** | `https://receipt.disha8-2.thenitishkr.in/` | CloudFront + ECS API | Immutable cryptographic transaction receipt. |
| **Public API** | `https://api.disha8-2.thenitishkr.in/` | AWS ALB + ECS FastAPI | Authenticated and rate-limited REST endpoints. |
| **System Status** | `https://status.disha8-2.thenitishkr.in/` | CloudWatch Synthetics | Public uptime and infrastructure health telemetry. |

---

## 3. Zero-Host Independence Policy

All system components (ReDroid container, ADB daemon, IMAP polling worker, and API runtime) are fully cloud-hosted in AWS `ap-southeast-2`. There is zero operational dependency on:
- Local Windows host processes.
- Local Python virtual environments.
- Local physical USB or wireless ADB links.
- The owner's personal laptop or workstation remaining powered on.
