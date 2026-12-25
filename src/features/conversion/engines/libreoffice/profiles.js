// SPDX-License-Identifier: AGPL-3.0-or-later
// Private LibreOffice profiles. Starting LibreOffice with a brand-new profile costs 8 to 10 seconds every time (it builds its
// settings first). Kumquat keeps a few profiles of its own (never the user's) and lends one to each conversion: the first use of a
// profile is slow, the rest take a few seconds. A profile can only serve one LibreOffice at a time, so concurrent conversions
// each take a free one, also across processes (the window and a --headless run).
//
// The lock is one the kernel frees when its process ends, however it ends, so a crash leaves no stale lock behind. On Linux it is
// a Unix socket in the abstract namespace: only one process can listen on a name. The Mac has no such names, so there it is a file
// held with the exclusive lock that open(2) takes.
const crypto = require('crypto');
const fs = require('fs');
const net = require('net');
const path = require('path');
const { CancelledError } = require('../../engine-kit/context');

const PROFILES = 3;
const RETRY_MS = 200;
const O_EXLOCK = 0x20;          // <fcntl.h> on the Mac; Node has no name for it

// -> { close() }, or null when another holds the slot.
function fileLock(root, slot) {
  fs.mkdirSync(root, { recursive: true, mode: 0o700 });
  const { O_RDWR, O_CREAT, O_NONBLOCK } = fs.constants;
  try {
    const fd = fs.openSync(path.join(root, `lo-profile-${slot}.lock`), O_RDWR | O_CREAT | O_EXLOCK | O_NONBLOCK, 0o600);
    return { close: () => fs.closeSync(fd) };
  } catch (e) {
    if (e.code === 'EAGAIN' || e.code === 'EWOULDBLOCK') return null;
    throw e;
  }
}

// -> the listening server, or null when another holds the slot.
function socketLock(root, slot) {
  const id = crypto.createHash('sha256').update(root).digest('hex').slice(0, 24);
  return new Promise((resolve, reject) => {
    const server = net.createServer((socket) => socket.destroy());
    server.once('error', (e) => (e.code === 'EADDRINUSE' ? resolve(null) : reject(e)));
    server.listen(`\0kumquat-lo-${process.getuid()}-${id}-${slot}`, () => resolve(server));
  });
}

// root: the folder the profiles are in. -> { slot: 1 to 3, release() }, waiting until one is free.
async function acquireProfile(root, signal, platform = process.platform) {
  const lock = platform === 'darwin' ? fileLock : socketLock;
  for (;;) {
    for (let slot = 1; slot <= PROFILES; slot++) {
      if (signal?.aborted) throw new CancelledError();
      const held = await lock(root, slot);
      if (held) return { slot, release: () => held.close() };
    }
    await new Promise((resolve) => setTimeout(resolve, RETRY_MS));
  }
}

module.exports = { acquireProfile };
