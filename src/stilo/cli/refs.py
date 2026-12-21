"""`stilo refs`: the references of a package (DECISIONS.md S32, S46, docs/packages.md).

`stilo.toml` lists them (`stilo.server.refs`); `references/` holds them,
flat, each as `<name>@<tag>.texlz`, a reference's own references beside it.
A reference id is `<owner>/<name>@<tag>` on a packages forge
(docs/forge-protocol.md; the forge is `--forge`, or `$STILO_FORGE`), or the
URL of a release (`https://`, `http://` or `file://`). The Stilo library of
this Stilo, `onlabs/stilo@<version>`, comes from Stilo itself.
"""

from __future__ import annotations

import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

from stilo.server.archive import Archive, ArchiveError
from stilo.server.home import MANIFEST, home_of
from stilo.server.refs import (NAME, REFERENCES, RefId, RefIdError, check_list, file_name, parse_ref_id,
                               read_list, read_table, write_list)

from .forge import FORGE_ENV, Forge, ForgeError
from .package import is_bundled, library_archive, top_of

TIMEOUT = 60  # seconds, for one download


class RefsError(Exception):
    """A reference that cannot be installed, in words for the user."""


# -- getting a release -------------------------------------------------------------

def release_url(ref: RefId, forge: str | None) -> str:
    """Where the release `ref` is downloaded from."""
    if ref.url:
        return ref.url
    if not forge:
        raise RefsError(f"{ref}: no packages forge set: use --forge <url> or set ${FORGE_ENV}, "
                        "or give the URL of the release")
    return (f"{forge.rstrip('/')}/packages/{quote(ref.owner, safe='')}/{quote(ref.name, safe='')}"
            f"/releases/{quote(ref.tag, safe='')}")


def fetch(ref: RefId, forge: str | None) -> bytes:
    """The bytes of the release `ref`, checked to be a packed package."""
    if is_bundled(ref):
        return library_archive()
    url = release_url(ref, forge)
    if ref.url:
        try:
            with urllib.request.urlopen(url, timeout=TIMEOUT) as response:
                data = response.read()
        except urllib.error.HTTPError as e:
            raise RefsError(f"{ref}: {url}: {e.code} {e.reason}") from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise RefsError(f"{ref}: {url}: {getattr(e, 'reason', e)}") from None
    else:  # on the forge, with the credentials git keeps for it (stilo login)
        try:
            _, data = Forge(forge.rstrip("/")).request("GET", Forge.release_path(ref.owner, ref.name, ref.tag))
        except ForgeError as e:
            raise RefsError(f"{ref}: {e}") from None
    try:
        if Archive(data, file_name(ref.name, ref.tag)).kind(MANIFEST) != "file":
            raise ArchiveError(f"no {MANIFEST} at its root")
    except ArchiveError as e:
        raise RefsError(f"{ref}: not a packed package: {e}") from None
    return data


def references_of(data: bytes, label: str) -> dict[str, RefId]:
    """The references a packed package lists in its own manifest."""
    try:
        text = Archive(data, label).read(MANIFEST).decode("utf-8")
    except (ArchiveError, KeyError, UnicodeDecodeError):
        return {}
    return read_list(text)


# -- a package's references --------------------------------------------------------

class Package:
    """A package on disk and its references."""

    def __init__(self, home: Path, forge: str | None = None):
        self.home = home
        self.forge = forge
        self.folder = home / REFERENCES

    @property
    def manifest(self) -> Path:
        return self.home / MANIFEST

    def text(self) -> str:
        return self.manifest.read_text(encoding="utf-8")

    def listed(self) -> dict[str, RefId]:
        return read_list(self.text())

    def write(self, refs: dict[str, RefId]) -> None:
        self.manifest.write_text(write_list(self.text(), refs), encoding="utf-8")

    def install(self, refs: dict[str, RefId], report) -> int:
        """Installs `refs` and their own references, flat; returns how many
        files it wrote. Files already there are kept as they are."""
        written = 0
        pending = list(refs.items())
        seen = set()
        while pending:
            name, ref = pending.pop(0)
            installed = file_name(name, ref.tag)
            if installed in seen:
                continue
            seen.add(installed)
            target = self.folder / installed
            if target.is_file():
                data = target.read_bytes()
            else:
                data = fetch(ref, self.forge)
                self.folder.mkdir(exist_ok=True)
                target.write_bytes(data)
                written += 1
                report(f"installed {REFERENCES}/{installed} ({ref})")
            pending.extend(references_of(data, installed).items())
        return written

    def needed(self) -> set[str]:
        """The files of `references/` that the listed references, and their
        own references, use."""
        needed = set()
        pending = list(self.listed().items())
        while pending:
            name, ref = pending.pop(0)
            installed = file_name(name, ref.tag)
            if installed in needed:
                continue
            needed.add(installed)
            target = self.folder / installed
            if target.is_file():
                pending.extend(references_of(target.read_bytes(), installed).items())
        return needed

    def prune(self, before: set[str], report) -> None:
        """Deletes the files of `references/` that were used `before` (a
        `needed()` of earlier) and that nothing uses any more."""
        needed = self.needed()
        for installed in sorted(before - needed):
            target = self.folder / installed
            if installed not in needed and target.is_file():
                target.unlink()
                report(f"deleted {REFERENCES}/{installed}")


def find_package(start: Path) -> Path | None:
    """The home of the package around `start`, or None."""
    start = start.resolve()
    home = home_of(start, top_of(start))
    return home if (home / MANIFEST).is_file() else None


# -- the command -------------------------------------------------------------------

def refs_arguments(parser):
    parser.add_argument("--package", type=Path, default=Path("."),
                        help="a folder in the package (default: the current folder)")
    parser.add_argument("--forge", default=os.environ.get(FORGE_ENV),
                        help=f"the packages forge, a URL (default: ${FORGE_ENV})")
    actions = parser.add_subparsers(dest="action", metavar="{list,add,remove,install}")
    actions.add_parser("list", help="list the package's references (the default)")
    add = actions.add_parser("add", help="add a reference, or change its tag, and install it")
    add.add_argument("ref_id", help="<owner>/<name>@<tag> on the forge, or the URL of a release")
    add.add_argument("--as", dest="name",
                     help="the name documents import it by (default: its name in the id)")
    remove = actions.add_parser("remove", help="remove a reference, and its files nothing else uses")
    remove.add_argument("name", help="the name the package imports it by")
    actions.add_parser("install", help="install the references stilo.toml lists that are missing")


def refs(args) -> int:
    """Lists, adds, removes and installs the references of a package."""
    home = find_package(args.package)
    if home is None:
        print(f"stilo: {args.package}: not in a package (no {MANIFEST}): run stilo init first",
              file=sys.stderr)
        return 1
    package = Package(home, args.forge)

    def report(line):
        print(f"Stilo: {line}")

    try:
        text = package.text()
        read_table(text)  # refuses a manifest that cannot be read
        for problem in check_list(text):
            print(f"stilo: {package.manifest}: {problem}", file=sys.stderr)
        action = args.action or "list"
        if action == "list":
            return list_refs(package)
        if action == "add":
            return add_ref(package, args, report)
        if action == "remove":
            return remove_ref(package, args.name, report)
        return install_refs(package, report)
    except (RefsError, RefIdError) as e:
        print(f"stilo: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"stilo: {e}", file=sys.stderr)
        return 1


def list_refs(package: Package) -> int:
    listed = package.listed()
    if not listed:
        print(f"Stilo: {package.home} lists no references")
        return 0
    for name, ref in listed.items():
        installed = file_name(name, ref.tag)
        state = "" if (package.folder / installed).is_file() else "  (not installed: stilo refs install)"
        print(f"{name}  {ref}  {REFERENCES}/{installed}{state}")
    return 0


def add_ref(package: Package, args, report) -> int:
    ref = parse_ref_id(args.ref_id)
    name = args.name or ref.name
    if not NAME.match(name):
        raise RefsError(f"{name}: not a name documents can import by (letters, digits and _, "
                        "not first a digit): choose one with --as")
    listed = package.listed()
    old = listed.get(name)
    before = package.needed()
    package.install({name: ref}, report)
    listed[name] = ref
    package.write(listed)
    if old is None:
        report(f"added {name} ({ref}): import it as {name}/…")
    elif str(old) == str(ref):
        report(f"{name} is already {ref}")
    else:
        report(f"changed {name} from {old} to {ref}")
        package.prune(before, report)
    return 0


def remove_ref(package: Package, name: str, report) -> int:
    listed = package.listed()
    if name not in listed:
        raise RefsError(f"{package.manifest} lists no reference {name}")
    before = package.needed()
    old = listed.pop(name)
    package.write(listed)
    report(f"removed {name} ({old})")
    package.prune(before, report)
    return 0


def install_refs(package: Package, report) -> int:
    written = package.install(package.listed(), report)
    if not written:
        report("every reference is installed")
    return 0

