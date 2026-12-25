// SPDX-License-Identifier: AGPL-3.0-or-later
// Opening an image with sharp, at any size: sharp's own cap of 268 megapixels is turned off. A vector image is rasterised at 192 dpi
// (twice the screen's 96), so it is not blurry when printed.

function sharpFrom(src, from, options = {}) {
  const sharp = require('sharp');
  // libvips keeps the files it read open in its cache (a WebP stays open for good).
  sharp.cache(false);
  const img = sharp(src, { density: from === 'svg' ? 192 : undefined, limitInputPixels: false, ...options });
  // A phone photo is often stored sideways with a note saying so. The note is not written to the output, so the turn is made here.
  return options.animated ? img : img.autoOrient();
}

module.exports = { sharpFrom };
