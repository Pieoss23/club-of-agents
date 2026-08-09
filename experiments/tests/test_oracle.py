from __future__ import annotations

from pathlib import Path

import pytest

from experiments.oracle import OracleError, free_port, http_json, running_server


def test_free_port_returns_a_bindable_port() -> None:
    port = free_port()
    assert 0 < port < 65536


def test_running_server_serves_the_unmodified_starter(starter_copy: Path) -> None:
    with running_server(starter_copy) as port:
        status, body = http_json(port, "/anything")
        assert status == 404
        assert body == {"error": "not_found"}


def test_running_server_raises_when_entry_file_is_missing(starter_copy: Path) -> None:
    with pytest.raises(OracleError):
        with running_server(starter_copy, entry="does-not-exist.mjs"):
            pass
