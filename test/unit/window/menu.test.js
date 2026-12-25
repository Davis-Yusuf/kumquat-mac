// SPDX-License-Identifier: AGPL-3.0-or-later
const test = require('node:test');
const assert = require('node:assert/strict');
const { menuTemplate } = require('../../../src/features/window/menu');

test('Linux has no menu; the Mac has app, Edit and Window, without reload or developer tools', () => {
  assert.equal(menuTemplate('linux'), null);
  const menu = menuTemplate('darwin');
  assert.deepEqual(menu.map((m) => m.role), ['appMenu', 'editMenu', 'window']);
  assert.ok(!/reload|devtools|viewmenu/i.test(JSON.stringify(menu)));
});
