// SPDX-License-Identifier: AGPL-3.0-or-later
// Things a conversion must not lose: the way up of a photo, and digits that do not fit in a number.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const images = require('../../../src/features/conversion/engines/builtin/images');
const sheets = require('../../../src/features/conversion/engines/builtin/spreadsheets');

const temp = (t) => { const d = fs.mkdtempSync(path.join(os.tmpdir(), 'kq-kept-')); t.after(() => fs.rmSync(d, { recursive: true, force: true })); return d; };

test('a photo stored sideways comes out upright', async (t) => {
  const dir = temp(t);
  const sharp = require('sharp');
  const src = path.join(dir, 'photo.jpg');
  await sharp({ create: { width: 60, height: 40, channels: 3, background: '#3200b4' } }).withMetadata({ orientation: 6 }).jpeg().toFile(src);
  for (const to of ['png', 'jpg', 'webp', 'gif', 'bmp', 'pdf']) {
    const [out] = await images.run({ src, from: 'jpg', to, dir, base: `out-${to}` });
    if (to === 'bmp') { const b = fs.readFileSync(out); assert.deepEqual([b.readInt32LE(18), b.readInt32LE(22)], [40, 60], to); continue; }
    if (to === 'pdf') { const p = (await require('pdf-lib').PDFDocument.load(fs.readFileSync(out))).getPage(0); assert.ok(p.getHeight() > p.getWidth(), to); continue; }
    const m = await sharp(out).metadata();
    assert.deepEqual([m.width, m.height, m.orientation ?? 1], [40, 60, 1], to);
  }
});

test('long numbers and leading zeros of a CSV are kept, ordinary numbers stay numbers', async (t) => {
  const dir = temp(t);
  const src = path.join(dir, 'a.csv');
  fs.writeFileSync(src, 'card,code,n,neg,dec,zero\n12345678901234567890,007,42,-5,0.25,0\n');
  const want = { card: '12345678901234567890', code: '007', n: 42, neg: -5, dec: 0.25, zero: 0 };
  const json = async (file, from, base) => JSON.parse(fs.readFileSync((await sheets.run({ src: file, from, to: 'json', dir, base }))[0], 'utf8'))[0];
  assert.deepEqual(await json(src, 'csv', 'direct'), want);
  for (const to of ['xlsx', 'xls', 'ods']) {
    const [out] = await sheets.run({ src, from: 'csv', to, dir, base: 'book' });
    assert.deepEqual(await json(out, to, `via-${to}`), want, to);
  }
});
