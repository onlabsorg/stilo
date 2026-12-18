"""The `stilo` subcommands.

Each command is a `Command`: a name, a help line, a function that adds its
arguments to a parser and a function that runs it. `COMMANDS` lists Stilo's own, in
the order `stilo --help` shows them; other packages add theirs through the
entry-point group `stilo.commands` (`__init__.py`, `plugin_commands`).
"""

import asyncio
import hashlib
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pytexl

from stilo.server import ARCHIVE_SUFFIX, ArchiveError, create_app, pack_package
from stilo.vcs import VersionError, changes_extension

from .errors import count_returned, find_errors, format_report, numbered_text
from .package import MANIFEST, REFERENCES, add_library, create_engine, library_file, make_package
from .changes import changes, changes_arguments, clone, clone_arguments, remote, remote_arguments
from .refs import refs, refs_arguments
from .tutor import tutor, tutor_arguments
from .web import WEB_DIST, run_server


@dataclass
class Command:
    name: str
    help: str
    add_arguments: Callable
    run: Callable  # (args) -> exit status


def render_arguments(parser):
    parser.add_argument("file", type=Path,
                        help="document to render; relative imports resolve from its folder")
    parser.add_argument("-o", "--output", type=Path,
                        help="output file (default: standard output)")
    parser.add_argument("-d", "--debug", action="store_true",
                        help="number the undefined values in the output and explain each one on standard error")
    parser.add_argument("--strict", action="store_true",
                        help="exit with status 1 if the document returned an undefined value")


def render(args) -> int:
    """Renders a document to standard output or a file, like `texl`."""
    path = args.file.resolve()
    try:
        doc = asyncio.run(create_engine().load(path.as_uri()))
    except pytexl.LoadError as e:
        print(f"stilo: {args.file}: could not be loaded: {e.reason}", file=sys.stderr)
        return 1
    errors = find_errors(doc)
    text = numbered_text(doc, errors) if args.debug else doc.text
    if args.output:
        try:
            args.output.write_text(text, encoding="utf-8")
        except OSError as e:
            print(f"stilo: {args.output}: {e}", file=sys.stderr)
            return 1
    else:
        sys.stdout.write(text)
        sys.stdout.flush()  # the document comes before the report on a terminal
    if errors:
        report_errors(args, doc, errors)
    return 1 if errors and args.strict else 0


def report_errors(args, doc, errors):
    """Says on standard error how many undefined values `doc` returned, and, with `--debug`, why."""
    count = count_returned(errors)
    summary = f"stilo: {args.file}: {count} undefined value{'' if count == 1 else 's'}"
    if args.debug:
        print(f"{summary}\n\n{format_report(doc, errors)}", file=sys.stderr)
    else:
        print(f"{summary} (use --debug to list them)", file=sys.stderr)


def serve_arguments(parser):
    parser.add_argument("folder", type=Path, nargs="?", default=Path("."),
                        help="folder of the documents (default: the current folder)")
    parser.add_argument("--host", default="127.0.0.1",
                        help="address to listen on (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8010,
                        help="port to listen on (default: 8010)")
    parser.add_argument("--web", type=Path, default=WEB_DIST,
                        help="built web app (default: the one installed with stilo)")


def serve(args) -> int:
    """Serves a folder of documents and the Stilo web app over HTTP."""
    if not args.folder.is_dir():
        print(f"stilo: {args.folder}: not a folder", file=sys.stderr)
        return 1
    print(f"Stilo: serving {args.folder.resolve()} at http://{args.host}:{args.port}/ "
          "(press Ctrl+C here to stop)")
    run_server(create_app(args.folder, args.web, extensions=builtin_extensions(args.folder)),
               args.host, args.port)
    return 0


def builtin_extensions(folder: Path) -> list:
    """Stilo's own server extensions for a served folder: `changes` (S33)
    when the folder is the top of a git repository."""
    if (folder / ".git").exists():
        try:
            return [changes_extension(folder)]
        except VersionError as e:
            print(f"stilo: versions are off: {e}", file=sys.stderr)
    return []


def init_arguments(parser):
    parser.add_argument("folder", type=Path, nargs="?", default=Path("."),
                        help="folder of the package, created if missing (default: the current folder)")
    parser.add_argument("--name", help="package name (default: the folder's name)")


def init(args) -> int:
    """Makes a folder a Stilo package: writes package.texl, listing the
    Stilo library as the reference `stilo`, and installs the library in
    references/ (references/stilo@<version>.texlz), never over an existing
    file. In a folder that is already a package, it leaves package.texl as
    it is but for listing the library if it lists no `stilo`, and installs
    the library if it is missing (S24, S32)."""
    folder = args.folder.resolve()
    if (folder / MANIFEST).exists():
        return complete_package(args, folder)
    try:
        kept = make_package(folder, args.name or folder.name)
    except OSError as e:
        print(f"stilo: {args.folder}: {e}", file=sys.stderr)
        return 1
    print(f"Stilo: {folder} is a package: {MANIFEST}, {REFERENCES}/")
    if kept:
        print(f"Stilo: {library_file()} already exists: left as it is")
    return 0


def complete_package(args, folder: Path) -> int:
    """`stilo init` in a package: lists and installs the Stilo library if
    it is missing, and changes nothing else."""
    try:
        added = add_library(folder)
    except OSError as e:
        print(f"stilo: {args.folder}: {e}", file=sys.stderr)
        return 1
    if args.name:
        print(f"Stilo: --name ignored: {MANIFEST} exists and is left as it is")
    if not added:
        print(f"Stilo: {folder} is already a package, with the Stilo library: nothing to do")
        return 0
    print(f"Stilo: {folder} is already a package: added the Stilo library, {library_file()}")
    old = [name for name in ("stilo.texlz", "stilo") if (folder / REFERENCES / name).exists()]
    if old:
        print(f"Stilo: the old {REFERENCES}/{old[0]} is left as it is: change "
              f"~/{REFERENCES}/{old[0]}/ to stilo/ in the imports, then delete it")
    return 0


def pack_arguments(parser):
    parser.add_argument("folder", type=Path, nargs="?", default=Path("."),
                        help="folder of the package (default: the current folder)")
    parser.add_argument("-o", "--output", type=Path,
                        help=f"file to write (default: the folder's name with {ARCHIVE_SUFFIX}, "
                             "next to the folder)")


def pack(args) -> int:
    """Packs a package folder into one file, a packed package (.texlz),
    which Stilo opens as a read-only folder. The same files always give the
    same bytes."""
    folder = args.folder.resolve()
    if not folder.is_dir():
        print(f"stilo: {args.folder}: not a folder", file=sys.stderr)
        return 1
    output = (args.output or folder.parent / f"{folder.name}{ARCHIVE_SUFFIX}").resolve()
    try:
        content = pack_package(folder, exclude=[output])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(content)
    except ArchiveError as e:
        print(f"stilo: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"stilo: {output}: {e}", file=sys.stderr)
        return 1
    with zipfile.ZipFile(output) as archive:
        count = len(archive.infolist())
    print(f"Stilo: packed {count} file{'' if count == 1 else 's'} into {output}")
    print(f"sha256 {hashlib.sha256(content).hexdigest()}")
    return 0


COMMANDS = [
    Command("changes", "the changes since the last commit: list, commit, diff, sync, log, resolve, restore",
            changes_arguments, changes),
    Command("clone", "get a working copy of a package kept in a git repository", clone_arguments, clone),
    Command("init", "make a folder a Stilo package, with the Stilo library", init_arguments, init),
    Command("pack", "pack a package into one file (.texlz), opened read-only", pack_arguments, pack),
    Command("refs", "list, add, remove and install the references of a package", refs_arguments, refs),
    Command("remote", "show or set the remote a package syncs with", remote_arguments, remote),
    Command("render", "render a Texl document", render_arguments, render),
    Command("serve", "serve a folder of Texl documents with the web app", serve_arguments, serve),
    Command("tutor", "learn Stilo: open the tutorial in the web app", tutor_arguments, tutor),
]
