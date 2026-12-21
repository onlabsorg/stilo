"""`stilo build`: texlz, html and pdf (DECISIONS.md S34)."""

import asyncio
import importlib.util
import zipfile
from pathlib import Path

import pytest

from stilo.cli import main
from stilo.cli.builders import BUILDERS, Builder, plugin_builders
from stilo.cli.builders.cells import output_spans, parse_cells
from stilo.cli.builders.markdown import markdown_html
from stilo.cli.builders.page import cells_html, document_links, render_page, sanitize
from stilo.cli.package import create_engine

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def write(folder: Path, files: dict[str, str]) -> Path:
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)
    return folder


def render(path: Path) -> str:
    return asyncio.run(render_page(create_engine(), path)).body


# -- cells -------------------------------------------------------------------

def test_cells_are_split_at_markers_outside_tags():
    source = ("Intro\n<!--{ abcd : markdown }-->\n# T\n"
              "<!--{ efgh : text | hidden | wide }-->\n<% x = \"\n<!--{ no : text }-->\n\" %>end\n")
    cells = parse_cells(source)
    assert [(c.type, c.name, c.marker, c.hidden, c.options) for c in cells] == [
        ("text", "", False, False, []),
        ("markdown", "abcd", True, False, []),
        ("text", "efgh", True, True, ["wide"]),
    ]
    assert source[cells[0].start:cells[0].end] == "Intro\n"
    assert source[cells[1].start:cells[1].end] == "# T\n"
    assert source[cells[2].start:cells[2].end].endswith("%>end\n")


def test_each_cell_gets_what_its_text_rendered_to(tmp_path):
    doc = write(tmp_path, {"d.texl": "<!--{ aaaa : text }-->\nA <% 1 + 1 %>\n<!--{ bbbb : text }-->\nB <% \"xyz\" %>\n"})
    rendered = asyncio.run(create_engine().load((doc / "d.texl").as_uri()))
    cells = parse_cells(rendered.source)
    assert [rendered.text[a:b] for a, b in output_spans(cells, rendered.tags)] == ["A 2\n", "B xyz\n"]


# -- Markdown and sanitising ------------------------------------------------

def test_equations_follow_the_editors_dollar_rules():
    out = markdown_html("Costs $5 and $10; $\\sigma = M/W$ here.\n\n$$\n\\frac{a}{b}\n$$\n")
    assert "Costs $5 and $10;" in out
    assert out.count("<svg") == 2
    assert 'aria-label="\\sigma = M/W"' in out
    assert "math-display" in out
    assert 'class="math-error"' in markdown_html("$\\frac{$")


def test_a_caption_next_to_a_table_goes_inside_it():
    out = markdown_html("| a |\n|---|\n| 1 |\n<caption>Table 1</caption>\n")
    assert "<caption>Table 1</caption></table>" in out


def test_untrusted_html_is_sanitised_and_svg_kept():
    out = sanitize("<p onclick='x'>a<script>bad()</script></p><a href='javascript:alert(1)'>j</a>"
                   "<svg viewBox='0 0 1 1'><path d='M0 0'/></svg><form><input></form>")
    assert "script" not in out and "onclick" not in out and "javascript" not in out
    assert "<form" not in out and "<input" not in out
    assert '<svg viewBox="0 0 1 1"><path d="M0 0"></path></svg>' in out


def test_links_to_documents_lead_to_their_pages():
    out = document_links('<a href="b.texl">b</a> <a href="../c/d.texl#x">d</a> '
                         '<a href="https://e.org/f.texl">f</a> <a href="/g.texl">g</a> <a href="#h">h</a>')
    assert 'href="b.html"' in out and 'href="../c/d.html#x"' in out
    assert 'href="https://e.org/f.texl"' in out and 'href="/g.texl"' in out
    assert document_links('<a href="b.texl">b</a>', ".pdf") == '<a href="b.pdf">b</a>'


def test_cells_show_as_their_type_does_and_hidden_ones_are_left_out(tmp_path):
    doc = write(tmp_path, {"d.texl": (
        "<!--{ aaaa : markdown }-->\n# Title *x*\n"
        "<!--{ bbbb : text }-->\n*not markdown*\n"
        "<!--{ cccc : rich | hidden }-->\nsecret\n"
        "<!--{ dddd : formula }-->\n<% 2 * 3 %>\n")})
    body = render(doc / "d.texl")
    assert '<div class="texl-cell" data-cell="aaaa" data-type="markdown"><h1>Title <em>x</em></h1>' in body
    assert "*not markdown*" in body
    assert "secret" not in body
    assert 'data-type="formula">6' in body


def test_undefined_values_are_marked_with_their_reason(tmp_path):
    doc = write(tmp_path, {"d.texl": "<!--{ aaaa : markdown }-->\nValue: <% 1 + \"a\" %>, [link](<% 1 + \"b\" %>)\n"})
    body = render(doc / "d.texl")
    assert '<span class="undefined-value" title="' in body
    assert "[[Undefined]]</span>" in body
    assert "\ue000" not in body and "%EE%80%80" not in body


# -- html --------------------------------------------------------------------

def test_a_folder_becomes_a_site(tmp_path, capsys):
    out = tmp_path / "site"
    assert main(["build", str(EXAMPLES / "packages/beam"), "-o", str(out), "--format", "html"]) == 0
    assert "built 3 pages" in capsys.readouterr().out
    for name in ("beam-check", "basis-of-design", "analysis"):
        assert (out / f"{name}.html").is_file()
    assert not (out / "stilo.toml").exists()  # the package's configuration (S46)
    assert (out / "figures/beam.svg").is_file()
    assert (out / "_stilo/style.css").is_file()
    assert list((out / "_stilo/fonts").glob("*.woff2"))
    page = (out / "beam-check.html").read_text()
    assert '<link rel="stylesheet" href="_stilo/style.css">' in page
    assert 'href="basis-of-design.html"' in page
    assert "<title>Mezzanine floor beam — design report</title>" in page


def test_a_former_build_is_replaced_and_anything_else_refused(tmp_path, capsys):
    source = write(tmp_path / "p", {"stilo.toml": "", "a.texl": "A", "b.texl": "B"})
    out = tmp_path / "out"
    assert main(["build", str(source), "-o", str(out), "--format", "html"]) == 0
    (source / "b.texl").unlink()
    assert main(["build", str(source), "-o", str(out), "--format", "html"]) == 0
    assert not (out / "b.html").exists()
    mine = write(tmp_path / "mine", {"keep.txt": "mine"})
    assert main(["build", str(source), "-o", str(mine), "--format", "html"]) == 1
    assert "not empty" in capsys.readouterr().err
    assert (mine / "keep.txt").read_text() == "mine"
    assert main(["build", str(source / "x"), "-o", str(tmp_path), "--format", "html"]) == 1
    assert main(["build", str(source), "-o", str(tmp_path), "--format", "html"]) == 1
    assert (source / "a.texl").exists()


def test_the_output_inside_the_folder_is_left_out(tmp_path):
    source = write(tmp_path / "p", {"stilo.toml": "", "a.texl": "A"})
    assert main(["build", str(source), "-o", str(source / "site"), "--format", "html"]) == 0
    assert main(["build", str(source), "-o", str(source / "site"), "--format", "html"]) == 0
    assert not (source / "site/site").exists()


def test_one_document_becomes_a_page_that_stands_alone(tmp_path):
    source = write(tmp_path, {"r.texl": "<!--{ aaaa : markdown }-->\n# Report\n"})
    assert main(["build", str(source / "r.texl"), "--format", "html"]) == 0
    page = (tmp_path / "r.html").read_text()
    assert "<h1>Report</h1>" in page
    assert "_stilo" not in page and "url(data:font/woff2;base64," in page


def test_strict_fails_on_undefined_values(tmp_path, capsys):
    source = write(tmp_path, {"r.texl": "<% 1 + \"a\" %>"})
    assert main(["build", str(source / "r.texl"), "--format", "html"]) == 0
    assert "1 undefined value" in capsys.readouterr().err
    assert main(["build", "--strict", str(source / "r.texl"), "--format", "html"]) == 1


# -- texlz -------------------------------------------------------------------

def test_texlz_leaves_out_the_references_unless_asked(tmp_path):
    out = tmp_path / "beam.texlz"
    assert main(["build", str(EXAMPLES / "packages/beam"), "-o", str(out)]) == 0
    names = zipfile.ZipFile(out).namelist()
    assert "beam-check.texl" in names and not any(n.startswith("references/") for n in names)
    assert main(["build", "--with-references", str(EXAMPLES / "packages/beam"), "-o", str(out), "--format", "texlz"]) == 0
    assert "references/steel@revA.texlz" in zipfile.ZipFile(out).namelist()


def test_pack_is_build_texlz_and_build_alone_packs_the_current_package(tmp_path, monkeypatch):
    source = write(tmp_path / "p", {"stilo.toml": "", "a.texl": "A", "sub/b.texl": "B"})
    assert main(["pack", str(source), "-o", str(tmp_path / "one.texlz")]) == 0
    monkeypatch.chdir(source / "sub")
    assert main(["build"]) == 0
    assert (tmp_path / "p.texlz").read_bytes() == (tmp_path / "one.texlz").read_bytes()
    (tmp_path / "p.texlz").unlink()
    assert main(["pack"]) == 0
    assert (tmp_path / "p.texlz").read_bytes() == (tmp_path / "one.texlz").read_bytes()


def test_build_without_a_path_builds_the_current_package_in_any_format(tmp_path, monkeypatch):
    source = write(tmp_path / "p", {"stilo.toml": "", "a.texl": "A", "sub/b.texl": "B"})
    monkeypatch.chdir(source / "sub")
    assert main(["build", "-f", "html"]) == 0
    assert sorted(p.name for p in (tmp_path / "p-html").glob("**/*.html")) == ["a.html", "b.html"]


def test_an_option_of_another_format_is_refused(tmp_path, capsys):
    source = write(tmp_path / "p", {"stilo.toml": "", "a.texl": "A"})
    assert main(["build", str(source), "--strict"]) == 2
    assert "--strict is not an option of the format texlz (only of html, pdf)" in capsys.readouterr().err
    assert main(["build", str(source), "--format", "html", "--with-references"]) == 2
    assert not (tmp_path / "p.texlz").exists() and not (tmp_path / "p-html").exists()
    with pytest.raises(SystemExit):
        main(["build", str(source), "--format", "docx"])


# -- pdf ---------------------------------------------------------------------

def _weasyprint_works():
    if importlib.util.find_spec("weasyprint") is None:
        return False
    try:
        import weasyprint  # noqa: F401
    except OSError:
        return False
    return True


@pytest.mark.skipif(not _weasyprint_works(), reason="WeasyPrint (stilo-cli[pdf]) not installed")
def test_pdf_of_a_document_and_of_a_folder(tmp_path):
    assert main(["build", str(EXAMPLES / "packages/beam/analysis.texl"), "-o", str(tmp_path / "a.pdf"), "--format", "pdf"]) == 0
    assert (tmp_path / "a.pdf").read_bytes().startswith(b"%PDF")
    out = tmp_path / "pdf"
    assert main(["build", str(EXAMPLES / "packages/beam"), "-o", str(out), "--format", "pdf"]) == 0
    assert sorted(p.name for p in out.glob("*.pdf")) == [
        "analysis.pdf", "basis-of-design.pdf", "beam-check.pdf"]


def test_pdf_without_weasyprint_says_how_to_install_it(tmp_path, monkeypatch, capsys):
    import builtins
    real_import = builtins.__import__

    def no_weasyprint(name, *args, **kwargs):
        if name == "weasyprint":
            raise ImportError("No module named 'weasyprint'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_weasyprint)
    source = write(tmp_path, {"r.texl": "R"})
    assert main(["build", str(source / "r.texl"), "--format", "pdf"]) == 1
    assert "pip install 'stilo-cli[pdf]'" in capsys.readouterr().err


# -- builders from other packages --------------------------------------------

class FakePoint:
    def __init__(self, name, value):
        self.name, self.value, self.dist = name, value, None

    def load(self):
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


def test_builders_of_other_packages_are_added_and_bad_ones_skipped(monkeypatch, capsys):
    mine = Builder("docx", "Word", lambda parser: None, lambda args: 0)
    points = [FakePoint("docx", mine), FakePoint("html", Builder("html", "x", lambda p: None, lambda a: 0)),
              FakePoint("broken", RuntimeError("boom")), FakePoint("odd", "not a builder")]
    monkeypatch.setattr("importlib.metadata.entry_points", lambda group: points if group == "stilo.builders" else [])
    assert plugin_builders({b.name for b in BUILDERS}) == [mine]
    err = capsys.readouterr().err
    assert "'html' already exists" in err and "boom" in err and "not a stilo.cli.Builder" in err
    assert main(["build", "--format", "docx"]) == 0
