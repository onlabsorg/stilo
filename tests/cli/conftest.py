"""Helpers shared by the tests of references and forges."""

import functools
import http.server
import threading

import pytest

from stilo.server import pack_package


@pytest.fixture
def static_server():
    """Serves folders as any static web server does; gives each one's address."""
    servers = []

    def serve(folder):
        class Handler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(folder)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_address[1]}"

    yield serve
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.fixture
def put_release(tmp_path):
    """Puts a release made of `files` in a folder laid out as a forge."""
    def put(forge, ref_id, files):
        package, tag = ref_id.rsplit("@", 1)
        source = tmp_path / "_sources" / ref_id
        for path, text in files.items():
            (source / path).parent.mkdir(parents=True, exist_ok=True)
            (source / path).write_text(text)
        target = forge / "packages" / package / "releases" / tag
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(pack_package(source))
        return target
    return put
