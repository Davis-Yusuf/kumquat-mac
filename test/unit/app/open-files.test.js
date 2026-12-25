// SPDX-License-Identifier: AGPL-3.0-or-later
const test = require('node:test');
const assert = require('node:assert/strict');
const { openFileBatcher } = require('../../../src/app/open-files');

test('several "open-file" events arrive as one batch', async () => {
  const batches = [];
  let prevented = 0;
  const open = openFileBatcher((files) => batches.push(files), 20);
  const event = { preventDefault: () => { prevented++; } };
  open(event, '/a');
  open(event, '/b');
  await new Promise((resolve) => setTimeout(resolve, 80));
  open(event, '/c');
  await new Promise((resolve) => setTimeout(resolve, 80));
  assert.deepEqual(batches, [['/a', '/b'], ['/c']]);
  assert.equal(prevented, 3);
});
