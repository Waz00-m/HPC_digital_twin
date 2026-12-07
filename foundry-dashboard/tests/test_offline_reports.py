"""The active evidence route must render without fetching a public source."""
import socket
from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_saved_evidence_route_renders_with_wan_connections_blocked(monkeypatch):
    connect = socket.socket.connect
    create_connection = socket.create_connection

    def check(address):
        if isinstance(address, tuple) and address[0] not in {"127.0.0.1", "::1", "localhost"}:
            raise AssertionError("The evidence route attempted an external network connection")

    def local_connect(connection, address):
        check(address)
        return connect(connection, address)

    def local_connection(address, *args, **kwargs):
        check(address)
        return create_connection(address, *args, **kwargs)

    monkeypatch.setattr(socket, "create_connection", local_connection)
    monkeypatch.setattr(socket.socket, "connect", local_connect)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30)
    source = "https://www.sebi.gov.in/sebi_data/attachdocs/sep-2025/1758262501785.pdf"
    app.query_params["view"] = "evidence"
    app.query_params["source"] = source
    app.run()
    assert not app.exception
    assert app.selectbox[0].value == source
    assert any("Original citation" in item.value for item in app.caption)
    assert app.dataframe
