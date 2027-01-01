import hashlib
import http.server
import threading

import pytest

import get_voices as g


def test_a_cut_off_download_carries_on(tmp_path):
    data, asked = bytes(range(256)) * 9000, []

    class Site(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def do_GET(self):
            r = self.headers.get("Range")
            asked.append(r)
            at = int(r[6:-1]) if r else 0
            self.send_response(206 if r else 200)
            self.send_header("Content-Length", str(len(data) - at))
            self.end_headers()
            self.wfile.write(data[at:] if r else data[:len(data) // 2])
    s = http.server.HTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    url, to, seen = f"http://127.0.0.1:{s.server_port}/a", tmp_path / "new" / "a", []
    g.fetch(url, hashlib.sha256(data).hexdigest(), to, seen.append, waits=(0, 0))
    assert to.read_bytes() == data and asked == [None, f"bytes={len(data) // 2}-"]
    assert seen == sorted(seen) and seen[-1] == 1 and not list(to.parent.glob("*.part"))
    with pytest.raises(g.Trouble):
        g.fetch(url, "0" * 64, tmp_path / "b", waits=())
    assert not (tmp_path / "b").exists()
