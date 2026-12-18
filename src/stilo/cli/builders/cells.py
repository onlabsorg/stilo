"""The cells of a document, and what each output in a rendering.

The rules of the editor's `web/src/editor/document.js` (`parseDocument`,
`outputSpans`), on the file's own text: a cell starts at a marker line
`<!--{ name : type | options }-->` outside a `<% %>` tag (or the older
`<!--% type %-->`); text before the first marker is a `text` cell without
marker. A cell outputs what its text rendered to, from after its marker
line to the next marker.
"""

import re
from dataclasses import dataclass, field

MARKER = re.compile(r"^<!--\{(.*?)\}-->[ \t]*$")
OLD_MARKER = re.compile(r"^<!--%(.*?)%-->[ \t]*$")
TAG_OPEN, TAG_CLOSE = "<%", "%>"


@dataclass
class Cell:
    """A cell: its type, name and options, and where its text is in the
    document's source (`start` to `end`, after its marker line)."""

    type: str
    name: str = ""
    hidden: bool = False
    options: list[str] = field(default_factory=list)
    marker: bool = True
    start: int = 0
    end: int = 0


def parse_marker(inner: str) -> dict:
    """The type, name and options of a marker's text (between `<!--{` and
    `}-->`)."""
    main, *words = (part.strip() for part in inner.split("|"))
    name, colon, type_ = main.partition(":")
    if not colon:
        name, type_ = "", main
    return {
        "type": type_.strip() or "text",
        "name": name.strip(),
        "hidden": "hidden" in words,
        "options": [word for word in words if word and word != "hidden"],
    }


def tag_spans(source: str) -> list[tuple[int, int]]:
    """The `<% %>` tags of a source, as (start, end); a `<%` with no `%>`
    after it is text."""
    spans = []
    start = source.find(TAG_OPEN)
    while start >= 0:
        close = source.find(TAG_CLOSE, start + len(TAG_OPEN))
        if close < 0:
            break
        end = close + len(TAG_CLOSE)
        spans.append((start, end))
        start = source.find(TAG_OPEN, end)
    return spans


def parse_cells(source: str) -> list[Cell]:
    """The cells of a document, in order."""
    cells: list[Cell] = []
    tags = tag_spans(source)
    following = 0  # the first tag not wholly before the line
    offset = 0
    current: Cell | None = None
    body_start = 0
    for line in source.splitlines(keepends=True):
        start, offset = offset, offset + len(line)
        text = line.rstrip("\r\n")
        while following < len(tags) and tags[following][1] <= start:
            following += 1
        if following < len(tags) and tags[following][0] < start + len(text):
            continue  # inside a tag
        match = MARKER.match(text)
        old = None if match else OLD_MARKER.match(text)
        if not (match or old):
            continue
        if current or start > 0:
            current = current or Cell("text", marker=False)
            current.start, current.end = body_start, start
            cells.append(current)
        if match:
            current = Cell(**parse_marker(match.group(1)))
        else:
            current = Cell(old.group(1).split("|")[-1].strip() or "text")
        body_start = offset
    if current or source:
        current = current or Cell("text", marker=False)
        current.start, current.end = body_start, len(source)
        cells.append(current)
    return cells


def output_spans(cells: list[Cell], tags) -> list[tuple[int, int]]:
    """What each cell output in a rendering, as (start, end) in its text.
    `tags` are the rendering's (`pytexl.Tag`: positions in the source and
    in the text)."""
    spans = []
    for cell in cells:
        spans.append((_in_text(cell.start, tags), _in_text(cell.end, tags)))
    return spans


def _in_text(offset: int, tags) -> int:
    """Where a place of the source outside every tag is in the rendered
    text."""
    shift = 0
    for tag in tags:
        if tag.end > offset:
            break
        shift += (tag.out_end - tag.out_start) - (tag.end - tag.start)
    return offset + shift
