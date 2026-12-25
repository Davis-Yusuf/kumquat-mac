// SPDX-License-Identifier: AGPL-3.0-or-later
// The Mac hands over files opened from Finder or dropped on the Dock icon as "open-file" events, one for each file, possibly before
// the app is ready. They are gathered here and delivered together. No Electron in here, so it is tested on its own.

function openFileBatcher(deliver, delay = 100) {
  let files = [];
  let timer = null;
  return (event, file) => {
    event.preventDefault();
    files.push(file);
    clearTimeout(timer);
    timer = setTimeout(() => deliver(files.splice(0)), delay);
  };
}

module.exports = { openFileBatcher };
