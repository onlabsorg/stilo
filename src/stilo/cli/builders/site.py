"""`stilo build html`: documents as web pages.

A document gives one page that stands alone (`report.html`, its style
and fonts inside). A folder gives a static site (`<folder>-html/`): each
document a page at the same path (`a/b.texl` → `a/b.html`, so a folder's
`index.texl` is its `index.html`), every other file copied, the style and
the fonts once, in `_stilo/`. Links between documents lead from page to
page. Rendering is the CLI's (`stilo render`): imports, `~` and
references resolved; the pages need no script.
"""

import asyncio
import shutil
import sys
from pathlib import Path

import pytexl

from stilo.server import ArchiveError
from stilo.server.archive import package_files
from stilo.server.files import DOCUMENT_SUFFIX
from stilo.server.home import MANIFEST

from ..package import create_engine
from .page import ASSETS, page_html, render_page, stylesheet

# The site's own files, at its top (a name the server keeps for itself)
SITE_ASSETS = "_stilo"


class BuildError(Exception):
    """A build that cannot be made; its message says why."""


def output_arguments(parser, kind: str, suffix: str, folder_suffix: str):
    parser.add_argument("path", type=Path, nargs="?", default=Path("."),
                        help="a document, or a folder (default: the current folder)")
    parser.add_argument("-o", "--output", type=Path,
                        help=f"where to write (default: next to it, a document's name with {suffix}, "
                             f"a folder's with {folder_suffix})")
    parser.add_argument("--strict", action="store_true",
                        help="fail (exit 1) if a document returns undefined values")


def html_arguments(parser):
    output_arguments(parser, "pages", ".html", "-html")


def default_output(source: Path, suffix: str, folder_suffix: str) -> Path:
    return source.with_suffix(suffix) if source.is_file() else source.parent / f"{source.name}{folder_suffix}"


def prepare_folder(output: Path, source: Path) -> None:
    """An empty output folder: a former build there (it has `_stilo/`, or
    the file `.stilo-build`) is replaced; anything else is refused, so
    nothing of the user's is deleted."""
    if output == source or output in source.parents:
        raise BuildError(f"{output}: the output cannot be the folder built, or hold it")
    if output.exists():
        if not output.is_dir():
            raise BuildError(f"{output}: not a folder")
        if any(output.iterdir()) and not (output / SITE_ASSETS).is_dir() and not (output / ".stilo-build").exists():
            raise BuildError(f"{output}: not empty, and not an earlier build: choose another with -o")
        shutil.rmtree(output)
    output.mkdir(parents=True)


def documents_of(folder: Path, output: Path) -> tuple[list[str], list[str]]:
    """The documents and the other files of a folder, as "/" paths: those
    a `.texlz` of it would hold (`package_files`: no hidden files, nothing
    git ignores), less the output itself and the packages' configuration
    (`stilo.toml`), which is not for readers."""
    try:
        paths = package_files(folder)
    except ArchiveError as e:
        raise BuildError(str(e)) from e
    paths = [p for p in paths if not (folder / p).resolve().is_relative_to(output)]
    documents = [p for p in paths if p.endswith(DOCUMENT_SUFFIX)]
    return documents, [p for p in paths if not p.endswith(DOCUMENT_SUFFIX) and Path(p).name != MANIFEST]


def report(path, count: int) -> None:
    if count:
        print(f"stilo: {path}: {count} undefined value{'' if count == 1 else 's'} "
              f"(stilo render --debug lists them)", file=sys.stderr)


async def _build_site(folder: Path, output: Path) -> tuple[int, int, bool]:
    """The pages and files of `folder` in `output`; (pages, undefined
    values, whether a document could not be loaded)."""
    documents, others = documents_of(folder, output)
    prepare_folder(output, folder)
    engine = create_engine()
    errors, failed = 0, False
    for path in documents:
        target = output / path[: -len(DOCUMENT_SUFFIX)]
        target = target.with_name(target.name + ".html")
        try:
            page = await render_page(engine, folder / path)
        except pytexl.LoadError as e:
            print(f"stilo: {path}: could not be loaded: {e.reason}", file=sys.stderr)
            failed = True
            continue
        report(path, page.errors)
        errors += page.errors
        depth = path.count("/")
        link = f'<link rel="stylesheet" href="{"../" * depth}{SITE_ASSETS}/style.css">'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page_html(page, style=link), encoding="utf-8")
    for path in others:
        (output / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(folder / path, output / path)
    assets = output / SITE_ASSETS
    (assets / "fonts").mkdir(parents=True)
    (assets / "style.css").write_text(stylesheet(), encoding="utf-8")
    for font in (ASSETS / "fonts").iterdir():
        (assets / "fonts" / font.name).write_bytes(font.read_bytes())
    return len(documents), errors, failed


def html(args) -> int:
    source = args.path.resolve()
    if not source.exists():
        print(f"stilo: {args.path}: no such file or folder", file=sys.stderr)
        return 1
    output = (args.output or default_output(source, ".html", "-html")).resolve()
    try:
        if source.is_file():
            page = asyncio.run(render_page(create_engine(), source))
            report(args.path, page.errors)
            style = f"<style>\n{stylesheet(inline_fonts=True)}\n</style>"
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(page_html(page, style=style), encoding="utf-8")
            print(f"Stilo: built {output}")
            return 1 if page.errors and args.strict else 0
        pages, errors, failed = asyncio.run(_build_site(source, output))
    except pytexl.LoadError as e:
        print(f"stilo: {args.path}: could not be loaded: {e.reason}", file=sys.stderr)
        return 1
    except (BuildError, OSError) as e:
        print(f"stilo: {e}", file=sys.stderr)
        return 1
    print(f"Stilo: built {pages} page{'' if pages == 1 else 's'} into {output}")
    return 1 if failed or (errors and args.strict) else 0
