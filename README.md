# Persian offline captures

Install the shared dependencies once: `python3 -m venv .venv`, then
`.venv/bin/python -m pip install -r requirements.txt`.

From this directory run a capture:

    .venv/bin/python bbc-persian/grab.py --depth 3 --output bbc-persian/bbcpersian.bpack
    .venv/bin/python radio-zamaneh/grab.py --depth 3 --output radio-zamaneh/radiozamaneh.bpack
    .venv/bin/python voa-farsi/grab.py --depth 3 --output voa-farsi/voafarsi.bpack
    .venv/bin/python iran-international/grab.py --depth 3 --output iran-international/iranintl.bpack
    .venv/bin/python iranwire/grab.py --depth 3 --output iranwire/iranwire.bpack
    .venv/bin/python radio-farda/grab.py --depth 3 --output radio-farda/radiofarda.bpack
    .venv/bin/python dw-persian/grab.py --depth 3 --output dw-persian/dw-persian.bpack
    .venv/bin/python euronews-persian/grab.py --depth 3 --output euronews-persian/euronews.bpack
    .venv/bin/python hrana/grab.py --depth 3 --output hrana/hrana.bpack

Depth is the number of links from the homepage (0–3). Add `--max-pages 10` for
a small capture. Extract the entire ZIP-compatible .bpack to an empty folder
and open index.html. Captured pages link locally; uncaptured destinations
are inactive. Photos and layout assets are retained; scripts and players are not.

To keep packages small, captures try a lower-quality encoding for static JPEG
and WebP photos over 4 KiB, fitting them within 800 × 1000 pixels without
upscaling. PNG graphics are optimized losslessly. A replacement is used only
when smaller; tiny images and animations are left alone.

[Existing BBC preview](bbc-persian/offline-linked-preview/index.html) ·
[Radio Zamaneh preview](radio-zamaneh/offline-preview/index.html) ·
[VOA Farsi preview](voa-farsi/offline-preview/index.html) ·
[Iran International preview](iran-international/offline-preview/index.html) ·
[Radio Farda preview](radio-farda/offline-preview/index.html) ·
[DW Persian preview](dw-persian/offline-preview/index.html) ·
[Euronews Persian preview](euronews-persian/offline-preview/index.html) ·
[HRANA preview](hrana/offline-preview/index.html)

## Viewer

Open a .bpack directly in your default browser without extracting it:

    .venv/bin/python viewer/viewer.py voa-farsi/preview.bpack

Use any package path, or omit it to choose a file with the desktop picker.
Keep the viewer running while reading. It serves only the open archive on
your computer; press Ctrl+C in the terminal to stop it.
