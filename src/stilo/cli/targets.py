"""What `stilo serve` and `stilo edit` serve: a folder, a packed package
to edit (S35), or a document, as an app of the server with Stilo's own
server extensions.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import quote

from stilo.server import ARCHIVE_SUFFIX, DOCUMENT_SUFFIX, ArchiveError, PackedStorage, create_app
from stilo.server.archive import Archive
from stilo.server.home import MANIFEST, home_of
from stilo.vcs import VersionError, changes_extension

from .forge import FORGE_ENV, ForgeError, check_address, is_web, read_forge
from .package import REFERENCES, is_bundled, library_archive, top_of
from .refs import Package, RefsError, Wanted
from .refs import fetch as fetch_release


class TargetError(Exception):
    """A path that cannot be served; its message says why."""


@dataclass
class Target:
    """A path made ready to serve: the app, what it is, the document to
    open first (a path in it, or ""), warnings, and how to let it go."""

    path: Path
    app: object
    kind: str  # "folder" or "packed"
    document: str = ""
    read_only: str | None = None
    warnings: list[str] = field(default_factory=list)
    close: Callable[[], None] = lambda: None

    @property
    def name(self) -> str:
        return self.path.name

    def url(self, base: str) -> str:
        """The address to open: the document, or the root."""
        return f"{base.rstrip('/')}/{quote(self.document)}"


def open_target(path: Path, web: Path) -> Target:
    """`path` ready to serve with the web app `web`: a folder; a `.texlz`
    file, unpacked to be edited; or a document, its package (or its
    folder) served and the document opened first. Raises `TargetError`."""
    path = path.resolve()
    if path.is_file() and path.suffix == ARCHIVE_SUFFIX:
        try:
            storage = PackedStorage.open(path, packed_reference(path))
        except (ValueError, OSError) as e:  # ArchiveError is a ValueError
            raise TargetError(str(e)) from e
        warnings = []
        if storage.missing:
            address = packed_forge(path)
            tried = f"the forge {address} did not give them: log in to it with stilo login if it needs that, or " \
                if address and is_web(address) else f"the forge {address} did not give them: " if address else ""
            otherwise = "" if address else f", or, if they are on a packages forge, set {FORGE_ENV} to it"
            warnings.append(f"references not found, their imports fail: {', '.join(storage.missing)} "
                            f"({tried}install them next to the file, in references/{otherwise})")
        return Target(path, create_app(storage, web), "packed", read_only=storage.read_only_reason,
                      warnings=warnings, close=storage.close)
    if path.is_file() and path.suffix == DOCUMENT_SUFFIX:
        folder = home_of(path.parent, top_of(path.parent))
        if not (folder / MANIFEST).is_file():
            folder = path.parent  # no package around it: its own folder
        target = open_target(folder, web)
        target.document = path.relative_to(folder).as_posix()
        return target
    if not path.is_dir():
        raise TargetError(f"{path}: not a folder, a document or a packed package ({ARCHIVE_SUFFIX})")
    return Target(path, create_app(path, web, extensions=builtin_extensions(path)), "folder",
                  warnings=not_installed(path))


def not_installed(folder: Path) -> list[str]:
    """A warning, if the package in `folder` lists references that are not
    installed."""
    try:
        package = Package(folder)
        names = [name for name, ref in package.listed().items() if not (package.folder / ref.file).is_file()]
    except (OSError, UnicodeDecodeError):  # no package
        return []
    return [f"references not installed, their imports fail: {', '.join(names)} (stilo refs install)"] \
        if names else []


def packed_forge(file: Path) -> str | None:
    """The forge a packed package gets its references from: the one it
    names, if that is a web address, else `$STILO_FORGE`, if set."""
    try:
        named = check_address(read_forge(Archive(file.read_bytes()).read(MANIFEST).decode("utf-8", "replace")) or "")
    except (OSError, ArchiveError, ForgeError):
        named = ""
    return named if is_web(named) else os.environ.get(FORGE_ENV)


def packed_reference(file: Path):
    """How a packed package being edited gets the references it lists but
    does not hold: the library this Stilo bundles, the installed file in a
    `references/` folder at or above the file's folder, or its release (a
    web address, or on the forge: the file's own, if that is a web address,
    else `$STILO_FORGE`). A folder or a `file://` in it is not opened: the
    file may come from someone else."""
    def fetch(name, ref):
        if is_bundled(ref):
            return library_archive()
        top = top_of(file.parent)
        for folder in (file.parent, *file.parent.parents):
            candidate = folder / REFERENCES / ref.file
            if candidate.is_file():
                return candidate.read_bytes()
            if folder == top:
                break
        try:  # its release, as stilo refs install fetches it
            return fetch_release(Wanted(ref, packed_forge(file), own=False))
        except RefsError:
            return None
    return fetch


def builtin_extensions(folder: Path) -> list:
    """Stilo's own server extensions for a served folder: `changes` (S33)
    when the folder is the top of a git repository."""
    if (folder / ".git").exists():
        try:
            return [changes_extension(folder)]
        except VersionError as e:
            import sys
            print(f"stilo: versions are off: {e}", file=sys.stderr)
    return []
