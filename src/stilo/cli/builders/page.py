"""One document as an HTML page, as the editor shows it.

Each cell becomes what its type shows (`viewHtml` in the editor): the
output of `markdown`, `rich`, `table` and `data` cells converted from
Markdown, that of every other type as it is; sanitised, as documents are
untrusted; in a `<div class="texl-cell" data-cell data-type>`. Hidden
cells are left out. The undefined values the document returned are
marked as the editor marks them (`.undefined-value`, its description as
the hover text). Links to documents (`*.texl`) point at their pages
(`*.html`).
"""

import base64
import html
import re
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

import nh3
import pytexl

from ..errors import UNDEFINED_TEXT, find_errors
from .cells import parse_cells, output_spans
from .markdown import markdown_html

ASSETS = files(__package__) / "assets"

# The types whose output is Markdown (`MarkdownCell` and its subclasses)
MARKDOWN_TYPES = {"markdown", "rich", "table", "data"}

# An error's place in the output, until the cell's HTML is sanitised:
# characters for private use, which neither Markdown nor the sanitiser
# touch; Markdown percent-encodes them in a link's address
MARK_OPEN, MARK_CLOSE = "\ue000", "\ue001"
_MARK = re.compile("\ue000(\\d+)\ue001")
_MARK_ENCODED = re.compile(r"(?:\ue000|%EE%80%80)(\d+)(?:\ue001|%EE%80%81)", re.I)
_TAG = re.compile(r"<[^>]*>")

# What the sanitiser keeps: HTML as DOMPurify keeps it by default, less
# forms and media, plus the SVG of charts and equations
_SVG_TAGS = {"svg", "g", "path", "line", "polyline", "polygon", "circle", "ellipse", "rect", "text",
             "tspan", "defs", "symbol", "use", "title", "desc", "lineargradient", "radialgradient",
             "stop", "clippath", "marker"}
_HTML_TAGS = {"span", "div", "caption", "figure", "figcaption", "u", "s", "del", "ins", "mark",
              "details", "summary", "section", "article", "header", "footer", "aside", "nav",
              "main", "time", "small", "colgroup", "col", "picture", "source"}
_GLOBAL = {"class", "title", "style", "id", "lang", "dir", "role", "aria-label", "aria-hidden", "align"}
_SVG_ATTRIBUTES = {
    "xmlns", "viewBox", "width", "height", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
    "d", "points", "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity",
    "stroke-linecap", "stroke-linejoin", "stroke-dasharray", "opacity", "transform", "dx", "dy",
    "text-anchor", "dominant-baseline", "font-size", "font-family", "font-weight", "font-style",
    "href", "preserveAspectRatio", "offset", "stop-color", "stop-opacity", "clip-path",
    "gradientUnits", "markerWidth", "markerHeight", "refX", "refY", "orient", "marker-end",
    "marker-start", "vector-effect",
}
TAGS = set(nh3.ALLOWED_TAGS) | _HTML_TAGS | _SVG_TAGS
ATTRIBUTES = {tag: set(names) for tag, names in nh3.ALLOWED_ATTRIBUTES.items()}
ATTRIBUTES["*"] = ATTRIBUTES.get("*", set()) | _GLOBAL
for _tag in _SVG_TAGS:
    ATTRIBUTES[_tag] = ATTRIBUTES.get(_tag, set()) | _SVG_ATTRIBUTES
ATTRIBUTES["td"] = ATTRIBUTES.get("td", set()) | {"colspan", "rowspan"}
ATTRIBUTES["th"] = ATTRIBUTES.get("th", set()) | {"colspan", "rowspan", "scope"}
ATTRIBUTES["img"] = ATTRIBUTES.get("img", set()) | {"src", "alt", "width", "height"}
ATTRIBUTES["a"] = ATTRIBUTES.get("a", set()) | {"href"}

# A link to a document, relative: `x.texl`, `../y.texl#z`
_DOCUMENT_LINK = re.compile(r'(<a\b[^>]*?\bhref=")(?![a-z][a-z0-9+.-]*:|/|#)([^"#?]*?)\.texl([#?][^"]*)?"', re.I)


@dataclass
class Page:
    """A rendered document: its title, the HTML of its cells, its errors."""

    title: str
    body: str
    errors: int


def sanitize(markup: str) -> str:
    """Untrusted HTML made safe to show: no scripts, handlers or forms."""
    return nh3.clean(markup, tags=TAGS, attributes=ATTRIBUTES, strip_comments=True)


def _show_marks(markup: str, messages: list[str]) -> str:
    """The error marks of sanitised HTML shown: in an attribute as the
    text of an undefined value, elsewhere highlighted, with its message."""
    markup = _TAG.sub(lambda tag: _MARK_ENCODED.sub(UNDEFINED_TEXT, tag.group(0)), markup)

    def value(match):
        number = int(match.group(1))
        message = html.escape(messages[number] if number < len(messages) else "", quote=True)
        return f'<span class="undefined-value" title="{message}">{UNDEFINED_TEXT}</span>'

    return _MARK.sub(value, markup)


def _boxed_tables(markup: str) -> str:
    """Each table in a box, which scrolls if the table is wider than the
    page (as `sanitizeOutput` boxes them)."""
    depth, out, last = 0, [], 0
    for match in re.finditer(r"<(/?)table\b[^>]*>", markup, re.I):
        closing = match.group(1) == "/"
        if not closing:
            if depth == 0:
                out.append(markup[last:match.start()] + '<div class="table-box">')
                last = match.start()
            depth += 1
        elif depth:
            depth -= 1
            if depth == 0:
                out.append(markup[last:match.end()] + "</div>")
                last = match.end()
    out.append(markup[last:])
    return "".join(out)


def document_links(markup: str, suffix: str = ".html") -> str:
    """Relative links to documents (`*.texl`) made links to their pages,
    the same path with `suffix`."""
    return _DOCUMENT_LINK.sub(lambda m: f'{m.group(1)}{m.group(2)}{suffix}{m.group(3) or ""}"', markup)


def _root_cause(value) -> str:
    while value.cause is not None:  # not `while value.cause`: an undefined value is falsy
        value = value.cause
    return value.description


def cells_html(doc: pytexl.Document, *, hidden: bool = False, links: str = ".html") -> tuple[str, int]:
    """The HTML of a rendered document's cells, and how many undefined
    values it returned. Links to documents get the suffix `links`."""
    cells = parse_cells(doc.source)
    errors = find_errors(doc)
    places = sorted(((place.out_start, place.out_end, error.number - 1)
                     for error in errors for place in error.places))
    messages = [_root_cause(error.value) for error in errors]
    parts = []
    for cell, (start, end) in zip(cells, output_spans(cells, doc.tags)):
        if cell.hidden and not hidden:
            continue
        output, cursor = [], start
        for out_start, out_end, number in places:
            if out_start < start or out_end > end or out_start < cursor:
                continue
            output.append(doc.text[cursor:out_start] + f"{MARK_OPEN}{number}{MARK_CLOSE}")
            cursor = out_end
        output.append(doc.text[cursor:end])
        text = "".join(output)
        markup = markdown_html(text) if cell.type in MARKDOWN_TYPES else text
        content = _boxed_tables(_show_marks(sanitize(markup), messages))
        parts.append(f'<div class="texl-cell" data-cell="{html.escape(cell.name, quote=True)}" '
                     f'data-type="{html.escape(cell.type, quote=True)}">{content}</div>')
    return document_links("\n".join(parts), links), sum(len(error.places) for error in errors)


def title_of(body: str, fallback: str) -> str:
    """A page's title: the text of its first heading of level 1, or
    `fallback`."""
    match = re.search(r"<h1\b[^>]*>(.*?)</h1>", body, re.S | re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", match.group(1))).strip() if match else ""
    return text or fallback


async def render_page(engine: pytexl.Engine, path: Path, *, links: str = ".html") -> Page:
    """The document at `path` rendered as a page, its links to documents
    with the suffix `links`. Raises `pytexl.LoadError` if it cannot be
    loaded."""
    doc = await engine.load(path.resolve().as_uri())
    body, errors = cells_html(doc, links=links)
    return Page(title_of(body, path.stem), body, errors)


def stylesheet(*, inline_fonts: bool = False, fonts_url: str | None = None) -> str:
    """The pages' style sheet; with `inline_fonts`, its fonts in it as data
    URLs, for a page that stands alone; with `fonts_url`, read from
    there."""
    css = (ASSETS / "style.css").read_text(encoding="utf-8")
    if fonts_url:
        css = css.replace("url(fonts/", f"url({fonts_url.rstrip('/')}/")
    elif inline_fonts:
        def embed(match):
            data = (ASSETS / "fonts" / match.group(1)).read_bytes()
            return f"url(data:font/woff2;base64,{base64.b64encode(data).decode()})"
        css = re.sub(r"url\(fonts/([^)]+)\)", embed, css)
    return css


def page_html(page: Page, *, style: str) -> str:
    """The whole HTML file of a page; `style` is a `<link>` or a `<style>`
    element."""
    from .. import package  # the version, without importing the CLI at load
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<meta name="generator" content="Stilo {html.escape(package.stilo_version())}">\n'
        f"<title>{html.escape(page.title)}</title>\n{style}\n</head>\n"
        f"<body>\n<main>\n{page.body}\n</main>\n</body>\n</html>\n"
    )
