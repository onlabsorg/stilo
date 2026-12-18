"""`stilo build texlz` (and `stilo pack`): a package in one file."""

import hashlib
import sys
import zipfile
from pathlib import Path

from stilo.server import ARCHIVE_SUFFIX, ArchiveError, pack_package
from stilo.server.home import MANIFEST
from stilo.server.refs import REFERENCES, file_name, read_list


def texlz_arguments(parser):
    parser.add_argument("folder", type=Path, nargs="?", default=Path("."),
                        help="folder of the package (default: the current folder)")
    parser.add_argument("-o", "--output", type=Path,
                        help=f"file to write (default: the folder's name with {ARCHIVE_SUFFIX}, "
                             "next to the folder)")
    parser.add_argument("--with-references", action="store_true",
                        help="put the package's references in too (by default they are left "
                             "out: who uses the package installs them)")


def reference_files(folder: Path) -> list[Path]:
    """The installed references `package.texl` lists, as their files in
    `references/` (those that exist)."""
    try:
        refs = read_list((folder / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return []
    files = (folder / REFERENCES / file_name(name, ref.tag) for name, ref in refs.items())
    return [path for path in files if path.exists()]


def texlz(args) -> int:
    """Packs a package folder into one file, a packed package (.texlz),
    which Stilo opens as a read-only folder. The same files always give the
    same bytes."""
    folder = args.folder.resolve()
    if not folder.is_dir():
        print(f"stilo: {args.folder}: not a folder", file=sys.stderr)
        return 1
    output = (args.output or folder.parent / f"{folder.name}{ARCHIVE_SUFFIX}").resolve()
    exclude = [output] if getattr(args, "with_references", False) else [output, *reference_files(folder)]
    try:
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
