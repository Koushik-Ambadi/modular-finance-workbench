from __future__ import annotations

import pytest

from quant_portfolio_analytics.cli import ServerConfig, get_server_config


def test_default_server_config_uses_dedicated_port() -> None:
    assert get_server_config({}) == ServerConfig()


def test_server_config_supports_container_binding() -> None:
    assert get_server_config({"QPA_HOST": "0.0.0.0", "QPA_PORT": "9006"}) == ServerConfig(
        host="0.0.0.0", port=9006
    )


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"QPA_HOST": ""}, "QPA_HOST"),
        ({"QPA_PORT": "nope"}, "QPA_PORT"),
        ({"QPA_PORT": "0"}, "QPA_PORT"),
    ],
)
def test_invalid_server_config_is_rejected(values: dict[str, str], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        get_server_config(values)
