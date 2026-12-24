# BBC Persian offline grabber

Archive the server-rendered BBC Persian homepage, sections and articles in a ZIP-compatible .bpack.
The archive retains the original page layout, inline styles, stylesheets, fonts, logos,
photographs and captions. Shared assets are downloaded once per capture. Images use a
single rendition rather than requiring the live responsive image service. Video, audio,
embedded players, scripts and tracking pixels are not needed for offline reading.

With Python 3.9 or newer:

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r ../requirements.txt
    python grab.py --depth 3 --output bbcpersian.bpack

For a quick preview add `--max-pages 10`. Depth 0 captures only the homepage;
1–3 include progressively more linked BBC Persian pages. Numeric pagination is
retained; tracking parameters are ignored. Links outside the capture are inactive.
Content requiring JavaScript is not rendered.

After the capture finishes, extract the entire archive into a new directory:

    unzip bbcpersian.bpack -d offline

Open offline/index.html, keeping the assets directory alongside the HTML files.
Old text-only archives must be regenerated; they contain no images or original styles.
Unavailable child pages and assets are reported and skipped. The output archive is
replaced only after the run completes. Run offline tests with `python -m unittest`.
