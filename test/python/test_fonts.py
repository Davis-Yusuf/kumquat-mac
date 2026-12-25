# SPDX-License-Identifier: AGPL-3.0-or-later
"""The installed fonts (python/pdf_fonts.py): python3 -m unittest discover -s test/python. Needs no Python packages."""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "python"))
import pdf_fonts  # noqa: E402

FOLDER = "/usr/share/fonts"


def font(family, weight=400, italic=False, width=5, typographic=None):
    """The bytes of a font that has only the tables the scanner reads."""
    strings, records = b"", b""
    for ident, text in ((1, family), (16, typographic)):
        if text:
            raw = text.encode("utf-16-be")
            records += struct.pack(">6H", 3, 1, 0x409, ident, len(raw), len(strings))
            strings += raw
    name = struct.pack(">HHH", 0, len(records) // 12, 6 + len(records)) + records + strings
    os2 = struct.pack(">HhHH", 4, 0, weight, width).ljust(62, b"\0") + struct.pack(">H", 1 if italic else 0)
    head = bytearray(54)
    head[18:20] = struct.pack(">H", 1000)
    tables = {b"OS/2": os2, b"head": bytes(head), b"hhea": struct.pack(">Ihhh", 0x10000, 900, -200, 50).ljust(36, b"\0"), b"name": name}
    out = struct.pack(">IHHHH", 0x10000, len(tables), 0, 0, 0)
    offset, body = 12 + 16 * len(tables), b""
    for tag, data in tables.items():
        out += struct.pack(">4sIII", tag, 0, offset + len(body), len(data))
        body += data
    return out + body


def collection(*fonts):
    """A .ttc of the fonts: their table offsets moved to where they stand in the file."""
    at = 12 + 4 * len(fonts)
    starts, body = [], b""
    for data in fonts:
        start = at + len(body)
        moved = bytearray(data)
        for i in range(struct.unpack(">H", data[4:6])[0]):
            field = 12 + 16 * i + 8
            moved[field:field + 4] = struct.pack(">I", struct.unpack(">I", data[field:field + 4])[0] + start)
        starts.append(start)
        body += bytes(moved)
    return struct.pack(">4sII%dI" % len(fonts), b"ttcf", 0x10000, len(fonts), *starts) + body


class Scanner(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)

    def write(self, name, data):
        path = os.path.join(self.folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def table(self, *folders):
        return pdf_fonts.family_table(pdf_fonts.scan_fonts(folders or (self.folder,)))

    def test_styles_and_names(self):
        regular = self.write("a.ttf", font("Demo"))
        bold = self.write("sub/b.otf", font("Demo", 700))
        italic = self.write("c.ttf", font("Demo", italic=True))
        light = self.write("d.ttf", font("Demo Light", 300, typographic="Demo"))
        self.write("0.ttf", font("Demo", width=3))
        table = self.table()
        self.assertEqual(table["demo"], ("Demo", {(False, False): regular, (True, False): bold, (False, True): italic}))
        self.assertEqual(table["demolight"], ("Demo Light", {(False, False): light}))

    def test_first_folder_wins_and_missing_folder(self):
        first = self.write("one/z.ttf", font("Demo"))
        self.write("two/a.ttf", font("Demo"))
        folders = [os.path.join(self.folder, n) for n in ("one", "two", "none")]
        self.assertEqual(self.table(*folders)["demo"][1][(False, False)], first)

    def test_collection_lists_its_first_face(self):
        path = self.write("x.ttc", collection(font("Face Zero"), font("Face One", 700)))
        self.assertEqual(self.table(), {"facezero": ("Face Zero", {(False, False): path})})

    def test_hidden_and_broken_files(self):
        good = font("Demo")
        self.write("hidden.ttf", font(".Apple Symbols Fallback"))
        self.write("._demo.ttf", good)
        self.write("empty.ttf", b"")
        self.write("junk.otf", b"\xff" * 200)
        self.write("short.ttc", b"ttcf\0\1\0\0")
        for length in range(0, len(good), 17):
            self.write("cut%d.ttf" % length, good[:length])
        self.assertLessEqual(set(self.table()), {"demo"})

    def test_free_font_stands_for_a_microsoft_one(self):
        path = self.write("a.ttf", font("Carlito"))
        self.assertEqual(self.table()["calibri"], ("Calibri", {(False, False): path}))

    def test_weight_scale(self):
        self.assertEqual([pdf_fonts.fc_weight(w) for w in (1, 100, 400, 600, 700, 950, 1200)], [0, 0, 80, 180, 200, 212.5, 215])

    def test_line_height(self):
        self.write("a.ttf", font("Demo"))
        old = pdf_fonts._installed
        pdf_fonts._installed = self.table()
        self.addCleanup(setattr, pdf_fonts, "_installed", old)
        self.assertAlmostEqual(pdf_fonts.line_height("Demo", True, False), 1.15)


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("fc-list") and os.path.isdir(FOLDER), "needs fontconfig and its fonts")
class AgainstFontconfig(unittest.TestCase):
    def test_same_families_and_files(self):
        out = subprocess.run(["fc-list", "--format", "%{family}\t%{weight}\t%{slant}\t%{file}\t%{index}\t%{variable}\t%{familylang}\n"],
                             capture_output=True, encoding="utf-8", errors="replace", timeout=60).stdout
        rows, variable = [], set()
        for line in sorted(out.splitlines()):
            families, weight, slant, path, index, varies, languages = line.split("\t")
            if not path.startswith(FOLDER + "/") or not path.lower().endswith((".ttf", ".otf", ".ttc")) or index != "0":
                continue
            if varies == "True":
                variable.add(path)                     # fontconfig gives a range of weights, the scanner the default one
            english = [f for f, language in zip(families.split(","), languages.split(",")) if language == "en"]   # the scanner reads English names
            rows.append((english, pdf_fonts.number(weight), pdf_fonts.number(slant), path, ()))
        if not rows:
            self.skipTest("no fonts")
        rows = [r for r in rows if r[3] not in variable]
        want = pdf_fonts.family_table(rows)
        got = pdf_fonts.family_table(r for r in pdf_fonts.scan_fonts([FOLDER]) if r[3] not in variable)
        self.assertEqual(sorted(got), sorted(want))
        weights = {(pdf_fonts.norm(f), r[3]): r[1] for r in rows for f in r[0]}
        for key, (_, styles) in want.items():
            self.assertEqual(sorted(got[key][1]), sorted(styles), key)
            for style, path in styles.items():
                other = got[key][1][style]
                if (key, path) in weights:             # not a METRIC stand-in
                    target = 200 if style[0] else 80
                    self.assertAlmostEqual(abs(weights[(key, other)] - target), abs(weights[(key, path)] - target), msg="%s %s %s" % (key, path, other))


@unittest.skipUnless(sys.platform == "darwin", "macOS fonts")
class MacFonts(unittest.TestCase):
    def test_core_families(self):
        for family in ("Arial", "Times New Roman", "Courier New"):
            styles = pdf_fonts.installed()[pdf_fonts.norm(family)][1]
            self.assertEqual(sorted(styles), [(False, False), (False, True), (True, False), (True, True)], family)
            for bold, italic in styles:
                self.assertTrue(1.0 < pdf_fonts.line_height(family, bold, italic) < 1.3, family)

    def test_no_hidden_families(self):
        self.assertFalse([name for name, _ in pdf_fonts.installed().values() if name.startswith(".")])


if __name__ == "__main__":
    unittest.main()
