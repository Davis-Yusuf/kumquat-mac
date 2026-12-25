<img src="assets/icon.png" width="96" alt="Kumquat icon">

# Kumquat for Mac

Kumquat converts files from one format to another on your own Mac. Nothing is uploaded.

This is the Mac version of [Kumquat](https://github.com/Davis-Yusuf/kumquat), which is for Linux. It is based on [Pomelo](https://github.com/zzvimalzz/pomelo).

## What converts to what

Kumquat offers only the targets that its installed programs can make. Some pairs need LibreOffice (see Installing). Targets are listed in the order Kumquat offers them.

| From | To |
|---|---|
| **Documents** | |
| DOCX | PDF, MD, TXT, HTML, EPUB, PNG, JPG, RTF, DOC, ODT |
| DOC | DOCX, PDF, MD, TXT, HTML, EPUB, PNG, JPG, RTF, ODT |
| RTF | DOCX, PDF, MD, TXT, HTML, EPUB, PNG, JPG, ODT, DOC |
| ODT | DOCX, PDF, MD, TXT, HTML, EPUB, PNG, JPG, RTF, DOC |
| TXT | PDF, DOCX, MD, HTML, EPUB, PNG, JPG, RTF |
| MD | PDF, DOCX, HTML, TXT, EPUB, PNG, JPG |
| HTML | PDF, DOCX, MD, TXT, EPUB, PNG, JPG |
| EPUB | PDF, DOCX, MD, TXT, HTML, PNG, JPG |
| **PDF** | |
| PDF | DOCX, PPTX, XLSX, PNG, JPG, TXT, MD, EPUB, HTML, DOC |
| **Spreadsheets** | |
| XLSX | PDF, CSV, XLS, ODS, TSV, HTML, JSON |
| XLS | XLSX, PDF, CSV, ODS, TSV, HTML, JSON |
| ODS | XLSX, PDF, CSV, XLS, TSV, HTML, JSON |
| CSV | XLSX, PDF, TSV, XLS, ODS, HTML, JSON |
| TSV | XLSX, PDF, CSV, XLS, ODS, HTML, JSON |
| **Slides** | |
| PPTX | PDF, PNG, JPG, PPT |
| PPT | PDF, PNG, JPG, PPTX |
| **Images** | |
| PNG | JPG, WEBP, HEIC, TIFF, AVIF, BMP, PDF, GIF |
| JPG | PNG, WEBP, HEIC, TIFF, AVIF, BMP, PDF, GIF |
| WEBP | PNG, JPG, HEIC, TIFF, AVIF, BMP, PDF, GIF |
| BMP | PNG, JPG, WEBP, HEIC, TIFF, AVIF, PDF, GIF |
| GIF | PNG, JPG, WEBP, HEIC, TIFF, AVIF, BMP, PDF |
| TIFF | PNG, JPG, WEBP, HEIC, AVIF, BMP, PDF, GIF |
| AVIF | PNG, JPG, WEBP, HEIC, TIFF, BMP, PDF, GIF |
| HEIC | JPG, PNG, WEBP, TIFF, AVIF, BMP, PDF, GIF |
| SVG | PNG, JPG, WEBP, PDF |
| **Subtitles** | |
| SRT | VTT, TXT |
| VTT | SRT, TXT |
| **Archives** | |
| ZIP | Folder (extract), 7Z, TAR, GZ |
| 7Z | Folder (extract), ZIP, TAR, GZ |
| TAR | Folder (extract), ZIP, 7Z, GZ |
| GZ | Folder (extract), ZIP, 7Z, TAR |
| RAR | Folder (extract), ZIP, 7Z, TAR, GZ |
| Folder | ZIP, 7Z, TAR, GZ |
| **Video** | |
| MP4, MOV, MKV, WEBM, AVI, WMV, M4V, MPG, FLV | The other video formats above, plus GIF and MP3 |
| **Audio** | |
| MP3, WAV, OGG, M4A, FLAC, OPUS, AIFF, WMA, AAC | The other audio formats above |

RAR files can only be read. Kumquat cannot write RAR.

## How to use it

**Window.** Open Kumquat from Applications. Drop files on the window, or click **Choose files** (Cmd+O also opens the file picker). After the files load, **Add files** adds more. Each group shows the targets they all share. Click **More** for the rest. Pick **Save to**, then click **Convert**. Kumquat writes new files and never changes your originals.

**Finder right-click menu.** Turn it on with the switch in **Settings** (the settings button in the window), or run `/Applications/Kumquat.app/Contents/MacOS/Kumquat --install-menu`. The actions appear under **Quick Actions** or **Services** in Finder's right-click menu: one "with Kumquat" action for each target format, and **More formats with Kumquat…** for the window. If they are missing, go to **System Settings > Keyboard > Keyboard Shortcuts > Services** and turn them on. Remove them with the same switch or with `--remove-menu`.

**Open With.** Kumquat is listed under Finder's **Open With** for the files it converts. It never makes itself their default app.

**Command line.** Examples:

    /Applications/Kumquat.app/Contents/MacOS/Kumquat --to=pdf report.docx
    mkdir -p "$HOME/Pictures/out"
    /Applications/Kumquat.app/Contents/MacOS/Kumquat --headless --to=png --out-dir="$HOME/Pictures/out" photo.heic
    /Applications/Kumquat.app/Contents/MacOS/Kumquat --headless --to=mp3 *.flac
    /Applications/Kumquat.app/Contents/MacOS/Kumquat --engines

`--headless` exits with 1 if any file failed.

## Installing

Kumquat is built for Apple silicon Macs (arm64) running macOS 15 or newer. There are no published releases yet, so you need to build the .dmg yourself (see Building).

1. Open the `.dmg` and drag **Kumquat** to **Applications**.
2. Kumquat is not notarized by Apple, so macOS may say it cannot check it or that it is damaged. Remove the quarantine mark once, in Terminal:

       xattr -dr com.apple.quarantine /Applications/Kumquat.app

   Alternatively, try to open Kumquat, then go to **System Settings > Privacy & Security** and click **Open Anyway**.

**LibreOffice.** Kumquat does not include LibreOffice. It must be in Applications. Without it, the app still works, but these conversions are unavailable: RTF, ODT, PPT and PPTX to PDF, PNG or JPG; PPTX and PPT to each other; DOC to EPUB, RTF or ODT; DOCX, RTF, ODT and PDF to DOC; and TXT to RTF. Install it with:

    brew install --cask libreoffice

or download it from [libreoffice.org](https://www.libreoffice.org).

## Building from source

You need an Apple silicon Mac running macOS 15 or newer, Node.js 22 or newer, `curl`, `tar` with xz support, and about 5 GB of free disk space.

    npm ci
    npm run dist:mac   # writes dist/Kumquat-<version>-mac-arm64.dmg and .zip

`npm run dist:mac` first downloads the bundled converters into vendor/engines. It publishes nothing. Do not commit `THIRD_PARTY_NOTICES.md` after a Mac build, because the build rewrites it for the Mac. See `docs/PACKAGING.md` for details.

GitHub Actions builds and tests each push to `main` on macOS 26 (`.github/workflows/mac.yml`). Changes that only touch `docs/` or Markdown files do not start a build. Each build is kept as a draft release that only the owner can see.

## Known limits

- **PDF to Word** rebuilds the document from the PDF. The result may differ from the original layout.
- **OCR** reads scanned pages. It works best on Latin-script text. The text it adds uses a Latin-1 font, so other characters may not show.
- **RAR** can only be read. A password-protected RAR is refused.

## Licence

Kumquat is licensed under AGPL-3.0-or-later. See [LICENSE](LICENSE). The bundled programs and libraries have their own licences, listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
