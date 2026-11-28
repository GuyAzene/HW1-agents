"""Shared test setup: the suite must cost nothing, so it may not call a model API.

Every test runs with a guard on outbound socket connections: socket.connect and
socket.connect_ex to any address other than this machine raise at once. So a test that
accidentally builds a real client and calls a model API fails instead of spending money
(AGENTS §7: control-flow tests cost nothing).

What the guard does NOT cover: DNS lookups (socket.getaddrinfo) are not intercepted, so
a host name can still be resolved before the blocked connection; and connections to
this machine (127.0.0.1, ::1, localhost) are allowed.
"""

import socket

import pytest

LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


def _host(address) -> str:
    """The host part of a socket address; a Unix socket path is local by nature."""
    return address[0] if isinstance(address, tuple) else "localhost"


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def refuse_if_remote(address) -> None:
        host = _host(address)
        if host not in LOCAL_HOSTS:
            raise RuntimeError(f"Tests must not use the network (tried to reach {host}).")

    def connect(self: socket.socket, address) -> None:
        refuse_if_remote(address)
        return real_connect(self, address)

    def connect_ex(self: socket.socket, address) -> int:
        refuse_if_remote(address)
        return real_connect_ex(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
