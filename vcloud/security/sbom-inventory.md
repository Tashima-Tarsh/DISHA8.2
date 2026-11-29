DISHA vCloud Mobile OS — SBOM Inventory
=======================================

Purpose
-------
Software Bill of Materials inventory for DISHA vCloud Mobile OS components.
Supports supply chain risk analysis, license compliance, and vulnerability tracking.

Format: CycloneDX 1.5 / SPDX 2.3

Components
----------

1. GrapheneOS Platform (Android 17)
   - Version: android-17.0.0_r1
   - Source: https://android.googlesource.com/
   - License: Apache 2.0 (with GPL components for kernel)
   - SHA-256: <to be populated after repo sync>
   - Components: framework, core, vold, NetworkStack, Wifi, Bluetooth, Telephony

2. GrapheneOS platform_manifest
   - Version: branch "17"
   - Source: https://github.com/GrapheneOS/platform_manifest
   - License: Apache 2.0
   - SHA-256: <to be populated after repo init>

3. device_google_cuttlefish (emulator target)
   - Version: branch "17"
   - Source: https://github.com/GrapheneOS/device_google_cuttlefish
   - License: Apache 2.0
   - SHA-256: <to be populated after repo sync>

4. kernel_manifest-6.18
   - Version: branch "17"
   - Source: https://github.com/GrapheneOS/kernel_manifest-6.18
   - License: GPL-2.0 (kernel)
   - SHA-256: <to be populated after repo sync>

5. OpenEUICC (eUICC reference implementation)
   - Version: under evaluation
   - Source: https://openeuicc.com/
   - License: Apache 2.0 / GPL
   - SHA-256: <not yet evaluated>
   - Status: research only, not integrated

6. AWS SDK for JavaScript v3
   - Version: latest (2026)
   - Source: https://github.com/aws/aws-sdk-js-v3
   - License: Apache 2.0
   - SHA-256: <to be populated at install>

7. Python 3.11+
   - Version: 3.11.x
   - Source: https://python.org/
   - License: PSF
   - SHA-256: <to be populated at install>

8. Node.js 24 LTS
   - Version: 24.x
   - Source: https://nodejs.org/
   - License: MIT / OpenSSL
   - SHA-256: <to be populated at install>

Supply Chain Risk Status
------------------------
[2026-11-29] SBOM inventory initialized.
   - GrapheneOS components identified with sources
   - OpenEUICC under evaluation (not yet integrated)
   - AWS SDK and runtime dependencies identified
   - License inventory pending
   - Vulnerability scanning pending
