#!/usr/bin/env bash
# DISHA vCloud Mobile OS — Build Script
# GrapheneOS Android 17 build for ARM64 (cuttlefish emulator target)
# Target host: x86_64 Linux (Ubuntu 24.04 / Debian 12 / Arch)
# Region: ap-southeast-2
#
# Usage:
#   ./build-disha.sh init        # Initialize repo and sync sources
#   ./build-disha.sh build         # Build DISHA vCloud OS image
#   ./build-disha.sh clean         # Clean build output
#   ./build-disha.sh test          # Run automated tests
#   ./build-disha.sh aws           # Provision AWS build infrastructure

set -euo pipefail

# --- Configuration -----------------------------------------------------------
readonly BUILD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
readonly MANIFEST="${BUILD_DIR}/manifests/grapheneos-17-disha.xml"
readonly BUILD_TOP="${BUILD_DIR}/os"
readonly ANDROID_HOME="${HOME}/android/grapheneos-17"
readonly DEVICE_TARGET="sdk_phone64_x86_64"
readonly BUILD_VARIANT="userdebug"
readonly BUILD_JOBS="${BUILD_JOBS:-$(nproc)}"
readonly OFFICIAL_BUILD="${OFFICIAL_BUILD:-false}"

# --- Colored output ----------------------------------------------------------
red()   { printf '\033[31m%s\033[0m\n' "$*"; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }
yellow() { printf '\033[33m%s\033[0m\n' "$*"; }

# --- Prerequisites check -----------------------------------------------------
check_prereqs() {
  local missing=0

  command -v repo >/dev/null 2>&1 || { red "MISSING: repo (install: curl https://storage.googleapis.com/git-repo-downloads/repo)"; missing=1; }
  command -v git >/dev/null 2>&1 || { red "MISSING: git"; missing=1; }
  command -v python3 >/dev/null 2>&1 || { red "MISSING: python3"; missing=1; }
  command -v gpg >/dev/null 2>&1 || { red "MISSING: gnupg"; missing=1; }
  command -v node >/dev/null 2>&1 || { red "MISSING: node.js 24 LTS (needed for adevtool)"; missing=1; }
  command -v openssl >/dev/null 2>&1 || { red "MISSING: openssl"; missing=1; }
  command -v zip >/dev/null 2>&1 || { red "MISSING: zip"; missing=1; }
  command -v unzip >/dev/null 2>&1 || { red "MISSING: unzip"; missing=1; }
  command -v rsync >/dev/null 2>&1 || { red "MISSING: rsync"; missing=1; }

  [[ "$(uname -m)" == "x86_64" ]] || { red "ERROR: x86_64 host required (got $(uname -m))"; missing=1; }

  if [[ ${missing} -ne 0 ]]; then
    red "Install missing prerequisites and re-run."
    exit 1
  fi

  green "All prerequisites present."
}

# --- Repo init ---------------------------------------------------------------
repo_init() {
  mkdir -p "${ANDROID_HOME}"
  cd "${ANDROID_HOME}"
  if [[ ! -d .repo ]]; then
    green "Initializing repo manifest..."
    repo init -u https://github.com/GrapheneOS/platform_manifest.git -b 17 --manifest-name="${MANIFEST##*/}"
  else
    yellow "Repo already initialized. Use 'repo sync' to update."
  fi
}

# --- Repo sync ---------------------------------------------------------------
repo_sync() {
  cd "${ANDROID_HOME}"
  green "Syncing sources (this may take 10–60 minutes)..."
  repo sync -c -j"${BUILD_JOBS}" --force-sync --no-tags --no-clone-bundle
}

# --- Build -------------------------------------------------------------------
build() {
  cd "${ANDROID_HOME}"
  source build/envsetup.sh
  lunch "${DEVICE_TARGET}-${BUILD_VARIANT}"
  export OFFICIAL_BUILD="${OFFICIAL_BUILD}"

  green "Building DISHA vCloud OS (${BUILD_JOBS} jobs)..."
  m -j"${BUILD_JOBS}" target-files-package

  green "Build complete. Output in: ${ANDROID_HOME}/out"
}

# --- Clean -------------------------------------------------------------------
clean() {
  rm -rf "${ANDROID_HOME}/out"
  green "Build output cleaned."
}

# --- AWS infrastructure provision --------------------------------------------
aws_provision() {
  green "Provisioning AWS build infrastructure in ap-southeast-2..."
  # Creates: EC2 ARM64 instance, VPC, subnets, security group, EBS volume, KMS key
  # See infrastructure/ for Terraform/CDK definitions
  aws ec2 describe-regions --region-names ap-southeast-2 >/dev/null || {
    red "AWS CLI not configured. Run 'aws configure' first."
    exit 1
  }
  green "AWS reachable. See infrastructure/README.md for provisioning steps."
}

# --- Tests -------------------------------------------------------------------
run_tests() {
  green "Running DISHA vCloud OS automated tests..."
  python3 -m pytest "${BUILD_DIR}/tests/" -v || {
    red "Tests failed."
    exit 1
  }
  green "All tests passed."
}

# --- Main --------------------------------------------------------------------
main() {
  case "${1:-}" in
    init)   check_prereqs; repo_init ;;
    sync)   repo_sync ;;
    build)  check_prereqs; build ;;
    clean)  clean ;;
    test)   run_tests ;;
    aws)    aws_provision ;;
    full)   check_prereqs; repo_init; repo_sync; build ;;
    *)
      echo "Usage: $0 {init|sync|build|clean|test|aws|full}"
      echo ""
      echo "  init   - Initialize repo manifest"
      echo "  sync   - Sync sources (repo sync)"
      echo "  build  - Build DISHA vCloud OS image"
      echo "  clean  - Clean build output"
      echo "  test   - Run automated tests"
      echo "  aws    - Check AWS build infrastructure"
      echo "  full   - init + sync + build"
      exit 1
      ;;
  esac
}

main "$@"
