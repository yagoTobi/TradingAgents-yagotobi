import socket

import pytest

from tests.conftest import BlockedNetworkError


def test_create_connection_to_public_host_is_blocked():
    with pytest.raises(BlockedNetworkError):
        socket.create_connection(("example.com", 80), timeout=1)


def test_socket_connect_to_public_ip_is_blocked():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(BlockedNetworkError):
            sock.connect(("8.8.8.8", 53))
    finally:
        sock.close()


def test_loopback_connection_passes_through_guard():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    try:
        client = socket.create_connection(("127.0.0.1", port), timeout=1)
        client.close()
    finally:
        server.close()
