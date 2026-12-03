# Isolated upstream startup smoke

The upstream image startup test validates Paperclip and OpenClaw in ephemeral GitHub-hosted runners using vendor-published containers. It is intentionally separate from production deployment. No repository checkout, cloud credentials, model credentials, mounted host directory, Docker socket, published port, registered agent or customer data is provided to the containers. Network is disabled at runtime. The only request is a loopback health check. Containers are removed after the test.

A green smoke test proves only that the observed image starts and responds inside its own isolated container. It does not prove DISHA integration, agent execution, production availability or payment verification. Mutable upstream tags are used for this exploratory test and their resolved image digests are printed for review. Production artifact approval requires separately reviewed immutable images.

Paperclip health contract: https://github.com/paperclipai/paperclip-docs/blob/main/docs/reference/api/overview.md
OpenClaw health contract: https://docs.openclaw.ai/gateway/health
OpenClaw container documentation: https://docs.openclaw.ai/install/docker

Hermes Agent, Agency Agents, MobileRun and Open-AutoGLM are outside this startup test. No activation flags, payment paths, credentials, production networking or database records are changed.
