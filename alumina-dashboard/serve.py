"""Serve the dashboard locally with Python's standard library."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import threading
import webbrowser
import json
from html import escape
from urllib.parse import urlsplit, parse_qs

SOURCE_ROOT = Path(__file__).resolve().parent.parent / "shared/offline-sources"


class DashboardHandler(SimpleHTTPRequestHandler):
    simulator_url = "http://127.0.0.1:8502/"
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".css": "text/css",
        ".svg": "image/svg+xml",
        ".ttf": "font/ttf",
    }

    def end_headers(self):
        # Runtime assets and API calls stay on this local server.
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'")
        super().end_headers()

    def source_library(self):
        path = SOURCE_ROOT / "catalogue.json"
        documents = json.loads(path.read_text(encoding="utf-8"))["documents"] if path.is_file() else []
        requested = parse_qs(urlsplit(self.path).query).get("source", [None])[0]
        selected = [row for row in documents if row["source_url"] == requested] if requested else documents
        sections = []
        for row in selected:
            link = (f'<p><a href="/source/{escape(row["filename"])}">Open saved document</a></p>'
                    if row.get("status") == "available" else '<p>Full document unavailable in this bundle.</p>')
            sections.append(f'<section><h2>{escape(row["title"])}</h2>{link}<p>{escape(row.get("note", ""))}</p><p>Original citation:</p><code>{escape(row["source_url"])}</code></section>')
        if not sections:
            sections.append("<p>This citation is retained in the source application. A full source copy is not bundled.</p>")
        html = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>ALUMINA · Offline source library</title><link rel="stylesheet" href="/style.css"><style>body{max-width:900px;margin:auto;padding:36px 24px}h1{font-size:42px;letter-spacing:-.03em;margin-top:32px}h2{font-size:22px;letter-spacing:0;margin-bottom:16px}section{padding:28px 0;border-top:1px solid #526d9e}a{text-decoration:underline;color:#b5ceff}code{overflow-wrap:anywhere;font-size:12px}</style></head><body><a href="/">Return to 3D dashboard</a><h1>Offline source library</h1><p>Prepared local copies. Original citation URLs are displayed as text; no external page is fetched.</p>' + ''.join(sections) + '</body></html>'
        payload = html.encode("utf-8")
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload))); self.end_headers(); self.wfile.write(payload)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/references":
            return self.source_library()
        if path.startswith("/source/"):
            filename = path.removeprefix("/source/")
            catalogue = SOURCE_ROOT / "catalogue.json"
            documents = json.loads(catalogue.read_text(encoding="utf-8"))["documents"] if catalogue.is_file() else []
            entry = next((row for row in documents if row.get("filename") == filename and row.get("status") == "available"), None)
            if entry and filename == Path(filename).name and (SOURCE_ROOT / filename).is_file():
                payload = (SOURCE_ROOT / filename).read_bytes()
                self.send_response(200); self.send_header("Content-Type", entry["mime"] + ("; charset=utf-8" if entry["mime"] == "text/plain" else ""))
                self.send_header("Content-Length", str(len(payload))); self.end_headers(); self.wfile.write(payload)
                return
            return self.send_error(404, "Saved source unavailable")
        if path == "/health":
            body = json.dumps({"service": "alumina-dashboard", "status": "ok",
                               "simulator_url": self.simulator_url}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path.rstrip("/") == "/simulator":
            self.send_response(302)
            self.send_header("Location", self.simulator_url)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        super().do_GET()


def main():
    parser = argparse.ArgumentParser(description="Run the ALUMINA dashboard locally.")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--simulator-url", default="http://127.0.0.1:8502/")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    parsed = urlsplit(args.simulator_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or any(c in args.simulator_url for c in "\r\n"):
        parser.error("--simulator-url must be an HTTP or HTTPS URL")
    DashboardHandler.simulator_url = args.simulator_url
    directory = Path(__file__).resolve().parent / "dist"
    if not (directory / "index.html").is_file():
        parser.error("The dist folder must be next to serve.py. Extract the complete ZIP first.")
    handler = partial(DashboardHandler, directory=str(directory))
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    except OSError as exc:
        parser.exit(1, f"Could not use port {args.port}: {exc}\nTry: python serve.py --port 8001\n")
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"\nALUMINA dashboard: {url}\nPress Ctrl+C to stop.\n", flush=True)
    if not args.no_browser:
        timer = threading.Timer(0.5, lambda: webbrowser.open(url))
        timer.daemon = True
        timer.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
