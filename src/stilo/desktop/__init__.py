"""Stilo in a window of its own (S36): `stilo edit [path]`.

The server runs in a thread, on a free port of this computer only; a
native window (pywebview: the system's web view on Windows and macOS,
Qt's on Linux) shows the same web app `stilo serve` serves. In it, the web
app's File menu opens a package folder or a packed package (`.texlz`), as
Word opens a file; without a path the window starts with that choice. A client of the
server, as the CLI is; its dependencies are the extra `stilo-cli[app]`.
"""

from .app import DesktopApp, ServerThread, free_port, run_app

__all__ = ["DesktopApp", "ServerThread", "free_port", "run_app"]
