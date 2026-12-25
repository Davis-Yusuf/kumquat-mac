// SPDX-License-Identifier: AGPL-3.0-or-later
// word-extractor 1.0.4 takes every character property whose low bits are zero for "this text was deleted" (sprmCFRMarkDel, 0x0800). Character
// spacing (0x8840) is one of them, so text condensed by an odd number of twips (-1, -5, ...) vanished from what was read out of a .doc. That reader
// is inside the library and cannot be reached from outside, so the one comparison is put right after each install.
const fs = require('fs');

const file = require.resolve('word-extractor/lib/word-ole-extractor.js');
const BAD = 'if (ispmd === sprmCFRMarkDel) {';
const GOOD = 'if (sprm === 0x0800) {';
const source = fs.readFileSync(file, 'utf8');
if (!source.includes(GOOD)) {
  if (!source.includes(BAD)) throw new Error(`${file} is not the word-extractor this patch was written for`);
  fs.writeFileSync(file, source.replace(BAD, GOOD));
}
