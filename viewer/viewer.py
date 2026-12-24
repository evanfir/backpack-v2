"""Open a .bpack in your browser without extracting it."""
import argparse
import mimetypes
import shutil
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import BadZipFile, ZipFile


def make_handler(archive):
    # Older Toosheh archives use Windows separators even in their ZIP index.
    files = {info.filename.replace("\\", "/"): info for info in archive.infolist()
             if not info.is_dir()}
    if "index.html" not in files:
        raise ValueError("This package has no index.html start page.")

    class PackageHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.serve(send_body=True)

        def do_HEAD(self):
            self.serve(send_body=False)

        def serve(self, send_body):
            path = unquote(urlsplit(self.path).path).removeprefix("/") or "index.html"
            entry = files.get(path)
            if entry is None:
                self.send_error(404, "Not in this package")
                return
            mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
            try:
                stream = archive.open(entry)
            except (BadZipFile, RuntimeError, NotImplementedError):
                self.send_error(422, "Unreadable archive entry")
                return
            with stream:
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(entry.file_size))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "default-src 'none'; "
                                 "img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                 "font-src 'self' data:; form-action 'none'; base-uri 'none'")
                self.end_headers()
                if send_body:
                    try:
                        shutil.copyfileobj(stream, self.wfile)
                    except (BrokenPipeError, ConnectionResetError):
                        pass

        def log_message(self, format, *args):
            pass

    return PackageHandler


def choose_package():
    try:
        from tkinter import Tk, TclError, filedialog
    except ImportError as exc:
        raise ValueError("File picker unavailable. Pass the .bpack path as an argument.") from exc
    try:
        root = Tk()
    except TclError as exc:
        raise ValueError("No desktop file picker. Pass the .bpack path as an argument.") from exc
    try:
        root.withdraw()
        return filedialog.askopenfilename(parent=root, title="Open a bpack",
                                          filetypes=[("Backpack archive", "*.bpack"), ("All files", "*")])
    finally:
        root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", nargs="?", type=Path, help="package path (otherwise use the file picker)")
    args = parser.parse_args()
    try:
        path = args.package or choose_package()
        if not path:
            return
        with ZipFile(path) as archive:
            handler = make_handler(archive)
            with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
                url = f"http://127.0.0.1:{server.server_port}/"
                print(f"Viewing {Path(path).name}: {url}\nPress Ctrl+C to close the viewer.", flush=True)
                webbrowser.open_new(url)
                server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, BadZipFile) as exc:
        parser.exit(1, f"Could not open package: {exc}\n")


if __name__ == "__main__":
    main()
