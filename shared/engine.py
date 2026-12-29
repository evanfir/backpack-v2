"""Shared breadth-first offline capture and ZIP packaging."""
import argparse
import os
import sys
import time
from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError, HTTPError
from zipfile import ZIP_DEFLATED, ZipFile

from bs4 import BeautifulSoup
from .assets import Assets


def capture(output, depth, limit, delay, loader, asset_loader, *, home, filename, flatten, domains, compact=False):
    queue = deque([(home, 0)])
    seen = {home}
    files = {}
    failed = 0
    count = 0
    with TemporaryDirectory(dir=output.parent) as directory:
        stage = Path(directory)
        assets = Assets(stage, asset_loader, domains, compact=compact)
        while queue and (limit is None or count < limit):
            url, level = queue.popleft()
            if url in files:
                continue
            try:
                if count or failed:
                    time.sleep(delay)
                final, raw = loader(url)
                if final in files:
                    files[url] = files[final]
                    continue
                html, links = flatten(raw, final, assets)
            except (ValueError, HTTPError, URLError, OSError) as exc:
                if url == home:
                    raise RuntimeError(f"homepage capture failed: {exc}") from exc
                print(f"Skipped {url}: {exc}", file=sys.stderr)
                failed += 1
                continue
            name = filename(home if url == home else final)
            files[url] = files[final] = name
            (stage / name).write_text(html, encoding="utf-8")
            count += 1
            print(f"[depth {level}] {url}", flush=True)
            if level < depth:
                for link in links:
                    if link not in seen:
                        seen.add(link)
                        queue.append((link, level + 1))

        archive = stage / "capture.zip"
        destinations = {filename(url): name for url, name in files.items()}
        with ZipFile(archive, "w", ZIP_DEFLATED) as pack:
            for asset in assets.directory.iterdir():
                pack.write(asset, "assets/" + asset.name)
            for name in sorted(set(files.values())):
                doc = BeautifulSoup((stage / name).read_text(encoding="utf-8"), "html.parser")
                for anchor in doc.select("a[href]"):
                    target, sep, fragment = anchor["href"].partition("#")
                    if target in destinations:
                        anchor["href"] = destinations[target] + sep + fragment
                    else:
                        del anchor["href"]
                pack.writestr(name, str(doc))
        os.replace(archive, output)
    return count, failed


def run_cli(capture, description, default_name):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--depth", type=int, choices=range(4), default=3)
    parser.add_argument("--max-pages", type=int, help="optional limit including the homepage")
    parser.add_argument("--output", type=Path, default=Path(default_name))
    args = parser.parse_args()
    if args.max_pages is not None and args.max_pages < 1:
        parser.error("--max-pages must be positive")
    try:
        count, failed = capture(args.output, args.depth, args.max_pages, 0.5)
    except (RuntimeError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Saved {count} pages to {args.output}; {failed} failed.")
