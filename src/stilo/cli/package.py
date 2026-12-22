"""Packages in the CLI (DECISIONS.md S10): the engine that resolves `~` in
file paths, finds references by their name (S32) and reads inside packed
packages (S23), and what `stilo init` (and `stilo tutor`, S14) writes.

The rules themselves are in `stilo.server.home`, `stilo.server.refs` and
`stilo.server.archive`, shared with the server, so that both read the same
way.
"""

from __future__ import annotations

import re
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import pytexl
import tomlkit
from pytexl.loaders import file_path, load_file

from stilo.server.archive import ArchiveError, Archives, pack_package
from stilo.server.files import INDEX
from stilo.server.home import MANIFEST, expand_home, has_home
from stilo.server.refs import REFERENCES, RefId, parse_ref_id, read_list, resolve_reference, write_list

# The Texl library Stilo bundles, a package installed as a reference of
# every package by `stilo init`, `references/onlabs/stilo@<version>.texlz`
# (S24, S51). Its source is `texl-lib/` at the root of the checkout; the wheel
# ships it as `stilo/texl-lib` (pyproject.toml), and it is packed when a
# package is made.
STILO_DIR = Path(__file__).resolve().parents[1]
_INSTALLED_LIB = STILO_DIR / "texl-lib"
TEXL_LIB = _INSTALLED_LIB if _INSTALLED_LIB.is_dir() else STILO_DIR.parents[1] / "texl-lib"

LIBRARY_NAME = "stilo"
LIBRARY_OWNER = "onlabs"
LIBRARY = f"{LIBRARY_OWNER}/{LIBRARY_NAME}"
# The library's earlier versions this Stilo gives too: those whose functions
# are the same. When the library changes, keep here only what still holds,
# and ship the older one if packages list it (S51).
SAME_LIBRARY = {"0.13.0", "0.14.0"}

# The packed packages the loader opened, kept until their file changes
ARCHIVES = Archives()


def library_archive() -> bytes:
    """The Stilo library as a packed package: `texl-lib/` packed, the same
    bytes for the same library, wherever Stilo is installed. Git's ignore
    rules do not apply: an install inside a repository that ignores it (a
    virtual environment in a project) would otherwise leave out every file."""
    return pack_package(TEXL_LIB, gitignore=False)


def library_id() -> RefId:
    """The reference id of the library this Stilo bundles:
    `onlabs/stilo@<version of Stilo>`."""
    return parse_ref_id(f"{LIBRARY_OWNER}/{LIBRARY_NAME}@{stilo_version()}")


def library_file() -> str:
    """Where `stilo init` installs the library: `references/onlabs/stilo@<version>.texlz`."""
    return f"{REFERENCES}/{library_id().file}"


def make_package(folder: Path, name: str) -> bool:
    """Makes `folder` a package: creates it if missing, writes `stilo.toml`
    (never over an existing one: `FileExistsError`), listing the Stilo
    library as its reference, writes its main document,
    `index.texl`, if there is none, and installs the library in
    `references/`. Returns whether the library's file was already there,
    which is then left as it is."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / MANIFEST, "x", encoding="utf-8") as file:
        file.write(manifest(name))
    try:
        with open(folder / INDEX, "x", encoding="utf-8") as file:
            file.write(index(name))
    except FileExistsError:
        pass  # the user's own
    return not add_library(folder)


def add_library(folder: Path) -> bool:
    """Makes sure the package in `folder` has the Stilo library: lists it
    in `stilo.toml` if it is not listed, and writes the bundled library into
    `references/` if the listed one is Stilo's own and its file is missing.
    Returns whether it changed anything. Raises `RefIdError` if `stilo.toml`
    cannot be read."""
    path = folder / MANIFEST
    text = path.read_text(encoding="utf-8")
    refs = read_list(text)
    changed = False
    ref = next((ref for ref in refs.values() if ref.package == LIBRARY), None)
    if ref is None:
        ref = refs[LIBRARY] = library_id()
        path.write_text(write_list(text, refs), encoding="utf-8")
        changed = True
    target = folder / REFERENCES / ref.file
    if is_bundled(ref) and not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(library_archive())
        changed = True
    return changed


def is_bundled(ref: RefId) -> bool:
    """Whether `ref` is the library this Stilo bundles, or an earlier
    version with the same functions."""
    return ref.owner is not None and ref.package == LIBRARY and ref.tag in {stilo_version(), *SAME_LIBRARY}


def stilo_version() -> str:
    """The version of the installed package (pyproject.toml), the one place it is set."""
    try:
        return version("stilo-cli")
    except PackageNotFoundError:  # a checkout run without installing
        return "0.0.0"


def top_of(folder: Path) -> Path:
    """The highest folder the search for a home may reach from `folder`: the
    user's home directory, or the file-system root for a folder outside it."""
    user_home = Path.home().resolve()
    return user_home if folder.is_relative_to(user_home) else Path(folder.anchor)


def resolve_file(uri: str) -> Path:
    """The file a `file://` URL or an absolute path stands for, `~` resolved."""
    path = file_path(uri)
    if not has_home(path):
        return path
    return expand_home(Path(path.anchor), path.parts[1:], top_of, ARCHIVES.is_package)


def find_reference_file(path: Path) -> Path | None:
    """The file `path` leads to through a reference found by its name
    (S32), or None if `path` names something or no reference is found."""
    if ARCHIVES.exists(path):
        return None
    return resolve_reference(Path(path.anchor), path.parts[1:], top_of, ARCHIVES.is_package,
                             ARCHIVES.exists, ARCHIVES.read_text)


def read_archived(path: Path) -> str | None:
    """The text of `path` if it goes through a packed package, read in
    memory; None if it goes through none."""
    try:
        content = ARCHIVES.read(path)
    except ArchiveError as e:
        raise ValueError(f"not a valid packed package: {e}") from None
    return None if content is None else content.decode("utf-8")


async def load_package_file(uri: str) -> str | tuple[str, str]:
    """pytexl's file loader, with `~` resolved, packed packages read as
    folders, and a folder or a packed package read as its `index.texl`
    (S25), as the server's redirects do. A path that resolves elsewhere
    gives the real file as the document's final URL (Texl 0.8): its
    identity, so imports of one document by different paths share it,
    relative imports resolve from its folder, and a cycle through `~` ends."""
    path = file_path(uri)
    final_url = None
    if has_home(path):
        path = resolve_file(uri)
        final_url = path.as_uri()
    elif (found := find_reference_file(path)) is not None:
        path = found
        final_url = path.as_uri()
    if ARCHIVES.is_folder(path):
        path = path / INDEX
        final_url = path.as_uri()
    text = read_archived(path)
    if text is None:
        text = await load_file(final_url or uri)
    return text if final_url is None else (final_url, text)


def create_engine() -> pytexl.Engine:
    """The engine of every CLI command that renders."""
    engine = pytexl.Engine()
    engine.add_loader("file", load_package_file)
    engine.set_default_loader(load_package_file)
    return engine


def manifest(name: str) -> str:
    """The text of a new `stilo.toml`."""
    return f"""# The configuration of a Stilo package. This file marks the package's home
# folder, `~` in an import.

[package]
name = {_toml(name)}
stilo_version = {_toml(stilo_version())}

# The packages this one uses, installed in references/ by `stilo refs`. A
# document imports one by its owner and name, as in "onlabs/stilo/index.texl".
[references]
"{LIBRARY}" = {_toml(stilo_version())}
"""


def index(name: str) -> str:
    """The text of a new `index.texl`: the package's name as a heading, in
    a `rich` cell. What Markdown or Texl would read as markup is escaped."""
    title = re.sub(r"([\\`*\[\]<>$%])", r"\\\1", " ".join(name.split()))
    return f"<!--{{ in00 : rich }}-->\n# {title}\n"


def _toml(text: str) -> str:
    """`text` as a TOML string, quoted and escaped."""
    return tomlkit.string(text).as_string()
