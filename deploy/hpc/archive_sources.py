"""Prepare reviewed source copies on a connected staging machine, never at runtime."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "shared/offline-sources"


class TextSnapshot(HTMLParser):
    def __init__(self):
        super().__init__(); self.hidden = 0; self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}: self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"}: self.hidden = max(0, self.hidden - 1)

    def handle_data(self, text):
        text = text.strip()
        if text and not self.hidden: self.parts.append(text)


def source_list():
    data = ROOT / "foundry-dashboard/data"
    sources = list(json.loads((data / "scrap-context.json").read_text(encoding="utf-8"))["sources"].values())
    for row in json.loads((data / "published-records.json").read_text(encoding="utf-8"))["records"]:
        sources.append(row["source"])
    for row in json.loads((data / "urban-waste-evidence.json").read_text(encoding="utf-8"))["records"]:
        sources.append({"url": row["source_url"], "title": row["place"] + " urban composition study"})
    for title, url in (
        ("Hydro: remelting and recycling", "https://www.hydro.com/en/global/aluminium/products/extruded-profiles/services/remelting-and-recycling/"),
        ("Primetals: aluminium rolling control", "https://www.primetals.com/en/portfolio/solutions/cold-rolling/non-ferrous/aluminum/alu-tcs/"),
        ("Honeywell: AFC and AGC", "https://process.honeywell.com/us/en/products/process-automation/quality-control-systems-qcs/metalsmaster/platform"),
    ): sources.append({"url": url, "title": title})
    return list({source["url"]: source for source in sources}.values())


def archive(source, fetch_missing=False):
    url = source["url"]
    entry = {"source_url": url, "title": source.get("title", url), "status": "missing"}
    expected = source.get("sha256")
    name = unquote(Path(urlsplit(url).path).name)
    candidates = [ROOT / folder / name for folder in (".runtime/foundry-evidence", ".runtime/research-waste-pdfs")]
    if "1758262501785.pdf" in url:
        candidates.insert(0, ROOT / ".runtime/scrap-research/aluminium-clusters-prospectus-2025.pdf")
    try:
        cached = next((path for path in candidates if path.is_file()), None)
        if cached:
            raw = cached.read_bytes()
        elif fetch_missing:
            request = Request(url, headers={"User-Agent": "Mozilla/5.0 OfflineSourceArchive/1.0"})
            with urlopen(request, timeout=18) as response: raw = response.read(40_000_001)
            if len(raw) > 40_000_000: raise ValueError("Document exceeds archive size limit")
        else:
            entry["note"] = "No cached copy. Citation and reviewed findings remain in the local catalogue."
            return entry
        digest = hashlib.sha256(raw).hexdigest()
        entry["retrieved_content_sha256"] = digest
        if expected and digest != expected:
            raise ValueError("The copy differs from the reviewed source hash; review before archiving")
        if raw.startswith(b"%PDF-"):
            content, extension, mime = raw, ".pdf", "application/pdf"
        else:
            parser = TextSnapshot(); parser.feed(raw.decode("utf-8", errors="replace"))
            text = "\n".join(parser.parts)
            if len(text) < 300: raise ValueError("No usable source text returned")
            content = (f"{entry['title']}\nOriginal source: {url}\n\n" + text).encode("utf-8")
            extension, mime = ".txt", "text/plain"
        filename = hashlib.sha256(url.encode()).hexdigest()[:20] + extension
        (DEST / filename).write_bytes(content)
        entry.update(status="available", filename=filename, mime=mime, bytes=len(content),
                     sha256=hashlib.sha256(content).hexdigest(),
                     reviewed_hash_match=bool(expected),
                     archived_on=datetime.now(timezone.utc).date().isoformat(),
                     note="Matches the reviewed PDF hash." if expected else "Saved source text/document; retrieval does not change the reviewed findings or reporting period.")
    except Exception as error:
        entry["note"] = str(error)[:220]
    return entry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-missing", action="store_true", help="Explicit connected preparation only")
    args = parser.parse_args()
    DEST.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        entries = list(pool.map(lambda source: archive(source, args.fetch_missing), source_list()))
    (DEST / "catalogue.json").write_text(json.dumps({"documents": entries,
        "note": "Immutable offline copies or explicit coverage gaps. No download happens when a dashboard starts."}, indent=2), encoding="utf-8")
    for entry in entries: print(f"{entry['status']}: {entry['title']} — {entry.get('note', '')}", flush=True)
    print(f"Archived {sum(entry['status']=='available' for entry in entries)}/{len(entries)} sources.")


if __name__ == "__main__": main()
