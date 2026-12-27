from __future__ import annotations

import socket
import time

RECEIVE_BUFFER_BYTES = 4 * 1024 * 1024
RESOLVE_RETRY_SECONDS = 1.0


class Channel:
    """A UDP socket to one peer. A failed send counts as a lost datagram."""

    def __init__(
        self, bind_addr: tuple[str, int], peer_addr: tuple[str, int], receive_timeout: float
    ) -> None:
        self._peer_name = peer_addr
        self._peer: tuple[str, int] | None = None
        self._next_resolve = 0.0
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, RECEIVE_BUFFER_BYTES)
        self._sock.bind(bind_addr)
        self._sock.settimeout(receive_timeout)

    def __enter__(self) -> Channel:
        return self

    def __exit__(self, *_: object) -> None:
        self._sock.close()

    def _resolve(self) -> tuple[str, int] | None:
        now = time.monotonic()
        if self._peer is None and now >= self._next_resolve:
            self._next_resolve = now + RESOLVE_RETRY_SECONDS
            host, port = self._peer_name
            try:
                self._peer = (socket.gethostbyname(host), port)
            except OSError:
                return None
        return self._peer

    def send(self, datagram: bytes) -> None:
        peer = self._resolve()
        if peer is None:
            return
        try:
            self._sock.sendto(datagram, peer)
        except OSError:
            return  # the resend timers and the idle timeout handle a lost datagram

    def receive(self) -> bytes | None:
        """Return one datagram, or None when none arrives within the receive timeout."""
        try:
            return self._sock.recv(65535)
        except OSError:
            return None
