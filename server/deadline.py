"""Requests to other sites that are over in time.

A socket's own timeout only measures silence: a site that sends a byte now and then never runs into it, and keeps one of the
server's threads for as long as it likes. A Deadline shuts the connection down after `seconds`, whatever it is doing.
"""
from __future__ import annotations

import http.client
import socket
import threading
import urllib.request


class Deadline:
    """with Deadline(20) as d: ...   A TimeoutError at the end when the time ran out, also when what came in looks whole
    (an answer that was cut off can). on() says which socket to shut down."""

    def __init__(self, seconds: float):
        self.late, self._sock = False, None
        self._timer = threading.Timer(max(.05, seconds), self._cut)
        self._timer.daemon = True

    def __enter__(self):
        self._timer.start()
        return self

    def __exit__(self, kind, e, tb):
        self._timer.cancel()
        if self.late and (kind is None or issubclass(kind, Exception)):
            raise TimeoutError("it took too long") from None

    def on(self, sock):
        self._sock = sock
        if self.late:  # it ran out in between
            raise TimeoutError("it took too long")
        return sock

    def tls(self, context, sock, host: str):
        """wrap_socket() takes the connection over from the plain socket, so from here on the new one has to be shut down;
        the handshake comes after that, because it can be slow too."""
        sock = self.on(context.wrap_socket(sock, server_hostname=host, do_handshake_on_connect=False))
        sock.do_handshake()
        return sock

    def _cut(self):
        self.late = True
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError):  # closed already, or none yet
            pass


def opener(d: Deadline, *handlers, connect=socket.create_connection) -> urllib.request.OpenerDirector:
    """urllib's opener with every connection under the deadline, made by `connect`, and never through a proxy."""
    def made(address, *a, **k):
        return d.on(connect(address, *a, **k))

    class Http(http.client.HTTPConnection):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._create_connection = made

    class Https(http.client.HTTPSConnection):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._create_connection = made

        def connect(self):
            http.client.HTTPConnection.connect(self)
            self.sock = d.tls(self._context, self.sock, self.host)

    class OpenHttp(urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(Http, req)

    class OpenHttps(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(Https, req)

    return urllib.request.build_opener(urllib.request.ProxyHandler({}), OpenHttp, OpenHttps, *handlers)
