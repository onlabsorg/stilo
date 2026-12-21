"""The window, what the page may ask of it, and the server behind it."""

from __future__ import annotations

import html
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Callable

import uvicorn
from platformdirs import user_data_dir

from stilo.cli.targets import Target, TargetError, open_target

HOST = "127.0.0.1"
TITLE = "Stilo"
STARTUP_TIMEOUT = 30  # seconds the server may take to start
QUIT_AFTER = 0.2  # seconds left to the page's call to return, before the window goes
WATCH_EVERY = 1.0  # seconds between two looks at the page's unsaved changes

# Whether the page has changes not saved, in any open document: asked before the window closes
# or opens something else
UNSAVED_JS = "Boolean(document.querySelector('stilo-app')?.stilo?.document?.anyUnsaved)"


def free_port() -> int:
    """A TCP port of this computer free at the moment."""
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return probe.getsockname()[1]


class ServerThread:
    """An app served by uvicorn in a thread, on a free local port."""

    def __init__(self, app, port: int | None = None):
        self.port = port or free_port()
        self.server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=self.port, log_level="warning"))
        # Signals are the main thread's: the window's toolkit owns it
        self.server.install_signal_handlers = lambda: None
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    @property
    def base(self) -> str:
        return f"http://{HOST}:{self.port}"

    def start(self) -> str:
        """Starts the server; returns its address once it accepts
        connections. Raises `RuntimeError` if it does not start."""
        self.thread.start()
        end = time.monotonic() + STARTUP_TIMEOUT
        while not self.server.started:
            if not self.thread.is_alive() or time.monotonic() > end:
                raise RuntimeError(f"the server did not start on port {self.port}")
            time.sleep(0.05)
        return self.base

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=10)


START_PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Stilo</title><style>
body {{ font-family: system-ui, sans-serif; background: #f6f7f9; color: #1d2330;
       display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; }}
main {{ text-align: center; }}
h1 {{ font-size: 1.6rem; margin: 0 0 0.4rem; }}
p {{ color: #687085; margin: 0 0 1.5rem; }}
button {{ font: inherit; padding: 0.6rem 1.2rem; margin: 0 0.3rem; border-radius: 6px;
         border: 1px solid #c9ced8; background: #fff; cursor: pointer; }}
button:hover {{ border-color: #2563eb; color: #2563eb; }}
.error {{ color: #b91c1c; margin-top: 1.2rem; }}
</style></head><body><main>
<h1>Stilo</h1>
<p>Open a package folder, or a packed package (.texlz).</p>
<button onclick="pywebview.api.open_folder()">Open folder…</button>
<button onclick="pywebview.api.open_file()">Open file…</button>
{error}
</main></body></html>"""


class DesktopApp:
    """One window, showing what is open; `webview` is the pywebview
    module (given, so tests can stand in for it)."""

    def __init__(self, web: Path, webview, *, opener: Callable[[Path, Path], Target] = open_target):
        self.web = web
        self.webview = webview
        self.opener = opener
        self.window = None
        self.target: Target | None = None
        self.server: ServerThread | None = None
        self.lock = threading.Lock()
        # Whether the page has unsaved changes, as last seen: the window's
        # own thread cannot ask the page (it would wait for itself)
        self.page_unsaved = False
        self.leaving = False
        self.running = threading.Event()

    # -- what is open ------------------------------------------------------------

    def open(self, path: Path) -> None:
        """Opens `path` in the window, in place of what was open; an error
        shows on the start page."""
        try:
            target = self.opener(Path(path), self.web)
        except TargetError as e:
            self.show_start(str(e))
            return
        server = ServerThread(target.app)
        try:
            url = target.url(server.start())
        except RuntimeError as e:
            target.close()
            self.show_start(str(e))
            return
        with self.lock:
            old_target, old_server = self.target, self.server
            self.target, self.server = target, server
        self.window.load_url(url)
        self.window.set_title(f"{target.name} — {TITLE}" + (" (read-only)" if target.read_only else ""))
        self._let_go(old_target, old_server)

    def _let_go(self, target, server) -> None:
        if server:
            server.stop()
        if target:
            target.close()

    def close(self) -> None:
        with self.lock:
            target, server = self.target, self.server
            self.target = self.server = None
        self._let_go(target, server)

    def show_start(self, error: str = "") -> None:
        message = f'<p class="error">{html.escape(error)}</p>' if error else ""
        self.window.load_html(START_PAGE.format(error=message))
        self.window.set_title(TITLE)

    # -- asking ------------------------------------------------------------------

    def unsaved(self) -> bool:
        """Asks the page whether it has unsaved changes; never from the
        window's own thread."""
        if not self.target:
            return False
        try:
            return bool(self.window.evaluate_js(UNSAVED_JS))
        except Exception:  # the page is not Stilo's, or not ready
            return False

    def watch(self) -> None:
        """Keeps `page_unsaved` current while the window is open."""
        while self.running.is_set():
            self.page_unsaved = self.unsaved()
            time.sleep(WATCH_EVERY)

    def may_leave(self) -> bool:
        """Whether what is open may be left: no unsaved changes, or the
        user agrees to lose them. Not from the window's own thread."""
        return not self.unsaved() or bool(self.window.create_confirmation_dialog(
            "Unsaved changes", "There are changes that are not saved. Leave them anyway?"))

    def choose(self, folder: bool) -> None:
        """Asks for a folder or a `.texlz` file, and opens it."""
        if not self.may_leave():
            return
        if folder:
            chosen = self.window.create_file_dialog(self.webview.FileDialog.FOLDER)
        else:
            chosen = self.window.create_file_dialog(
                self.webview.FileDialog.OPEN, file_types=("Packed packages (*.texlz)", "All files (*.*)"))
        if chosen:
            self.open(Path(chosen[0] if isinstance(chosen, (list, tuple)) else chosen))

    def open_in_browser(self) -> None:
        if self.server and self.target:
            webbrowser.open(self.target.url(self.server.base))

    def on_closing(self):
        """The window is closing (on its own thread): with unsaved changes
        it stays open and the user is asked, from another thread; if they
        agree, it closes."""
        if self.leaving or not self.page_unsaved:
            self.running.clear()
            return None
        threading.Thread(target=self._ask_to_leave, daemon=True).start()
        return False

    def _ask_to_leave(self) -> None:
        if self.may_leave():
            self.leaving = True
            self.window.destroy()

    # -- the window --------------------------------------------------------------

    def run(self, path: Path | None) -> None:
        """Shows the window until it is closed."""
        api = Api(self)
        self.window = self.webview.create_window(TITLE, html=START_PAGE.format(error=""), js_api=api,
                                                 width=1280, height=860, min_size=(640, 480))
        self.window.events.closing += self.on_closing
        storage = Path(user_data_dir("stilo", appauthor=False)) / "window"
        storage.mkdir(parents=True, exist_ok=True)
        def started():
            self.running.set()
            threading.Thread(target=self.watch, daemon=True).start()
            if path:
                self.open(path)

        try:
            self.webview.start(started, gui=gui(),
                               private_mode=False, storage_path=str(storage))
        finally:
            self.running.clear()
            self.close()


def gui() -> str | None:
    """The toolkit: Qt on Linux (the extra installs it; pywebview would
    try GTK first), the system's web view elsewhere."""
    return "qt" if sys.platform.startswith("linux") else None


class Api:
    """What the page calls (`pywebview.api`): the start page's buttons, and
    the web app's File menu (`web/src/builtins/desktop.js`). Every call
    returns at once and acts from a thread of its own: pywebview answers a
    call in the page it came from, which may be gone once it is done."""

    def __init__(self, app: DesktopApp):
        self._app = app

    def open_folder(self):
        _soon(lambda: self._app.choose(folder=True))

    def open_file(self):
        _soon(lambda: self._app.choose(folder=False))

    def open_in_browser(self):
        _soon(self._app.open_in_browser)

    def quit(self):
        """Closes the window, as its own button does."""
        _soon(self._app.window.destroy, QUIT_AFTER)


def _soon(action: Callable[[], object], delay: float = 0) -> None:
    timer = threading.Timer(delay, action)
    timer.daemon = True
    timer.start()


def run_app(path: Path | None, web: Path) -> None:
    """`stilo edit`: the window, until it is closed. Raises `ImportError`
    without the extra `stilo-cli[app]`."""
    import webview
    DesktopApp(web, webview).run(path)
