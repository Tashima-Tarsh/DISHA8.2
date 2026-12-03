# Isolated upstream startup smoke

The test runs in the dedicated `disha82-pr76-upstream-smoke` AWS CodeBuild project in `ap-southeast-2`. The project has no production VPC attachment, data access or deployment role. Its service role can write only to its own CloudWatch log streams. The CodeBuild host pulls the digest-pinned images from GHCR. The containers have no network, published port, host bind mount, model credentials, customer data or Docker socket. Each receives a bounded CPU, memory and PID budget. The only application request is a loopback health check, and test containers are removed on exit.

Paperclip's vendor entrypoint initially starts as root and failed while switching to the `node` account with all Linux capabilities dropped. CodeBuild now builds a thin test image from the pinned vendor image with `USER node` and provides a bounded, temporary data mount owned by that UID. Paperclip uses its own embedded PostgreSQL and two fresh, run-local application signing secrets. OpenClaw starts in local gateway mode with an ephemeral, unshared token and binds only to loopback.

`ops/upstream-runtime-smoke.sh` defines the digests and checks. Its `--check-config` mode is used by GitHub Actions to check the pins without running Docker or obtaining AWS credentials. The AWS build separately verifies Paperclip `/api/health` and OpenClaw `/healthz`. These tests cover upstream liveness in isolation. Production connectivity, agent execution and financial verification require separate evidence.

Paperclip health contract: https://github.com/paperclipai/paperclip-docs/blob/main/docs/reference/api/overview.md
OpenClaw health contract: https://docs.openclaw.ai/gateway/health
OpenClaw container documentation: https://docs.openclaw.ai/install/docker

Hermes Agent, Agency Agents, MobileRun and Open-AutoGLM are outside this startup test. No activation flags, payment paths, credentials, production networking or database records are changed.
