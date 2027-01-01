"""Receives the conversation from the add-on inside the game. Stays on this computer."""
import json
import logging
import socket
import sys
import threading
import time

PORT = 47823
log = logging.getLogger("wayward")


class GameLink(threading.Thread):
    def __init__(self, got, port=PORT):
        super().__init__(daemon=True)
        self.got = got
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if sys.platform == "win32":
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        self.sock.bind(("127.0.0.1", port))

    def run(self):
        while True:
            try:
                m = json.loads(self.sock.recvfrom(65535)[0].decode("utf-8"))
                if m["kind"] == "line":
                    for k in ("id", "race", "sex", "age", "feeling", "strength", "cause", "mourning"):
                        m.setdefault(k, None)
                    m["name"] = m.get("name") or "Stranger"
                    m["text"], m["notice"] = m.get("text") or "", m.get("notice") or ""
                    m["at"] = time.monotonic()
                    m["choices"] = m.get("choices") or []
                self.got(m)
            except (ValueError, KeyError, TypeError, OSError):
                log.exception("bad message from the game")
