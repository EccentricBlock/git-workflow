#!/usr/bin/env bash
# Standard-library Python runtime; optional apt installs are explicitly requested.
set -euo pipefail
mode="${1:---check}"
if [[ $# -gt 1 ]]; then
  echo 'Usage: bash scripts/install.sh [--check|--check-local|--install-system]' >&2
  exit 2
fi
case "$mode" in
  --help) echo 'Usage: bash scripts/install.sh [--check|--check-local|--install-system]'; exit 0 ;;
  --check|--check-local) ;;
  --install-system)
    if [[ ! -r /etc/os-release ]]; then echo 'Cannot identify Linux distribution.' >&2; exit 2; fi
    # Administrator-owned OS metadata, not repository-controlled input.
    . /etc/os-release
    case "${ID:-}" in debian|ubuntu) ;; *) echo 'Automatic installation supports Debian/Ubuntu only.' >&2; exit 2 ;; esac
    if ! command -v apt-get >/dev/null 2>&1; then echo 'apt-get missing.' >&2; exit 2; fi
    elevate=()
    if [[ $EUID -ne 0 ]]; then
      if ! command -v sudo >/dev/null 2>&1; then echo 'Run as an authorized administrator or install packages manually.' >&2; exit 2; fi
      elevate=(sudo)
    fi
    "${elevate[@]}" apt-get update
    "${elevate[@]}" apt-get install -y python3 git glab jq
    ;;
  *) echo 'Usage: bash scripts/install.sh [--check|--check-local|--install-system]' >&2; exit 2 ;;
esac
missing=0
if ! command -v python3 >/dev/null 2>&1; then
  echo 'Missing Python 3.12+.' >&2; missing=1
elif ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,12) and sys.platform.startswith("linux") else 2)'; then
  echo 'Linux and Python 3.12+ required; use an approved supported runtime.' >&2; missing=1
else
  python3 --version
fi
dependencies=(git glab jq)
if [[ "$mode" == --check-local ]]; then dependencies=(git); fi
for tool in "${dependencies[@]}"; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "Missing dependency: $tool. See references/environment.md." >&2; missing=1
  else
    "$tool" --version
  fi
done
if [[ $missing -ne 0 ]]; then exit 2; fi
if [[ "$mode" == --check-local ]]; then
  echo 'Local Git runtime dependencies found. Verify required Git capabilities for this repository.'
else
  echo 'Runtime dependencies found. Authentication and server capabilities still require verification.'
fi
