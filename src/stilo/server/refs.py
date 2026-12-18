"""The references of a package, and how an import finds them (DECISIONS.md S32).

A package lists its references in its manifest, `package.texl`, in one tag:

    <% references = {stilo: "onlabs/stilo@0.13.0", steel: "kci/steel@revA"} %>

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
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import unquote, urlsplit

from .archive import ARCHIVE_SUFFIX
from .home import MANIFEST, home_of

REFERENCES = "references"
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*\Z")
_SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
_LIST = re.compile(r"<%\s*references\s*=\s*\{(?P<body>[^{}]*)\}\s*%>")
_ENTRY = re.compile(r'\s*([A-Za-z_][A-Za-z0-9_]*)\s*:\s*"([^"]*)"\s*')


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


def read_list(manifest: str) -> dict[str, RefId]:
    """The references a manifest lists, by import name; entries that cannot
    be read are left out (`check_list` reports them)."""
    found = _LIST.search(manifest)
    if not found:
        return {}
    refs = {}
    for entry in _entries(found["body"]):
        match = _ENTRY.fullmatch(entry)
        if match:
            try:
                refs[match[1]] = parse_ref_id(match[2])
            except RefIdError:
                pass
    return refs


def check_list(manifest: str) -> list[str]:
    """What is wrong with the list of references of a manifest, in words."""
    lists = _LIST.findall(manifest)
    if len(lists) > 1:
        return [f"{MANIFEST} binds references more than once: only the first counts"]
    if not lists:
        return []
    problems = []
    for entry in _entries(lists[0]):
        match = _ENTRY.fullmatch(entry)
        if not match:
            problems.append(f"not a reference: {entry.strip()}")
            continue
        try:
            parse_ref_id(match[2])
        except RefIdError as e:
            problems.append(str(e))
    return problems


def _entries(body: str) -> list[str]:
    return [entry for entry in body.split(",") if entry.strip()]


def write_list(manifest: str, refs: dict[str, RefId]) -> str:
    """`manifest` with its list of references replaced by `refs`, or, if it
    has none, with a line added at its end. The rest is left as it is."""
    line = list_tag(refs)
    if _LIST.search(manifest):
        return _LIST.sub(lambda _: line, manifest, count=1)
    if manifest and not manifest.endswith("\n"):
        manifest += "\n"
    return manifest + line + "\n"


def list_tag(refs: dict[str, RefId]) -> str:
    """The tag binding `references`, its entries in the order given."""
    entries = ", ".join(f'{name}: "{ref}"' for name, ref in refs.items())
    return f"<% references = {{{entries}}} %>"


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
