"""Download the public geoBoundaries India layer; simplify for a local no-token map."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from shapely.geometry import mapping, shape

ROOT = Path(__file__).resolve().parent
SNAPSHOT = "1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc"
API = "https://www.geoboundaries.org/api/current/gbOpen/IND/ADM0/"
URL = f"https://www.geoboundaries.org/data/snapshots/{SNAPSHOT}/gbOpen/IND/ADM0/geoBoundaries-IND-ADM0_simplified.geojson"


def read(url):
    with urlopen(Request(url, headers={"User-Agent": "AluminiumFoundryDashboard/0.1 public-data-fetch"}), timeout=50) as response:
        return response.read()


if __name__ == "__main__":
    raw = read(URL)
    data = json.loads(raw)
    for feature in data["features"]:
        feature["geometry"] = mapping(shape(feature["geometry"]).simplify(0.012, preserve_topology=True))
        feature["properties"] = {"name": "India", "note": "Geographic context only; not waste coverage"}
    out = ROOT / "data"
    out.mkdir(parents=True, exist_ok=True)
    (out / "india.geojson").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    metadata = json.loads(read(API))
    metadata.update({"download_url_used": URL, "source_sha256": hashlib.sha256(raw).hexdigest(),
                     "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                     "display_simplification_degrees": 0.012,
                     "attribution": "geoBoundaries / DataMeet India community / Election Commission of India, CC BY 2.5 IN",
                     "license_url": "https://creativecommons.org/licenses/by/2.5/in/"})
    (out / "boundary-source.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {out / 'india.geojson'} ({(out / 'india.geojson').stat().st_size:,} bytes)")
    states_url = URL.replace('/ADM0/', '/ADM1/').replace('-ADM0_', '-ADM1_')
    states_raw = read(states_url)
    states = json.loads(states_raw)
    for feature in states['features']:
        feature['geometry'] = mapping(shape(feature['geometry']).simplify(0.018, preserve_topology=True))
        feature['properties'] = {'name': feature['properties']['shapeName']}
    (out / 'india-states.geojson').write_text(json.dumps(states, separators=(',', ':')), encoding='utf-8')
    (out / 'states-boundary-source.json').write_text(json.dumps({
        'download_url_used': states_url, 'sha256': hashlib.sha256(states_raw).hexdigest(),
        'retrieved_at_utc': datetime.now(timezone.utc).isoformat(),
        'attribution': metadata['attribution'], 'license_url': metadata['license_url'],
        'display_simplification_degrees': 0.018}, indent=2) + '\n', encoding='utf-8')
    print('Saved state boundaries:', [feature['properties']['name'] for feature in states['features']])
