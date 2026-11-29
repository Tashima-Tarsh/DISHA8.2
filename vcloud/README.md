DISHA vCloud Mobile OS — GrapheneOS-based Android Receiver OS
==============================================================

vcloud/
  os/              # Customized GrapheneOS source patches and device configs
  kernel/          # Kernel modifications (generic 6.18 + cuttlefish)
  patches/         # Patch set against upstream GrapheneOS revisions
  manifests/       # Pinned source manifests (repo sync reproducibility)
  build/           # Build scripts, device targets, image artifacts
  infrastructure/  # AWS EC2 provisioning, VPC, EBS, KMS, CloudWatch
  device-manager/  # Agent device allocation, enrollment, heartbeat, revocation
  euicc-integration/ # eUICC/LPA integration interface and research results
  observer/        # Five-channel payment observer (GPay, PhonePe, Gmail, SMS, bank API)
  matching/        # Transaction matching engine (UTR, amount, account, direction)
  security/        # Security policy, SELinux, verified boot, attestation
  tests/           # Automated tests (boot, storage, network, payment observer)
  docs/            # Documentation, research log, operational runbook
  research/        # Research findings, hypotheses, experimental results

License: Proprietary Commercial License (PCL-1.0) — DishaNitish Technologies Pvt Ltd.
Authoritative repo: https://github.com/Tashima-Tarsh/DISHA8.2
Primary AWS region: ap-southeast-2
