"""The `stilo` subcommands.

Each command is a `Command`: a name, a help line, a function that adds its
arguments to a parser and a function that runs it. `COMMANDS` lists Stilo's own, in
the order `stilo --help` shows them; other packages add theirs through the
entry-point group `stilo.commands` (`__init__.py`, `plugin_commands`).
"""

import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pytexl

from stilo.server import ARCHIVE_SUFFIX
from stilo.server.files import INDEX
from stilo.server.refs import RefIdError

from .builders import build, build_arguments, current_package, path_arguments
from .builders.texlz import texlz, texlz_arguments
from .errors import count_returned, find_errors, format_report, numbered_text
from .package import MANIFEST, REFERENCES, add_library, create_engine, library_file, make_package
from .changes import changes, changes_arguments, clone, clone_arguments, remote, remote_arguments
from .publish import login, login_arguments, publish, publish_arguments, release, release_arguments
from .refs import refs, refs_arguments
from .targets import TargetError, builtin_extensions, open_target  # noqa: F401 (builtin_extensions: tests)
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


def edit_arguments(parser):
    parser.add_argument("path", type=Path, nargs="?",
                        help="a package folder, a packed package (.texlz) or a document to open "
                             "(default: choose in the window)")
    parser.add_argument("--web", type=Path, default=WEB_DIST,
                        help="built web app (default: the one installed with stilo)")


APP_HINT = "stilo edit needs the app part of Stilo: pip install 'stilo-cli[app]'"


def edit(args) -> int:
    """Opens Stilo in a window of its own (S36): a folder, a packed package
    or a document, or a choice of one."""
    if args.path is not None and not args.path.exists():
        print(f"stilo: {args.path}: no such file or folder", file=sys.stderr)
        return 1
    try:
        from stilo.desktop import run_app
        run_app(args.path, args.web)
    except ImportError as e:  # the extra is missing, or its system libraries
        print(f"stilo: {APP_HINT} ({e})", file=sys.stderr)
        return 1
    return 0


def serve_arguments(parser):
    parser.add_argument("folder", type=Path, nargs="?", default=Path("."),
                        help="folder of the documents, or a packed package (.texlz) to edit "
                             "(default: the current folder)")
    parser.add_argument("--host", default="127.0.0.1",
                        help="address to listen on (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8010,
                        help="port to listen on (default: 8010)")
    parser.add_argument("--web", type=Path, default=WEB_DIST,
                        help="built web app (default: the one installed with stilo)")


def serve(args) -> int:
    """Serves a folder of documents and the Stilo web app over HTTP; a
    packed package (.texlz) is unpacked and packed again after every
    change (S35)."""
    if args.folder.is_file() and args.folder.suffix != ARCHIVE_SUFFIX:
        print(f"stilo: {args.folder}: not a folder", file=sys.stderr)
        return 1
    try:
        target = open_target(args.folder, args.web)
    except TargetError as e:
        print(f"stilo: {e}", file=sys.stderr)
        return 1
    try:
        for warning in target.warnings:
            print(f"stilo: {warning}", file=sys.stderr)
        if target.kind == "packed":
            state = f" (read-only: {target.read_only})" if target.read_only else ""
            print(f"Stilo: editing {target.path}{state} at http://{args.host}:{args.port}/ "
                  "(press Ctrl+C here to stop)")
        else:
            print(f"Stilo: serving {target.path} at http://{args.host}:{args.port}/ "
                  "(press Ctrl+C here to stop)")
        run_server(target.app, args.host, args.port)
    finally:
        target.close()
    return 0


def init_arguments(parser):
    parser.add_argument("folder", type=Path, nargs="?", default=Path("."),
                        help="folder of the package, created if missing (default: the current folder)")
    parser.add_argument("--name", help="package name (default: the folder's name)")


def init(args) -> int:
    """Makes a folder a Stilo package: writes stilo.toml, listing the
    Stilo library as the reference `stilo`, and index.texl, the package's
    main document, with its name as the title; and installs the library in
    references/ (references/stilo@<version>.texlz), never over an existing
    file. In a folder that is already a package, it leaves stilo.toml as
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
    print(f"Stilo: {folder} is a package: {MANIFEST}, {INDEX}, {REFERENCES}/")
    if kept:
        print(f"Stilo: {library_file()} already exists: left as it is")
    if (folder / "package.texl").exists():  # the manifest before 0.13 (S46)
        print(f"Stilo: package.texl, of an older Stilo, is now an ordinary document: if it lists "
              f"references, add them with stilo refs add, then delete it")
    report_old_library(folder)
    return 0


def complete_package(args, folder: Path) -> int:
    """`stilo init` in a package: lists and installs the Stilo library if
    it is missing, and changes nothing else."""
    try:
        added = add_library(folder)
    except (OSError, RefIdError) as e:
        print(f"stilo: {args.folder}: {e}", file=sys.stderr)
        return 1
    if args.name:
        print(f"Stilo: --name ignored: {MANIFEST} exists and is left as it is")
    if not added:
        print(f"Stilo: {folder} is already a package, with the Stilo library: nothing to do")
        return 0
    print(f"Stilo: {folder} is already a package: added the Stilo library, {library_file()}")
    report_old_library(folder)
    return 0


def report_old_library(folder: Path) -> None:
    """Says how to move off a library installed before 0.13, if there is one."""
    old = [name for name in ("stilo.texlz", "stilo") if (folder / REFERENCES / name).exists()]
    if old:
        print(f"Stilo: the old {REFERENCES}/{old[0]} is left as it is: change "
              f"~/{REFERENCES}/{old[0]}/ to stilo/ in the imports, then delete it")


def pack_arguments(parser):
    path_arguments(parser, f"file to write (default: the package folder's name with {ARCHIVE_SUFFIX}, "
                           "next to it)")
    texlz_arguments(parser)


def pack(args) -> int:
    """`stilo build --format texlz`."""
    if args.path is None:
        args.path = current_package()
    return texlz(args)


COMMANDS = [
    Command("build", "build a package or a document: --format texlz (default), html, pdf",
            build_arguments, build),
    Command("changes", "the changes since the last commit: list, commit, diff, sync, log, resolve, restore",
            changes_arguments, changes),
    Command("clone", "get a working copy of a package kept in a git repository", clone_arguments, clone),
    Command("edit", "open a package, a packed package or a document in Stilo's own window",
            edit_arguments, edit),
    Command("init", "make a folder a Stilo package, with the Stilo library", init_arguments, init),
    Command("login", "keep your credentials for a packages forge (with git's credential helper)",
            login_arguments, login),
    Command("pack", "pack a package into one file (.texlz): the same as stilo build --format texlz",
            pack_arguments, pack),
    Command("publish", "build the folder's web site and publish it: on the forge, or on a git branch",
            publish_arguments, publish),
    Command("refs", "list, add, remove and install the references of a package", refs_arguments, refs),
    Command("release", "send the package to a packages forge, as a release that never changes",
            release_arguments, release),
    Command("remote", "show or set the remote a package syncs with", remote_arguments, remote),
    Command("render", "render a Texl document", render_arguments, render),
    Command("serve", "serve a folder of Texl documents with the web app", serve_arguments, serve),
    Command("tutor", "learn Stilo: open the tutorial in the web app", tutor_arguments, tutor),
]
