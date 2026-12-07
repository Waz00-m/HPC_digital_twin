from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "evidence.py"


def test_dashboard_filters_siting_and_empty_state():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    app.selectbox(key="plant_route").select("Scrap-based").run()
    assert any("Published resource" in title.value for title in app.title)
    initial_cost = app.metric[0].value
    app.selectbox(key="foundry").select("Bengaluru").run()
    assert not app.exception
    assert app.metric[0].value != initial_cost
    app.text_input(key="search").set_value("no-source-for-this-place-123").run()
    assert not app.exception
    assert any("No published records" in message.value for message in app.info)
    assert len(app.metric) == 0
    app.selectbox(key="period").select("2024-25").run()
    next(button for button in app.button if button.label == "Clear filters").click().run()
    assert not app.exception
    assert app.text_input(key="search").value == ""
    assert app.selectbox(key="period").value == "Latest verified per site"
    assert app.selectbox(key="material").value == "aluminium_dross"
    assert app.dataframe


def test_material_switch_and_invalid_custom_location():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    app.selectbox(key="material").select("aluminium_scrap").run()
    assert not app.exception
    assert "Run" in app.dataframe[0].value.iloc[0]["Material"]
    app.selectbox(key="foundry").select("Custom coordinates").run()
    next(item for item in app.number_input if item.label == "Foundry latitude").set_value(20.0)
    next(item for item in app.number_input if item.label == "Foundry longitude").set_value(70.0).run()
    assert not app.exception
    assert any("outside" in message.value for message in app.error)
    assert len(app.metric) == 0
