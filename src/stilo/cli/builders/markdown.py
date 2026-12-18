"""Markdown to HTML, as the editor's Markdown cells convert it.

The editor converts with `marked` (GitHub's flavour: tables,
strikethrough, raw HTML) and typesets equations with KaTeX
(`web/src/editor/math.js`); here markdown-it does the Markdown, with the
same rules for equations, and ziamath typesets them, as SVG drawn in its
own math font, so a page needs no script and a PDF printer shows them.
"""

import html
import re

import ziamath
from markdown_it import MarkdownIt

# The rules of web/src/editor/math.js: the opening $ has no white space
# after it, the closing one none before it and no digit after it (so that
# "$5 and $10" stays text); a \$ inside an equation does not close it.
INLINE = re.compile(r"\$(?!\s)((?:\\[\s\S]|[^$\\])+?)(?<!\s)\$(?!\d)")
DISPLAY_INLINE = re.compile(r"\$\$((?:\\[\s\S]|[^$\\])+?)\$\$")
DISPLAY_BLOCK = re.compile(r" {0,3}\$\$((?:\\[\s\S]|[^$\\])+?)\$\$[ \t]*(?:\n+|$)")
BLANK_LINE = re.compile(r"\n[ \t]*\n")

# The size an equation is drawn at, in px: one em of the text
EM = 16
# An equation's text holds an error mark (`page.py`): it shows as text
ERROR_MARK = "\ue000"

_VIEW_BOX = re.compile(r'viewBox="([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+)"')


def typeset(tex: str, display: bool) -> str:
    """An equation as HTML: an SVG sized in ems, on the text's baseline;
    a text that is no equation, as its LaTeX in the error colour."""
    if ERROR_MARK in tex:
        return html.escape(tex.strip(), quote=False)
    try:
        svg = ziamath.Latex(tex, size=EM, inline=not display, color="currentColor").svg()
    except Exception:  # latex2mathml's and ziamath's errors have no common base
        return f'<span class="math-error">{html.escape(tex, quote=False)}</span>'
    box = _VIEW_BOX.search(svg)
    if box:
        _, top, width, height = (float(n) for n in box.groups())
        svg = re.sub(r'^<svg ([^>]*?)width="[^"]*" height="[^"]*"',
                     rf'<svg \1width="{width / EM:.3f}em" height="{height / EM:.3f}em"', svg, count=1)
        svg = svg.replace("<svg ", f'<svg style="vertical-align: {-(top + height) / EM:.3f}em" ', 1)
    label = html.escape(tex, quote=True)
    svg = svg.replace("<svg ", f'<svg role="img" aria-label="{label}" ', 1)
    return f'<span class="math math-display">{svg}</span>' if display else f'<span class="math">{svg}</span>'


def _math_block(state, start, end, silent):
    begin = state.bMarks[start] + state.tShift[start]
    if state.sCount[start] - state.blkIndent >= 4 or not state.src.startswith("$$", begin):
        return False
    match = DISPLAY_BLOCK.match(state.src, state.bMarks[start])
    if not match or BLANK_LINE.search(match.group(1)):
        return False
    if silent:
        return True
    consumed = state.src[match.start():match.end()].rstrip("\n").count("\n") + 1
    token = state.push("math_block", "", 0)
    token.content = match.group(1)
    token.map = [start, start + consumed]
    state.line = start + consumed
    return True


def _math_inline(state, silent):
    if state.src[state.pos] != "$":
        return False
    match = DISPLAY_INLINE.match(state.src, state.pos) or INLINE.match(state.src, state.pos)
    if not match or BLANK_LINE.search(match.group(1)):
        return False
    if not silent:
        token = state.push("math_inline", "", 0)
        token.content = match.group(1)
        token.meta = {"display": match.group(0).startswith("$$")}
    state.pos = match.end()
    return True


def _parser() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
    md.block.ruler.before("fence", "math_block", _math_block, {"alt": ["paragraph"]})
    md.inline.ruler.before("escape", "math_inline", _math_inline)
    md.add_render_rule("math_block", lambda self, tokens, i, options, env:
                       f"<p>{typeset(tokens[i].content, True)}</p>\n")
    md.add_render_rule("math_inline", lambda self, tokens, i, options, env:
                       typeset(tokens[i].content, tokens[i].meta["display"]))
    return md


_MARKDOWN = _parser()

# A table's caption is an HTML <caption> on its own line right after the
# table (or right before it): moved inside, as captionTables does
_CAPTION = r"<caption\b[^>]*>[\s\S]*?</caption>"
_CAPTION_AFTER = re.compile(rf"</table>\s*({_CAPTION})", re.I)
_CAPTION_BEFORE = re.compile(rf"({_CAPTION})\s*(<table\b[^>]*>)", re.I)


def markdown_html(text: str) -> str:
    """The HTML of a Markdown text, equations typeset, captions in their
    tables. Not sanitised."""
    out = _MARKDOWN.render(text)
    return _CAPTION_BEFORE.sub(r"\2\1", _CAPTION_AFTER.sub(r"\1</table>", out))
