#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Tries to break the installed Mac app (/Applications/Kumquat.app). The cases are in test/mac/edge/.
# Prints one line per case (ok / FAIL / NOTE) and totals; exits 1 on any FAIL. Replaces nothing but moves LibreOffice and
# rewrites the Quick Actions while it runs, so it is meant for a throwaway Mac (.github/workflows/edge.yml).
#   test/mac/edge.sh [section ...]
export PYTHONDONTWRITEBYTECODE=1
exec python3 "$(cd "$(dirname "$0")" && pwd)/edge/run.py" "$@"
