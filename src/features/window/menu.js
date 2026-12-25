// SPDX-License-Identifier: AGPL-3.0-or-later
// The application menu. Linux has none. The Mac needs one, or Cmd+Q, C, V, W, H and M do nothing; it has no reload or developer tools.

function menuTemplate(platform = process.platform) {
  if (platform !== 'darwin') return null;
  const roles = (...names) => names.map((role) => (role === '-' ? { type: 'separator' } : { role }));
  return [
    { role: 'appMenu' },
    { role: 'editMenu' },
    { label: 'Window', role: 'window', submenu: roles('minimize', 'zoom', 'close', '-', 'front') },
  ];
}

module.exports = { menuTemplate };
