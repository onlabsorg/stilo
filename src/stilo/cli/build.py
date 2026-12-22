"""`stilo build`: a package in one file, `.texlz` (S23, S34, S48)."""

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

from stilo.server import ARCHIVE_SUFFIX, ArchiveError, pack_package
from stilo.server.home import holds_manifest

from .refs import Package


def current_package(folder: Path | None = None) -> Path:
    """The package `folder` (the current folder by default) is in: the
    nearest folder at or above it that holds `stilo.toml`; the folder
    itself if none does."""
    folder = (folder or Path.cwd()).resolve()
    return next((f for f in (folder, *folder.parents) if holds_manifest(f)), folder)


def build_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("path", type=Path, nargs="?",
                        help="the package's folder (default: the current package)")
    parser.add_argument("-o", "--output", type=Path, metavar="FILE",
                        help=f"file to write (default: the folder's name with {ARCHIVE_SUFFIX}, next to it)")
    parser.add_argument("--with-references", action="store_true",
                        help="put the package's references in too (by default they are left "
                             "out: who uses the package installs them)")
    parser.add_argument("-f", "--format", help=argparse.SUPPRESS)  # until 0.13


def build(args: argparse.Namespace) -> int:
    """Packs a package folder into one file, a packed package (.texlz),
    which Stilo opens as a read-only folder. The same files always give the
    same bytes."""
    if args.format is not None:
        print("stilo: --format is gone: stilo build makes a .texlz, with no option"
              + ("" if args.format == "texlz" else f"; Stilo builds no {args.format} for now"), file=sys.stderr)
        return 2
    path = args.path or current_package()
    folder = path.resolve()
    if not folder.is_dir():
        print(f"stilo: {path}: not a folder", file=sys.stderr)
        return 1
    output = (args.output or folder.parent / f"{folder.name}{ARCHIVE_SUFFIX}").resolve()
    try:
        exclude = [output]
        if not args.with_references and holds_manifest(folder):
            exclude += Package(folder).reference_files()
        content = pack_package(folder, exclude=exclude)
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
