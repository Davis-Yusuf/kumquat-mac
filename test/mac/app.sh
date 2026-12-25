#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Checks the built Mac app as a user gets it: installed from the disk image, started from the command line, from Finder's
# Quick Actions and through "Open With". Needs a Mac with a logged-in desktop; it replaces /Applications/Kumquat.app.
#   test/mac/app.sh dist/Kumquat-<version>-mac-arm64.dmg OUTPUT_DIR
set -u
DMG=$1; OUT=$2; mkdir -p "$OUT"
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
APP=/Applications/Kumquat.app; BIN=$APP/Contents/MacOS/Kumquat
W=$HOME/Desktop/kumquat-check; rm -rf "$W"; mkdir -p "$W/out"
FAILED=0
ok() { echo "  ok   $1"; }
no() { echo "  FAIL $1"; FAILED=1; }
check() { local what=$1; shift; if "$@" >"$OUT/last.log" 2>&1; then ok "$what"; else no "$what"; tail -5 "$OUT/last.log"; fi; }
wait_for() { for _ in $(seq 60); do [ -s "$1" ] && return 0; sleep 0.5; done; return 1; }
running() { pgrep -f "^$BIN( |$)" | wc -l | tr -d ' '; }

hdiutil attach -nobrowse -quiet -mountpoint /tmp/kq-dmg "$DMG" || exit 1
check 'the disk image has an Applications link' test -L /tmp/kq-dmg/Applications
rm -rf "$APP"; ditto /tmp/kq-dmg/Kumquat.app "$APP"; hdiutil detach -quiet /tmp/kq-dmg
check 'the signature is valid' codesign --verify --deep --strict "$APP"
codesign -dv "$APP" 2>&1 | grep -E 'Signature|Identifier'
du -sh "$APP"

check '--version' "$BIN" --version
"$BIN" --engines | tee "$OUT/engines.json"
check 'every converter is found' node -e 'const e=JSON.parse(require("fs").readFileSync(process.argv[1]));process.exit(Object.keys(e).length>=8&&Object.values(e).every(Boolean)?0:1)' "$OUT/engines.json"

printf '# Title\n\nKumquat converts **files**.\n\n- one\n- two\n' > "$W/my note's \$file.md"
cp "$W/my note's \$file.md" "$W/two.md"; cp "$ROOT/assets/icon.png" "$W/pic.png"
convert() { local to=$1; shift; "$BIN" --headless --to="$to" --out-dir="$W/out" "$@"; }
check 'md to pdf' convert pdf "$W/two.md"
check 'md to docx' convert docx "$W/two.md"
check 'pdf to docx' convert docx "$W/out/two.pdf"
check 'docx to odt (LibreOffice)' convert odt "$W/out/two.docx"
check 'png to heic' convert heic "$W/pic.png"
check 'png to 7z is refused' bash -c '! "$0" --headless --to=7z "$1"' "$BIN" "$W/pic.png"
ls "$W/out"

check '--install-menu' "$BIN" --install-menu
S="$HOME/Library/Services"
ls "$S" | wc -l
lint() { for f in "$S"/*.workflow/Contents/*; do plutil -lint -s "$f" || return 1; done; }
check 'the Quick Actions are valid property lists' lint
sleep 3
/System/Library/CoreServices/pbs -dump_pboard > "$OUT/pbs.txt" 2>&1
check 'macOS knows the Quick Actions' grep -q 'Convert to PDF with Kumquat' "$OUT/pbs.txt"

check 'the Convert to PDF action runs' automator -i "$W/my note's \$file.md" "$S/Convert to PDF.workflow"
check 'and writes the PDF' wait_for "$W/my note's \$file.pdf"
sleep 2; screencapture -x "$OUT/action.png" || true
check 'a second action runs' automator -i "$W/pic.png" "$S/Convert to JPG.workflow"
check 'and the open window converts it' wait_for "$W/pic.jpg"
sleep 2
[ "$(running)" = 1 ] && ok 'one Kumquat is running' || no "$(running) Kumquats are running"
open -a "$APP" "$W/two.md" "$W/pic.png"; sleep 4; screencapture -x "$OUT/open-with.png" || true
check 'it quits when asked' osascript -e 'tell application "Kumquat" to quit'
sleep 4
[ "$(running)" = 0 ] && ok 'nothing is left running' || no 'Kumquat is still running'
open -a "$APP" "$W/two.md" "$W/pic.png"; sleep 6; screencapture -x "$OUT/cold-open.png" || true
osascript -e 'tell application "Kumquat" to quit'; sleep 3
tail -20 "$HOME/Library/Application Support/kumquat/debug.log"

# What macOS says each format is, and which actions Finder therefore offers.
node "$ROOT/test/mac/types.js" || FAILED=1
check '--remove-menu' "$BIN" --remove-menu
rm -f "$OUT/last.log"
exit $FAILED
