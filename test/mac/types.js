// SPDX-License-Identifier: AGPL-3.0-or-later
// On a Mac with the Quick Actions installed: for every source format, the actions Finder offers (it matches a file's type and all
// the types that one conforms to) must include all those of its group. macOS leads to some more, which are listed below.
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');
const { GROUPS } = require('../../src/features/desktop/groups');
const { services } = require('../../src/features/desktop/finder');

const exts = GROUPS.flatMap((g) => g.members).filter((e) => e !== 'folder');
const SWIFT = `import UniformTypeIdentifiers
for e in CommandLine.arguments.dropFirst() {
  guard let t = UTType(filenameExtension: e) else { print(e); continue }
  print(([e, t.identifier] + t.supertypes.map { $0.identifier }.sorted()).joined(separator: " "))
}`;
const file = path.join(os.tmpdir(), 'kq-types.swift');
fs.writeFileSync(file, SWIFT);
const lines = execFileSync('swift', [file, ...exts], { encoding: 'utf8' }).trim().split('\n');
const dir = path.join(os.homedir(), 'Library/Services');
const offered = services().map((s) => {
  const info = JSON.parse(execFileSync('plutil', ['-convert', 'json', '-o', '-', path.join(dir, `${s.name}.workflow`, 'Contents/Info.plist')], { encoding: 'utf8' }));
  return { ...s, types: info.NSServices[0].NSSendFileTypes };
});
// Markdown, CSV and TSV are kinds of plain text to macOS, so the actions for TXT show for them too. OPUS and OGG are one type.
const TEXT = offered.filter((s) => s.exts.includes('txt')).map((s) => s.to || 'more');
const extra = (ext) => [ext, ...(['md', 'csv', 'tsv'].includes(ext) ? [...TEXT, 'txt'] : [])];
let bad = 0;
for (const line of lines) {
  const [ext, ...types] = line.split(' ');
  const got = offered.filter((s) => s.types.some((t) => types.includes(t))).map((s) => s.to || 'more').sort();
  const want = offered.filter((s) => s.exts.includes(ext)).map((s) => s.to || 'more').sort();
  if (want.every((a) => got.includes(a)) && got.every((a) => want.includes(a) || extra(ext).includes(a))) console.log(`  ok   ${ext}: ${types[0]}`);
  else { bad++; console.log(`  FAIL ${ext}: ${types.join(' ')}\n         offered ${got}\n         wanted  ${want}`); }
}
process.exit(bad ? 1 : 0);
