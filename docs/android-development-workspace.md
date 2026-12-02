# Android development workspace

The existing isolated EC2 development host runs ReDroid Android 15. Host-level checks verified boot, launcher and Settings, actual PNG capture, and data persistence after a container restart. A host-level result is not proof of portal connectivity.

This draft retains the current main branch merchant/payment and Super Admin changes. It removes the obsolete emulator-template changes and unnecessary MobileRun adapter introduced by the older draft. The phone preview uses tenant-scoped status and fresh authenticated screen retrieval; there is no synthetic device, fabricated certification, credential input, or financial-app automation.

No production runtime binding or permissions are granted by this PR. A separately authorized development device and authenticated transport must be configured and tested before any live screen is advertised. The development host remains private. Production bank accounts, payment evidence and checkout behavior are unchanged.

Validation still required: current-head CI, authenticated development screen retrieval, tenant isolation, and review of the deployment binding. Do not mark the workspace production-ready on the basis of host boot alone.
