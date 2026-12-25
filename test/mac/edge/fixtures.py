# SPDX-License-Identifier: AGPL-3.0-or-later
# Run with the app's own Python (it has Pillow, pillow-heif and PyMuPDF):  fixtures.py OUTPUT_DIR
import os, struct, sys, wave, zlib
from PIL import Image, ImageDraw
import pymupdf

out = sys.argv[1]
os.chdir(out)


def png16(name, w, h):                      # 16 bits a channel, RGB, written by hand (Pillow cannot)
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + struct.pack(">HHH", 40000, 20000, 5000) * w for _ in range(h))
    with open(name, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 16, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


photo = Image.new("RGB", (640, 480), (30, 120, 200))
d = ImageDraw.Draw(photo)
for i in range(0, 640, 20):
    d.line((i, 0, 640 - i, 479), fill=(i % 256, 200, 90), width=4)
for n in ("photo.png", "photo.jpg", "photo.webp", "photo.bmp", "photo.tiff", "photo.gif"):
    photo.save(n)
import pillow_heif
pillow_heif.register_heif_opener()
photo.save("photo.heic")
Image.new("RGB", (1, 1), (255, 0, 0)).save("one.png")
Image.new("RGB", (12000, 9000), (10, 200, 10)).save("huge.png", compress_level=1)
png16("deep.png", 64, 48)
Image.new("I;16", (64, 48), 30000).save("grey16.png")
Image.new("CMYK", (80, 60), (0, 255, 255, 0)).save("cmyk.jpg")          # red
t = Image.new("RGBA", (60, 40), (0, 0, 0, 0))
ImageDraw.Draw(t).rectangle((20, 10, 40, 30), fill=(255, 0, 0, 255))
t.save("clear.png")
frames = [Image.new("RGB", (50, 40), c) for c in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
frames[0].save("anim.gif", save_all=True, append_images=frames[1:], duration=200, loop=0)
# A phone photo held upright: stored 60x40, EXIF says turn it 90 degrees. Left half red, right half blue.
r = Image.new("RGB", (60, 40), (255, 0, 0))
ImageDraw.Draw(r).rectangle((30, 0, 59, 39), fill=(0, 0, 255))
ex = Image.Exif()
ex[0x0112] = 6
r.save("rotated.jpg", exif=ex.tobytes(), quality=95)

with open("plain.svg", "w") as f:
    f.write('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="30"><rect width="40" height="30" fill="#0a0"/></svg>')

doc = pymupdf.open()
doc.new_page().insert_text((72, 100), "Kumquat secret page", fontsize=18)
doc.save("text.pdf")
doc.save("locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw123", owner_pw="own456")
doc.save("owner-only.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="own456")
doc.close()
doc = pymupdf.open()
for i in range(200):
    doc.new_page(width=300, height=300).insert_text((40, 100), "Page number %d of the long one" % (i + 1), fontsize=12)
doc.save("long.pdf")
doc.close()
# A scan: a picture of words and no text layer.
src = pymupdf.open()
p = src.new_page(width=420, height=200)
p.insert_text((30, 80), "ORANGE HARBOUR", fontsize=34)
p.insert_text((30, 140), "scanned words here", fontsize=24)
pix = p.get_pixmap(dpi=200)
scan = pymupdf.open()
scan.new_page(width=420, height=200).insert_image(pymupdf.Rect(0, 0, 420, 200), stream=pix.tobytes("png"))
scan.save("scan.pdf")


def wav(name, rate, channels, seconds):
    with wave.open(name, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", (i * 997) % 20000 - 10000) * channels for i in range(int(rate * seconds))))


wav("tone.wav", 44100, 2, 1.0)
wav("blip.wav", 44100, 2, 0.05)
wav("mono8k.wav", 8000, 1, 1.0)


def raw(name, w, h, n):
    with open(name, "wb") as f:
        for i in range(n):
            f.write(bytes(((x + i * 7) % 256, (y * 2) % 256, 128)[c] for y in range(h) for x in range(w) for c in range(3)))


raw("odd.rgb", 321, 241, 12)
raw("small.rgb", 640, 360, 24)
