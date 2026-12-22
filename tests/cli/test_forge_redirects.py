"""The token goes only to the forge's own scheme, host and port (S48)."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from stilo.cli.forge import Forge


@pytest.fixture
def server():
    """Makes servers that answer, or redirect, and record what they got."""
    made = []

    def make(redirects=None):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                seen.append((self.path, self.headers.get("Authorization")))
                target = (redirects or {}).get(self.path)
                self.send_response(302 if target else 200)
                if target:
                    self.send_header("Location", target)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        made.append(httpd)
        return f"http://127.0.0.1:{httpd.server_address[1]}", seen

    yield make
    for httpd in made:
        httpd.shutdown()
        httpd.server_close()


def test_a_redirect_to_another_server_gets_no_token(server):
    other, seen = server()
    url, own = server({"/a": f"{other}/b"})
    assert Forge(url, credentials=("ada", "secret")).request("GET", "/a")[1] == b"ok"
    assert own[0][1].startswith("Basic ")
    assert seen == [("/b", None)]


def test_a_redirect_on_the_same_server_keeps_it(server):
    url, own = server({"/a": "/a/"})
    Forge(url, credentials=("ada", "secret")).request("GET", "/a")
    assert [path for path, _ in own] == ["/a", "/a/"]
    assert own[1][1] == own[0][1] and own[0][1]


def test_a_redirect_away_and_back_does_not_get_it_again(server):
    redirects = {}
    other, seen = server(redirects)
    url, own = server({"/a": f"{other}/b"})
    redirects["/b"] = f"{url}/c"
    Forge(url, credentials=("ada", "secret")).request("GET", "/a")
    assert seen == [("/b", None)]
    assert own[-1] == ("/c", None)
