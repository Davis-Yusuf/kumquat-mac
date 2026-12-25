# SPDX-License-Identifier: AGPL-3.0-or-later
"""PostScript font names -> the family names Word knows (Cambria-Bold -> Cambria, ArialMT -> Arial, ...)."""
import os
import re
import struct
import subprocess
import sys

KNOWN = {
    "TIMESNEWROMAN": "Times New Roman", "TIMESNEWROMANPS": "Times New Roman", "TIMESNEWROMANPSMT": "Times New Roman",
    "ARIAL": "Arial", "ARIALMT": "Arial", "ARIALNARROW": "Arial Narrow", "ARIALBLACK": "Arial Black",
    "COURIERNEW": "Courier New", "COURIERNEWPS": "Courier New", "COURIERNEWPSMT": "Courier New",
    "TAHOMA": "Tahoma", "VERDANA": "Verdana", "GEORGIA": "Georgia", "TREBUCHETMS": "Trebuchet MS",
    "SEGOEUI": "Segoe UI", "CALIBRILIGHT": "Calibri Light", "CAMBRIAMATH": "Cambria Math",
    "LIBERATIONSERIF": "Liberation Serif", "LIBERATIONSANS": "Liberation Sans", "LIBERATIONMONO": "Liberation Mono",
    "HELVETICA": "Arial", "HELVETICANEUE": "Helvetica Neue", "TIMES": "Times New Roman", "COURIER": "Courier New",
}
STYLE_TAIL = re.compile(r"[-,_ ]?(BoldItalic|BoldOblique|Bold|Italic|Oblique|Regular|Roman|Semibold|Medium|BdIt|It|Bd|MT|PS)+$", re.I)


SUBSTITUTES = {"serif": ("Cambria", "Times New Roman", "Georgia"), "sans": ("Calibri", "Arial", "Segoe UI"), "mono": ("Consolas", "Courier New")}
SAMPLE = "The quick brown fox jumps over the lazy dog 0123456789"
KINDS = (
    ("mono", re.compile(r"mono|courier|consolas|typewriter|code", re.I)),
    ("sans", re.compile(r"sans|arial|helvet|futura|gothic|calibri|segoe|verdana|tahoma|trebuchet|roboto|lato|montserrat|nunito|univers|frutiger|myriad|avenir|ubuntu", re.I)),
    ("serif", re.compile(r"serif|times|georgia|garamond|palatino|minion|cambria|baskerville|didot|playfair|lora|merriweather|caslon|bodoni|roman", re.I)),
)
# Free fonts drawn to the same widths as the Microsoft ones. LibreOffice puts them in place of those names by itself.
METRIC = {"Arial": "Liberation Sans", "Arial Narrow": "Liberation Sans Narrow", "Times New Roman": "Liberation Serif", "Courier New": "Liberation Mono",
          "Calibri": "Carlito", "Cambria": "Caladea", "Georgia": "Gelasio"}
# macOS has no fontconfig: the folders its fonts are read from, the system's first, and the ones Word brings for itself last.
MAC_FONT_FOLDERS = ("/System/Library/Fonts", "/System/Library/Fonts/Supplemental", "/Library/Fonts", "~/Library/Fonts",
                    "/Applications/Microsoft Word.app/Contents/Resources/DFonts")
# OS/2 usWeightClass -> fontconfig's weight, as fontconfig itself converts it.
WEIGHTS = ((100, 0), (200, 40), (300, 50), (350, 55), (380, 75), (400, 80), (500, 100), (600, 180), (700, 200), (800, 205), (900, 210), (1000, 215))
_installed = None
_files = {}
_heights = {}
_symbols = {}


def norm(family):
    return re.sub(r"[^a-z0-9]", "", family.lower())


LATIN = re.compile(r"[\x00-\u024f\u1e00-\u1eff\u2000-\u206f\u20a0-\u20cf\u2100-\u214f\ufb00-\ufb06]*")


def latin(text):
    """Latin text, with the quotes, dashes, ellipses, currency signs and ligatures English is set with."""
    return bool(LATIN.fullmatch(text))


MATH_ITALIC = re.compile(r"(?:CMMI|LMMathItalic|[tp]xmi)", re.I)
MATH_SYMBOLS = re.compile(r"CMSY|CMEX|MSAM|MSBM|rsfs|Math", re.I)


def math_font(font, text):
    """True when Word sets the span in Cambria Math: mathematical letters, or the symbols of a mathematics font. Plain letters in an italic mathematics font are not
    (Cambria Math sets ASCII letters upright outside an equation), they are italic text in the serif stand-in."""
    if any(0x1D400 <= ord(c) <= 0x1D7FF for c in text):
        return True
    name = re.sub(r"^[A-Z]{6}\+", "", font)
    if MATH_ITALIC.match(name):
        return not text.isascii()
    return bool(MATH_SYMBOLS.search(name))


def kind_of(font, flags):
    """Serif, sans or mono: from the name when it says, else from the font's own flags, which some producers set wrongly."""
    return next((k for k, rx in KINDS if rx.search(font)), "mono" if flags & 8 else "serif" if flags & 4 else "sans")


def number(value):
    """The first number of a fontconfig value: a variable font gives a range such as [40 210]."""
    found = re.search(r"\d+(\.\d+)?", value)
    return float(found.group()) if found else 0.0


def fc_fonts():
    """(family names, fontconfig weight, slant, file, ()) for every font fc-list knows."""
    try:
        out = subprocess.run(["fc-list", "--format", "%{family}\t%{weight}\t%{slant}\t%{file}\n"], capture_output=True, encoding="utf-8", errors="replace", timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return
    for line in sorted(out.splitlines()):
        parts = line.split("\t")
        if len(parts) == 4 and parts[3].lower().endswith((".ttf", ".otf", ".ttc")):
            families, weight, slant, path = parts
            yield [f.strip() for f in families.split(",")], number(weight), number(slant), path, ()


def fc_weight(value):
    """An OS/2 weight class on fontconfig's scale."""
    value = value * 100 if value < 10 else value                         # some old fonts count 1 to 9
    low = WEIGHTS[0]
    for high in WEIGHTS:
        if value <= high[0]:
            return high[1] if high is low else low[1] + (high[1] - low[1]) * (value - low[0]) / (high[0] - low[0])
        low = high
    return low[1]


def sfnt_face(path):
    """(family names, fontconfig weight, slant, width class) of a font file, of the first face of a collection, from its name, OS/2 and head tables."""
    with open(path, "rb") as f:
        tables = sfnt_tables(f)

        def at(offset, shape):
            f.seek(offset)
            return struct.unpack(shape, f.read(struct.calcsize(shape)))

        base = tables[b"name"]
        _, count, strings = at(base, ">HHH")
        records = f.read(12 * count)
        found = {}                                                       # name ID -> (preference, name)
        for platform, encoding, language, ident, length, offset in struct.iter_unpack(">6H", records[:len(records) // 12 * 12]):
            if ident not in (1, 16):
                continue
            if platform == 3 and language & 0x3FF == 9:                  # Windows, any English
                rank, codec = (0 if language == 0x409 else 1), "utf-16-be"
            elif platform == 1 and encoding == 0 and language == 0:      # Macintosh Roman, English
                rank, codec = 2, "mac_roman"
            else:
                continue
            if ident not in found or rank < found[ident][0]:
                f.seek(base + strings + offset)
                raw = f.read(length)
                if len(raw) != length:
                    raise ValueError("the file is cut short")
                name = raw.decode(codec, "replace").strip("\0 ")
                if name:
                    found[ident] = (rank, name)
        families = list(dict.fromkeys(found[i][1] for i in (16, 1) if i in found and not found[i][1].startswith(".")))
        mac = at(tables[b"head"] + 44, ">H")[0] if b"head" in tables else 0
        weight, width, italic = 0, 5, mac & 2
        if b"OS/2" in tables:
            weight, width = at(tables[b"OS/2"] + 4, ">HH")
            italic |= at(tables[b"OS/2"] + 62, ">H")[0] & 0x201          # italic or oblique
    return families, fc_weight(weight) if weight else 200 if mac & 1 else 80, 100 if italic else 0, width


def scan_fonts(folders):
    """The rows of fc_fonts, read from the font files in `folders` and below them. A file that cannot be read is left out. The last item of a row
    decides between files of one style: the normal width, then the file with the fewer family names, then the earlier folder."""
    seen = set()
    for place, folder in enumerate(folders):
        for root, dirs, names in os.walk(os.path.expanduser(folder)):
            dirs.sort()
            for name in sorted(names):
                path = os.path.join(root, name)
                if name.startswith(".") or not name.lower().endswith((".ttf", ".otf", ".ttc")) or path in seen or not os.path.isfile(path):
                    continue
                seen.add(path)
                try:
                    families, weight, slant, width = sfnt_face(path)
                except Exception:
                    continue
                yield families, weight, slant, path, (abs(width - 5), len(families), place)


def family_table(fonts):
    """The dictionary installed() returns, made from the rows of fc_fonts or scan_fonts."""
    table, best = {}, {}
    for families, weight, slant, path, rank in fonts:
        bold = weight >= 180                                             # fontconfig: 80 regular, 180 semibold, 200 bold
        score = (abs(weight - (200 if bold else 80)), *rank)
        style = (bold, slant > 0)
        for family in filter(None, families):
            key = norm(family)
            styles = table.setdefault(key, (family, {}))[1]
            if (key, style) not in best or score < best[(key, style)]:
                best[(key, style)] = score
                styles[style] = path
    for name, clone in METRIC.items():
        if norm(name) not in table and norm(clone) in table:
            table[norm(name)] = (name, table[norm(clone)][1])
    return table


def installed():
    """{norm(family): (family name, {(bold, italic): font file})} for the installed fonts, read once: from fc-list, or on macOS from the files in
    MAC_FONT_FOLDERS. A Microsoft family that is missing while its same-width free font is installed is listed under its own name, with the free
    font's files. Of a collection (.ttc) on macOS only the first face is listed, the one that opening the file reads."""
    global _installed
    if _installed is None:
        _installed = family_table(scan_fonts(MAC_FONT_FOLDERS) if sys.platform == "darwin" else fc_fonts())
    return _installed


def installed_name(family):
    """The family's name as installed, or None when this computer does not have it."""
    return installed().get(norm(family), (None,))[0]


def installed_font(family, bold, italic):
    """The pymupdf.Font of an installed family in the nearest style it has, or None."""
    styles = installed().get(norm(family), ("", {}))[1]
    path = styles.get((bold, italic)) or styles.get((bold, False)) or styles.get((False, False))
    if path not in _files:
        try:
            import pymupdf
            _files[path] = pymupdf.Font(fontfile=path) if path else None
        except Exception:
            _files[path] = None
    return _files[path]


def sfnt_tables(f):
    """{tag: offset} of the tables of an open TrueType or OpenType file, of the first font in a collection."""
    head = f.read(12)
    base = 0
    if head[:4] == b"ttcf":
        f.seek(12)
        base = struct.unpack(">I", f.read(4))[0]
    f.seek(base + 4)
    count = struct.unpack(">H", f.read(2))[0]
    f.seek(base + 12)
    tables = {}
    for _ in range(min(count, 64)):
        tag, _, offset, _ = struct.unpack(">4sIII", f.read(16))
        tables[tag] = offset
    return tables


def symbol_glyphs(family):
    """{glyph number: (the character a symbol font's own table gives that glyph, its advance per point of size)} of an installed symbol font such as Wingdings, else {}."""
    styles = installed().get(norm(family), ("", {}))[1]
    path = styles.get((False, False))
    if path not in _symbols:
        _symbols[path] = {}
        try:
            with open(path, "rb") as f:
                tables = sfnt_tables(f)

                def at(offset, shape):
                    f.seek(offset)
                    return struct.unpack(shape, f.read(struct.calcsize(shape)))

                cmap = tables[b"cmap"]
                records = [at(cmap + 4 + 8 * i, ">HHI") for i in range(min(at(cmap + 2, ">H")[0], 32))]
                sub = next(cmap + offset for platform, encoding, offset in records if (platform, encoding) == (3, 0))
                kind, _, _, double = at(sub, ">HHHH")
                em, metrics = at(tables[b"head"] + 18, ">H")[0], at(tables[b"hhea"] + 34, ">H")[0]
                for k in range(min(double // 2, 256) if kind == 4 else 0):
                    ends, starts, deltas, ranges = (sub + 14 + n * double + 2 * k + (2 if n else 0) for n in range(4))
                    first, last, delta, jump = at(starts, ">H")[0], at(ends, ">H")[0], at(deltas, ">H")[0], at(ranges, ">H")[0]
                    for code in range(max(first, 0xF000), min(last, 0xF0FF) + 1):
                        glyph = at(ranges + jump + 2 * (code - first), ">H")[0] if jump else code
                        if glyph or not jump:
                            glyph = (glyph + delta) & 0xFFFF
                            _symbols[path][glyph] = (chr(code), at(tables[b"hmtx"] + 4 * min(glyph, metrics - 1), ">H")[0] / em)
        except Exception:
            _symbols[path] = {}
    return _symbols[path]


def line_height(family, bold, italic):
    """How tall Word sets a line of an installed family, per point of size: the ascent, descent and line gap of the font's hhea table. None when the file cannot be read."""
    styles = installed().get(norm(family), ("", {}))[1]
    path = styles.get((bold, italic)) or styles.get((bold, False)) or styles.get((False, False))
    if path not in _heights:
        _heights[path] = None
        try:
            with open(path, "rb") as f:
                tables = sfnt_tables(f)
                f.seek(tables[b"head"] + 18)
                em = struct.unpack(">H", f.read(2))[0]
                f.seek(tables[b"hhea"] + 4)
                up, down, gap = struct.unpack(">hhh", f.read(6))
                if em:
                    _heights[path] = (up - down + gap) / em
        except Exception:
            pass
    return _heights[path]


def stand_in(font, flags, bold, italic, measured):
    """The family Word is told to use for a PDF font: its own when it is installed, otherwise an installed family that its name contains (AGaramondPro is a Garamond), otherwise the installed serif, sans or mono family closest in width to `measured`, the font as the PDF embeds it, so Word does not pick for itself. A font that cannot be measured (Type 3) keeps its own name."""
    own = word_family(font) or "Arial"
    if installed_name(own):
        return installed_name(own)
    named = max((k for k in installed() if len(k) >= 6 and k in norm(own)), key=len, default=None)
    if named:
        return installed()[named][0]
    pool = {f: installed_font(f, bold, italic) for f in SUBSTITUTES[kind_of(font, flags)]}
    pool = {f: m for f, m in pool.items() if m}
    if not measured or not pool:
        return own
    try:
        want = measured.text_length(SAMPLE, fontsize=10)
        widths = {f: m.text_length(SAMPLE, fontsize=10) for f, m in pool.items()}
    except Exception:
        return own
    return min(pool, key=lambda f: abs(widths[f] - want))


def word_family(name: str) -> str:
    base = (name or "").split("+")[-1].strip()
    if not base:
        return base
    key = re.sub(r"[^A-Za-z]", "", base).upper()
    stripped = base
    for _ in range(3):  # peel -Bold, -Italic, MT, PS ... repeatedly (TimesNewRomanPS-BoldItalicMT), stopping at a known family
        new = STYLE_TAIL.sub("", stripped)
        if new == stripped or not new:
            break
        stripped = new
        if re.sub(r"[^A-Za-z]", "", stripped).upper() in KNOWN:
            break
    skey = re.sub(r"[^A-Za-z]", "", stripped).upper()
    if skey in KNOWN:
        return KNOWN[skey]
    if key in KNOWN:
        return KNOWN[key]
    stripped = stripped.replace("-", " ").replace("_", " ")
    stripped = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", stripped) if " " not in stripped and len(stripped) > 14 else stripped
    return stripped.strip()
