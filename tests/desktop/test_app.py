"""`stilo edit` (S36): the window's logic, with a stand-in for pywebview,
and the targets it opens. A real window is not opened here."""

import builtins
import re
import threading
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from stilo.cli import main
from stilo.cli.targets import TargetError, open_target
from stilo.cli.web import WEB_DIST
from stilo.desktop import DesktopApp, ServerThread, free_port
from stilo.desktop.app import Api
from stilo.server import pack_package

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


class FakeWindow:
    def __init__(self):
        self.urls, self.titles, self.pages = [], [], []
        self.unsaved = False
        self.dialog_answer = None
        self.confirm = True
        self.destroyed = False
        self.events = SimpleNamespace(closing=Handlers())

    def load_url(self, url):
        self.urls.append(url)

    def load_html(self, html):
        self.pages.append(html)

    def set_title(self, title):
        self.titles.append(title)

    def evaluate_js(self, script):
        return self.unsaved

    def create_file_dialog(self, kind, **options):
        self.dialog_kind = kind
        return self.dialog_answer

    def create_confirmation_dialog(self, title, message):
        return self.confirm

    def destroy(self):
        self.destroyed = True


class Handlers(list):
    def __iadd__(self, handler):
        self.append(handler)
        return self


def fake_webview(window):
    started = {}

    def start(func, **options):
        started.update(options)
        func()

    return SimpleNamespace(
        create_window=lambda title, **options: window, start=start, started=started,
        FileDialog=SimpleNamespace(OPEN="open", FOLDER="folder"))


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setattr("stilo.desktop.app.user_data_dir", lambda *a, **k: str(tmp_path / "data"))
    window = FakeWindow()
    desktop = DesktopApp(WEB_DIST, fake_webview(window))
    desktop.window = window
    yield desktop
    desktop.close()


def get(url):
    with urllib.request.urlopen(url, timeout=10) as response:
        return response.status


# -- the server --------------------------------------------------------------

def test_the_server_runs_in_a_thread_on_a_free_port():
    port = free_port()
    target = open_target(EXAMPLES / "packages/steel", WEB_DIST)
    server = ServerThread(target.app, port)
    assert server.start() == f"http://127.0.0.1:{port}"
    assert get(f"{server.base}/_api/tree/") == 200
    server.stop()
    assert not server.thread.is_alive()


# -- what opens --------------------------------------------------------------

def test_a_document_opens_in_its_package():
    target = open_target(EXAMPLES / "packages/beam/analysis.texl", WEB_DIST)
    assert target.path == (EXAMPLES / "packages/beam").resolve()
    assert target.document == "analysis.texl"
    assert target.url("http://x:1") == "http://x:1/analysis.texl"


def test_a_document_outside_a_package_opens_in_its_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes/a.texl").write_text("A")
    target = open_target(tmp_path / "notes/a.texl", WEB_DIST)
    assert target.path == tmp_path / "notes" and target.document == "a.texl"


def test_a_packed_package_opens_to_be_edited_and_closes(tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p/package.texl").write_text("")
    (tmp_path / "p.texlz").write_bytes(pack_package(tmp_path / "p"))
    target = open_target(tmp_path / "p.texlz", WEB_DIST)
    assert target.kind == "packed" and target.read_only is None
    folder = target.app.state.storage.folder
    target.close()
    assert not folder.exists()


def test_what_cannot_be_opened_is_refused(tmp_path):
    (tmp_path / "x.txt").write_text("x")
    with pytest.raises(TargetError):
        open_target(tmp_path / "x.txt", WEB_DIST)


# -- the window --------------------------------------------------------------

def test_opening_loads_the_page_and_names_the_window(app):
    app.open(EXAMPLES / "packages/beam/beam-check.texl")
    assert app.window.urls[-1].endswith("/beam-check.texl")
    assert get(app.window.urls[-1]) == 200
    assert app.window.titles[-1] == "beam — Stilo"


def test_opening_another_lets_the_first_go(app, tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p/package.texl").write_text("")
    (tmp_path / "p.texlz").write_bytes(pack_package(tmp_path / "p"))
    app.open(tmp_path / "p.texlz")
    first_server, folder = app.server, app.target.app.state.storage.folder
    app.open(EXAMPLES / "packages/steel")
    assert not first_server.thread.is_alive()
    assert not folder.exists()
    assert app.window.titles[-1] == "steel — Stilo"


def test_an_error_shows_on_the_start_page(app, tmp_path):
    (tmp_path / "bad.texlz").write_bytes(b"nope")
    app.open(tmp_path / "bad.texlz")
    assert "not a zip file" in app.window.pages[-1]
    assert app.target is None


def test_choosing_opens_a_folder_or_a_file_unless_kept(app):
    app.target = SimpleNamespace(close=lambda: None)  # something open, for unsaved() to ask
    app.window.dialog_answer = [str(EXAMPLES / "packages/steel")]
    app.window.unsaved, app.window.confirm = True, False
    app.choose(folder=True)
    assert app.window.urls == []  # the user kept the unsaved changes
    app.window.confirm = True
    app.target = None
    app.choose(folder=True)
    assert app.window.dialog_kind == "folder" and app.window.titles[-1] == "steel — Stilo"


def wait_for(condition):
    end = time.monotonic() + 5
    while not condition() and time.monotonic() < end:
        time.sleep(0.02)
    assert condition()


def test_the_page_can_open_and_quit(app, monkeypatch):
    opened = []
    monkeypatch.setattr("stilo.desktop.app.webbrowser.open", opened.append)
    api = Api(app)
    app.window.dialog_answer = [str(EXAMPLES / "packages/steel")]
    api.open_folder()
    wait_for(lambda: app.window.titles[-1:] == ["steel — Stilo"])
    api.open_in_browser()
    wait_for(lambda: opened == [app.window.urls[-1]])
    app.window.dialog_answer = None
    api.open_file()
    wait_for(lambda: app.window.dialog_kind == "open")
    api.quit()
    assert not app.window.destroyed  # the call returns first
    wait_for(lambda: app.window.destroyed)


def test_the_page_calls_only_what_the_window_offers():
    """The web app's File menu calls these by name."""
    offered = {name for name in vars(Api) if not name.startswith("_")}
    source = (Path(__file__).resolve().parents[2] / "web/src/builtins/desktop.js").read_text()
    assert set(re.findall(r'call: "(\w+)"', source)) == offered


def test_closing_with_unsaved_changes_asks_first(app):
    assert app.on_closing() is None  # nothing unsaved: it closes
    app.target = SimpleNamespace(close=lambda: None)
    app.page_unsaved = app.window.unsaved = True
    app.window.confirm = False
    assert app.on_closing() is False
    time.sleep(0.2)
    assert not app.window.destroyed  # kept
    app.window.confirm = True
    assert app.on_closing() is False
    time.sleep(0.2)
    assert app.window.destroyed and app.leaving
    assert app.on_closing() is None


def test_run_shows_the_window_with_the_path_and_keeps_its_storage(monkeypatch, tmp_path):
    monkeypatch.setattr("stilo.desktop.app.user_data_dir", lambda *a, **k: str(tmp_path / "data"))
    window = FakeWindow()
    webview = fake_webview(window)
    desktop = DesktopApp(WEB_DIST, webview)
    desktop.run(EXAMPLES / "packages/steel")
    assert window.urls and window.events.closing == [desktop.on_closing]
    assert webview.started["private_mode"] is False
    assert "menu" not in webview.started  # the web app has the menus (S42)
    assert Path(webview.started["storage_path"]).is_dir()
    assert desktop.server is None  # closed when the window was


def test_edit_without_the_app_part_says_how_to_install_it(monkeypatch, capsys):
    real_import = builtins.__import__

    def no_webview(name, *args, **kwargs):
        if name == "webview":
            raise ImportError("No module named 'webview'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_webview)
    assert main(["edit", str(EXAMPLES / "packages/steel")]) == 1
    assert "pip install 'stilo-cli[app]'" in capsys.readouterr().err
    assert main(["edit", "/no/such/path"]) == 1
