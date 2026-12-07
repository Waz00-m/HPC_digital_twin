"""Check published source availability without confusing retrieval with measurement."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import time
from urllib.request import Request, urlopen


def check_one(source):
    checked = datetime.now(timezone.utc).isoformat()
    try:
        request = Request(source["url"], headers={"User-Agent": "AluminiumFoundryDashboard/0.1 source-verification"})
        with urlopen(request, timeout=18) as response:
            # Bounded download; no credentials and no source mutation.
            prefix = response.read(5)
            if prefix != b"%PDF-":
                raise ValueError("Source did not return a PDF")
            hasher = hashlib.sha256(prefix)
            size = len(prefix)
            started = time.monotonic()
            while block := response.read(65536):
                size += len(block)
                if size > 160_000_000 or time.monotonic() - started > 35:
                    raise ValueError("Source exceeded the bounded download size or time limit")
                hasher.update(block)
            digest = hasher.hexdigest()
            expected = source.get("sha256")
            status = "Matches reviewed PDF" if expected and expected == digest else "Changed — review needed" if expected else "Reachable — no reviewed hash"
            return {"url": source["url"], "status": status, "checked_at_utc": checked,
                    "sha256": digest, "reporting_year_changed": "Not inferred from a network check"}
    except Exception as error:
        return {"url": source["url"], "status": "Could not check — retained published snapshot",
                "checked_at_utc": checked, "detail": str(error)[:240]}


def check_sources(records, extra_sources=()):
    unique = {record.source["url"]: record.source for record in records}
    unique.update({source['url']: source for source in extra_sources})
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(check_one, unique.values()))
