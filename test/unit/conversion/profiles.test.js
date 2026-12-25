// SPDX-License-Identifier: AGPL-3.0-or-later
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');
const { once } = require('events');
const { acquireProfile } = require('../../../src/features/conversion/engines/libreoffice/profiles');
const tmp = require('../../support/tmp');

const MODULE = path.join(__dirname, '../../../src/features/conversion/engines/libreoffice/profiles.js');
const soon = (promise) => Promise.race([promise, new Promise((resolve) => setTimeout(resolve, 600, null))]);

// another process that takes `n` profiles and holds them
async function holder(root, n) {
  const code = `const { acquireProfile } = require(${JSON.stringify(MODULE)});
    (async () => { const got = []; for (let i = 0; i < ${n}; i++) got.push((await acquireProfile(${JSON.stringify(root)})).slot); console.log(got.join()); setInterval(() => {}, 1000); })();`;
  const child = spawn(process.execPath, ['-e', code], { stdio: ['ignore', 'pipe', 'inherit'] });
  const [line] = await once(child.stdout, 'data');
  return { child, slots: String(line).trim() };
}

test('a profile held by another process is not lent, and is free again once that process is killed', async (t) => {
  const root = tmp.dir('profiles');
  const { child, slots } = await holder(root, 2);
  t.after(() => child.kill('SIGKILL'));
  assert.equal(slots, '1,2');
  const third = await acquireProfile(root);
  assert.equal(third.slot, 3);
  const waiting = acquireProfile(root);
  assert.equal(await soon(waiting), null, 'all three are taken');
  child.kill('SIGKILL');
  const taken = await waiting;
  assert.equal(taken.slot, 1);
  taken.release();
  third.release();
});

test('waiting for a profile can be cancelled', async () => {
  const root = tmp.dir('profiles-cancel');
  const held = [await acquireProfile(root), await acquireProfile(root), await acquireProfile(root)];
  const stop = new AbortController();
  const waiting = acquireProfile(root, stop.signal);
  setTimeout(() => stop.abort(), 100);
  await assert.rejects(waiting, { name: 'CancelledError' });
  for (const p of held) p.release();
});

// The Mac's lock, with open(2) stood in for, so that it is also checked where O_EXLOCK means nothing.
test('on the Mac a slot is a file opened with an exclusive lock, and "would block" means taken', async (t) => {
  const root = path.join(tmp.dir('profiles-mac'), 'not made yet');
  const opened = [];
  const closed = [];
  t.mock.method(fs, 'openSync', (file, flags) => {
    opened.push([path.basename(file), flags & 0x20]);
    if (file.endsWith('lo-profile-1.lock')) throw Object.assign(new Error('held'), { code: 'EAGAIN' });
    return 1234;
  });
  t.mock.method(fs, 'closeSync', (fd) => closed.push(fd));
  const profile = await acquireProfile(root, undefined, 'darwin');
  assert.equal(profile.slot, 2);
  assert.ok(fs.existsSync(root));
  assert.deepEqual(opened, [['lo-profile-1.lock', 0x20], ['lo-profile-2.lock', 0x20]]);
  profile.release();
  assert.deepEqual(closed, [1234]);
});
