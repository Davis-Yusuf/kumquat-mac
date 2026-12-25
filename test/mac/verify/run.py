# SPDX-License-Identifier: AGPL-3.0-or-later
# Usage (from ../verify.sh): run.py REPO WORK
import array, csv, gzip, hashlib, html, io, json, os, random, re, shutil, struct, subprocess, sys, tarfile, time, unicodedata, zipfile, zlib
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

REPO, WORK = os.path.realpath(sys.argv[1]), os.path.realpath(sys.argv[2])
APP = '/Applications/Kumquat.app/Contents/MacOS/Kumquat'
SOFFICE = '/Applications/LibreOffice.app/Contents/MacOS/soffice'
IN, OUT, TMP = WORK + '/in', WORK + '/out', WORK + '/tmp'
for d in (IN, OUT, TMP):
    os.makedirs(d, exist_ok=True)


class Bad(Exception):
    pass


def need(cond, why):
    if not cond:
        raise Bad(why)


def run(cmd, timeout=240, text=True):
    r = subprocess.run(cmd, capture_output=True, text=text, timeout=timeout, errors='replace' if text else None)
    if r.returncode:
        err = r.stderr if text else r.stderr.decode('utf8', 'replace')
        raise Bad('%s failed (%d): %s' % (os.path.basename(cmd[0]), r.returncode, err.strip()[-300:]))
    return r.stdout


def scratch():
    scratch.n += 1
    d = '%s/%d' % (TMP, scratch.n)
    os.makedirs(d)
    return d


scratch.n = 0


def probe(mode, path, *more):
    r = json.loads(run([WORK + '/probe', mode, path, *more]))
    need('error' not in r, r.get('error'))
    return r


def read(path):
    with open(path, 'rb') as f:
        return f.read()


def write(path, data):
    with open(path, 'wb') as f:
        f.write(data.encode('utf8') if isinstance(data, str) else data)


def magic(path, start, what):
    need(read(path)[:len(start)] == start, 'not a %s file (starts %r)' % (what, read(path)[:8]))


def office(src, to, outdir, infilter=None):
    cmd = [SOFFICE, '-env:UserInstallation=file://%s/lo-profile' % WORK, '--headless']
    if infilter:
        cmd.append('--infilter=' + infilter)
    run(cmd + ['--convert-to', to, '--outdir', outdir, src])
    out = os.path.join(outdir, os.path.splitext(os.path.basename(src))[0] + '.' + to.split(':')[0])
    need(os.path.exists(out), 'LibreOffice cannot convert it to ' + to)
    return out


def norm(s):
    s = unicodedata.normalize('NFC', s).replace('\u00a0', ' ').replace('\u00ad', '')
    return ' '.join(s.split())


def squash(s):
    return ''.join(c for c in s.lower() if c.isalnum())


# ---------------------------------------------------------------- the content that goes in
TITLE = 'Orchard Report'
S1 = 'The quick kumquat harvest begins on Tuesday morning.'
S2 = 'Seventeen purple lanterns hang beside the river.'
ACCENT = 'Café Zürich naïve façade'
DOCTABLE = [['Fruit', 'Crates'], ['Mango', '42'], ['Papaya', '317']]
PDF1 = [TITLE, S1, S2]
PDF2 = ['The orchard closes early in November.']
PDFTABLE = [['Item', 'Quantity', 'Price'], ['Apple', '3', '1.25'], ['Mango', '12', '0.50'], ['Cherry', '47', '10.75']]
SHEET = [['Item', 'Quantity', 'Price'], ['Apple', '3', '1.25'], ['Kumquat, sweet', '12', '0.5'], ['Crème brûlée', '7', '10']]
SLIDE1, SLIDE2 = 'Harvest plan for the northern orchard', 'Lantern festival begins on Friday'
CUES = [('00:00:01.000', '00:00:02.500', 'Hello from the orchard.'), ('00:01:03.250', '00:01:05.750', 'Crème brûlée is ready, at last.')]
COLOURS = [(220, 30, 30), (30, 170, 60), (30, 60, 220), (240, 220, 30)]  # top left, top right, bottom left, bottom right
IW, IH = 320, 200
VW, VH, SECONDS = 320, 240, 3.0


def png_bytes(w, h):
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw += bytes(COLOURS[(2 if y >= h // 2 else 0) + (1 if x >= w // 2 else 0)])
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(bytes(raw))) + chunk(b'IEND', b'')


def doc_html():
    rows = ''.join('<tr><td>%s</td><td>%s</td></tr>' % tuple(r) for r in DOCTABLE)
    return ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>%s</title></head><body><h1>%s</h1><p>%s</p><p>%s</p><p>%s</p>'
            '<table border="1">%s</table></body></html>') % (TITLE, TITLE, S1, S2, ACCENT, rows)


def make_epub(path):
    x = doc_html().replace('<!DOCTYPE html><html>', '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml">').replace('<meta charset="utf-8">', '')
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('mimetype', 'application/epub+zip')
        z.writestr('META-INF/container.xml', '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/c.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr('OEBPS/c.opf', '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="i"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="i">urn:uuid:4b1d0c1e-1111-4222-8333-123456789abc</dc:identifier><dc:title>%s</dc:title><dc:language>en</dc:language><meta property="dcterms:modified">2026-01-01T00:00:00Z</meta></metadata><manifest><item id="n" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="c" href="ch.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="c"/></spine></package>' % TITLE)
        z.writestr('OEBPS/nav.xhtml', '<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>n</title></head><body><nav epub:type="toc"><ol><li><a href="ch.xhtml">Start</a></li></ol></nav></body></html>')
        z.writestr('OEBPS/ch.xhtml', x)


def make_pdf(path):
    # written by hand: two A4 pages in Helvetica, the table on page 2 with ruled lines
    def text(x, y, size, s):
        return 'BT /F1 %d Tf %d %d Td (%s) Tj ET\n' % (size, x, y, s)
    p1 = text(72, 760, 22, PDF1[0]) + ''.join(text(72, 720 - 26 * i, 13, s) for i, s in enumerate(PDF1[1:]))
    p2 = text(72, 760, 13, PDF2[0])
    xs, top, rh = [72, 232, 352, 472], 720, 28
    for r, row in enumerate(PDFTABLE):
        p2 += ''.join(text(xs[c] + 8, top - rh * r - 19, 13, v) for c, v in enumerate(row))
    for r in range(len(PDFTABLE) + 1):
        p2 += '%d %d m %d %d l S\n' % (xs[0], top - rh * r, xs[-1], top - rh * r)
    for x in xs:
        p2 += '%d %d m %d %d l S\n' % (x, top, x, top - rh * len(PDFTABLE))
    objs = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [4 0 R 6 0 R] /Count 2 >>',
            '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>']
    for i, body in enumerate((p1, p2)):
        objs.append('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>' % (5 + 2 * i))
        objs.append('<< /Length %d >>\nstream\n%s\nendstream' % (len(body), body))
    out, offs = bytearray(b'%PDF-1.4\n'), []
    for n, o in enumerate(objs, 1):
        offs.append(len(out))
        out += ('%d 0 obj\n%s\nendobj\n' % (n, o)).encode('latin1')
    xref = len(out)
    out += ('xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1) + ''.join('%010d 00000 n \n' % o for o in offs)
            + 'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objs) + 1, xref)).encode()
    write(path, bytes(out))


def make_fodp(path):
    pages = ''.join('<draw:page draw:name="p%d" draw:master-page-name="M"><draw:frame svg:x="2cm" svg:y="4cm" svg:width="24cm" svg:height="4cm"><draw:text-box><text:p text:style-name="P">%s</text:p></draw:text-box></draw:frame></draw:page>' % (i, s) for i, s in enumerate((SLIDE1, SLIDE2)))
    ns = ' '.join('xmlns:%s="urn:oasis:names:tc:opendocument:xmlns:%s:1.0"' % (a, b) for a, b in [('office', 'office'), ('style', 'style'), ('text', 'text'), ('draw', 'drawing'), ('fo', 'xsl-fo-compatible'), ('svg', 'svg-compatible'), ('presentation', 'presentation')])
    write(path, '<?xml version="1.0" encoding="UTF-8"?><office:document %s office:version="1.3" office:mimetype="application/vnd.oasis.opendocument.presentation">'
          '<office:automatic-styles><style:page-layout style:name="L"><style:page-layout-properties fo:page-width="28cm" fo:page-height="15.75cm"/></style:page-layout>'
          '<style:style style:name="P" style:family="paragraph"><style:text-properties fo:font-size="32pt"/></style:style></office:automatic-styles>'
          '<office:master-styles><style:master-page style:name="M" style:page-layout-name="L"/></office:master-styles>'
          '<office:body><office:presentation>%s</office:presentation></office:body></office:document>' % (ns, pages))


def make_rar(path, tree):
    # RAR 4, stored: enough for any reader, and nothing free writes RAR
    def block(kind, flags, rest):
        h = struct.pack('<BHH', kind, flags, 7 + len(rest)) + rest
        return struct.pack('<H', zlib.crc32(h) & 0xffff) + h
    out = b'Rar!\x1a\x07\x00' + block(0x73, 0, b'\0' * 6)
    for name, data in tree.items():
        isdir = data is None
        n = name.rstrip('/').replace('/', '\\').encode('utf8')
        d = data or b''
        flags = 0x8000 | (0 if name.isascii() else 0x200) | (0xe0 if isdir else 0)
        rest = struct.pack('<IIBIIBBHI', len(d), len(d), 3, zlib.crc32(d), 0x58210000, 29, 0x30, len(n), 0o40755 if isdir else 0o100644) + n
        out += block(0x74, flags, rest) + d
    write(path, out + block(0x7b, 0x4000, b''))


random.seed(7)
TREE = {'hello.txt': b'hello from the archive\n', 'sub/': None, 'sub/deeper/': None, 'sub/deeper/data.bin': bytes(random.getrandbits(8) for _ in range(70000)),
        'space name é.txt': 'accents: àéîõü\n'.encode(), '.hidden': b'dot file\n', 'zero.txt': b'', 'emptydir/': None}
SINGLE = b'a single gzipped file, not a tar\n' * 50


def put_tree(root):
    for name, data in TREE.items():
        p = os.path.join(root, name)
        if data is None:
            os.makedirs(p, exist_ok=True)
        else:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            write(p, data)


def walk_tree(root):
    got = {}
    for base, dirs, files in os.walk(root):
        for n in dirs + files:
            p = os.path.join(base, n)
            need(not os.path.islink(p), 'unexpected symbolic link ' + n)
            rel = unicodedata.normalize('NFC', os.path.relpath(p, root))
            got[rel + ('/' if n in dirs else '')] = None if n in dirs else read(p)
    return got


def same_tree(got, root_names):
    want = {unicodedata.normalize('NFC', k): v for k, v in TREE.items()}
    got = {unicodedata.normalize('NFC', k): v for k, v in got.items() if k not in ('./', '.')}
    got = {(k[2:] if k.startswith('./') else k): v for k, v in got.items()}
    tops = {k.split('/')[0] for k in got}
    if len(tops) == 1 and next(iter(tops)) in root_names:   # one folder around everything, named after the input
        top = next(iter(tops)) + '/'
        got = {k[len(top):]: v for k, v in got.items() if k != top}
    for k in list(want):                                     # parent folders need no entry of their own
        if want[k] is None and k not in got and any(g.startswith(k) for g in got):
            got[k] = None
    missing, extra = sorted(set(want) - set(got)), sorted(set(got) - set(want))
    need(not missing and not extra, 'file list differs: missing %s, extra %s' % (missing, extra))
    wrong = [k for k in want if want[k] != got[k]]
    need(not wrong, 'bytes differ: %s' % wrong)


def make_archives():
    stage = WORK + '/stage'
    put_tree(stage)
    names = list(TREE)
    with zipfile.ZipFile(IN + '/x_zip_in.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for n in names:
            z.writestr(n, TREE[n] or b'')
    for path, mode in ((IN + '/x_tar_in.tar', 'w'), (IN + '/x_gz_in.tar.gz', 'w:gz')):
        with tarfile.open(path, mode, format=tarfile.PAX_FORMAT) as t:
            for n in names:
                t.add(os.path.join(stage, n), arcname=n.rstrip('/'), recursive=False)
    subprocess.run(['7zz', 'a', '-bso0', '-bsp0', IN + '/x_7z_in.7z', '.'], cwd=stage, check=True)
    make_rar(IN + '/x_rar_in.rar', TREE)
    with gzip.GzipFile(IN + '/x_gzs_in.txt.gz', 'wb', mtime=0) as g:
        g.write(SINGLE)
    put_tree(IN + '/x_folder_in')


def ff(*args):
    run(['ffmpeg', '-v', 'error', '-nostdin', '-y', *args])


def make_av(sources):
    boxes = ','.join('drawbox=x=%d:y=%d:w=%d:h=%d:color=0x%02x%02x%02x:t=fill' % ((i % 2) * VW // 2, (i // 2) * VH // 2, VW // 2, VH // 2, *c) for i, c in enumerate(COLOURS))
    video = ['-f', 'lavfi', '-i', 'color=c=white:s=%dx%d:r=25:d=%g,format=rgb24,%s' % (VW, VH, SECONDS, boxes)]
    tone = ['-f', 'lavfi', '-i', 'aevalsrc=0.5*sin(2*PI*440*t)|0.5*sin(2*PI*880*t):s=48000:d=%g' % SECONDS]
    h264 = ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac']
    enc = {'mp4': h264, 'mov': h264, 'm4v': h264 + ['-f', 'mp4'], 'mkv': h264,
           'webm': ['-c:v', 'libvpx-vp9', '-pix_fmt', 'yuv420p', '-c:a', 'libopus'],
           'avi': ['-c:v', 'mpeg4', '-q:v', '3', '-c:a', 'libmp3lame'], 'wmv': ['-c:v', 'wmv2', '-q:v', '3', '-c:a', 'wmav2'],
           'mpg': ['-c:v', 'mpeg2video', '-q:v', '3', '-c:a', 'mp2'], 'flv': ['-c:v', 'flv', '-q:v', '3', '-ar', '44100', '-c:a', 'libmp3lame']}
    for e in sources['video']:
        ff(*video, *tone, *enc[e], '-shortest', '%s/x_%s_in.%s' % (IN, e, e))
    aenc = {'mp3': ['-c:a', 'libmp3lame'], 'wav': ['-c:a', 'pcm_s16le'], 'ogg': ['-c:a', 'vorbis', '-strict', '-2'], 'm4a': ['-c:a', 'aac'],
            'flac': ['-c:a', 'flac'], 'opus': ['-c:a', 'libopus'], 'aiff': ['-c:a', 'pcm_s16be'], 'wma': ['-c:a', 'wmav2'], 'aac': ['-c:a', 'aac', '-f', 'adts']}
    for e in sources['audio']:
        ff(*tone, *aenc[e], '%s/x_%s_in.%s' % (IN, e, e))


def make_inputs(sources):
    p = lambda e: '%s/x_%s_in.%s' % (IN, e, e)
    write(p('html'), doc_html())
    write(p('txt'), '\n\n'.join([TITLE, S1, S2, ACCENT] + ['  '.join(r) for r in DOCTABLE]) + '\n')
    table = '\n'.join(['| %s | %s |' % tuple(DOCTABLE[0]), '|---|---|'] + ['| %s | %s |' % tuple(r) for r in DOCTABLE[1:]])
    write(p('md'), '# %s\n\n%s\n\n%s\n\n**%s**\n\n%s\n' % (TITLE, S1, S2, ACCENT, table))
    for e in ('docx', 'doc', 'rtf', 'odt'):
        run(['textutil', '-convert', e, '-output', p(e), p('html')])
    make_epub(p('epub'))
    make_pdf(p('pdf'))
    for e, sep in (('csv', ','), ('tsv', '\t')):
        s = io.StringIO()
        csv.writer(s, delimiter=sep, lineterminator='\n').writerows(SHEET)
        write(p(e), s.getvalue())
    for e in ('xlsx', 'xls', 'ods'):
        d = scratch()
        shutil.copy(p('csv'), '%s/x_%s_in.csv' % (d, e))
        shutil.move(office('%s/x_%s_in.csv' % (d, e), e, d, 'CSV:44,34,76,1'), p(e))
    for e in ('pptx', 'ppt'):
        d = scratch()
        make_fodp('%s/x_%s_in.fodp' % (d, e))
        shutil.move(office('%s/x_%s_in.fodp' % (d, e), e, d), p(e))
    write(p('png'), png_bytes(IW, IH))
    for e, f in (('jpg', 'jpeg'), ('tiff', 'tiff'), ('bmp', 'bmp'), ('gif', 'gif'), ('heic', 'heic')):
        run(['sips', '-s', 'format', f, p('png'), '--out', p(e)])
    run(['cwebp', '-quiet', '-lossless', p('png'), '-o', p('webp')])
    run(['avifenc', '-q', '95', p('png'), p('avif')])
    rects = ''.join('<rect x="%d" y="%d" width="%d" height="%d" fill="rgb(%d,%d,%d)"/>' % ((i % 2) * IW // 2, (i // 2) * IH // 2, IW // 2, IH // 2, *c) for i, c in enumerate(COLOURS))
    write(p('svg'), '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">%s</svg>' % (IW, IH, IW, IH, rects))
    write(p('srt'), ''.join('%d\n%s --> %s\n%s\n\n' % (i, a.replace('.', ','), b.replace('.', ','), t) for i, (a, b, t) in enumerate(CUES, 1)))
    write(p('vtt'), 'WEBVTT\n\n' + ''.join('%s --> %s\n%s\n\n' % c for c in CUES))
    make_archives()
    make_av(sources)


# ---------------------------------------------------------------- judging what comes out
class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text, self.rows, self.skip, self.cell, self.tags = [], [], 0, None, set()

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        if tag in ('script', 'style'):
            self.skip += 1
        if tag == 'tr':
            self.rows.append([])
        if tag in ('td', 'th'):
            self.cell = []

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.skip -= 1
        if tag in ('td', 'th') and self.cell is not None and self.rows:
            self.rows[-1].append(''.join(self.cell).strip())
            self.cell = None
        if tag in ('p', 'div', 'td', 'th', 'tr', 'li', 'h1', 'h2', 'h3', 'br'):
            self.text.append(' ')

    def handle_data(self, d):
        if not self.skip:
            self.text.append(d)
            if self.cell is not None:
                self.cell.append(d)


def parse_html(s):
    p = Page()
    p.feed(s)
    return p


def epub_text(path):
    with zipfile.ZipFile(path) as z:
        need(z.testzip() is None, 'broken zip')
        first = z.infolist()[0]
        need(first.filename == 'mimetype' and z.read('mimetype') == b'application/epub+zip', 'no leading mimetype entry: not a valid EPUB')
        root = ET.fromstring(z.read('META-INF/container.xml')).find('.//{*}rootfile').get('full-path')
        opf = ET.fromstring(z.read(root))
        items = {i.get('id'): i.get('href') for i in opf.findall('.//{*}manifest/{*}item')}
        text = []
        for ref in opf.findall('.//{*}spine/{*}itemref'):
            name = os.path.normpath(os.path.join(os.path.dirname(root), items[ref.get('idref')].replace('%20', ' ')))
            body = z.read(name)
            ET.fromstring(body)
            text.append(''.join(parse_html(body.decode('utf8')).text))
        return ' '.join(text)


def text_of(path, e):
    if e in ('docx', 'doc', 'rtf', 'odt'):
        magic(path, {'docx': b'PK', 'odt': b'PK', 'rtf': b'{\\rtf', 'doc': b'\xd0\xcf\x11\xe0'}[e], e.upper())
        if e == 'docx':
            need('word/document.xml' in zipfile.ZipFile(path).namelist(), 'no word/document.xml')
        if e == 'odt':
            need(zipfile.ZipFile(path).read('mimetype') == b'application/vnd.oasis.opendocument.text', 'wrong ODT mimetype')
        return run(['textutil', '-convert', 'txt', '-stdout', path])
    if e == 'epub':
        return epub_text(path)
    s = read(path).decode('utf8')
    if e == 'html':
        p = parse_html(s)
        need(p.tags & {'html', 'body', 'p', 'table', 'div', 'h1'}, 'no HTML markup')
        return ''.join(p.text)
    if e == 'md':
        need(not re.search(r'<(html|body|p|table|h1)\b', s), 'HTML, not Markdown')
        return re.sub(r'\\([^\w\s])', r'\1', s).replace('**', '').replace('__', '')
    return s


def has(text, phrases, where='the text'):
    t = norm(text)
    missing = [p for p in phrases if norm(p) not in t]
    need(not missing, 'missing from %s: %s; got %r' % (where, missing, t[:240]))


def pdf(path, pages=None):
    magic(path, b'%PDF', 'PDF')
    r = probe('pdf', path, scratch())
    need(r['pages'], 'PDF without pages')
    if pages:
        need(len(r['pages']) == pages, '%d pages, expected %d' % (len(r['pages']), pages))
    return r


def ocr_has(path, phrases):
    got = squash(probe('ocr', path)['text'])
    missing = [p for p in phrases if squash(p) not in got]
    need(not missing, 'Vision OCR of %s does not find %s; read %r' % (os.path.basename(path), missing, got[:240]))


UTI = {'png': 'public.png', 'jpg': 'public.jpeg', 'webp': 'org.webmproject.webp', 'heic': 'public.heic', 'tiff': 'public.tiff',
       'avif': 'public.avif', 'bmp': 'com.microsoft.bmp', 'gif': 'com.compuserve.gif'}


def colours(r, what):
    need(len(r['samples']) == 4, what + ' is blank')
    for want, got in zip(COLOURS, r['samples']):
        need(max(abs(a - b) for a, b in zip(want, got)) <= 45, 'wrong colours in %s: quarters are %s, expected %s' % (what, r['samples'], COLOURS))


def raster(path, e, size=None):
    r = probe('img', path)
    need(r['type'] == UTI[e], 'the file is %s, not %s' % (r['type'], e))
    if size:
        need((r['w'], r['h']) == size, 'size %dx%d, expected %dx%d' % (r['w'], r['h'], *size))
    else:
        need(r['w'] >= IW and abs(r['w'] / r['h'] - IW / IH) < 0.02, 'size %dx%d, expected the shape of %dx%d' % (r['w'], r['h'], IW, IH))
    colours(r, 'the picture')


def pdf_picture(path):
    r = probe('img', pdf(path, 1)['images'][0])
    colours(r, 'the PDF page')
    need(abs(r['boxw'] / r['boxh'] - IW / IH) < 0.04, 'picture on the page is %dx%d, wrong shape' % (r['boxw'], r['boxh']))


def number(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return norm(str(v))


def rows_are(rows, want, where):
    trimmed = []
    for r in rows:
        r = ['' if v is None else v for v in r]
        while r and r[-1] == '':
            r = r[:-1]
        if r:
            trimmed.append([number(v) for v in r])
    need(trimmed == [[number(v) for v in r] for r in want], '%s rows differ: %s' % (where, str(trimmed)[:300]))


def xlsx_sheets(path):
    magic(path, b'PK', 'XLSX')
    S = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        need('xl/workbook.xml' in names, 'no xl/workbook.xml')
        shared = []
        if 'xl/sharedStrings.xml' in names:
            shared = [''.join(t.text or '' for t in si.iter(S + 't')) for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall(S + 'si')]
        sheets = []
        for n in sorted(n for n in names if re.match(r'xl/worksheets/[^/]+\.xml$', n)):
            rows = []
            for row in ET.fromstring(z.read(n)).iter(S + 'row'):
                cells = {}
                for i, c in enumerate(row.findall(S + 'c')):
                    ref = re.match(r'[A-Z]+', c.get('r', ''))
                    col = i
                    if ref:
                        col = 0
                        for ch in ref.group():
                            col = col * 26 + ord(ch) - 64
                        col -= 1
                    v = c.findtext(S + 'v')
                    if c.get('t') == 's':
                        v = shared[int(v)]
                    elif c.get('t') == 'inlineStr':
                        v = ''.join(t.text or '' for t in c.iter(S + 't'))
                    cells[col] = v
                rows.append([cells.get(i, '') for i in range(max(cells, default=-1) + 1)])
            sheets.append(rows)
        return sheets


def ods_rows(path):
    magic(path, b'PK', 'ODS')
    T = '{urn:oasis:names:tc:opendocument:xmlns:table:1.0}'
    with zipfile.ZipFile(path) as z:
        need(z.read('mimetype') == b'application/vnd.oasis.opendocument.spreadsheet', 'wrong ODS mimetype')
        root = ET.fromstring(z.read('content.xml'))
    rows = []
    for row in root.iter(T + 'table-row'):
        r = []
        for c in row.findall(T + 'table-cell'):
            v = '\n'.join(''.join(p.itertext()) for p in c.findall('{*}p'))
            r += [v] * min(int(c.get(T + 'number-columns-repeated', 1)), 20)
        rows.append(r)
    return rows


def json_rows(x):
    if isinstance(x, dict):
        need(len(x) >= 1, 'empty JSON object')
        for k in ('rows', 'data'):
            if k in x:
                return json_rows(x[k])
        return json_rows(next(iter(x.values())))
    need(isinstance(x, list) and x, 'JSON holds no rows')
    if isinstance(x[0], dict):
        keys = list(x[0])
        return [keys] + [[o.get(k) for k in keys] for o in x]
    return x


def judge_sheet(path, e, to):
    if to == 'pdf':
        r = pdf(path)
        t = ' '.join(r['pages'])
        has(t, [v for row in SHEET for v in row], 'the PDF')
    elif to in ('csv', 'tsv'):
        rows_are(list(csv.reader(io.StringIO(read(path).decode('utf-8-sig'), newline=''), delimiter=',' if to == 'csv' else '\t')), SHEET, to)
    elif to == 'xlsx':
        rows_are(xlsx_sheets(path)[0], SHEET, to)
    elif to == 'xls':
        magic(path, b'\xd0\xcf\x11\xe0', 'XLS')
        out = office(path, 'csv:Text - txt - csv (StarCalc):44,34,76', scratch())
        rows_are(list(csv.reader(io.StringIO(read(out).decode('utf-8-sig')))), SHEET, to)
    elif to == 'ods':
        rows_are(ods_rows(path), SHEET, to)
    elif to == 'html':
        rows_are(parse_html(read(path).decode('utf8')).rows, SHEET, to)
    elif to == 'json':
        rows_are(json_rows(json.loads(read(path).decode('utf8'))), SHEET, to)
    else:
        raise Bad('no check for this target')


def pictures_of_pages(paths, to, per_page):
    need(len(paths) == len(per_page), '%d pictures for %d pages: %s' % (len(paths), len(per_page), [os.path.basename(p) for p in paths]))
    for path, phrases in zip(sorted(paths, key=lambda p: [int(x) if x.isdigit() else x for x in re.split(r'(\d+)', p)]), per_page):
        r = probe('img', path)
        need(r['type'] == UTI[to], 'the file is %s, not %s' % (r['type'], to))
        need(r['w'] >= 500 and r['h'] >= 250, 'page picture only %dx%d' % (r['w'], r['h']))
        ocr_has(path, phrases)


def judge_doc(paths, e, to):
    if to in ('png', 'jpg'):
        pictures_of_pages(paths, to, [[TITLE, S1, S2, 'Mango', 'Papaya', '317']])   # one page
        return
    path = one(paths)
    want = [TITLE, S1, S2, ACCENT] + [v for r in DOCTABLE for v in r]
    if to == 'pdf':
        has(' '.join(pdf(path)['pages']), want, 'the PDF')
    else:
        has(text_of(path, to), want)


def judge_pdf(paths, to):
    want = PDF1 + PDF2 + [v for r in PDFTABLE for v in r]
    if to in ('png', 'jpg'):
        pictures_of_pages(paths, to, [PDF1, PDF2 + ['Apple', 'Mango', 'Cherry', '10.75']])
        return
    path = one(paths)
    if to == 'xlsx':
        sheets = xlsx_sheets(path)
        rows = [[number(v) for v in r if v not in ('', None)] for s in sheets for r in s]
        for row in PDFTABLE:
            need([number(v) for v in row] in rows, 'table row %s not a row of cells; sheets: %s' % (row, str(sheets)[:300]))
    elif to == 'pptx':
        magic(path, b'PK', 'PPTX')
        n = len([x for x in zipfile.ZipFile(path).namelist() if re.match(r'ppt/slides/slide\d+\.xml$', x)])
        need(n == 2, '%d slides for 2 pages' % n)
        r = pdf(office(path, 'pdf', scratch()), 2)
        for i, phrases in enumerate((PDF1, PDF2 + ['Apple', 'Cherry', '10.75'])):
            if not all(squash(p) in squash(r['pages'][i]) for p in phrases):
                ocr_has(r['images'][i], phrases)
    else:
        has(text_of(path, to), want)


def judge_slides(paths, to):
    if to in ('png', 'jpg'):
        pictures_of_pages(paths, to, [[SLIDE1], [SLIDE2]])
        return
    path = one(paths)
    if to != 'pdf':
        magic(path, b'PK' if to == 'pptx' else b'\xd0\xcf\x11\xe0', to.upper())
        path = office(path, 'pdf', scratch())
    r = pdf(path, 2)
    has(r['pages'][0], [SLIDE1], 'slide 1')
    has(r['pages'][1], [SLIDE2], 'slide 2')


def judge_subtitle(path, to):
    s = read(path).decode('utf-8-sig').replace('\r\n', '\n').strip()
    blocks = [b.split('\n') for b in re.split(r'\n\s*\n', s)]
    if to == 'txt':
        need('-->' not in s and not re.search(r'\d\d:\d\d', s), 'time stamps left in the text')
        need([l.strip() for l in s.split('\n') if l.strip()] == [c[2] for c in CUES], 'lines differ: %r' % s[:200])
        return
    if to == 'vtt':
        need(blocks[0][0].startswith('WEBVTT'), 'no WEBVTT header')
        blocks = blocks[1:]
    got = []
    for b in blocks:
        if '-->' not in b[0]:
            need(len(b) > 1 and '-->' in b[1], 'bad cue %r' % b)
            b = b[1:]
        stamp = r'(\d\d:\d\d:\d\d%s\d{3})' % (',' if to == 'srt' else r'\.')
        m = re.match(stamp + r' --> ' + stamp, b[0])
        need(m, 'bad time line %r' % b[0])
        got.append((m[1].replace(',', '.'), m[2].replace(',', '.'), '\n'.join(b[1:])))
    need(got == CUES, 'cues differ: %s' % got)


def judge_archive(paths, e, to):
    path = one(paths)
    single = e == 'gzs'
    d = scratch()
    if to == 'folder':
        need(os.path.isdir(path) or single, 'not a folder')
        got = walk_tree(path) if os.path.isdir(path) else {os.path.basename(path): read(path)}
    elif to == 'zip':
        with zipfile.ZipFile(path) as z:
            need(z.testzip() is None, 'broken zip')
            got = {i.filename: None if i.is_dir() else z.read(i) for i in z.infolist()}
            # names without the UTF-8 flag are read as cp437 by Python
            got = {(k if z.getinfo(k).flag_bits & 0x800 or k.isascii() else k.encode('cp437').decode('utf8', 'replace')): v for k, v in got.items()}
    elif to in ('tar', 'gz'):
        if to == 'gz':
            magic(path, b'\x1f\x8b', 'gzip')
            need(path.endswith(('.tar.gz', '.tgz', '.gz')), 'name ' + os.path.basename(path))
        with tarfile.open(path, 'r:' if to == 'tar' else 'r:gz') as t:
            got = {}
            for m in t:
                need(m.isfile() or m.isdir(), 'unexpected entry type ' + m.name)
                if m.name != '.':
                    got[m.name + ('/' if m.isdir() else '')] = t.extractfile(m).read() if m.isfile() else None
    elif to == '7z':
        magic(path, b'7z\xbc\xaf\x27\x1c', '7z')
        run(['7zz', 'x', '-bso0', '-bsp0', '-o' + d, path])
        got = walk_tree(d)
    else:
        raise Bad('no check for this target')
    if single:
        files = {k: v for k, v in got.items() if v is not None}
        need(len(files) == 1 and next(iter(files.values())) == SINGLE, 'expected the one file with its bytes, got %s' % list(got))
        need(next(iter(files)).endswith('.txt'), 'file lost its .txt name: %s' % list(files))
    else:
        same_tree(got, {'x_%s_in' % e})


def streams(path):
    return json.loads(run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', path]))


def tone(path):
    raw = run(['ffmpeg', '-v', 'error', '-nostdin', '-i', path, '-vn', '-f', 's16le', '-ac', '2', '-ar', '16000', '-'], text=False)
    a = array.array('h', raw)
    dur = len(a) / 2 / 16000
    need(abs(dur - SECONDS) <= 0.25, 'sound lasts %.2f s, expected %g' % (dur, SECONDS))
    for ch, hz in ((0, 440), (1, 880)):
        mid = a[ch::2][8000:40000]
        rms = (sum(x * x for x in mid) / len(mid)) ** 0.5
        need(rms > 4000, 'channel %d is too quiet (rms %.0f of about 11500)' % (ch + 1, rms))
        ups = sum(1 for x, y in zip(mid, mid[1:]) if x < 0 <= y)
        f = ups / (len(mid) / 16000)
        need(abs(f - hz) <= 8, 'channel %d plays %.0f Hz, expected %d' % (ch + 1, f, hz))


FORMAT = {'mp4': 'mp4', 'mov': 'mov', 'mkv': 'matroska', 'webm': 'webm', 'avi': 'avi', 'wmv': 'asf', 'gif': 'gif', 'mp3': 'mp3',
          'wav': 'wav', 'ogg': 'ogg', 'm4a': 'm4a', 'flac': 'flac', 'opus': 'ogg', 'aiff': 'aiff', 'wma': 'asf'}
VCODEC = {'mp4': r'h264|hevc|av1', 'mov': r'h264|hevc|prores', 'mkv': r'h264|hevc|av1|vp9|vp8', 'webm': r'vp8|vp9|av1',
          'avi': r'mpeg4|h264|msmpeg4.*|mjpeg', 'wmv': r'wmv\d|msmpeg4.*|vc1', 'gif': r'gif'}
ACODEC = {'mp4': r'aac|mp3|alac', 'mov': r'aac|alac|pcm_.*', 'mkv': r'aac|mp3|opus|vorbis|flac|ac3', 'webm': r'opus|vorbis',
          'avi': r'mp3|aac|ac3|pcm_.*', 'wmv': r'wma.*', 'mp3': r'mp3', 'wav': r'pcm_.*le|pcm_u8', 'ogg': r'vorbis|opus|flac',
          'm4a': r'aac|alac', 'flac': r'flac', 'opus': r'opus', 'aiff': r'pcm_.*be', 'wma': r'wma.*'}
NATIVE = {'mp4', 'mov', 'm4a', 'mp3', 'wav', 'aiff', 'flac'}


def judge_media(path, group, to):
    info = streams(path)
    fmt = info['format']['format_name']
    need(FORMAT[to] in fmt.split(','), 'container is %s, not %s' % (fmt, to))
    if to in ('mkv', 'webm'):
        magic(path, b'\x1a\x45\xdf\xa3', 'Matroska')
        need((b'webm' in read(path)[:64]) == (to == 'webm'), 'wrong Matroska DocType')
    v = [s for s in info['streams'] if s['codec_type'] == 'video' and not s.get('disposition', {}).get('attached_pic')]
    a = [s for s in info['streams'] if s['codec_type'] == 'audio']
    if to in VCODEC:
        need(len(v) == 1, '%d video streams' % len(v))
        need(re.fullmatch(VCODEC[to], v[0]['codec_name']), 'video codec ' + v[0]['codec_name'])
        w, h = v[0]['width'], v[0]['height']
        if to == 'gif':
            need(abs(w / h - VW / VH) < 0.02, 'shape %dx%d' % (w, h))
        else:
            need((w, h) == (VW, VH), 'size %dx%d, expected %dx%d' % (w, h, VW, VH))
        dur = float(info['format'].get('duration', 0))
        need(abs(dur - SECONDS) <= 0.3, 'duration %.2f s, expected %g' % (dur, SECONDS))
        frame = scratch() + '/f.png'
        ff('-ss', '1.5', '-i', path, '-frames:v', '1', frame)
        colours(probe('img', frame), 'the frame at 1.5 s')
    else:
        need(not v, 'audio file has a video stream')
    if to == 'gif':
        need(not a, 'GIF with sound')
    else:
        need(len(a) == 1, '%d audio streams' % len(a))
        need(re.fullmatch(ACODEC[to], a[0]['codec_name']), 'audio codec ' + a[0]['codec_name'])
        tone(path)
    if to in NATIVE:
        r = probe('av', path)
        need(r['playable'], 'AVFoundation says it is not playable')
        need(abs(r['duration'] - SECONDS) <= 0.3, 'AVFoundation duration %.2f s' % r['duration'])
    if to in ('wav', 'aiff', 'mp3', 'm4a', 'flac'):
        run(['afinfo', path])


def one(paths):
    need(len(paths) == 1, 'expected one output, got %d: %s' % (len(paths), [os.path.basename(p) for p in paths]))
    return paths[0]


def judge(group, e, to, paths):
    if to != 'folder':
        paths = [f for p in paths for f in ([os.path.join(p, n) for n in sorted(os.listdir(p))] if os.path.isdir(p) else [p])]
        for p in paths:
            ext = os.path.splitext(p)[1][1:].lower()
            need(ext == to, 'written with extension .%s' % ext)
            need(os.path.getsize(p) > 0, 'empty file')
    if group == 'doc':
        judge_doc(paths, e, to)
    elif group == 'pdf':
        judge_pdf(paths, to)
    elif group == 'sheet':
        judge_sheet(one(paths), e, to)
    elif group == 'slide':
        judge_slides(paths, to)
    elif group == 'image':
        p = one(paths)
        if to == 'pdf':
            pdf_picture(p)
        else:
            raster(p, to, None if e == 'svg' else (IW, IH))
    elif group == 'subtitle':
        judge_subtitle(one(paths), to)
    elif group == 'archive':
        judge_archive(paths, e, to)
    else:
        judge_media(one(paths), group, to)


# ---------------------------------------------------------------- the pairs
GROUP = {'Documents': 'doc', 'PDF': 'pdf', 'Spreadsheets': 'sheet', 'Slides': 'slide', 'Images': 'image', 'Subtitles': 'subtitle',
         'Archives': 'archive', 'Video': 'video', 'Audio': 'audio'}


def readme_table():
    text = read(REPO + '/README.md').decode()
    section = text.split('## What converts to what')[1].split('\n## ')[0]
    rows, group = [], None
    for line in section.split('\n'):
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) != 2 or cells[0] == 'From' or set(cells[0]) <= {'-'}:
            continue
        if cells[0].startswith('**'):
            group = GROUP[cells[0].strip('*')]
            continue
        rows.append((group, cells[0], cells[1]))
    return rows


def pairs():
    app = json.loads(run(['node', '-e', 'process.stdout.write(JSON.stringify(require(process.argv[1]).TARGET_ORDER))', REPO + '/src/features/conversion/catalog/formats.js']))
    listed, notes, out, sources = set(), [], [], {}
    for group, froms, tos in readme_table():
        names = [f.strip().lower() for f in froms.split(',')]
        sources.setdefault(group, []).extend(names)
        for e in names:
            listed.add(e)
            if tos.startswith('The other'):
                claimed = [x for x in names if x != e] + (['gif', 'mp3'] if group == 'video' else [])
                offered = [x for x in app[e] if x != e]
                if set(claimed) != set(offered):
                    notes.append('%s: README claims %s more than the app offers; app offers %s more than README' % (e, sorted(set(claimed) - set(offered)) or 'nothing', sorted(set(offered) - set(claimed)) or 'nothing'))
            else:
                claimed = ['folder' if t.strip().startswith('Folder') else t.strip().lower() for t in tos.split(',')]
                offered = app[e]
                if claimed != offered:
                    notes.append('%s: README %s, formats.js %s' % (e, claimed, offered))
                offered = claimed
            out += [(group, e, to) for to in offered]
    for e in sorted(set(app) - listed):
        notes.append('formats.js has a source README does not list: ' + e)
    out += [('archive', 'gzs', to) for to in ('folder', 'zip', '7z', 'tar')]   # a .gz that is not a tar is a GZ too
    return out, sources, app, notes


def source_path(e):
    special = {'gz': 'x_gz_in.tar.gz', 'gzs': 'x_gzs_in.txt.gz', 'folder': 'x_folder_in'}
    return IN + '/' + special.get(e, 'x_%s_in.%s' % (e, e))


def fingerprint():
    h = {}
    for base, dirs, files in os.walk(IN):
        for n in dirs:
            h[os.path.join(base, n)] = 'dir'
        for n in files:
            p = os.path.join(base, n)
            h[p] = hashlib.sha256(read(p)).hexdigest()
    return h


def fixtures(all_sources):
    # the checks are run on the inputs themselves, so that a bad input or a bad check is not blamed on the app
    bad = 0
    for group, e in all_sources:
        p = source_path(e)
        try:
            if group == 'doc':
                has(text_of(p, e), [TITLE, S1, S2, 'Mango', '317'])
            elif group == 'pdf':
                r = pdf(p, 2)
                has(' '.join(r['pages']), PDF1 + PDF2)
                ocr_has(r['images'][1], PDF2 + ['Apple', 'Mango', 'Cherry', '10.75'])
                ocr_has(r['images'][0], PDF1)
            elif group == 'sheet':
                judge_sheet(p, e, e)
            elif group == 'slide':
                judge_slides([p], e)
            elif group == 'image' and e != 'svg':
                raster(p, e, (IW, IH))
            elif group == 'subtitle':
                judge_subtitle(p, e)
            elif group == 'archive':
                if e == 'rar':
                    d = scratch()
                    run(['bsdtar', '-xf', p, '-C', d])
                    same_tree(walk_tree(d), set())
                    d = scratch()
                    run(['7zz', 'x', '-bso0', '-bsp0', '-o' + d, p])
                    same_tree(walk_tree(d), set())
                elif e not in ('folder', 'gzs'):
                    judge_archive([p], e, e)
                elif e == 'folder':
                    same_tree(walk_tree(p), set())
            elif group in ('video', 'audio'):
                s = streams(p)
                tone(p)
                if group == 'video':
                    frame = scratch() + '/f.png'
                    ff('-ss', '1.5', '-i', p, '-frames:v', '1', frame)
                    colours(probe('img', frame), 'the frame')
        except Exception as x:
            bad += 1
            print('FIXTURE-FAIL %s: %s' % (e, x))
    print('fixture checks: %d inputs, %d failed' % (len(all_sources), bad))
    return bad


def controls():
    # wrong outputs on purpose: every check has to turn each one down, or its "ok" means nothing
    d = scratch()
    src = lambda e: source_path(e)
    flipped = d + '/flipped.png'
    ff('-i', src('png'), '-vf', 'hflip', flipped)
    half = d + '/half.png'
    write(half, png_bytes(IW // 2, IH // 2))
    other = d + '/other.csv'
    write(other, read(src('csv')).replace(b'1.25', b'1.26'))
    swapped = d + '/swapped.wav'
    ff('-i', src('wav'), '-af', 'pan=stereo|c0=c1|c1=c0', swapped)
    changed, short = d + '/changed.zip', d + '/short.zip'
    for path, edit in ((changed, lambda n, b: b[:-1] + b'?' if n == 'hello.txt' else b), (short, lambda n, b: None if n == 'zero.txt' else b)):
        with zipfile.ZipFile(path, 'w') as z:
            for n, b in TREE.items():
                b = edit(n, b or b'')
                if b is not None:
                    z.writestr(n, b)
    mirrored = d + '/mirrored.mp4'
    ff('-i', src('mp4'), '-vf', 'hflip', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'copy', mirrored)
    pages = pdf(src('pdf'))['images']
    cases = {
        'mirrored picture': lambda: raster(flipped, 'png', (IW, IH)),
        'half size picture': lambda: raster(half, 'png', (IW, IH)),
        'wrong picture format': lambda: raster(src('png'), 'jpg', (IW, IH)),
        'text page as a picture PDF': lambda: pdf_picture(src('pdf')),
        'OCR of a missing sentence': lambda: ocr_has(pages[0], [SLIDE1]),
        'pages in the wrong order': lambda: pictures_of_pages([pages[1], pages[0]], 'png', [PDF1, PDF2]),
        'document without the table': lambda: judge_doc([src('pptx')], 'pptx', 'pdf'),
        'one changed table value': lambda: judge_sheet(other, 'csv', 'csv'),
        'channels swapped': lambda: tone(swapped),
        'mirrored video': lambda: judge_media(mirrored, 'video', 'mp4'),
        'video as the wrong container': lambda: judge_media(src('mkv'), 'video', 'mp4'),
        'archive with a changed byte': lambda: judge_archive([changed], 'zip', 'zip'),
        'archive with a file missing': lambda: judge_archive([short], 'zip', 'zip'),
        'SRT offered as VTT': lambda: judge_subtitle(src('srt'), 'vtt'),
        'other text in place of the PDF source': lambda: judge_pdf([src('docx')], 'txt'),
    }
    bad = 0
    for name, case in cases.items():
        try:
            case()
            bad += 1
            print('CONTROL-FAIL accepted: ' + name)
        except Bad as why:
            print('control rejected %s: %s' % (name, str(why).replace(chr(10), ' ')[:110]))
    print('negative controls: %d, %d wrongly accepted' % (len(cases), bad))
    return bad


def convert(to, files, outdir):
    os.makedirs(outdir)
    t = time.time()
    try:
        r = subprocess.run([APP, '--headless', '--to=' + to, '--out-dir=' + outdir, *files], capture_output=True, text=True, timeout=600, errors='replace')
        rc, out, err = r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired as x:
        dec = lambda b: b.decode('utf8', 'replace') if isinstance(b, bytes) else (b or '')
        rc, out, err = 'timeout after 600 s', dec(x.stdout), dec(x.stderr)
    print('  --to=%s: %d files, exit %s, %.0f s' % (to, len(files), rc, time.time() - t), flush=True)
    return rc, [l for l in out.split('\n') if l.strip()], err


def main():
    todo, sources, app, notes = pairs()
    for n in notes:
        print('README-vs-app ' + n)
    all_sources = list(dict.fromkeys((g, e) for g, e, _ in todo))
    make_inputs(sources)
    bad_fixtures = fixtures(all_sources) + controls()
    before = fingerprint()
    print(run([APP, '--version']).strip())

    # what the installed app says it offers, asked with a target nothing has
    rc, _, err = convert('zzz', [source_path(e) for _, e in all_sources], OUT + '/_offers')
    for _, e in all_sources:
        m = re.search(re.escape(source_path(e)) + r': cannot be converted to zzz(?: \(possible: ([^)]*)\))?', unicodedata.normalize('NFC', err))
        offered = m[1].split(', ') if m and m[1] else []
        want = app['gz' if e == 'gzs' else e]
        if sorted(offered) != sorted(want):
            print('INSTALLED-APP %s: offers %s, formats.js %s' % (e, offered, want))

    results = {}
    by_target = {}
    for g, e, to in todo:
        by_target.setdefault(to, []).append((g, e))
    for to, items in by_target.items():
        outdir = os.path.realpath(OUT) + '/' + to
        files = [source_path(e) for _, e in items]
        rc, printed, err = convert(to, files, outdir)
        claimed = set()
        for g, e in items:
            stem = 'x_%s_in' % e
            mine = [p for p in printed if os.path.realpath(p).startswith(outdir + '/') and re.match(re.escape(stem) + r'($|[ ./_-])', os.path.relpath(os.path.realpath(p), outdir))]
            claimed.update(mine)
            said = [l for l in err.split('\n') if os.path.basename(source_path(e)) in l]
            try:
                need(mine, 'nothing written: ' + (' / '.join(said) or err.strip()[-300:] or 'exit %s' % rc))
                need(all(os.path.exists(p) for p in mine), 'a printed path does not exist')
                need(not any('cannot' in l or 'failed' in l.lower() for l in said), 'reported an error: ' + ' / '.join(said))
                judge(g, e, to, mine)
                results[g, e, to] = None
            except Exception as x:
                results[g, e, to] = str(x) if isinstance(x, Bad) else '%s: %s' % (type(x).__name__, x)
            print('%-4s %s -> %s%s' % ('ok' if results[g, e, to] is None else 'FAIL', e, to, '' if results[g, e, to] is None else ': ' + results[g, e, to].replace('\n', ' | ')[:600]), flush=True)
        stray = [p for p in printed if p not in claimed]
        if stray:
            print('NOTE --to=%s printed paths that belong to no input: %s' % (to, stray))
        ok = all(results[g, e, to] is None for g, e in items)
        if ok and rc != 0:
            results['exit', to, to] = 'exit %s although every output is good: %s' % (rc, err[-300:])
            print('FAIL --to=%s %s' % (to, results['exit', to, to]))

    after = fingerprint()
    changed = sorted(set(k for k in set(before) | set(after) if before.get(k) != after.get(k)))
    print('inputs: %s' % ('unchanged (%d files and folders, SHA-256), nothing added beside them' % len(before) if not changed else 'FAIL changed: %s' % changed))

    print('\n=== totals ===')
    per = {}
    for (g, e, to), why in results.items():
        c = per.setdefault(g, [0, 0])
        c[0 if why is None else 1] += 1
    for g, (ok, no) in per.items():
        print('%-9s ok %3d  FAIL %3d' % (g, ok, no))
    failed = {k: v for k, v in results.items() if v is not None}
    print('pairs checked %d, passed %d, failed %d; fixture failures %d' % (len(results), len(results) - len(failed), len(failed), bad_fixtures))
    for (g, e, to), why in failed.items():
        print('FAILED %s -> %s: %s' % (e, to, why.replace('\n', ' | ')[:600]))
    sys.exit(1 if failed or changed or bad_fixtures else 0)


main()
