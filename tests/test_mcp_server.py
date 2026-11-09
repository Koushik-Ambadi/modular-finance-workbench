from __future__ import annotations

import pytest

from market_structure_evidence_engine.mcp_server import ServerConfig, get_server_config


def test_default_server_config_preserves_stdio_entry_point() -> None:
    assert get_server_config({}) == ServerConfig()


def test_http_server_config_is_environment_driven() -> None:
    assert get_server_config(
        {
            "MSEE_TRANSPORT": "streamable-http",
            "MSEE_HOST": "0.0.0.0",
            "MSEE_PORT": "9005",
        }
    ) == ServerConfig(transport="streamable-http", host="0.0.0.0", port=9005)


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"MSEE_TRANSPORT": "sse"}, "MSEE_TRANSPORT"),
        ({"MSEE_HOST": "  "}, "MSEE_HOST"),
        ({"MSEE_PORT": "abc"}, "MSEE_PORT"),
        ({"MSEE_PORT": "70000"}, "MSEE_PORT"),
    ],
)
def test_invalid_server_config_is_rejected(
    values: dict[str, str], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        get_server_config(values)
