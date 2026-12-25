# SPDX-License-Identifier: AGPL-3.0-or-later
# Run with the app's own Python: probe.py FILE... -> one JSON object per line about each picture or PDF.
import json, sys
import pillow_heif
import pymupdf
from PIL import Image, ImageOps

pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = None

for path in sys.argv[1:]:
    try:
        if path.lower().endswith(".pdf"):
            with pymupdf.open(path) as d:
                page = d[0]
                pix = page.get_pixmap(dpi=36)
                info = {"pages": len(d), "w": page.rect.width, "h": page.rect.height, "text": "".join(p.get_text() for p in d)[:4000],
                        "topmid": pix.pixel(pix.width // 2, pix.height // 8)[:3], "mid": pix.pixel(pix.width // 2, pix.height // 2)[:3]}
        else:
            im = Image.open(path)
            frames = getattr(im, "n_frames", 1)
            mode = im.mode
            shown = ImageOps.exif_transpose(im)           # as a viewer shows it
            rgba = shown.convert("RGBA")
            w, h = rgba.size
            info = {"w": w, "h": h, "frames": frames, "mode": mode, "topmid": rgba.getpixel((w // 2, h // 8)),
                    "mid": rgba.getpixel((w // 2, h // 2)), "corner": rgba.getpixel((0, 0))}
    except Exception as e:
        info = {"error": str(e)[:200]}
    print(json.dumps(info))
