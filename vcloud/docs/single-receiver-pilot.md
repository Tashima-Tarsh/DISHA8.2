# One-device production receiver pilot (#2)

Scope: one Android receiver, one authorized Indian eSIM subscription, one authorized receiving VPA initially, one linked worker. No new persistent environment. Existing fleet capacity stays unchanged. Additional subscriptions or hosts require a separate decision.

## Implemented integration

The Android candidate's Receiver / eSIM Setup screen checks native eUICC availability (API 28+), opens the system profile-management screen, uses existing key-backed device pairing, and links to UPI registration. It never substitutes a physical SIM READY state for eSIM activation. It does not request activation secrets or claim a carrier connection from a capability check.

## Compute selection for a cloud build/runtime candidate

AWS ap-southeast-2 offers m8i.2xlarge (8 vCPU, 32 GiB) and m8i.4xlarge (16 vCPU, 64 GiB), verified through EC2 instance type and offering APIs. AWS documents nested KVM on supported M8i instances: https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/amazon-ec2-nested-virtualization.html . Start with one appropriately sized encrypted host only after explicit procurement approval and verify actual nested virtualization availability, /dev/kvm, disk capacity and boot. A cloud compute instance is not an eUICC or a carrier radio. No purchases or launches have been made.

## Activation and acceptance

1. Build and boot the actual image; record source lock, image digest, security state and runtime.
2. Connect a supported carrier-approved eUICC and network service; if unavailable, stop carrier acceptance rather than spoofing device features.
3. Use the system eSIM management UI for the owner's carrier activation; verify genuine service and authorized SMS.
4. Install the official supported Google Play components and permitted receiver apps; test real compatibility.
5. Enroll the device from Super Admin using the one-time pairing code and device key; register one receiving VPA.
6. Authorize the bank credit email observer independently, then exercise a real owner-authorized INR 1 payment using QR and Copy UPI ID.
7. Confirm unique matching, immediate first-valid-source callback, browser update, receipt, duplicate protection and later reconciliation. No evidence within 120 seconds means pending, not paid.

Status: source implementation pending CI/APK build and actual device acceptance. Cloud Android image, carrier activation, observer runtime and payment acceptance remain unverified. No claim of certification or live connectivity.

References: https://developer.android.com/reference/android/telephony/euicc/EuiccManager ; https://grapheneos.org/usage#esim-support ; https://grapheneos.org/faq#supported-devices .
