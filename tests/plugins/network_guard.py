"""No network outside `@pytest.mark.live` tests (QA-06).

`socket.socket.connect` is replaced once for the whole session; it refuses internet
connections unless the running test is marked `live`. Model responses are replayed
from `tests/cassettes/`.
"""

from __future__ import annotations

import socket
from collections.abc import Generator
from typing import Any

import pytest

MESSAGE = "network access is forbidden outside @pytest.mark.live tests (QA-06)"
_LOCAL_FAMILIES = {getattr(socket, "AF_UNIX", None)}
_live: list[bool] = []
_original_connect = socket.socket.connect
_original_connect_ex = socket.socket.connect_ex
_original_getaddrinfo = socket.getaddrinfo


def network_allowed() -> bool:
    """True while a `live` test runs."""
    return bool(_live and _live[-1])


def _check(sock: socket.socket, address: object) -> None:
    if sock.family not in _LOCAL_FAMILIES and not network_allowed():
        raise RuntimeError(f"{MESSAGE}: {address!r}")


def _blocked_connect(self: socket.socket, address: Any) -> None:
    _check(self, address)
    return _original_connect(self, address)


def _blocked_connect_ex(self: socket.socket, address: Any) -> int:
    _check(self, address)
    return _original_connect_ex(self, address)


def _blocked_getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
    """Name resolution is network access too (DNS)."""
    if host not in (None, "localhost") and not network_allowed():
        raise RuntimeError(f"{MESSAGE}: resolving {host!r}")
    return _original_getaddrinfo(host, *args, **kwargs)


def pytest_configure(config: pytest.Config) -> None:
    socket.socket.connect = _blocked_connect  # type: ignore[method-assign]
    socket.socket.connect_ex = _blocked_connect_ex  # type: ignore[method-assign]
    socket.getaddrinfo = _blocked_getaddrinfo


def pytest_unconfigure(config: pytest.Config) -> None:
    socket.socket.connect = _original_connect  # type: ignore[method-assign]
    socket.socket.connect_ex = _original_connect_ex  # type: ignore[method-assign]
    socket.getaddrinfo = _original_getaddrinfo


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item: pytest.Item) -> Generator[None]:
    _live.append(item.get_closest_marker("live") is not None)
    try:
        yield
    finally:
        _live.pop()
