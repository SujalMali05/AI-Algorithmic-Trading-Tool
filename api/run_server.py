"""
Dual-stack Uvicorn launcher for AlgoTrade AI.

On Windows, binding Uvicorn only to IPv4 (0.0.0.0) leaves IPv6 (::1) closed, so
browsers opening http://localhost:8000 stall ~2,000ms per new TCP connection waiting
for ::1 SYN timeout before falling back to 127.0.0.1. Binding only to "::" in Uvicorn
CLI leaves IPV6_V6ONLY enabled on Windows, refusing http://127.0.0.1:8000.

Creating an AF_INET6 socket with IPV6_V6ONLY=0 solves both sides cleanly so both
http://localhost:8000 and http://127.0.0.1:8000 respond with zero TCP fallback delay.
"""

from __future__ import annotations

import argparse
import os
import socket
import sys

import uvicorn

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


def _apply_socket_reuse(sock: socket.socket) -> None:
    """Use exclusive binding on Windows so duplicate servers cannot silently share port 8000."""
    if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)


def _create_dual_stack_socket(port: int) -> socket.socket:
    """Bind a dual-stack IPv6+IPv4 listening socket, falling back to IPv4 if needed."""
    try:
        sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        _apply_socket_reuse(sock)
        if hasattr(socket, "IPV6_V6ONLY"):
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        sock.bind(("::", port))
        sock.listen(2048)
        sock.set_inheritable(True)
        return sock
    except OSError:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        _apply_socket_reuse(sock)
        sock.bind(("0.0.0.0", port))
        sock.listen(2048)
        sock.set_inheritable(True)
        return sock


def main() -> None:
    parser = argparse.ArgumentParser(description="Run AlgoTrade AI FastAPI dual-stack server")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on (default: 8000)")
    parser.add_argument("--log-level", default="info", help="Uvicorn log level")
    args = parser.parse_args()

    sock = _create_dual_stack_socket(args.port)
    config = uvicorn.Config(
        "api.main:app",
        host="::" if sock.family == socket.AF_INET6 else "0.0.0.0",
        port=args.port,
        log_level=args.log_level,
    )
    server = uvicorn.Server(config)
    try:
        server.run(sockets=[sock])
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
