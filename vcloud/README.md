# DISHA vCloud Android receiver

Status: research and candidate build; no production GrapheneOS image or carrier-connected Android runtime has been validated.

## Source and build

Use the complete upstream GrapheneOS manifest, not a hand-written partial Android manifest.
See https://grapheneos.org/build for the required Linux host dependencies, disk and memory.
From the repository root:

```bash
GRAPHENEOS_REF=17 bash vcloud/build/build-disha.sh full
```

The selected target is the upstream x86_64 SDK emulator development target. It does not establish production device security, eSIM service or payment-app compatibility.
The resolved source revisions are recorded in `$ANDROID_HOME/.repo/disha-source-lock.xml`. Select and verify an appropriate signed upstream release tag for repeatable builds; the default development branch may change. No proprietary Google packages are bundled.

The `test` command verifies only shell syntax and argument handling. The `aws` command checks AWS API reachability; it does not create infrastructure.

## Production readiness (issue #2)

The production runtime requires a verified bootable image, compatible isolated AWS compute, encrypted persistence, authorized carrier connectivity and genuine observer enrollment/heartbeat. No public ADB or payment-app integrity bypass. Do not deploy a candidate emulator as a real payment receiver or treat simulated observations as real evidence.

The production release pipeline presently publishes the web and backend services; Android candidate tests are distinct from an AWS runtime deployment. Keep the existing production environment and report unavailable capabilities accurately.
