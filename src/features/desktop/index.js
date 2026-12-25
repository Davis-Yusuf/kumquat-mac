// SPDX-License-Identifier: AGPL-3.0-or-later
// The right-click menu of this system: Finder Quick Actions on the Mac, Dolphin service menus elsewhere.
// Both have installMenu({ exec }), removeMenu(), menuInstalled(), menuFromPackage() and serviceMenus(exec).
module.exports = process.platform === 'darwin' ? require('./finder') : require('./dolphin');
