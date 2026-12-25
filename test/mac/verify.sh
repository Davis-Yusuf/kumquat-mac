#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Independent check of the installed app: every pair in README.md's "What converts to what", with the output's content.
# Inputs are made and outputs judged with macOS's and other standard tools. Needs /Applications/Kumquat.app and LibreOffice.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
export HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_CLEANUP=1
for pair in ffmpeg:ffmpeg sevenzip:7zz webp:cwebp libavif:avifenc; do
  command -v "${pair#*:}" >/dev/null || brew install --quiet "${pair%:*}"
done
WORK=$(mktemp -d "${TMPDIR:-/tmp}/kq-verify.XXXXXX")
swiftc -suppress-warnings -O "$HERE/verify/probe.swift" -o "$WORK/probe"
exec python3 -I "$HERE/verify/run.py" "$HERE/../.." "$WORK"
