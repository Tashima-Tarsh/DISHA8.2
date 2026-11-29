DISHA vCloud Mobile OS — eUICC / LPA Integration Interface Design
================================================================

Purpose
-------
Define the modular interface between the GrapheneOS Android framework and
authorized eUICC / Local Profile Assistant (LPA) implementations for carrier-
approved remote SIM provisioning on DISHA vCloud Mobile OS devices.

Scope
-----
- Native Android eUICC architecture (TelephonyManager, EuiccManager)
- Local Profile Assistant (LPA) API surface
- Remote SIM Provisioning (RSP) via GSMA RSP.2 / RSP.3 specifications
- OpenEUICC reference implementation evaluation
- Secure cloud execution environment integration (AWS Nitro Enclaves / CloudHSM)
- Modular interface design for carrier-approved provisioning technologies

Component Architecture
----------------------
+---------------------+      +---------------------+      +---------------------+
|   Android Framework |      |   DISHA eUICC HAL   |      |   Carrier LPA       |
|  (Telephony, SMS)   |<---->|   (EuiccManager HAL)|<---->|   (OpenEUICC /     |
+---------------------+      +---------------------+      |   proprietary LPA)  |
                                                        +---------------------+
                                                             |
                                                             v
                                                    +---------------------+
                                                    | AWS Nitro Enclave   |
                                                    | (Secure key storage)|
                                                    +---------------------+

Interface Contract
------------------
1. EuiccManager API (Android framework)
   - EuiccManager.downloadSubscription(activationCode, callback)
   - EuiccManager.switchToSubscription(subscriptionId, callback)
   - EuiccManager.deleteSubscription(subscriptionId, callback)
   - EuiccManager.getEuiccInfo(callback)
   - EuiccManager.getEuiccCertificates(callback)

2. DISHA eUICC HAL (device manager layer)
   - downloadProfile(activationCode: String): ProfileResult
   - switchProfile(profileId: String): ProfileResult
   - deleteProfile(profileId: String): ProfileResult
   - listProfiles(): List<ProfileInfo>
   - getEuiccInfo(): EuiccInfo
   - getCertificates(): CertificateChain

3. Carrier LPA Interface (modular plug-in)
   - loadProfile(activationCode): boolean
   - switchProfile(profileId): boolean
   - deleteProfile(profileId): boolean
   - getProfiles(): List<Profile>
   - authenticateCarrier(credentials): AuthResult

Security Properties
-------------------
- Protected subscriber credentials are NEVER extracted or stored in plaintext
- eSIM profiles are provisioned only through carrier-approved LPA implementations
- IMEI, EID, and ICCID are never manipulated or forged
- Secure Element integration preserves hardware-bound key storage
- AWS Nitro Enclaves provide isolated key storage for carrier authentication keys
- All provisioning actions are audited with immutable evidence ledger entries

Research Status
---------------
- OpenEUICC (https://openeuicc.com/) — reference implementation under evaluation
- LPAC implementations (https://gitea.angry.im/PeterCxy/OpenEUICC) — under review
- GSMA RSP specifications — reference for interface contract
- AWS Nitro Enclaves SDK — available for secure key storage integration

External Dependencies (External Approval Required)
--------------------------------------------------
- Carrier-approved LPA implementation (carrier-specific, proprietary)
- GSMA RSP compliance certification
- Indian telecom operator eSIM provisioning agreements (Airtel, Jio, Vi)
- TRAI / DoT regulatory approval for eSIM-based mobile connectivity

Research Log
------------
[2026-11-29] Initial interface design documented.
   - OpenEUICC identified as reference implementation candidate
   - AWS Nitro Enclaves identified for secure key storage
   - Carrier approval dependency flagged as external approval required
   - No eSIM profiles provisioned yet — laboratory simulation only
