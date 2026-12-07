"""Local, tile-free India map. Geometry and chart data ship with the app."""
import math
import pydeck as pdk
from shapely.geometry import Point, shape


COLOURS = {
    "land": [233, 240, 243, 255], "outline": [126, 148, 160, 255],
    "source": [8, 127, 115, 220], "selected": [193, 89, 20, 255],
    "foundry": [30, 64, 175, 255], "route": [193, 89, 20, 175],
    "text": [21, 44, 59, 255],
}


def inside_india(geojson, latitude, longitude):
    point = Point(longitude, latitude)
    return any(shape(feature["geometry"]).covers(point) for feature in geojson["features"])


def make_deck(geojson, records, *, view="Source sites", foundry=None, selected_id=None, show_labels=True, show_connection=True,
              bauxite_regions=None, mine_sites=()):
    points = []
    for record in records:
        points.append({"position": record.position, "weight": record.quantity_tonnes,
                       "radius": max(12000, math.sqrt(record.quantity_tonnes) * 950),
                       "colour": COLOURS["selected"] if record.id == selected_id else COLOURS["source"],
                       "label": record.locality,
                       "tooltip": f"{record.facility}\n{record.locality}, {record.state}\n{record.material_detail}: {record.quantity_tonnes:,.3f} t\nFY {record.financial_year} · reported annual generation\n{record.coordinate_precision}\nPDF page {record.source['page']} · {record.source['publisher']}"})
    layers = [pdk.Layer("GeoJsonLayer", geojson, id="india-boundary", pickable=False,
                        stroked=True, filled=True, get_fill_color=COLOURS["land"],
                        get_line_color=COLOURS["outline"], line_width_min_pixels=1)]
    if bauxite_regions:
        layers.append(pdk.Layer("GeoJsonLayer", bauxite_regions, id="bauxite-state-reports", pickable=True,
                                stroked=True, filled=True, get_fill_color="properties.fill",
                                get_line_color=COLOURS["outline"], line_width_min_pixels=0.8))
    if view == "Heatmap" and any(point["weight"] > 0 for point in points):
        layers.append(pdk.Layer("HeatmapLayer", points, id="reported-generation-heat",
                                get_position="position", get_weight="weight", radius_pixels=65,
                                intensity=1.2, threshold=0.08,
                                color_range=[[215, 237, 231], [113, 195, 165], [25, 145, 120],
                                             [249, 190, 68], [232, 123, 35], [181, 55, 28]]))
    # Points remain available for exact tooltip values even in heatmap mode.
    layers.append(pdk.Layer("ScatterplotLayer", points, id="published-source-sites", pickable=True,
                            get_position="position", get_radius="radius", get_fill_color="colour",
                            radius_min_pixels=4 if view == "Heatmap" else 6,
                            radius_max_pixels=6 if view == "Heatmap" else 24,
                            stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=1.5))
    if show_labels:
        layers.append(pdk.Layer("TextLayer", points, id="source-labels", pickable=False,
                                get_position="position", get_text="label", get_color=COLOURS["text"],
                                get_size=13, get_pixel_offset=[0, 17], get_text_anchor="middle",
                                get_alignment_baseline="top", font_family="sans-serif"))
    if mine_sites:
        mine_points = [{"position": site.position, "label": site.facility,
                        "tooltip": f"{site.facility}\nBauxite mine · {site.state}\n{site.coordinate_precision}\nVerified mine reference, not a production or availability estimate"}
                       for site in mine_sites]
        layers.append(pdk.Layer("ScatterplotLayer", mine_points, id="verified-bauxite-mine-locations",
                                pickable=True, get_position="position", get_fill_color=[151, 69, 12, 255],
                                get_radius=13000, radius_min_pixels=6, radius_max_pixels=10,
                                stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=1.5))
    if foundry:
        selected = next((r for r in [*records, *mine_sites] if r.id == selected_id), None)
        if selected and show_connection:
            layers.append(pdk.Layer("LineLayer", [{"source": selected.position, "target": foundry["position"]}],
                                    id="illustrative-connection", get_source_position="source",
                                    get_target_position="target", get_color=COLOURS["route"], get_width=2,
                                    pickable=False))
        layers.append(pdk.Layer("ScatterplotLayer", [foundry], id="candidate-foundry", get_position="position",
                                get_radius=17000, radius_min_pixels=8, radius_max_pixels=12,
                                get_fill_color=COLOURS["foundry"], get_line_color=[255, 255, 255],
                                line_width_min_pixels=2, stroked=True, pickable=True))
        layers.append(pdk.Layer("TextLayer", [foundry], id="foundry-label", get_position="position",
                                get_text="label", get_size=14, get_pixel_offset=[0, -17],
                                get_color=COLOURS["foundry"], get_alignment_baseline="bottom"))
    return pdk.Deck(layers=layers, map_style=None, map_provider=None,
                    initial_view_state=pdk.ViewState(latitude=22.8, longitude=81.5, zoom=3.5,
                                                     min_zoom=2, max_zoom=12, pitch=0),
                    tooltip={"text": "{tooltip}"},
                    parameters={"clearColor": [0.975, 0.985, 0.99, 1]},
                    description="India with source-backed annual aluminium waste reports and a hypothetical foundry. Areas without records have unknown coverage.")
