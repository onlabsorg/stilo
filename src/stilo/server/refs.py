"""The references of a package, and how an import finds them (DECISIONS.md S32, S46).

A package lists its references in its manifest, `stilo.toml`, in one table:

    [references]
    stilo = "onlabs/stilo@0.13.0"
    steel = "kci/steel@revA"

Each entry gives the name the package imports a reference by, and the
reference id it was installed from: `<owner>/<name>@<tag>` on a packages
forge, or the URL of a release whose file is named `<name>@<tag>.texlz`.
The references are installed flat in the package's `references/` folder,
each as `<name>@<tag>.texlz`, a reference's own references beside it.

An import path finds a reference by its name: `texl.import "stilo/index.texl"`
from `/p/docs/a.texl` asks for `/p/docs/stilo/index.texl`. Texl has already
joined the path with the importing document's folder, so a host cannot tell
`stilo/…` from `./stilo/…`; the rule therefore looks at the joined path:
at the first segment, from the left, that names nothing (no file or folder,
on disk or in a packed package), if that segment is a reference listed in
the manifest of the package around the folder before it, the path continues
in `references/<name>@<tag>.texlz` of that package, or, if that file is not
there, of its parent package (the package around its home's folder). A
path that names something is never changed, so existing relative imports
keep their meaning. Paths with `~` do not use the rule (their callers skip
it): `~/` always means the package's own home.

The tag comes from the manifest of the importing document's package, so
each package of a chain resolves a name through its own list.

Used by the server (`storage.py`) and by the CLI's file loader, as
`home.py` is, so that both resolve the same way. It reads the file system
only through the functions it is given; validating the result is the
caller's job.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import unquote, urlsplit

import tomlkit

from .archive import ARCHIVE_SUFFIX
from .home import MANIFEST, home_of

REFERENCES = "references"
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*\Z")
_SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")


class RefIdError(ValueError):
    """A reference id, or a list of references, that cannot be read."""


@dataclass(frozen=True)
class RefId:
    """A reference id: `owner/name@tag` on a forge, or a release's URL."""
    text: str
    name: str  # the package's name in the id (the default import name)
    tag: str
    owner: str | None = None  # for a forge id
    url: str | None = None  # for a URL

    def __str__(self) -> str:
        return self.text


def parse_ref_id(text: str) -> RefId:
    """The reference id in `text`. Raises `RefIdError`."""
    text = text.strip()
    if "://" in text:
        name = unquote(urlsplit(text).path.rstrip("/").rsplit("/", 1)[-1])
        if not name.endswith(ARCHIVE_SUFFIX) or "@" not in name:
            raise RefIdError(f"{text}: the URL of a release ends with <name>@<tag>{ARCHIVE_SUFFIX}")
        name, tag = name[:-len(ARCHIVE_SUFFIX)].rsplit("@", 1)
        if not (_SEGMENT.match(name) and TAG.match(tag)):
            raise RefIdError(f"{text}: not a valid name and tag")
        return RefId(text, name, tag, url=text)
    owner, _, rest = text.partition("/")
    name, at, tag = rest.partition("@")
    if not (at and _SEGMENT.match(owner) and _SEGMENT.match(name) and TAG.match(tag)):
        raise RefIdError(f"{text}: a reference id is <owner>/<name>@<tag>, or the URL of a release")
    return RefId(text, name, tag, owner=owner)


def file_name(name: str, tag: str) -> str:
    """The file a reference is installed as: `name@tag.texlz`."""
    return f"{name}@{tag}{ARCHIVE_SUFFIX}"


def read_table(manifest: str) -> dict:
    """The table `[references]` of a manifest, {} if it has none. Raises
    `RefIdError` if the manifest is not valid TOML, or that is no table."""
    try:
        table = tomllib.loads(manifest).get(REFERENCES, {})
    except tomllib.TOMLDecodeError as e:
        raise RefIdError(f"{MANIFEST} is not valid TOML: {e}") from None
    if not isinstance(table, dict):
        raise RefIdError(f"{REFERENCES} in {MANIFEST} is not a table: write [{REFERENCES}], "
                         'then a line <name> = "<reference id>" for each')
    return table


def _read_entry(name: str, value: object) -> RefId:
    """The reference id of one entry of the table. Raises `RefIdError`."""
    if not NAME.match(name):
        raise RefIdError(f"{name}: not a name documents can import by (letters, digits and _, "
                         "not first a digit)")
    if not isinstance(value, str):
        raise RefIdError(f"{name}: a reference id is a text, between quotes")
    return parse_ref_id(value)


def read_list(manifest: str) -> dict[str, RefId]:
    """The references a manifest lists, by import name; entries that cannot
    be read, or all in a manifest that cannot, are left out (`check_list`
    reports them)."""
    refs = {}
    try:
        table = read_table(manifest)
    except RefIdError:
        return refs
    for name, value in table.items():
        try:
            refs[name] = _read_entry(name, value)
        except RefIdError:
            pass
    return refs


def check_list(manifest: str) -> list[str]:
    """What is wrong with the list of references of a manifest, in words."""
    try:
        table = read_table(manifest)
    except RefIdError as e:
        return [str(e)]
    problems = []
    for name, value in table.items():
        try:
            _read_entry(name, value)
        except RefIdError as e:
            problems.append(str(e))
    return problems


def write_list(manifest: str, refs: dict[str, RefId]) -> str:
    """`manifest` with its list of references made `refs`: entries are
    changed, added and removed one by one, and the rest (other tables,
    comments, entries that cannot be read) is left as it is. Raises
    `RefIdError` if the manifest cannot be read."""
    read_table(manifest)
    listed = read_list(manifest)
    document = tomlkit.parse(manifest)
    if REFERENCES not in document:
        document[REFERENCES] = tomlkit.table()
    table = document[REFERENCES]
    for name in listed:
        if name not in refs:
            del table[name]
    for name, ref in refs.items():
        if name not in listed or str(listed[name]) != str(ref):
            table[name] = str(ref)
    return tomlkit.dumps(document)


def resolve_reference(base: Path, segments: Iterable[str],
                      top_of: Callable[[Path], Path],
                      is_package: Callable[[Path], bool],
                      exists: Callable[[Path], bool],
                      read_text: Callable[[Path], str | None]) -> Path | None:
    """The path `segments` under `base` lead to through a reference (see
    the module's text), or None if they name something, or if the first
    segment that names nothing is not a reference found. `top_of(folder)`
    gives the highest folder the search for that folder's home may reach;
    `exists` and `read_text` see the file system and packed packages."""
    current = base
    segments = list(segments)
    for i, segment in enumerate(segments):
        candidate = current / segment
        if exists(candidate):
            current = candidate
            continue
        found = find_reference(current, segment, top_of, is_package, exists, read_text)
        return None if found is None else found.joinpath(*segments[i + 1:])
    return None


def find_reference(folder: Path, name: str,
                   top_of: Callable[[Path], Path],
                   is_package: Callable[[Path], bool],
                   exists: Callable[[Path], bool],
                   read_text: Callable[[Path], str | None]) -> Path | None:
    """The installed file of the reference `name` that a document in
    `folder` imports, through the manifest of the package around `folder`:
    in that package's `references/`, else in its parent package's. None if
    the package lists no such reference or neither folder holds it."""
    home = home_of(folder, top_of(folder), is_package)
    if not is_package(home):
        return None
    ref = read_list(read_text(home / MANIFEST) or "").get(name)
    if ref is None:
        return None
    installed = file_name(name, ref.tag)
    for package in (home, parent_package(home, top_of, is_package)):
        if package is not None and exists(package / REFERENCES / installed):
            return package / REFERENCES / installed
    return None


def parent_package(home: Path, top_of: Callable[[Path], Path],
                   is_package: Callable[[Path], bool]) -> Path | None:
    """The package around the folder that holds `home`, or None."""
    if home == top_of(home) or home.parent == home:
        return None
    parent = home_of(home.parent, top_of(home.parent), is_package)
    return parent if is_package(parent) else None
