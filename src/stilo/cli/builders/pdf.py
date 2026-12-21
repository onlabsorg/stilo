"""`stilo build --format pdf`: documents as PDF files, printed by WeasyPrint.

The pages of `stilo build --format html`, printed on A4 with numbered pages: a
document gives `report.pdf`; a folder gives `<folder>-pdf/`, a PDF for
each document at the same path, links between documents leading from
file to file. WeasyPrint is an optional dependency (`stilo-cli[pdf]`).
Documents are untrusted: it reads data URLs, web addresses and files
under the user's home folder (images), none hidden.
"""

import asyncio
import logging
import sys
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

import pytexl


from ..package import create_engine, top_of
from .page import ASSETS, page_html, render_page, stylesheet
from .site import BuildError, default_output, documents_of, output_arguments, prepare_folder, report

INSTALL_HINT = "stilo build --format pdf needs WeasyPrint: pip install 'stilo-cli[pdf]'"
MARKER = ".stilo-build"


def pdf_arguments(parser):
    output_arguments(parser)


def _weasyprint():
    try:
        import weasyprint
    except (ImportError, OSError) as e:  # OSError: its system libraries are missing
        raise BuildError(f"{INSTALL_HINT} ({e})") from e
    for name in ("weasyprint", "fontTools"):
        logging.getLogger(name).setLevel(logging.ERROR)
    return weasyprint


def _fetcher(weasyprint, root: Path):
    """WeasyPrint's URL fetcher, limited: data URLs, web addresses, and
    files under `root` (the user's home folder, as for imports) with no
    hidden segment, or Stilo's fonts."""
    assets = Path(str(ASSETS)).resolve()

    class Fetcher(weasyprint.urls.URLFetcher):
        def fetch(self, url, headers=None):
            parsed = urlparse(url)
            if parsed.scheme == "file":
                path = Path(url2pathname(parsed.path)).resolve()
                inside = path.is_relative_to(root) and not any(
                    part.startswith(".") for part in path.relative_to(root).parts)
                if not (inside or path.is_relative_to(assets)):
                    raise ValueError(f"not read while building: {url}")
            return super().fetch(url, headers)

    return Fetcher(allowed_protocols={"file", "data", "http", "https"})


class Printer:
    """Prints pages to PDF files, with one style sheet."""

    def __init__(self, root: Path):
        self.weasyprint = _weasyprint()
        self.fetcher = _fetcher(self.weasyprint, root)
        fonts = (Path(str(ASSETS)) / "fonts").resolve().as_uri()
        # @font-face rules take effect only through a font configuration
        self.fonts = self.weasyprint.text.fonts.FontConfiguration()
        self.css = self.weasyprint.CSS(string=stylesheet(fonts_url=fonts), url_fetcher=self.fetcher,
                                       font_config=self.fonts)

    def print(self, page, source: Path, target: Path) -> None:
        document = self.weasyprint.HTML(string=page_html(page, style=""), base_url=source.as_uri(),
                                        url_fetcher=self.fetcher)
        target.parent.mkdir(parents=True, exist_ok=True)
        document.write_pdf(target, stylesheets=[self.css], font_config=self.fonts)


async def _build_folder(folder: Path, output: Path) -> tuple[int, int, bool]:
    documents, _ = documents_of(folder, output)
    printer = Printer(top_of(folder))
    prepare_folder(output, folder)
    (output / MARKER).write_text("Made by stilo build --format pdf: rebuilt as a whole.\n", encoding="utf-8")
    engine = create_engine()
    errors, failed = 0, False
    for path in documents:
        try:
            page = await render_page(engine, folder / path, links=".pdf")
        except pytexl.LoadError as e:
            print(f"stilo: {path}: could not be loaded: {e.reason}", file=sys.stderr)
            failed = True
            continue
        report(path, page.errors)
        errors += page.errors
        printer.print(page, folder / path, (output / path).with_suffix(".pdf"))
    return len(documents), errors, failed


def pdf(args) -> int:
    source = args.path.resolve()
    if not source.exists():
        print(f"stilo: {args.path}: no such file or folder", file=sys.stderr)
        return 1
    output = (args.output or default_output(source, ".pdf", "-pdf")).resolve()
    try:
        if source.is_file():
            printer = Printer(top_of(source.parent))
            page = asyncio.run(render_page(create_engine(), source, links=".pdf"))
            report(args.path, page.errors)
            printer.print(page, source, output)
            print(f"Stilo: built {output}")
            return 1 if page.errors and args.strict else 0
        count, errors, failed = asyncio.run(_build_folder(source, output))
    except pytexl.LoadError as e:
        print(f"stilo: {args.path}: could not be loaded: {e.reason}", file=sys.stderr)
        return 1
    except (BuildError, OSError) as e:
        print(f"stilo: {e}", file=sys.stderr)
        return 1
    print(f"Stilo: built {count} PDF file{'' if count == 1 else 's'} into {output}")
    return 1 if failed or (errors and args.strict) else 0
