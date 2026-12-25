// SPDX-License-Identifier: AGPL-3.0-or-later
const test = require('node:test');
const assert = require('node:assert/strict');
const { throughLink } = require('../../../src/features/conversion/engines/archive');

test('an entry under a link is found, also in another case on the Mac', () => {
  const links = new Set(['lnk']);
  assert.equal(throughLink(['lnk/x'], links, 'linux'), true);
  assert.equal(throughLink(['LNK/x'], links, 'linux'), false);
  assert.equal(throughLink(['LNK/x'], links, 'darwin'), true);
});
