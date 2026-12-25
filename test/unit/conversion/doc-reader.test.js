// SPDX-License-Identifier: AGPL-3.0-or-later
const test = require('node:test');
const assert = require('node:assert/strict');
const zlib = require('zlib');
const WordExtractor = require('word-extractor');

// A Word 97 file written by LibreOffice: "Quarterly Report" condensed by one twip, then "Kept". Gzipped.
const DOC = [
  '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',
].join('');

test('text with condensed character spacing is not taken for deleted text', async () => {
  const doc = await new WordExtractor().extract(zlib.gunzipSync(Buffer.from(DOC, 'base64')));
  assert.equal(doc.getBody().trim(), 'Quarterly Report\nKept');
});
