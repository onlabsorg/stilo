"""`stilo refs`: the references of a package (DECISIONS.md S32, S46, S51, docs/packages.md).

`stilo.toml` lists them (`stilo.server.refs`); `references/` holds them,
each as `<owner>/<name>@<tag>.texlz`, a reference's own references beside
it. A reference comes from a packages forge (`forge.py`: the one the package
uses), or from the URL of its release (`https://`, `http://` or `file://`).
The Stilo library of this Stilo, `onlabs/stilo@<version>`, comes from Stilo
itself.

A reference's own references come from the forge its `stilo.toml` names, if
that is a web address, else from the forge it came from itself. A folder or
a `file://` in it was written by someone else, about another computer: it is
never opened.
"""

from __future__ import annotations

import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, urlsplit

from stilo.server.archive import ARCHIVE_SUFFIX, Archive, ArchiveError
from stilo.server.files import DOCUMENT_SUFFIX
from stilo.server.home import MANIFEST, home_of
from stilo.server.refs import (REFERENCES, RefId, RefIdError, check_list, file_0_13, parse_package, parse_ref_id,
                               read_list, read_table, write_list)

from .forge import ForgeError, check_address, choose_forge, is_web, latest_tag, open_forge, read_forge
from .package import LIBRARY, is_bundled, library_archive, library_id, top_of

TIMEOUT = 60  # seconds, for one download


class RefsError(Exception):
    """A reference that cannot be installed, in words for the user."""


# -- getting a release -------------------------------------------------------------

@dataclass(frozen=True)
class Wanted:
    """A reference to install, and where from: the forge, None if none is
    set; `own` if the user's package lists it, not another's."""

    ref: RefId
    forge: str | None
    own: bool = True

    @property
    def source(self) -> str:
        """Where it comes from, to tell two sources of one file apart."""
        if is_bundled(self.ref):
            return "Stilo"
        return self.ref.url or f"{self.ref} on {self.forge or 'no forge'}"

    @property
    def is_foreign_file(self) -> bool:
        return not self.own and bool(self.ref.url) and not is_web(self.ref.url)


def fetch(wanted: Wanted) -> bytes:
    """The bytes of a release, checked to be a packed package."""
    ref = wanted.ref
    if is_bundled(ref):
        return library_archive()
    if wanted.is_foreign_file:
        raise RefsError(f"{ref}: a file on the computer of who made the package that lists it: get it from "
                        "them, and add it yourself with stilo refs add file://…")
    if ref.url:
        if urlsplit(ref.url).scheme.lower() not in ("http", "https", "file"):
            raise RefsError(f"{ref}: only https://, http:// and file:// addresses")
        try:
            with urllib.request.urlopen(ref.url, timeout=TIMEOUT) as response:
                data = response.read()
        except urllib.error.HTTPError as e:
            raise RefsError(f"{ref}: {e.code} {e.reason}") from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise RefsError(f"{ref}: {getattr(e, 'reason', e)}") from None
    else:
        try:
            if not wanted.forge:
                choose_forge(None, None)  # says how to set one
            data = open_forge(wanted.forge).get_release(ref.owner, ref.name, ref.tag)
        except ForgeError as e:
            raise RefsError(f"{ref}: {e}") from None
    try:
        Archive(data, ref.file)
    except ArchiveError as e:
        raise RefsError(f"{ref}: not a packed package: {e}") from None
    return data


def _manifest(data: bytes) -> str:
    """The manifest of a packed package, "" if it cannot be read."""
    try:
        return Archive(data).read(MANIFEST).decode("utf-8")
    except (ArchiveError, KeyError, UnicodeDecodeError):
        return ""


def references_of(data: bytes, forge: str | None) -> tuple[list[Wanted], set[str]]:
    """The references a packed package that came from `forge` lists, and the
    files Stilo 0.13 installed them as."""
    text = _manifest(data)
    try:
        named = check_address(read_forge(text) or "")
    except ForgeError:
        named = ""
    forge = named if is_web(named) else forge
    listed = read_list(text)
    return [Wanted(ref, forge, own=False) for ref in listed.values()], files_0_13(listed)


def files_0_13(listed: dict[str, RefId]) -> set[str]:
    """The files of `references/` Stilo 0.13 installed a list's entries as."""
    return {file_0_13(name, ref.tag) for name, ref in listed.items() if "/" not in name}


# -- a package's references --------------------------------------------------------

@dataclass
class Installed:
    """What a package uses of its `references/`: each file with where it
    comes from, those that are missing, and the files Stilo 0.13 made."""

    sources: dict[str, set[str]] = field(default_factory=dict)
    missing: set[str] = field(default_factory=set)
    old: set[str] = field(default_factory=set)


class Package:
    """A package on disk and its references. `forge` is the forge to use, a
    web address or the full path of a folder, or None."""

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

    def _on_disk(self, file: str) -> bytes | None:
        """An installed file; None if it is missing, or damaged."""
        try:
            data = (self.folder / file).read_bytes()
            Archive(data, file)
        except (OSError, ArchiveError):
            return None
        return data

    def installed(self, listed: dict[str, RefId] | None = None) -> Installed:
        """What the references `listed` (by default the package's), and
        their own references, use of `references/`."""
        listed = self.listed() if listed is None else listed
        found = Installed(old=files_0_13(listed))
        pending = [Wanted(ref, self.forge) for ref in listed.values()]
        while pending:
            wanted = pending.pop(0)
            file = wanted.ref.file
            sources = found.sources.setdefault(file, set())
            if wanted.source in sources:
                continue
            sources.add(wanted.source)
            data = self._on_disk(file)
            if data is None:
                found.missing.add(file)
                continue
            own, old = references_of(data, wanted.forge)
            pending.extend(own)
            found.old |= old
        return found

    def install(self, refs: dict[str, RefId], report, others: Installed | None = None,
                before: Installed | None = None) -> int:
        """Installs `refs` and their own references; returns how many files
        it wrote. Nothing is written unless everything was fetched. A file
        that is there is kept, unless `before` (what the package used before
        a change) says that it came from elsewhere; then it is replaced, but
        never if `others`, the rest of the package's references, use it."""
        contents: dict[str, bytes] = {}
        pending = [Wanted(ref, self.forge) for ref in refs.values()]
        seen = set()
        while pending:
            wanted = pending.pop(0)
            file = wanted.ref.file
            if (file, wanted.source) in seen:
                continue
            seen.add((file, wanted.source))
            there = self._on_disk(file)
            if there is not None and (before is None or wanted.source in before.sources.get(file, ())):
                data = there
            elif wanted.is_foreign_file and (file in contents or there is not None):
                data = contents.get(file, there)  # the user's own copy of it
            else:
                data = fetch(wanted)
            used = there if others is not None and file in others.sources else None
            for other in (contents.get(file), used):
                if other is not None and other != data:
                    raise RefsError(f"{REFERENCES}/{file}: two different releases have this name, one of them "
                                    f"from {wanted.source}: a package cannot use both")
            contents[file] = data
            pending.extend(references_of(data, wanted.forge)[0])
        written = 0
        for file, data in contents.items():
            target = self.folder / file
            if self._on_disk(file) == data:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(f".{target.name}.tmp")
            try:
                temporary.write_bytes(data)
                os.replace(temporary, target)
            finally:
                temporary.unlink(missing_ok=True)
            written += 1
            report(f"installed {REFERENCES}/{file}")
        return written

    def prune(self, before: Installed, report) -> None:
        """Deletes the files of `references/` that were used `before` and
        that nothing uses any more, those of Stilo 0.13 included. While a
        reference is missing, what it uses is not known: nothing goes."""
        now = self.installed()
        if now.missing:
            return
        for file in sorted((set(before.sources) - set(now.sources)) | self.replaced(before.old | now.old)):
            target = self.folder / file
            if target.is_file():
                target.unlink()
                report(f"deleted {REFERENCES}/{file}")
                if target.parent != self.folder and not any(target.parent.iterdir()):
                    target.parent.rmdir()

    def replaced(self, old: set[str]) -> set[str]:
        """Those of `old`, files Stilo 0.13 installed, that no document of
        the package imports by their path."""
        old = {file for file in old if (self.folder / file).is_file()}
        return old - self.imported_by_path(old) if old else old

    def imported_by_path(self, files: set[str]) -> set[str]:
        """Those of `files`, in `references/`, whose path a document of the
        package names."""
        named = set()
        for here, dirs, names in os.walk(self.home):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in names:
                if not name.endswith(DOCUMENT_SUFFIX):
                    continue
                try:
                    text = (Path(here) / name).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                named |= {file for file in files - named
                          if f"{REFERENCES}/{file}" in text or f"{REFERENCES}/{quote(file)}" in text}
        return named

    def reference_files(self) -> list[Path]:
        """The installed references, a reference's own included, as their
        files: what a build leaves out, as who uses the package installs
        them. A file no list names stays in if a document imports it by its
        path: it is the package's own."""
        used = self.installed()
        found = {path.relative_to(self.folder).as_posix() for path in self.folder.glob(f"*/*{ARCHIVE_SUFFIX}")
                 if "@" in path.name and not path.name.startswith(".")}
        unlisted = found - set(used.sources)
        files = (found - (self.imported_by_path(unlisted) if unlisted else set())) | self.replaced(used.old)
        return [self.folder / file for file in sorted(files)]


def find_package(start: Path) -> Path | None:
    """The home of the package around `start`, or None."""
    start = start.resolve()
    home = home_of(start, top_of(start))
    return home if (home / MANIFEST).is_file() else None


# -- the command -------------------------------------------------------------------

def refs_arguments(parser):
    parser.add_argument("--package", type=Path, default=Path("."),
                        help="a folder in the package (default: the current folder)")
    parser.add_argument("--forge", help="the packages forge, a web address or a folder "
                                        "(default: the package's, stilo forge)")
    actions = parser.add_subparsers(dest="action", metavar="{list,add,remove,install}")
    actions.add_parser("list", help="list the package's references (the default)")
    add = actions.add_parser("add", help="add a reference, or change its tag, and install it")
    add.add_argument("ref_id", help="<owner>/<name>@<tag> on the forge (without @<tag>, the latest), "
                                    "or the URL of a release")
    remove = actions.add_parser("remove", help="remove a reference, and its files nothing else uses")
    remove.add_argument("name", help="the name it is listed by, <owner>/<name>")
    actions.add_parser("install", help="install the references stilo.toml lists that are missing")


def refs(args) -> int:
    """Lists, adds, removes and installs the references of a package."""
    home = find_package(args.package)
    if home is None:
        print(f"stilo: {args.package}: not in a package (no {MANIFEST}): run stilo init first",
              file=sys.stderr)
        return 1

    def report(line):
        print(f"Stilo: {line}")

    try:
        try:
            forge = choose_forge(args.forge, home)[0]
        except ForgeError:
            if args.forge or read_forge((home / MANIFEST).read_text(encoding="utf-8")):
                raise  # a wrong one
            forge = None  # may not be needed
        package = Package(home, forge)
        text = package.text()
        read_table(text)  # refuses a manifest that cannot be read
        for problem in check_list(text):
            print(f"stilo: {package.manifest}: {problem}", file=sys.stderr)
        action = args.action or "list"
        if action == "list":
            return list_refs(package)
        if action == "add":
            return add_ref(package, args.ref_id, report)
        if action == "remove":
            return remove_ref(package, args.name, report)
        return install_refs(package, report)
    except (RefsError, RefIdError, ForgeError, OSError) as e:
        print(f"stilo: {e}", file=sys.stderr)
        return 1


def list_refs(package: Package) -> int:
    listed = package.listed()
    if not listed:
        print(f"Stilo: {package.home} lists no references")
        return 0
    for name, ref in listed.items():
        state = "" if (package.folder / ref.file).is_file() else "  (not installed: stilo refs install)"
        print(f"{name}  {ref}  {REFERENCES}/{ref.file}{state}")
    return 0


def find_ref_id(package: Package, text: str) -> RefId:
    """The reference id `text`; without a tag, that of the latest release."""
    names = parse_package(text.strip())
    if names is None or "@" in text:
        return parse_ref_id(text)
    if text.strip() == LIBRARY:
        return library_id()
    if not package.forge:
        choose_forge(None, None)  # says how to set one
    tag = latest_tag(open_forge(package.forge).releases(*names), text.strip())
    return parse_ref_id(f"{text.strip()}@{tag}")


def add_ref(package: Package, text: str, report) -> int:
    ref = find_ref_id(package, text)
    listed = package.listed()
    # The entry it changes: one in the form of Stilo 0.13 keeps its name
    names = [name for name, other in listed.items() if other.package == ref.package] or [ref.package]
    old = listed.get(names[0])
    before = package.installed()
    others = package.installed({name: other for name, other in listed.items() if name not in names})
    package.install({ref.package: ref}, report, others, before)
    listed.update({name: ref for name in names})
    package.write(listed)
    if old is None:
        report(f"added {ref}: import it as {ref.package}/…")
    elif str(old) == str(ref):
        report(f"{ref.package} is already {ref}")
    else:
        report(f"changed {ref.package} from {old if old.url else old.tag} to {ref if ref.url else ref.tag}")
    package.prune(before, report)
    return 0


def remove_ref(package: Package, name: str, report) -> int:
    listed = package.listed()
    names = [key for key, ref in listed.items() if name in (key, ref.package)]
    if not names:
        raise RefsError(f"{package.manifest} lists no reference {name}")
    before = package.installed()
    removed = {str(listed.pop(key)) for key in names}
    package.write(listed)
    report(f"removed {name} ({', '.join(sorted(removed))})")
    package.prune(before, report)
    return 0


def install_refs(package: Package, report) -> int:
    before = package.installed()
    written = package.install(package.listed(), report)
    package.prune(before, report)
    if not written:
        report("every reference is installed")
    return 0
