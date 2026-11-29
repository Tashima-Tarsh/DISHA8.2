# DISHA 8.2 — Production Rollback & Disaster Recovery Plan

**Document:** `docs/ROLLBACK_PLAN.md`  
**System:** DISHA 8.2 Enterprise Payment Orchestration & Agentic Pay  
**Target Environment:** PRODUCTION (AWS `ap-southeast-2`)  

---

## 1. Rollback Triggers

A production rollback is immediately initiated if any of the following conditions occur:
1. Critical payment initiation failure on `https://checkout.disha8-2.thenitishkr.in/` (HTTP 5xx error rate $>1\%$).
2. Database migration corruption or connection pool exhaustion on Amazon RDS Sydney.
3. Persistent TLS handshake rejection or DNS routing resolution failure across canonical subdomains.
4. Total loss of ReDroid ADB connectivity lasting $>10$ minutes without self-recovery.

---

## 2. Emergency Rollback Procedures

### Frontend Rollback (S3 / CloudFront)
CloudFront distribution `EU4MI1375P7CE` points to versioned assets in bucket `disha8-2-official-website-602322433189`.
To revert immediately to the previous stable release:
```bash
# 1. Download previous release artifact
aws s3 sync s3://disha8-2-official-website-602322433189/backups/latest-stable/ s3://disha8-2-official-website-602322433189/ --delete

# 2. Invalidate CloudFront edge cache
aws cloudfront create-invalidation --distribution-id EU4MI1375P7CE --paths "/*"
```

### Backend Rollback (Amazon ECS Fargate)
The ECS service maintains rolling deployment task definitions:
```bash
# Update ECS service to the previous task definition revision
aws ecs update-service \
  --cluster disha8-2-production \
  --service checkout-api \
  --task-definition checkout-api:<previous-revision> \
  --region ap-southeast-2
```

---

## 3. Database Integrity & Ledger Protection

- Continuous automated snapshots are retained in AWS RDS Sydney with a 35-day retention window.
- The financial ledger (`ap_settlement_states` and `ap_orders`) utilizes append-only journal entries; rolling back application code will never delete or alter already settled transaction records.
