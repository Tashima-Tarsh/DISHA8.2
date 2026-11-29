#!/usr/bin/env bash
# GrapheneOS emulator candidate only. Not a certified payment device.
set -euo pipefail

readonly BUILD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
readonly ANDROID_HOME="${ANDROID_HOME:-$HOME/android/grapheneos-17}"
readonly GRAPHENEOS_REF="${GRAPHENEOS_REF:-17}"
readonly BUILD_JOBS="${BUILD_JOBS:-$(nproc)}"
readonly TARGET="sdk_phone64_x86_64-cur-userdebug"

check_prereqs() {
  local tool
  for tool in repo git python3 gpg openssl zip unzip rsync; do
    command -v "$tool" >/dev/null || { echo "Missing required tool: $tool" >&2; return 1; }
  done
  [[ "$(uname -m)" == x86_64 ]] || { echo "An x86_64 Linux build host is required" >&2; return 1; }
}

repo_init() {
  check_prereqs
  mkdir -p "$ANDROID_HOME"
  cd "$ANDROID_HOME"
  repo init -u https://github.com/GrapheneOS/platform_manifest.git -b "$GRAPHENEOS_REF"
}

repo_sync() {
  cd "$ANDROID_HOME"
  test -d .repo/manifests
  repo sync -j"$BUILD_JOBS"
  repo manifest -r -o "$ANDROID_HOME/.repo/disha-source-lock.xml"
}

build() {
  cd "$ANDROID_HOME"
  test -s .repo/disha-source-lock.xml
  test -f build/envsetup.sh
  # Upstream Android shell functions may access unset variables.
  set +u
  source build/envsetup.sh
  lunch "$TARGET"
  export OFFICIAL_BUILD=false
  m -j"$BUILD_JOBS"
  set -u
  test -s "${ANDROID_PRODUCT_OUT:?Android build output not set}/system.img"
  printf 'Candidate system image: %s/system.img\n' "$ANDROID_PRODUCT_OUT"
  printf 'Resolved source manifest: %s/.repo/disha-source-lock.xml\n' "$ANDROID_HOME"
  echo 'Boot, device security and real carrier/application compatibility have NOT been validated.'
}

usage() {
  echo "Usage: $0 {init|sync|build|full|test|aws|clean}"
}

test_entrypoint() {
  # Lightweight shell validation only, never an Android boot or payment test.
  bash -n "${BASH_SOURCE[0]}"
  bash "${BASH_SOURCE[0]}" --help >/dev/null
  if bash "${BASH_SOURCE[0]}" invalid-command >/dev/null 2>&1; then
    echo "Unexpected success for invalid command" >&2
    return 1
  fi
  echo "Build entrypoint syntax and argument validation passed."
}

case "${1:-}" in
  init) repo_init ;;
  sync) repo_sync ;;
  build) check_prereqs; build ;;
  full) repo_init; repo_sync; build ;;
  clean) echo "For safety, remove the verified Android output directory manually." >&2; exit 1 ;;
  aws) aws ec2 describe-regions --region-names ap-southeast-2 >/dev/null; echo "AWS API reachable; no infrastructure provisioned." ;;
  test) test_entrypoint ;;
  -h|--help) usage ;;
  *) usage >&2; exit 2 ;;
esac
