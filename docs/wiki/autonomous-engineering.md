# Bounded engineering setup

Tracked in #109. Shared project skills live under .agents/skills. Kilo loads the project configuration from .kilo/kilo.jsonc. Codex uses .codex/agents and the trusted project configuration. Use the existing workspace. No global approval override is required. Inspect the resolved permissions before unattended work. Shell approvals and platform policies still apply.

## Source review

- [Guideline revision](https://github.com/multica-ai/andrej-karpathy-skills/tree/2c606141936f1eeef17fa3043a72095b4765b9c2) supplies Markdown guidance and plugin metadata. This adaptation keeps small diffs and testable outcomes. Resolve ordinary ambiguity from project evidence.
- [Experiment revision](https://github.com/karpathy/autoresearch/tree/228791fb499afffb54b46200aca536f79142f117) targets language modeling with PyTorch 2.9.1, CUDA 12.8, tokenizers, external corpora and runtime kernels. No upstream executable, notebook, package, perpetual loop or Git reset is installed.

## Handoff

Keep payment verification fail-closed. Use approved nonproduction identities only for development. Never load cricket state, customer data, payment credentials or production secrets into experiments. Follow the release and component constraints in this repository. Recheck CI before any explicitly authorized release.

Use the AWS SDK default provider chain on the authorized worker. Verify caller and target before actions. A browser session cannot stand in for worker credentials. Never commit a profile, temporary token or access key. Check the same role and resource again after renewal before claiming rotation.

For an isolated Kilo JSONL benchmark, use identical inputs before and after and run `python .agents/skills/disha-execution/measure.py before.jsonl after.jsonl --expected "expected reply"`. Measure process duration externally. Event time omits startup. A repeated input is a review signal, not proof of waste. Do not publish the raw streams.
