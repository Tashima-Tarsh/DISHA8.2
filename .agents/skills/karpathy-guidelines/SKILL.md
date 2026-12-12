---
name: karpathy-guidelines
description: Use for scoped implementation, debugging and review when a minimal change needs an observable acceptance test.
---

# Engineering discipline

Adapted from the approach described in [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills/tree/2c606141936f1eeef17fa3043a72095b4765b9c2). No plugin or executable dependency.

1. Write one sentence about the user-visible outcome and how to falsify it. Read the closest applicable instructions. Resolve uncertainty from the repository before asking about consequential choices.
2. Trace the shortest path from input to observed failure. Select the simplest change that addresses the cause. State material assumptions.
3. Preserve unrelated edits, public contracts and conventions. Avoid speculative abstractions, formatting churn and unrelated dependency changes.
4. Reproduce the failing behavior when feasible. Make one change and rerun the same check plus a nearby regression test. Inspect the diff. Record failures and distinguish local evidence from live behavior.
