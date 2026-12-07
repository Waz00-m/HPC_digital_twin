"""Text equivalents for scrap context. Bauxite belongs outside the scrap-only map."""
import json
from pathlib import Path
import pandas as pd
import streamlit as st
from urllib.parse import quote
from model import load_catalogue, select_records
from scrap_context import load_scrap_context, context_table

ROOT = Path(__file__).resolve().parent


def offline_library():
    """Serve prepared source copies without making a network request."""
    folder = ROOT.parent / "shared/offline-sources"
    path = folder / "catalogue.json"
    st.subheader("Offline source library")
    if not path.is_file():
        st.info("Full source copies are not installed. The bundled catalogue and reviewed findings below remain available offline.")
        return
    documents = {row["source_url"]: row for row in json.loads(path.read_text(encoding="utf-8"))["documents"]}
    requested = st.query_params.get("source")
    urls = list(documents)
    index = urls.index(requested) if requested in urls else (None if requested else 0)
    selected = st.selectbox("Saved source document", urls, index=index,
                            format_func=lambda url: documents[url]["title"])
    if selected:
        entry = documents[selected]
        st.caption(entry.get("note", ""))
        filename = entry.get("filename", "")
        source = folder / filename
        if entry["status"] == "available" and filename == Path(filename).name and source.is_file():
            st.download_button("Download saved source", source.read_bytes(),
                               file_name=filename, mime=entry["mime"])
            st.caption(f"Archived {entry['archived_on']} · SHA256 {entry['sha256']}")
        else:
            st.info("This full document is not bundled; its reviewed findings and citation remain available.")
        st.caption("Original citation URL (copy for use on a connected machine)")
        st.code(selected, language=None)


def source_link(url):
    return "?view=evidence&source=" + quote(url, safe="")


def main():
    st.button("Return to simulator", on_click=lambda: st.query_params.clear())
    st.title("Scrap evidence and coverage")
    data = load_scrap_context(ROOT / "data/scrap-context.json")
    st.write(data["coverage_note"])
    st.write(f"Reviewed {data['reviewed_on']}. Each source has its own observation period.")
    offline_library()
    st.header("Recycling clusters and urban scrap activity")
    search = st.text_input("Find a place or state", key="scrap_evidence_search")
    rows = context_table(data)
    for row in rows:
        row["Source"] = source_link(row["Source"].split("#page=")[0])
    if search:
        rows = [row for row in rows if search.casefold() in f"{row['Place']} {row['State']}".casefold()]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                     column_config={"Source": st.column_config.LinkColumn(display_text="Open source")})
    else:
        st.info("No evidence matches this search. Missing coverage is unknown, not zero scrap.")
    st.write("Aluminium clusters are named recycling / demand locations. Vehicle-scrapping records cover mixed materials. The Hyderabad record documents a non-ferrous stakeholder network. No city aluminium generation, available stock or intensity ranking is assigned.")
    st.write("Uttarakhand remains a state-level locator. NCR is explicitly a regional anchor at New Delhi. Paired callouts retain the original source label; city anchors do not imply separate measured production sites.")
    st.download_button("Download scrap-context catalogue", json.dumps(data, indent=2),
                       "scrap-context.json", mime="application/json")
    for source in data["sources"].values():
        with st.expander(source["title"]):
            st.write(f"{source['publisher']} · published {source['published_on']} · {source['period']}")
            st.write(source["notes"])
            st.caption("Use the offline source library above for the saved copy. Original citation:")
            st.code(source["url"], language=None)
    st.write(f"Place anchors: {data['coordinate_attribution']['publisher']}, {data['coordinate_attribution']['license']}. {data['coordinate_attribution']['precision']}")
    st.header("Urban waste composition studies")
    urban = json.loads((ROOT / "data/urban-waste-evidence.json").read_text(encoding="utf-8"))
    for row in urban["records"]:
        with st.expander(f"{row['place']} · {row['published']}"):
            st.write(row["finding"])
            st.write(row["scope"])
            st.write(row["availability"])
            st.caption("Saved copy: select this study in the offline source library above.")
            st.code(row["source_url"], language=None)
    st.header("Reported industrial generation")
    _, records = load_catalogue(ROOT / "data/published-records.json")
    selected = select_records(records)
    st.write("These historical annual quantities are separate from the categorical hub layer. Process scrap can be captive internal reuse; dross requires specialist recovery. Neither establishes a supply offer for a foundry.")
    st.dataframe(pd.DataFrame([dict(Facility=r.facility, Place=r.locality, Material=r.material_detail,
                                   Period=r.financial_year, Annual_tonnes=r.quantity_tonnes,
                                   Supply_note=r.availability_note,
                                   Source=source_link(r.source['url'])) for r in selected]),
                 hide_index=True, width="stretch",
                 column_config={"Source": st.column_config.LinkColumn(display_text="Report")})
    st.write("Generation, recycled output, collection, imported feedstock, capacity, aluminium content and current inventory are different metrics. Missing values remain unknown. These context records do not change simulation coefficients.")


if __name__ == "__main__":
    main()
