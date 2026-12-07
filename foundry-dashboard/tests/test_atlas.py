"""Checks for the shipped geographic data pack, independent of a warm cache."""
import hashlib
import json
import math
from pathlib import Path

ATLAS = Path(__file__).resolve().parents[1] / 'static/geography'


def test_every_declared_geographic_asset_is_present_and_unchanged():
    manifest = json.loads((ATLAS / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['coverage'] == 'India overview only'
    assert manifest['imagery']['source_dimensions'] == [21600, 10800]
    assert '2004' in manifest['imagery']['title']
    assert manifest['max_native_zoom'] == 6
    for item in manifest['tiles'] + manifest['assets']:
        file = ATLAS / item['path']
        assert file.is_file(), item['path']
        assert hashlib.sha256(file.read_bytes()).hexdigest() == item['sha256']


def test_india_zoom_tiles_cover_settlements_and_known_labels_are_geographic():
    places = json.loads((ATLAS / 'places.json').read_text(encoding='utf-8'))
    expected = {'Mumbai': (19.0, 72.8), 'Delhi': (28.7, 77.2),
                'Bengaluru': (13.0, 77.6), 'Kolkata': (22.6, 88.4)}
    for name, (latitude, longitude) in expected.items():
        city = next(row for row in places if row['name'] == name)
        assert abs(city['lat'] - latitude) < .2
        assert abs(city['lng'] - longitude) < .2
    for city in places:
        assert 'quantity_tonnes' not in city
        for zoom in (4, 5, 6):
            n = 2 ** zoom
            x = int((city['lng'] + 180) / 360 * n)
            y = int((1 - math.asinh(math.tan(math.radians(city['lat']))) / math.pi) / 2 * n)
            assert (ATLAS / f'tiles/{zoom}/{x}/{y}.jpg').is_file(), city['name']


def test_roads_are_real_line_features_with_explicit_scope():
    roads = json.loads((ATLAS / 'roads.geojson').read_text(encoding='utf-8'))
    manifest = json.loads((ATLAS / 'manifest.json').read_text(encoding='utf-8'))
    assert len(roads['features']) == manifest['roads']['segments'] > 1000
    assert 'not a complete street network' in manifest['roads']['limitation']
    assert all(row['geometry']['type'] in ('LineString', 'MultiLineString') for row in roads['features'])
