# SPDX-License-Identifier: AGPL-3.0-or-later
# Edge cases against the installed app, used the way a user uses it. See ../edge.sh. Runs with the system's python3.
import hashlib, io, json, os, plistlib, re, shutil, signal, stat, subprocess, sys, tarfile, time, traceback, unicodedata, zipfile

APP = "/Applications/Kumquat.app"
BIN = APP + "/Contents/MacOS/Kumquat"
ENGINES = APP + "/Contents/Resources/engines"
PY = ENGINES + "/python/bin/python3"
FFMPEG = ENGINES + "/bin/ffmpeg"
SEVENZ = ENGINES + "/bin/7zz"
LO = "/Applications/LibreOffice.app"
HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
W = HOME + "/kq-edge"
FX = W + "/fx"
TMP = W + "/tmp"
HELPERS = r"Kumquat\.app/Contents|LibreOffice\.app/Contents/MacOS/soffice"

counts = {"ok": 0, "FAIL": 0, "NOTE": 0}
failures = []
started = time.time()


def say(kind, name, detail=""):
    counts[kind] += 1
    detail = re.sub(r"\s+", " ", detail).strip()[:400]
    line = "%-4s %s%s" % (kind, name, (" | " + detail) if detail else "")
    print(line, flush=True)
    if kind == "FAIL":
        failures.append(line)


def check(name, good, detail="", bad="FAIL"):
    say("ok" if good else bad, name, "" if good else detail)
    return good


class R:
    def __init__(self, rc, out, err, timed_out, secs):
        self.rc, self.out, self.err, self.timed_out, self.secs = rc, out, err, timed_out, secs

    @property
    def paths(self):
        return [l for l in self.out.split("\n") if l.startswith("/")]

    @property
    def said(self):
        """The app's last line about a file (Chromium may log its own lines after it)."""
        lines = [l for l in self.err.strip().splitlines() if l.startswith(W)]
        return (lines or self.err.strip().splitlines() or [""])[-1]

    def msg(self):
        return "rc=%s%s %.0fs stderr=%r" % (self.rc, " TIMEOUT" if self.timed_out else "", self.secs, self.err.strip()[-300:])


def base_env(extra=None):
    env = dict(os.environ)
    env["TMPDIR"] = TMP + "/"
    env.pop("PYTHONDONTWRITEBYTECODE", None)          # the app must get what a user's app gets
    env.update(extra or {})
    return env


def spawn(argv, env=None, cwd=None):
    def reset():
        for s in (signal.SIGINT, signal.SIGQUIT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(s, signal.SIG_DFL)
        os.setpgrp()
    return subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=env or base_env(), cwd=cwd, preexec_fn=reset)


def finish(p, timeout, t0):
    timed_out = False
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        subprocess.run(["pkill", "-9", "-f", HELPERS])
        try:
            out, err = p.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            out, err = b"", b""
    return R(p.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace"), timed_out, time.time() - t0)


def run(argv, timeout=90, env=None, cwd=None):
    t0 = time.time()
    return finish(spawn(argv, env, cwd), timeout, t0)


def kq(to, files, out=None, timeout=90, **kw):
    argv = [BIN, "--headless", "--to=" + to]
    if out:
        argv.append("--out-dir=" + out)
    return run(argv + list(files), timeout, **kw)


def helpers_alive(wait=6):
    end = time.time() + wait
    while True:
        r = subprocess.run(["pgrep", "-fl", HELPERS], capture_output=True, text=True)
        if not r.stdout.strip():
            return ""
        if time.time() > end:
            return r.stdout.strip()[:300]
        time.sleep(0.5)


def temp_left():
    return [n for n in os.listdir(TMP) if n.startswith("kumquat-")]


VOLUME_OWN = {".fseventsd", ".Spotlight-V100", ".Trashes", ".TemporaryItems", ".DocumentRevisions-V100"}      # macOS's, on a mounted volume


def clear_temp():
    for n in temp_left():
        shutil.rmtree(TMP + "/" + n, ignore_errors=True)
        if os.path.exists(TMP + "/" + n):
            os.remove(TMP + "/" + n)


def snapshot(root):
    found = {}
    for base, dirs, files in os.walk(root):
        dirs[:] = [n for n in dirs if n not in VOLUME_OWN]
        for n in dirs + files:
            p = os.path.join(base, n)
            st = os.lstat(p)
            rel = os.path.relpath(p, root)
            if stat.S_ISLNK(st.st_mode):
                found[rel] = ("link", os.readlink(p))
            elif stat.S_ISDIR(st.st_mode):
                found[rel] = ("dir", "")
            else:
                try:
                    with open(p, "rb") as f:
                        h = hashlib.sha1()
                        for block in iter(lambda: f.read(1 << 20), b""):
                            h.update(block)
                    found[rel] = ("file", h.hexdigest())
                except OSError:
                    found[rel] = ("file", "unreadable %d" % st.st_size)
    return found


ncase = 0


def case_dir(*copies, **named):
    """A fresh folder with in/ and out/. copies: fixtures put in in/ under their own names; named: new name -> fixture or bytes."""
    global ncase
    ncase += 1
    d = "%s/c/%03d" % (W, ncase)
    os.makedirs(d + "/in")
    os.makedirs(d + "/out")
    for c in copies:
        shutil.copy(os.path.join(FX, c), d + "/in/" + c)
    return d


def put(path, data):
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    return path


def fx(name, d, as_name=None):
    p = d + "/in/" + (as_name or name)
    shutil.copy(FX + "/" + name, p)
    return p


RAW = re.compile(r"\n\s+at |Traceback|TypeError|ReferenceError|RangeError|Cannot read properties|is not a function|\[object Object\]|Segmentation|FATAL|Unhandled", re.M)
JARGON = re.compile(r"\bE[A-Z]{3,}:|(?i:Error opening|Invalid argument|Input buffer|Input file contains|moov atom|ended with code|unknown error)")


def convert(name, to, files, d, expect="ok", timeout=90, out=True, env=None, cwd=None, outdir=None):
    """One call, with the promises checked: originals unchanged, no temp or partial file, no helper left, a plain failure.
    expect: ok | fail | either. Returns (R, passed) where passed means nothing was reported as FAIL."""
    before = snapshot(d)
    outdir = outdir or (d + "/out" if out else None)
    r = kq(to, files, outdir, timeout, env=env, cwd=cwd)
    after = snapshot(d)
    bad, notes = [], []
    changed = [k for k, v in before.items() if after.get(k) != v and v[0] != "dir"]
    if changed:
        bad.append("changed or removed existing %s" % changed[:3])
    new = [k for k in after if k not in before]
    if r.timed_out:
        bad.append("hang (limit %ds)" % timeout)
    elif r.rc not in (0, 1):
        bad.append("exit code %s" % r.rc)
    if RAW.search(r.err):
        bad.append("raw program error on stderr")
    if expect == "ok" and r.rc != 0:
        bad.append("expected success")
    if expect == "fail" and r.rc == 0:
        bad.append("expected a failure, got success: %s" % r.out.strip()[:200])
    if r.rc == 1:
        if not r.err.strip():
            bad.append("failed without a message")
        if len(files) == 1:
            stray = [k for k in new if after[k][0] == "file"]
            if stray:
                bad.append("partial file left %s" % stray[:3])
            elif new:
                notes.append("folder left behind after failure %s" % new[:3])
        if JARGON.search(r.err):
            notes.append("technical wording")
    if r.rc == 0:
        for p in ([] if any("\n" in f for f in files) else r.paths):
            if not os.path.exists(p) or (os.path.isfile(p) and os.path.getsize(p) == 0 and not p.endswith((".txt", ".md", ".csv", ".tsv"))):
                bad.append("printed %s but it is missing or empty" % os.path.basename(p))
    if temp_left():
        bad.append("temp files left %s" % temp_left()[:3])
        clear_temp()
    left = helpers_alive()
    if left:
        bad.append("helper left running: " + left)
        subprocess.run(["pkill", "-9", "-f", HELPERS])
    if bad:
        say("FAIL", name, "; ".join(bad + notes) + " | " + r.msg())
    elif notes:
        say("NOTE", name, "; ".join(notes) + " | " + r.msg())
    elif r.rc == 1:
        say("ok", name, "refused: " + r.err.strip()[-220:])
    elif expect == "either":
        say("NOTE", name, "succeeded | " + r.msg())
    else:
        say("ok", name, "%.0fs" % r.secs if r.secs > 10 else "")
    return r, not bad


def planted():
    """Anything called 'planted' that an archive managed to write outside the folder it was unpacked into."""
    return subprocess.run(["find", W, "/private/tmp", "-name", "planted", "-not", "-path", "*/out/*"], capture_output=True, text=True, timeout=60).stdout.strip()


def probe(*paths):
    r = subprocess.run([PY, "-I", "-B", HERE + "/probe.py"] + list(paths), capture_output=True, text=True, timeout=120)
    got = [json.loads(l) for l in r.stdout.splitlines()]
    return got if len(got) == len(paths) else [{"error": r.stderr[-200:]}] * len(paths)


def near(px, rgb, tol=60):
    return all(abs(a - b) <= tol for a, b in zip(px[:3], rgb))


def read(p):
    with open(p, "rb") as f:
        return f.read().decode("utf-8-sig", "replace")


def docx_text(p):
    with zipfile.ZipFile(p) as z:
        return re.sub(r"<[^>]+>", "", z.read("word/document.xml").decode("utf-8", "replace").replace("</w:p>", "\n"))


def ff(*args):
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y"] + list(args), check=True, timeout=120, cwd=FX)


def media_info(p):
    return subprocess.run([FFMPEG, "-hide_banner", "-i", p], capture_output=True, text=True, timeout=60).stderr


def setup():
    subprocess.run(["chflags", "-R", "nouchg", W], capture_output=True)
    subprocess.run(["chmod", "-R", "u+rwX", W], capture_output=True)
    shutil.rmtree(W, ignore_errors=True)
    os.makedirs(FX)
    os.makedirs(TMP)
    subprocess.run([PY, "-I", "-B", HERE + "/fixtures.py", FX], check=True, timeout=240)
    ff("-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "640x360", "-r", "12", "-i", "small.rgb", "-i", "tone.wav", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "clip.mp4")
    ff("-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "640x360", "-r", "12", "-i", "small.rgb", "-c:v", "libx264", "-pix_fmt", "yuv420p", "silent.mp4")
    ff("-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "321x241", "-r", "12", "-i", "odd.rgb", "-c:v", "libx264", "-pix_fmt", "yuv444p", "odd.mp4")
    ff("-i", "tone.wav", "-c:a", "libmp3lame", "tone.mp3")
    ff("-stream_loop", "400", "-i", "clip.mp4", "-c", "copy", "long.mp4")
    put(FX + "/data.csv", "name,qty\napple,3\npear,5\n")
    put(FX + "/note.md", "# Title\n\nKumquat converts **files**.\n\n- one\n- two\n")
    put(FX + "/sub.srt", "1\n00:00:01,000 --> 00:00:02,000\nHello\n")
    put(FX + "/memo.rtf", "{\\rtf1\\ansi Hello from a rich text memo.\\par}")
    with zipfile.ZipFile(FX + "/good.zip", "w") as z:
        z.writestr("a.txt", "alpha")
        z.writestr("sub/b.txt", "beta")


# ---- cases ----------------------------------------------------------------------------------------

KINDS = [("text.pdf", "txt"), ("photo.png", "jpg"), ("photo.jpg", "png"), ("photo.heic", "jpg"), ("anim.gif", "png"), ("clip.mp4", "mp3"),
         ("tone.wav", "mp3"), ("data.csv", "xlsx"), ("good.zip", "folder"), ("sub.srt", "vtt"), ("note.md", "pdf"), ("memo.rtf", "pdf")]


def bad_files():
    for name, to in KINDS:
        ext = name.rsplit(".", 1)[1]
        d = case_dir()
        put(d + "/in/empty." + ext, b"")
        convert("empty .%s -> %s" % (ext, to), to, [d + "/in/empty." + ext], d, "fail")
    d = case_dir()
    for ext in ("docx", "xlsx", "pptx", "7z", "tar", "gz", "rar", "epub", "vtt", "svg", "webp", "tiff", "bmp"):
        to = {"7z": "folder", "tar": "folder", "gz": "folder", "rar": "folder", "docx": "pdf", "xlsx": "csv", "pptx": "pdf", "epub": "txt", "vtt": "srt"}.get(ext, "png")
        d = case_dir()
        put(d + "/in/junk." + ext, b"this is not really a ." + ext.encode() + b" file\n" * 5)
        convert("text under the name .%s -> %s" % (ext, to), to, [d + "/in/junk." + ext], d, "either" if ext in ("gz", "docx", "pptx") else "fail")
    for ext, to in [("docx", "pdf"), ("pptx", "pdf"), ("xlsx", "pdf"), ("odt", "pdf"), ("doc", "pdf")]:
        d = case_dir()
        put(d + "/in/noise." + ext, bytes((i * 131 + i // 251) % 256 for i in range(5000)))
        convert("binary noise named .%s -> %s" % (ext, to), to, [d + "/in/noise." + ext], d, "fail")
    # Truncated to half, with a good file in the same call.
    made = case_dir()
    for name, to in [("note.md", "docx"), ("data.csv", "xlsx")]:
        kq(to, [fx(name, made)], made + "/out")
    for src, to in [("text.pdf", "txt"), ("long.pdf", "png"), ("photo.png", "jpg"), ("photo.jpg", "png"), ("photo.heic", "png"), ("photo.webp", "png"),
                    ("anim.gif", "webp"), ("clip.mp4", "webm"), ("tone.wav", "mp3"), ("tone.mp3", "wav"), ("good.zip", "7z"),
                    (made + "/out/note.docx", "pdf"), (made + "/out/data.xlsx", "csv")]:
        source = src if src.startswith("/") else FX + "/" + src
        if not os.path.exists(source):
            say("NOTE", "truncated %s: could not make the source" % os.path.basename(source))
            continue
        d = case_dir()
        with open(source, "rb") as f:
            data = f.read()
        cut = put(d + "/in/cut." + source.rsplit(".", 1)[1], data[: len(data) // 2])
        good = fx("data.csv", d)
        files = [cut, good] if to in ("xlsx",) else [cut]
        convert("truncated .%s -> %s" % (source.rsplit(".", 1)[1], to), to, files, d, "either")


def odd_inputs():
    d = case_dir()
    p = fx("photo.png", d, "really-png.jpg")
    r, good = convert("PNG named .jpg -> png", "png", [p], d)
    d = case_dir()
    p = fx("photo.png", d, "really-png.jpg")
    convert("PNG named .jpg -> pdf", "pdf", [p], d)
    d = case_dir()
    p = put(d + "/in/words.pdf", "just some text\n")
    g = fx("text.pdf", d)
    r, _ = convert("text named .pdf, with a good PDF in the same call", "txt", [p, g], d, "either")
    check("  the good PDF was still converted and exit is 1", r.rc == 1 and os.path.exists(d + "/out/text.txt"), r.msg())
    d = case_dir()
    p = put(d + "/in/noext", "hello")
    g = fx("data.csv", d)
    r, _ = convert("file without extension, with a good file", "json", [p, g], d, "either")
    check("  the good file was still converted and exit is 1", r.rc == 1 and os.path.exists(d + "/out/data.json"), r.msg())
    d = case_dir()
    convert("upper-case extension .PNG -> jpg", "jpg", [fx("photo.png", d, "SHOUT.PNG")], d)
    d = case_dir()
    g = fx("data.csv", d)
    r, _ = convert("missing file, with a good file", "json", [d + "/in/nothere.csv", g], d, "either")
    check("  the good file was still converted and exit is 1", r.rc == 1 and os.path.exists(d + "/out/data.json"), r.msg())
    d = case_dir()
    os.mkdir(d + "/in/x.pdf")
    convert("directory named x.pdf -> txt", "txt", [d + "/in/x.pdf"], d, "fail")
    for name, to in [("data.csv", "json"), ("photo.png", "jpg"), ("text.pdf", "txt"), ("clip.mp4", "mp3"), ("note.md", "pdf"), ("good.zip", "7z"), ("sub.srt", "vtt"), ("memo.rtf", "pdf")]:
        d = case_dir()
        p = fx(name, d)
        os.chmod(p, 0)
        r, _ = convert("unreadable (chmod 000) %s -> %s" % (name, to), to, [p], d, "fail")
        last = r.said
        if r.rc == 1:
            check("  the message for unreadable %s says it cannot be read" % name, re.search(r"(?i)permission|cannot be read|allowed to (read|open)", last), last[-200:])
        os.chmod(p, 0o644)
    d = case_dir()
    fx("data.csv", d)
    os.symlink("data.csv", d + "/in/link.csv")
    r, _ = convert("symlink as input", "json", [d + "/in/link.csv"], d)
    d = case_dir()
    os.symlink("gone.csv", d + "/in/dangling.csv")
    convert("dangling symlink as input", "json", [d + "/in/dangling.csv"], d, "fail")
    d = case_dir()
    p = fx("photo.png", d)
    r, _ = convert("already the target format", "png", [p], d)


def names():
    cases = ["with several  spaces", "it's \"quoted\"", "cost $HOME `id` $(id)", "emoji 🍊👨‍👩‍👧", unicodedata.normalize("NFC", "café-nfc"),
             unicodedata.normalize("NFD", "café-nfd"), "100% %d %s", "تقرير المبيعات", "中文报告", "semi;amp&pipe|star*q?[x]", "back\\slash", "colon:name", "trail. ", ".hidden"]
    for n in cases:
        d = case_dir()
        p = fx("data.csv", d, n + ".csv")
        r, good = convert("name %r" % n, "json", [p], d)
        if good:
            got = os.listdir(d + "/out")
            want = n + ".json"
            check("  output keeps the name %r" % n, len(got) == 1 and unicodedata.normalize("NFC", got[0]) == unicodedata.normalize("NFC", want), "got %r" % got, "NOTE")
    for n in ("clip 100%d", "-dash @at"):
        d = case_dir()
        convert("video named %r -> gif" % n, "gif", [fx("clip.mp4", d, n + ".mp4")], d)
    d = case_dir()
    p = fx("data.csv", d, "two\nlines.csv")
    r, good = convert("name with a newline", "json", [p], d)
    check("  output written", os.path.exists(d + "/out/two\nlines.json"), r.msg())
    for n, to in [("-dash", "json"), ("--to=pdf", "json"), ("--no-sandbox", "json"), ("--help", "json"), ("-psn_0_1", "json")]:
        d = case_dir()
        fx("data.csv", d, n + ".csv")
        before = snapshot(d)
        r = run([BIN, "--headless", "--to=" + to, "--out-dir=" + d + "/out", "--", n + ".csv"], cwd=d + "/in")
        check("leading dash after --: %r, relative path" % (n + ".csv"), r.rc == 0 and os.path.exists(d + "/out/" + n + ".json"), r.msg() + " stdout=" + r.out[:100])
    for label, n in [("250 bytes", "a" * 246 + ".csv"), ("255 bytes", "b" * 251 + ".csv"), ("250 bytes of Chinese", "长" * 82 + ".csv")]:
        d = case_dir()
        p = fx("data.csv", d, n)
        convert("name of %s -> xlsx" % label, "xlsx", [p], d, "either" if len(n.encode()) > 250 else "ok")
        if len(n.encode()) <= 250:
            convert("name of %s -> xlsx again (needs ' (1)')" % label, "xlsx", [p], d, "either")


def outputs():
    d = case_dir()
    p = fx("data.csv", d)
    put(d + "/out/data.json", "precious")
    r, _ = convert("existing output of the same name", "json", [p], d)
    check("  written beside it as ' (1)'", os.path.exists(d + "/out/data (1).json"), r.out)
    d = case_dir()
    p = fx("data.csv", d)
    put(d + "/out/DATA.JSON", "precious")
    r, _ = convert("existing output differing only in case", "json", [p], d)
    d = case_dir()
    p = fx("data.csv", d, unicodedata.normalize("NFC", "é.csv"))
    put(d + "/out/" + unicodedata.normalize("NFD", "é.json"), "precious")
    convert("existing output differing only in accent form (NFD)", "json", [p], d)
    d = case_dir()
    os.mkdir(d + "/in/two")
    a, b = fx("data.csv", d, "Same.csv"), put(d + "/in/two/same.csv", "name,qty\nfig,9\n")
    r, _ = convert("two inputs whose names differ only in case, one out folder", "json", [a, b], d)
    check("  two different outputs", len(os.listdir(d + "/out")) == 2, str(os.listdir(d + "/out")))
    d = case_dir()
    p = fx("data.csv", d)
    r, _ = convert("the same file twice in one call", "json", [p, p], d)
    check("  two outputs", len(os.listdir(d + "/out")) == 2, str(os.listdir(d + "/out")))
    d = case_dir()
    p = fx("data.csv", d)
    os.symlink("../outside.json", d + "/out/data.json")
    convert("a dangling symlink sits at the output name", "json", [p], d)
    check("  nothing written through the link", not os.path.exists(d + "/outside.json"), "outside.json was written")
    for name, to in [("data.csv", "json"), ("photo.png", "jpg"), ("clip.mp4", "mp3"), ("note.md", "pdf"), ("good.zip", "folder"), ("text.pdf", "docx"), ("memo.rtf", "pdf")]:
        d = case_dir()
        p = fx(name, d)
        os.chmod(d + "/out", 0o555)
        convert("read-only output folder: %s -> %s" % (name, to), to, [p], d, "fail")
        os.chmod(d + "/out", 0o755)
    d = case_dir()
    convert("missing output folder", "json", [fx("data.csv", d)], d, "fail", out=False, outdir=d + "/nothere")
    d = case_dir()
    f = put(d + "/afile", "x")
    convert("output folder is a file", "json", [fx("data.csv", d)], d, "fail", out=False, outdir=f)
    d = case_dir()
    os.mkdir(d + "/in/pack")
    put(d + "/in/pack/a.txt", "a")
    r = kq("zip", [d + "/in/pack"], d + "/in/pack", 60)
    check("folder zipped into itself ends", not r.timed_out and r.rc in (0, 1) and read(d + "/in/pack/a.txt") == "a", r.msg())
    disks()


def attach(image, mount, *extra):
    subprocess.run(["hdiutil", "attach", "-nobrowse", "-quiet", "-mountpoint", mount, image] + list(extra), check=True, timeout=90)


def detach(mount):
    subprocess.run(["hdiutil", "detach", "-quiet", "-force", mount], timeout=90)


def disks():
    d = case_dir()
    # read-only volume, output beside the source
    os.mkdir(d + "/src")
    for n in ("data.csv", "photo.png", "clip.mp4"):
        shutil.copy(FX + "/" + n, d + "/src/" + n)
    subprocess.run(["hdiutil", "create", "-quiet", "-srcfolder", d + "/src", "-fs", "HFS+", "-format", "UDRO", d + "/ro.dmg"], check=True, timeout=90)
    attach(d + "/ro.dmg", d + "/ro", "-readonly")
    try:
        for n, to in [("data.csv", "json"), ("photo.png", "jpg"), ("clip.mp4", "mp3")]:
            convert("source on a read-only volume, output beside it: %s" % n, to, [d + "/ro/" + n], d + "/out", "fail", out=False)
        convert("source on a read-only volume, --out-dir elsewhere", "json", [d + "/ro/data.csv"], d, "ok")
    finally:
        detach(d + "/ro")
    # case-sensitive volume
    subprocess.run(["hdiutil", "create", "-quiet", "-size", "60m", "-fs", "Case-sensitive APFS", "-volname", "kqcase", d + "/cs.dmg"], check=True, timeout=90)
    attach(d + "/cs.dmg", d + "/cs")
    try:
        os.mkdir(d + "/cs/out")
        put(d + "/cs/out/DATA.json", "upper")
        p = fx("data.csv", d)
        r = kq("json", [p], d + "/cs/out")
        check("case-sensitive volume keeps the other-case file", r.rc == 0 and read(d + "/cs/out/DATA.json") == "upper" and len(os.listdir(d + "/cs/out")) == 2, r.msg() + str(os.listdir(d + "/cs/out")))
        r = kq("folder", [fx("good.zip", d)], d + "/cs/out")
        check("extract onto a case-sensitive volume", r.rc == 0, r.msg())
    finally:
        detach(d + "/cs")
    # full disk
    big = put(d + "/in/big.csv", "a,b,c\n" + "".join("%d,%d,word%d\n" % (i, i * 7, i) for i in range(40000)))
    subprocess.run(["hdiutil", "create", "-quiet", "-size", "12m", "-fs", "HFS+", "-volname", "kqfull", d + "/full.dmg"], check=True, timeout=90)
    attach(d + "/full.dmg", d + "/full")
    try:
        os.mkdir(d + "/full/out")
        free = shutil.disk_usage(d + "/full").free
        with open(d + "/full/filler", "wb") as f:
            f.write(b"\0" * max(0, free - 24 * 1024))
        ff("-i", "tone.wav", "-t", "1", d + "/in/t.aiff")
        for p, to in [(big, "xlsx"), (big, "json"), (FX + "/photo.png", "bmp"), (FX + "/photo.png", "heic"), (FX + "/clip.mp4", "mov"), (FX + "/long.pdf", "png"),
                      (FX + "/long.pdf", "docx"), (FX + "/note.md", "pdf"), (FX + "/huge.png", "jpg")]:
            q = d + "/in/" + os.path.basename(p)
            if q != p:
                shutil.copy(p, q)
            r, _ = convert("full disk: %s -> %s" % (os.path.basename(p), to), to, [q], d + "/full", "either", out=False, outdir=d + "/full/out", timeout=120)
            left = os.listdir(d + "/full/out")
            if r.rc != 0 and left:
                say("FAIL", "  full disk left something in the output folder", str(left[:5]))
            for n in left:
                x = d + "/full/out/" + n
                shutil.rmtree(x) if os.path.isdir(x) else os.remove(x)
    finally:
        detach(d + "/full")


def images():
    targets = ["jpg", "png", "webp", "heic", "tiff", "avif", "bmp", "pdf", "gif"]
    for src in ("one.png", "deep.png", "grey16.png", "cmyk.jpg", "clear.png", "anim.gif", "rotated.jpg"):
        ext = src.rsplit(".", 1)[1]
        want = [t for t in targets if t != ext]
        d = case_dir()
        p = fx(src, d)
        outs = {}
        for to in want:
            r = kq(to, [p], d + "/out")
            if r.rc == 0 and r.paths:
                outs[to] = r.paths[0]
            else:
                say("FAIL", "%s -> %s" % (src, to), r.msg())
        got = dict(zip(outs, probe(*outs.values()))) if outs else {}
        for to, i in got.items():
            name = "%s -> %s" % (src, to)
            if "error" in i:
                say("FAIL", name, "output cannot be opened: " + i["error"])
            elif src == "one.png":
                size_ok = to == "pdf" or (i["w"], i["h"]) == (1, 1)
                check(name, size_ok and (to == "pdf" or near(i["mid"], (255, 0, 0))), str(i))
            elif src == "deep.png":
                check(name, near(i["mid"], (156, 78, 19), 25), "colour wrong: %s" % (i["mid"],))
            elif src == "grey16.png":
                check(name, near(i["mid"], (117, 117, 117), 25), "16-bit grey came out as %s" % (i["mid"],))
            elif src == "cmyk.jpg":
                check(name, i["mid"][0] > 170 and i["mid"][1] < 100 and i["mid"][2] < 100, "CMYK red came out as %s" % (i["mid"],))
            elif src == "clear.png":
                if to == "pdf":
                    check(name, near(i["topmid"], (255, 255, 255)) and near(i["mid"], (255, 0, 0)), str(i))
                elif to in ("jpg", "bmp"):
                    check(name, near(i["corner"], (255, 255, 255)) and near(i["mid"], (255, 0, 0)), "corner %s mid %s" % (i["corner"], i["mid"]))
                else:
                    check(name, i["corner"][3] == 0 and near(i["mid"], (255, 0, 0)), "transparency lost: corner %s mid %s" % (i["corner"], i["mid"]))
            elif src == "anim.gif":
                if to == "webp":
                    check(name + " keeps 3 frames", i["frames"] == 3, str(i))
                elif to == "pdf":
                    check(name + " (first frame)", i["pages"] == 1 and near(i["mid"], (255, 0, 0)), str(i))
                else:
                    check(name + " (first frame)", near(i["mid"], (255, 0, 0)) and (i["w"], i["h"]) == (50, 40), str(i))
            elif src == "rotated.jpg":
                # Held upright: 40 wide, 60 tall, red on top and blue below.
                upright = i["h"] > i["w"] and near(i["topmid"], (255, 0, 0), 90)
                check("EXIF-rotated JPG stays upright -> %s" % to, upright, "shows as %sx%s, top %s" % (i["w"], i["h"], i["topmid"]))
    for to in targets:
        if to == "png":
            continue
        d = case_dir()
        r, good = convert("12000x9000 png -> %s" % to, to, [fx("huge.png", d)], d, "either" if to in ("heic", "avif", "webp", "gif") else "ok", timeout=150)
        if r.rc == 0 and to != "pdf":
            i = probe(r.paths[0])[0]
            check("  12000x9000 %s keeps its size" % to, (i.get("w"), i.get("h")) == (12000, 9000), str(i))
    d = case_dir()
    r, _ = convert("SVG -> png", "png", [fx("plain.svg", d)], d)


def num(s):
    try:
        return float(s)
    except ValueError:
        return None


def csv_quote(s):
    return '"' + s.replace('"', '""') + '"' if any(c in s for c in ',"\n\r;') else s


def sheets():
    import csv
    values = {"neg": "-42", "negfloat": "-0.5", "huge": "1e308", "sum": repr(0.1 + 0.2), "zip": "007", "long": "12345678901234567890", "card": "4111111111111111111",
              "frac": "1/2", "formula": "=1+1", "thousands": "1,000", "bool": "TRUE", "date": "2024-03-05", "quote": 'say "hi"', "comma": "a,b", "newline": "line1\nline2", "lead": "  padded  ", "exp": "1E5", "gene": "MARCH1", "pct": "50%", "money": "$5"}
    keys = list(values)
    d = case_dir()
    p = put(d + "/in/v.csv", ",".join(keys) + "\n" + ",".join(csv_quote(values[k]) for k in keys) + "\n")

    def judge(label, got):
        for k in keys:
            s, g = values[k], got.get(k)
            exact = num(s)
            if k in ("neg", "negfloat", "huge", "sum"):
                same = g is not None and num(str(g)) == exact
                check("%s: %s %s" % (label, k, s), same, "got %r" % g)
            elif k in ("long", "card"):
                check("%s: long digit string %s kept" % (label, s), str(g) == s, "became %r" % g)
            elif k == "zip":
                check("%s: leading zeros 007 kept" % label, str(g) == s, "became %r" % g, "NOTE")
            else:
                check("%s: cell %r kept" % (label, s), str(g) == s, "became %r" % g, "NOTE" if g not in (None, "") else "FAIL")

    r, _ = convert("values CSV -> json", "json", [p], d)
    if r.rc == 0:
        judge("csv->json", json.loads(read(d + "/out/v.json"))[0])
    r, _ = convert("values CSV -> tsv", "tsv", [p], d)
    if r.rc == 0:
        rows = list(csv.reader(io.StringIO(read(d + "/out/v.tsv")), delimiter="\t"))
        judge("csv->tsv", dict(zip(rows[0], rows[1])))
    for via in ("xlsx", "xls", "ods"):
        r, _ = convert("values CSV -> %s" % via, via, [p], d)
        if r.rc == 0:
            e = case_dir()
            r2 = kq("json", [r.paths[0]], e + "/out")
            if check("  %s reads back" % via, r2.rc == 0, r2.msg()):
                judge("csv->%s->json" % via, json.loads(read(e + "/out/v.json"))[0])
    for label, data, to, want in [
        ("header only (0 rows)", b"name,qty\n", "json", []),
        ("1 cell", b"42\n", "json", None),
        ("UTF-8 BOM", b"\xef\xbb\xbfname,qty\ncaf\xc3\xa9,1\n", "json", [{"name": "café", "qty": 1}]),
        ("Latin-1", b"name,qty\ncaf\xe9,1\n", "json", [{"name": "café", "qty": 1}]),
        ("CR line ends", b"name,qty\rfig,1\r", "json", [{"name": "fig", "qty": 1}]),
        ("semicolons inside a quoted header", b'"a;b;c;d",qty\nx,1\n', "json", [{"a;b;c;d": "x", "qty": 1}]),
        ("one column with spaces and commas in quotes", b'"Smith, John"\n"Doe, Jane"\n', "json", [{"Smith, John": "Doe, Jane"}]),
        ("newline inside a quoted header", b'"first\nsecond",b\n1,2\n', "json", [{"first\nsecond": 1, "b": 2}]),
        ("ragged rows", b"a,b\n1\n2,3,4\n", "json", None),
    ]:
        d = case_dir()
        p = put(d + "/in/c.csv", data)
        r, _ = convert("CSV %s -> %s" % (label, to), to, [p], d, "either" if want is None else "ok")
        if r.rc == 0:
            got = json.loads(read(d + "/out/c.json"))
            if want is None:
                say("NOTE", "  CSV %s gives" % label, json.dumps(got))
            else:
                check("  CSV %s content" % label, got == want, "got %s" % json.dumps(got, ensure_ascii=False))
    for label, data in [("empty header only -> xlsx", "a,b\n"), ("only newlines -> xlsx", "\n\n\n"), ("header only -> pdf", "a,b\n")]:
        d = case_dir()
        convert("CSV " + label, label.rsplit(" ", 1)[1], [put(d + "/in/c.csv", data)], d, "either")
    d = case_dir()
    big = put(d + "/in/big.csv", "i,square,word\n" + "".join("%d,%d,w%d\n" % (i, i * i, i) for i in range(1, 200001)))
    total = sum(i * i for i in range(1, 200001))
    r, _ = convert("200000 rows -> json", "json", [big], d, timeout=90)
    if r.rc == 0:
        rows = json.loads(read(d + "/out/big.json"))
        check("  200000 rows and the sum of squares %d" % total, len(rows) == 200000 and sum(x["square"] for x in rows) == total, "%d rows" % len(rows))
    r, _ = convert("200000 rows -> tsv", "tsv", [big], d, timeout=90)
    if r.rc == 0:
        check("  200001 lines", read(d + "/out/big.tsv").rstrip("\n").count("\n") == 200000)
    r, _ = convert("200000 rows -> xlsx", "xlsx", [big], d, timeout=90)
    convert("200000 rows -> pdf", "pdf", [big], d, "either", timeout=150)


def media():
    for src in ("blip.wav", "mono8k.wav"):
        for to in ("mp3", "ogg", "m4a", "flac", "opus", "aiff", "wma"):
            d = case_dir()
            r, good = convert("%s -> %s" % (src, to), to, [fx(src, d)], d)
            if good and r.rc == 0:
                info = media_info(r.paths[0])
                check("  %s -> %s has audio" % (src, to), "Audio:" in info, info[-200:])
    for to in ("mp3", "wav"):
        if to == "mp3":
            d = case_dir()
            convert("video without sound -> mp3", "mp3", [fx("silent.mp4", d)], d, "fail")
    for to in ("webm", "mkv", "gif", "mov", "avi", "wmv"):
        d = case_dir()
        convert("video without sound -> %s" % to, to, [fx("silent.mp4", d)], d)
    for to in ("mkv", "mov", "webm", "avi", "wmv", "gif"):
        d = case_dir()
        r, good = convert("321x241 video -> %s" % to, to, [fx("odd.mp4", d)], d)
    ff("-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "320x240", "-r", "12", "-i", "small.rgb", "-frames:v", "8", "-c:v", "libx264", "-pix_fmt", "yuv444p", "even444.mp4")
    ff("-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "321x241", "-r", "12", "-i", "odd.rgb", "-c:v", "mpeg4", "-pix_fmt", "yuv420p", "odd420.avi")
    for src in ("even444.mp4", "odd420.avi"):
        d = case_dir()
        convert("%s -> wmv" % src, "wmv", [fx(src, d)], d)
    for to in ("vtt", "txt"):
        d = case_dir()
        p = put(d + "/in/s.srt", b"\xef\xbb\xbf1\r\n00:00:01,000 --> 00:00:02,500\r\nfirst\r\n\r\n2\r\n00:00:03,000 --> 00:00:04,000\r\n\r\n\r\n3\r\n25:00:00,000 --> 101:00:01,000\r\nlate <i>one</i>\r\n")
        r, good = convert("SRT with BOM, CRLF, empty cue, hours over 24 -> %s" % to, to, [p], d)
        if r.rc == 0:
            t = read(d + "/out/s." + to)
            if to == "vtt":
                check("  times and text kept", "25:00:00.000 --> 101:00:01.000" in t and "00:00:01.000 --> 00:00:02.500" in t and "first" in t and t.count("-->") == 2, repr(t))
            else:
                check("  text only", t.split("\n")[:2] == ["first", "late one"], repr(t))
    d = case_dir()
    p = put(d + "/in/s.srt", "1\n00:00:01,000 --> 00:00:02,000\nfirst\n \n2\n00:00:03,000 --> 00:00:04,000\nsecond\n")
    r, _ = convert("SRT whose blank line holds a space -> vtt", "vtt", [p], d)
    if r.rc == 0:
        t = read(d + "/out/s.vtt")
        check("  both cues stay separate", t.count("-->") == 2 and "00:00:03,000" not in t, repr(t))
    for label, data in [("no cues", "hello\n"), ("only empty cues", "1\n00:00:01,000 --> 00:00:02,000\n\n")]:
        d = case_dir()
        convert("SRT with %s" % label, "vtt", [put(d + "/in/s.srt", data)], d, "fail")
    d = case_dir()
    p = put(d + "/in/s.vtt", "WEBVTT\n\nNOTE x\n\n00:01.000 --> 00:02.000 position:50%\nshort form\n")
    r, _ = convert("VTT without hours, with a note and settings -> srt", "srt", [p], d)
    if r.rc == 0:
        check("  cue kept", "00:00:01,000 --> 00:00:02,000" in read(d + "/out/s.srt"), repr(read(d + "/out/s.srt")))


def documents():
    five_mb = ("The quick brown kumquat jumps over the lazy orange. " * 20 + "\n\n") * 4900
    rtl = "Emoji 🍊🎉 then Arabic مرحبا بالعالم and Hebrew שלום עולם and 中文.\n"
    for label, text, expect in [("empty", "", "fail"), ("whitespace only", "  \n\t\n   \n", "either"), ("emoji and right-to-left", rtl, "ok")]:
        for ext in ("txt", "md"):
            for to in ("pdf", "docx"):
                d = case_dir()
                r, _ = convert("%s .%s -> %s" % (label, ext, to), to, [put(d + "/in/t." + ext, text)], d, expect)
                if r.rc == 0 and label.startswith("emoji"):
                    got = probe(r.paths[0])[0].get("text", "") if to == "pdf" else docx_text(r.paths[0])
                    check("  emoji, Arabic, Hebrew, Chinese survive", all(x in got for x in ("🍊", "中", "ש")) or (to == "pdf" and "中" in got), repr(got[:200]), "NOTE" if to == "pdf" else "FAIL")
    for ext, to in [("txt", "docx"), ("txt", "md"), ("txt", "html"), ("txt", "epub"), ("md", "docx"), ("txt", "pdf")]:
        d = case_dir()
        r, _ = convert("5 MB .%s -> %s" % (ext, to), to, [put(d + "/in/t." + ext, five_mb)], d, timeout=120)
    for to in ("txt", "docx", "md", "xlsx", "pptx", "html", "epub"):
        d = case_dir()
        r, _ = convert("scanned PDF -> %s" % to, to, [fx("scan.pdf", d)], d, "either" if to == "xlsx" else "ok", timeout=150)
        if r.rc == 0 and to in ("txt", "docx", "md"):
            t = docx_text(r.paths[0]) if to == "docx" else read(r.paths[0])
            check("  scanned words were read", "ORANGE" in t.upper() and "HARBOUR" in t.upper(), repr(t[:200]))
    for to in ("txt", "docx", "png", "pptx", "xlsx", "jpg"):
        d = case_dir()
        r, _ = convert("200-page PDF -> %s" % to, to, [fx("long.pdf", d)], d, timeout=150)
        if r.rc == 0 and to == "txt":
            check("  page 1 and page 200 are there", "Page number 1 of" in read(r.paths[0]) and "Page number 200 of" in read(r.paths[0]))
        if r.rc == 0 and to in ("png", "jpg"):
            check("  200 pictures", len(r.paths) == 200, "%d" % len(r.paths))
    for to in ("txt", "docx", "png"):
        d = case_dir()
        g = fx("text.pdf", d)
        r, _ = convert("password PDF -> %s, with a good PDF" % to, to, [fx("locked.pdf", d), g], d, "either")
        check("  refused with a password message, the good one converted", r.rc == 1 and "password" in r.err and any("text." in n or "text (" in n for n in os.listdir(d + "/out")), r.msg())
    d = case_dir()
    convert("PDF with only an owner password -> txt", "txt", [fx("owner-only.pdf", d)], d)


def archives():
    def bytes_zip(path, entries):
        with zipfile.ZipFile(path, "w") as z:
            for name, data, mode in entries:
                info = zipfile.ZipInfo(name)
                info.create_system = 3
                info.external_attr = mode << 16
                z.writestr(info, data)
        return path

    def tar_of(path, entries):
        with tarfile.open(path, "w") as t:
            for name, kind, data in entries:
                i = tarfile.TarInfo(name)
                if kind == "file":
                    i.size = len(data)
                    t.addfile(i, io.BytesIO(data.encode()))
                else:
                    i.type = tarfile.SYMTYPE if kind == "sym" else tarfile.LNKTYPE
                    i.linkname = data
                    t.addfile(i)
        return path

    d = case_dir()
    p = bytes_zip(d + "/in/empty.zip", [])
    for to in ("folder", "7z"):
        convert("empty zip -> %s" % to, to, [p], d, "fail")
    d = case_dir()
    secret = put(d + "/secret", "secret")
    target = d + "/planted"
    evil = [("zip slip ../", [("../planted", "x", 0o100644)]), ("zip slip deep", [("a/../../planted", "x", 0o100644)]),
            ("absolute path", [(target, "x", 0o100644)]), ("symlink outward", [("l", secret, 0o120777)]),
            ("symlink then write through it", [("l", d, 0o120777), ("l/planted", "x", 0o100644)]),
            ("relative symlink outward", [("l", "../../../..", 0o120777)]), ("symlink to a sibling then ..", [("a/b", "..", 0o120777), ("c", "a/b/..", 0o120777)])]
    for label, entries in evil:
        for to in ("folder", "7z"):
            e = case_dir()
            p = bytes_zip(e + "/in/evil.zip", [(n.replace(d, e) if isinstance(n, str) else n, data.replace(d, e), m) for n, data, m in entries])
            r, _ = convert("zip with %s -> %s" % (label, to), to, [p], e, "either" if "relative" in label or "sibling" in label else "fail")
            check("  nothing planted outside", not planted(), planted())
            for base, dirs, files in os.walk(e + "/out"):
                for n in dirs + files:
                    x = os.path.join(base, n)
                    if os.path.islink(x) and not os.path.realpath(x).startswith(os.path.realpath(e + "/out") + "/"):
                        say("FAIL", "  extracted link points outside: %s" % label, "%s -> %s" % (n, os.readlink(x)))
    for label, entries in [("symlink outward", [("l", "sym", "/etc/hosts")]), ("hard link outward", [("l", "hard", "/etc/hosts")]), ("../ entry", [("../planted", "file", "x")]),
                           ("link then file through it", [("l", "sym", ".."), ("l/planted", "file", "x")])]:
        e = case_dir()
        p = tar_of(e + "/in/evil.tar", entries)
        convert("tar with %s -> folder" % label, "folder", [p], e, "either" if "hard" in label else "fail")
        check("  nothing planted outside", not planted(), planted())
    d = case_dir()
    deep = "/".join("d%d" % i for i in range(50)) + "/leaf.txt"
    p = bytes_zip(d + "/in/deep.zip", [(deep, "leaf", 0o100644)])
    r, _ = convert("folders 50 deep -> folder", "folder", [p], d)
    if r.rc == 0:
        check("  the leaf is there", any("leaf.txt" in f for _, _, f in os.walk(d + "/out")))
    for label, names in [("case", ["A.txt", "a.txt"]), ("accent form", ["é.txt", "é.txt"]), ("case of folders", ["Dir/x.txt", "dir/x.txt"])]:
        for to in ("folder", "tar"):
            d = case_dir()
            p = bytes_zip(d + "/in/twins.zip", [(n, "content %d" % i, 0o100644) for i, n in enumerate(names)])
            r, _ = convert("two entries differing only in %s -> %s" % (label, to), to, [p], d, "either")
            if r.rc == 0:
                if to == "folder":
                    got = [read(os.path.join(b, f)) for b, _, fs in os.walk(d + "/out") for f in fs]
                else:
                    with tarfile.open(r.paths[0]) as t:
                        got = [t.extractfile(m).read().decode() for m in t.getmembers() if m.isfile()]
                check("  both contents kept (%s -> %s)" % (label, to), sorted(got) == ["content 0", "content 1"], "got %s" % got)
    d = case_dir()
    p = bytes_zip(d + "/in/ds.zip", [("a.txt", "a", 0o100644), (".DS_Store", "j", 0o100644), ("__MACOSX/._a.txt", "j", 0o100644)])
    r, _ = convert("zip with .DS_Store -> folder", "folder", [p], d)
    if r.rc == 0:
        got = [f for _, _, fs in os.walk(d + "/out") for f in fs]
        check("  only a.txt comes out", got == ["a.txt"], str(got))
    d = case_dir()
    p = bytes_zip(d + "/in/many.zip", [("f%d.txt" % i, "x", 0o100644) for i in range(200)] + [("-r.txt", "x", 0o100644), ("@list.txt", "x", 0o100644), ("*.txt", "x", 0o100644)])
    r, _ = convert("zip with 203 entries incl. -r, @list, * -> 7z", "7z", [p], d)
    d = case_dir()
    os.makedirs(d + "/in/My Folder/sub")
    put(d + "/in/My Folder/sub/a.txt", "a")
    put(d + "/secret", "TOPSECRET")
    os.symlink(d + "/secret", d + "/in/My Folder/outward")
    for to in ("zip", "7z", "tar", "gz"):
        r, _ = convert("folder with an outward symlink -> %s" % to, to, [d + "/in/My Folder"], d)
        if r.rc == 0:
            listing = subprocess.run([SEVENZ, "l", "-slt", r.paths[0]], capture_output=True, text=True, timeout=30).stdout
            if to != "gz":
                check("  the link is stored as a link (%s)" % to, "Size = 9\n" not in listing, "the target's 9 bytes were stored", "NOTE")
    d = case_dir()
    os.mkdir(d + "/in/hollow")
    convert("empty folder -> zip", "zip", [d + "/in/hollow"], d, "either")
    d = case_dir()
    g = fx("good.zip", d)
    put(d + "/in/s.txt", "secret")
    subprocess.run([SEVENZ, "a", "-tzip", "-ppw123", d + "/in/locked.zip", d + "/in/s.txt"], capture_output=True, check=True, timeout=30)
    subprocess.run([SEVENZ, "a", "-ppw123", "-mhe=on", d + "/in/locked.7z", d + "/in/s.txt"], capture_output=True, check=True, timeout=30)
    for n in ("locked.zip", "locked.7z"):
        r, _ = convert("password %s -> folder, with a good zip" % n, "folder", [d + "/in/" + n, g], d, "either")
        check("  refused with a password message, the good one converted", r.rc == 1 and "password" in r.err and len(os.listdir(d + "/out")) > 0, r.msg())


def same_time():
    d = case_dir()
    p = fx("data.csv", d)
    t0 = time.time()
    ps = [spawn([BIN, "--headless", "--to=xlsx", "--out-dir=" + d + "/out", p]) for _ in range(8)]
    rs = [finish(x, 120, t0) for x in ps]
    paths = [q for r in rs for q in r.paths]
    check("8 calls at once succeed (same source)", all(r.rc == 0 for r in rs), "; ".join(r.msg() for r in rs if r.rc != 0))
    check("8 calls at once write 8 different files, none overwritten", len(set(paths)) == 8 and len(os.listdir(d + "/out")) == 8,
          "%d calls printed %d different paths, %d files exist" % (len(rs), len(set(paths)), len(os.listdir(d + "/out"))))
    for src, to in [("photo.png", "jpg"), ("clip.mp4", "webm"), ("memo.rtf", "pdf")]:
        d = case_dir()
        p = fx(src, d)
        t0 = time.time()
        ps = [spawn([BIN, "--headless", "--to=" + to, "--out-dir=" + d + "/out", p]) for _ in range(8)]
        rs = [finish(x, 180, t0) for x in ps]
        paths = [q for r in rs for q in r.paths]
        check("8 at once %s -> %s all succeed" % (src, to), all(r.rc == 0 for r in rs), "; ".join(r.msg() for r in rs if r.rc != 0)[:300])
        check("8 at once %s -> %s: 8 different files" % (src, to), len(set(paths)) == 8 and len(os.listdir(d + "/out")) == 8,
              "%d different printed paths, %d files" % (len(set(paths)), len(os.listdir(d + "/out"))))
    d = case_dir()
    files = [fx("memo.rtf", d, "m%d.rtf" % i) for i in range(8)]
    t0 = time.time()
    ps = [spawn([BIN, "--headless", "--to=odt", "--out-dir=" + d + "/out", f]) for f in files]
    rs = [finish(x, 180, t0) for x in ps]
    check("8 LibreOffice calls at once (different files)", all(r.rc == 0 for r in rs) and len(os.listdir(d + "/out")) == 8, "; ".join(r.msg() for r in rs if r.rc != 0)[:300])
    check("  no helper left", not helpers_alive(), helpers_alive(1))


def signals():
    for sig, group, label in [(signal.SIGINT, False, "SIGINT to the app"), (signal.SIGTERM, False, "SIGTERM to the app"),
                              (signal.SIGINT, True, "Ctrl+C in a terminal (SIGINT to the group)"), (signal.SIGTERM, True, "SIGTERM to the group"),
                              (signal.SIGHUP, True, "closing the terminal (SIGHUP to the group)")]:
        d = case_dir()
        p = fx("long.mp4", d)
        before = snapshot(d)
        t0 = time.time()
        proc = spawn([BIN, "--headless", "--to=webm", "--out-dir=" + d + "/out", p])
        while time.time() - t0 < 30 and not os.listdir(d + "/out"):
            time.sleep(0.2)
        time.sleep(3)
        if not check("%s: conversion was running" % label, proc.poll() is None and os.listdir(d + "/out"), "not running"):
            finish(proc, 1, t0)
            continue
        os.killpg(proc.pid, sig) if group else os.kill(proc.pid, sig)
        r = finish(proc, 30, t0)
        time.sleep(3)
        check("%s: the app ends" % label, not r.timed_out, r.msg())
        left = os.listdir(d + "/out")
        check("%s: partial file removed" % label, not left, "left %s (%s bytes); %s" % (left, [os.path.getsize(d + "/out/" + n) for n in left], r.msg()))
        alive = helpers_alive(5)
        check("%s: no helper left" % label, not alive, alive)
        subprocess.run(["pkill", "-9", "-f", HELPERS])
        check("%s: no temp files left" % label, not temp_left(), str(temp_left()))
        clear_temp()
        check("%s: exit code is not success" % label, r.rc != 0, r.msg(), "NOTE")
        check("%s: original unchanged" % label, snapshot(d)["in/long.mp4"] == before["in/long.mp4"])
    # during an archive and a LibreOffice conversion
    for src, to in [("long.pdf", "docx"), ("memo.rtf", "odt")]:
        d = case_dir()
        p = fx(src, d)
        t0 = time.time()
        proc = spawn([BIN, "--headless", "--to=" + to, "--out-dir=" + d + "/out", p])
        while time.time() - t0 < 30 and proc.poll() is None and not subprocess.run(["pgrep", "-f", "soffice|pdf_to_docx"], capture_output=True).stdout:
            time.sleep(0.1)
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGINT)
        r = finish(proc, 30, t0)
        alive = helpers_alive(8)
        check("Ctrl+C during %s -> %s: ends, no helper, nothing partial" % (src, to), not r.timed_out and not alive and (r.rc == 0 or not os.listdir(d + "/out")) and not temp_left(),
              "alive=%s out=%s tmp=%s %s" % (alive, os.listdir(d + "/out"), temp_left(), r.msg()))
        clear_temp()
        subprocess.run(["pkill", "-9", "-f", HELPERS])


def environment():
    pairs = [("data.csv", "xlsx"), ("photo.png", "heic"), ("note.md", "pdf"), ("memo.rtf", "pdf"), ("clip.mp4", "mp3"), ("text.pdf", "docx"), ("good.zip", "7z")]
    hs = W + "/home with space"
    ts = W + "/tmp with space"
    os.makedirs(hs, exist_ok=True)
    os.makedirs(ts, exist_ok=True)
    for label, extra in [("HOME with a space", {"HOME": hs}), ("TMPDIR with a space", {"TMPDIR": ts + "/"}), ("PATH=/usr/bin:/bin", {"PATH": "/usr/bin:/bin"}),
                         ("empty environment but HOME", None)]:
        for src, to in pairs:
            d = case_dir()
            env = base_env(extra) if extra is not None else {"HOME": HOME, "TMPDIR": TMP + "/"}
            convert("%s: %s -> %s" % (label, src, to), to, [fx(src, d)], d, env=env, timeout=120)
    check("TMPDIR with a space is left empty", not [n for n in os.listdir(ts) if n.startswith("kumquat-")], str(os.listdir(ts)))


def no_libreoffice():
    away = W + "/LibreOffice.moved"
    if not os.path.isdir(LO):
        return say("FAIL", "LibreOffice is not installed on this runner")
    subprocess.run(["sudo", "mv", LO, away], check=True, timeout=60)
    wrapper = shutil.which("soffice")
    wrapper_away = W + "/soffice.wrapper"
    try:
        say("NOTE", "a soffice on PATH after moving the app (Homebrew's wrapper script)", str(wrapper))
        for stale in (True, False):
            if not stale:
                if not wrapper:
                    break
                subprocess.run(["sudo", "mv", wrapper, wrapper_away], check=True, timeout=60)
            tag = "without LibreOffice (%s)" % ("Homebrew's soffice script left over" if stale else "nothing left of it")
            d = case_dir()
            r, _ = convert(tag + ": rtf -> pdf", "pdf", [fx("memo.rtf", d)], d, "fail")
            last = r.said
            check("  the message says LibreOffice is needed", "LibreOffice is" in last or "install" in last.lower(), last[-250:], "NOTE")
            d = case_dir()
            convert(tag + ": rtf -> docx (Pandoc)", "docx", [fx("memo.rtf", d)], d)
            d = case_dir()
            convert(tag + ": md -> pdf still works", "pdf", [fx("note.md", d)], d)
            d = case_dir()
            r = kq("docx", [fx("note.md", d)], d + "/out")
            convert(tag + ": docx -> pdf falls back", "pdf", r.paths or [d], d)
            convert(tag + ": docx -> doc refused", "doc", r.paths or [d], d, "fail")
            d = case_dir()
            r, _ = convert(tag + ": rtf refused, the md beside it converted", "pdf", [fx("memo.rtf", d), fx("note.md", d)], d, "either")
            check("  note.pdf written, exit 1", r.rc == 1 and os.path.exists(d + "/out/note.pdf"), r.msg())
    finally:
        subprocess.run(["sudo", "mv", away, LO], check=True, timeout=60)
        if os.path.exists(wrapper_away):
            subprocess.run(["sudo", "mv", wrapper_away, wrapper], check=True, timeout=60)
    d = case_dir()
    convert("LibreOffice moved back: rtf -> pdf", "pdf", [fx("memo.rtf", d)], d, timeout=120)


def app_pids():
    r = subprocess.run(["pgrep", "-f", "^" + BIN + "( |$)"], capture_output=True, text=True)
    return r.stdout.split()


def window_and_menu():
    d = case_dir()
    a, b = fx("note.md", d, "first one.md"), fx("note.md", d, "second.md")
    subprocess.run(["pkill", "-9", "-f", HELPERS])
    for f in (a, b):
        subprocess.run(["open", "-n", "-a", APP, "--args", "--to=pdf", f], check=True, timeout=30)
    end = time.time() + 45
    want = [d + "/in/first one.pdf", d + "/in/second.pdf"]
    while time.time() < end and not all(os.path.exists(x) for x in want):
        time.sleep(1)
    time.sleep(3)
    check("window: open -n twice quickly writes both outputs", all(os.path.exists(x) for x in want), str(os.listdir(d + "/in")))
    check("window: one Kumquat process", len(app_pids()) == 1, "%d processes" % len(app_pids()))
    r = run(["osascript", "-e", 'tell application "Kumquat" to quit'], 30)
    time.sleep(3)
    check("window: quits, no helper left", not helpers_alive(8), helpers_alive(1))
    subprocess.run(["pkill", "-9", "-f", HELPERS])

    s = HOME + "/Library/Services"
    os.makedirs(s, exist_ok=True)

    def workflow(name, marker):
        p = s + "/" + name + ".workflow"
        shutil.rmtree(p, ignore_errors=True)
        os.makedirs(p + "/Contents")
        with open(p + "/Contents/Info.plist", "wb") as f:
            plistlib.dump({"NSServices": [], "Mine": marker}, f)
        put(p + "/Contents/document.wflow", "mine " + marker)
        return p

    run([BIN, "--remove-menu"], 60)
    shutil.rmtree(s + "/Convert to PDF.workflow", ignore_errors=True)
    r1 = run([BIN, "--install-menu"], 60)
    n1 = sorted(os.listdir(s))
    r2 = run([BIN, "--install-menu"], 60)
    check("--install-menu twice", r1.rc == 0 and r2.rc == 0 and sorted(os.listdir(s)) == n1, r2.msg() + " %d vs %d" % (len(n1), len(os.listdir(s))))
    other = workflow("My own thing", "other")
    r = run([BIN, "--remove-menu"], 60)
    check("--remove-menu leaves other workflows alone", r.rc == 0 and [n for n in os.listdir(s) if not n.startswith(".")] == ["My own thing.workflow"] and read(other + "/Contents/document.wflow") == "mine other", r.msg() + str(os.listdir(s)))
    mine = workflow("Convert to PDF", "foreign")
    before = snapshot(s)
    r = run([BIN, "--install-menu"], 60)
    check("--install-menu refuses a foreign 'Convert to PDF' and writes nothing", r.rc == 1 and "not written by Kumquat" in r.err and snapshot(s) == before, r.msg())
    run([BIN, "--remove-menu"], 60)
    check("--remove-menu keeps the foreign 'Convert to PDF'", snapshot(s) == before, str(os.listdir(s)))
    shutil.rmtree(mine)
    shutil.rmtree(other)
    for argv, what in [(["--headless", "--to=pdf"], "no files"), (["--headless", "x.md"], "no --to"), (["--bogus"], "unknown option"), (["--headless", "--to=", "a"], "empty --to")]:
        r = run([BIN] + argv, 30)
        check("usage error: %s" % what, r.rc != 0 and not r.timed_out and r.err.strip() != "", r.msg())


def app_files():
    found = {}
    for base, dirs, files in os.walk(APP):
        for n in files:
            st = os.lstat(os.path.join(base, n))
            found[os.path.relpath(os.path.join(base, n), APP)] = (st.st_size, st.st_mtime_ns)
    return found


installed = {}


def signature(name):
    r = run(["codesign", "--verify", "--deep", "--strict", "--verbose=4", APP], 120)
    check(name, r.rc == 0, (r.err.strip().splitlines() or [""])[-1])
    now = app_files()
    for what, names in (("added", sorted(set(now) - set(installed))), ("removed", sorted(set(installed) - set(now))),
                        ("changed", sorted(k for k in now if k in installed and now[k] != installed[k]))):
        if names:
            print("     %d files %s in the app since it was installed, for example:" % (len(names), what))
            for n in names[:6]:
                print("       " + n)
            where = sorted({os.path.dirname(n) for n in names})
            print("     in %d folders, such as %s" % (len(where), ", ".join(where[:4])))


def quarantine():
    signature("the app's signature is still valid after all the runs (nothing written into it)")
    subprocess.run(["xattr", "-r", "-w", "com.apple.quarantine", "0081;00000000;Safari;", APP], check=True, timeout=120)
    r = run(["xattr", "-dr", "com.apple.quarantine", APP], 120)
    check("xattr -dr removes the quarantine", r.rc == 0 and "com.apple.quarantine" not in subprocess.run(["xattr", "-lr", APP], capture_output=True, text=True).stdout, r.msg())
    r = run([BIN, "--version"], 60)
    check("after dequarantine: the app runs", r.rc == 0 and "Kumquat" in r.out, r.msg())
    for src, to, who in [("clip.mp4", "mp3", "ffmpeg"), ("good.zip", "7z", "7zz"), ("note.md", "docx", "pandoc"), ("text.pdf", "docx", "Python"), ("photo.png", "heic", "Python HEIC"), ("photo.png", "avif", "sharp"), ("note.md", "pdf", "Electron print"), ("memo.rtf", "pdf", "LibreOffice")]:
        d = case_dir()
        convert("after dequarantine: a conversion through %s" % who, to, [fx(src, d)], d)


def main():
    installed.update(app_files())
    signature("the installed app's signature is valid before anything has run")
    setup()
    r = run([BIN, "--engines"], 90)
    found = json.loads(r.out) if r.rc == 0 else {}
    check("--engines finds every converter", bool(found) and all(found.values()), r.out + r.err)
    say("NOTE", "macOS", subprocess.run(["sw_vers"], capture_output=True, text=True).stdout)
    put(W + "/marker", "")
    time.sleep(1)
    sections = [bad_files, odd_inputs, names, outputs, images, sheets, media, documents, archives, same_time, signals, environment, no_libreoffice, window_and_menu]
    wanted = sys.argv[1:]
    for section in sections + [None]:
        if section is None:
            # Nothing new in the home folder outside this run's own folder (Library is macOS's and the app's own).
            found = subprocess.run("find '%s' -newer '%s/marker' -not -path '%s*' -not -path '%s/Library*' -not -path '%s' 2>/dev/null | head -10" % (HOME, W, W, HOME, HOME),
                                   shell=True, capture_output=True, text=True, timeout=120).stdout.strip()
            check("nothing written elsewhere in the home folder", not found, found, "NOTE")
            section = quarantine
        if wanted and section.__name__ not in wanted:
            continue
        t0 = time.time()
        print("--- %s (at %ds)" % (section.__name__, t0 - started), flush=True)
        try:
            section()
        except Exception:
            say("FAIL", "the check itself broke in %s" % section.__name__, traceback.format_exc()[-600:])
            subprocess.run(["pkill", "-9", "-f", HELPERS])
        print("    %s took %ds" % (section.__name__, time.time() - t0), flush=True)
    print("\n=== %(ok)d ok, %(FAIL)d FAIL, %(NOTE)d NOTE" % counts, "in %ds" % (time.time() - started))
    for line in failures:
        print(line)
    sys.exit(1 if counts["FAIL"] else 0)


main()
