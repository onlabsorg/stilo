"""`stilo init`, `~` and references found by their name in `stilo render` (DECISIONS.md S10, S24, S51)."""

import shutil
import subprocess
import tomllib
import zipfile
from pathlib import Path

import pytest

from stilo.cli import main
from stilo.cli import package as package_module
from stilo.cli.package import TEXL_LIB, library_file, library_id, resolve_file

IMPORT = '<% texl.import "onlabs/stilo/index.texl" ~> (lib -> bind "stilo" lib.data.stilo) %>'
OLD_IMPORT = '<% texl.import "~/references/stilo.texlz/index.texl" ~> (lib -> bind "stilo" lib.data.stilo) %>'


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A user's home directory, in the temporary folder."""
    user = tmp_path / "home"
    user.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: user))
    return user


def test_bundled_library_exists():
    assert (TEXL_LIB / "index.texl").is_file()
    assert (TEXL_LIB / "dataframe.texl").is_file()


def test_init(home, capsys):
    package = home / "beam"
    assert main(["init", str(package)]) == 0
    manifest = (package / "stilo.toml").read_text()
    assert tomllib.loads(manifest) == {
        "package": {"name": "beam", "stilo_version": library_id().tag},
        "references": {"onlabs/stilo": library_id().tag}}
    # The library, listed and installed as the reference onlabs/stilo (S24, S51)
    assert library_file() == f"references/onlabs/stilo@{library_id().tag}.texlz"
    assert [p for p in (package / "references").rglob("*") if p.is_file()] == [package / library_file()]
    with zipfile.ZipFile(package / library_file()) as library:
        for name in ("stilo.toml", "index.texl", "dataframe.texl", "charts.texl"):
            assert library.read(name) == (TEXL_LIB / name).read_bytes()


def test_init_name_cannot_break_the_manifest(home, capsys):
    name = 'A "quoted" \\ name\n[x]'
    assert main(["init", str(home / "p"), "--name", name]) == 0
    assert tomllib.loads((home / "p" / "stilo.toml").read_text())["package"]["name"] == name


def test_init_writes_the_index(home, capsys):
    assert main(["init", str(home / "beam_1")]) == 0
    assert (home / "beam_1" / "index.texl").read_text() == "<!--{ in00 : rich }-->\n# beam_1\n"
    # A name that looks like markup stays text
    assert main(["init", str(home / "p"), "--name", "a <% 1 + 1 %> *b*\n<i>"]) == 0
    capsys.readouterr()
    assert main(["render", "--strict", str(home / "p")]) == 0
    assert r"# a \<\% 1 + 1 \%\> \*b\* \<i\>" in capsys.readouterr().out


def test_init_never_writes_over_or_adds_back_an_index(home, capsys):
    (home / "index.texl").write_text("mine")
    assert main(["init", str(home)]) == 0
    assert (home / "index.texl").read_text() == "mine"
    (home / "index.texl").unlink()
    assert main(["init", str(home)]) == 0  # already a package
    assert not (home / "index.texl").exists()


def test_init_says_what_an_old_manifest_is_now(home, capsys):
    (home / "package.texl").write_text("old")  # the manifest before 0.13 (S46)
    (home / "references").mkdir()
    (home / "references" / "stilo.texlz").write_bytes(b"old copy")
    assert main(["init", str(home)]) == 0
    out = capsys.readouterr().out
    assert "package.texl, of an older Stilo, is now an ordinary document" in out
    assert "change ~/references/stilo.texlz/ to onlabs/stilo/" in out
    assert (home / "package.texl").read_text() == "old"


def test_init_leaves_a_broken_manifest_as_it_is(home, capsys):
    (home / "stilo.toml").write_text("[package\n")
    assert main(["init", str(home)]) == 1
    assert "not valid TOML" in capsys.readouterr().err
    assert (home / "stilo.toml").read_text() == "[package\n"


def test_init_adds_the_library_to_an_existing_package(home, capsys):
    """A package made before S32, with the library as references/stilo.texlz:
    init lists the library and installs it, and leaves the rest of
    stilo.toml and the old file as they are."""
    (home / "stilo.toml").write_text("# mine\n")
    (home / "references").mkdir()
    (home / "references" / "stilo.texlz").write_bytes(b"old copy")
    assert main(["init", str(home), "--name", "other"]) == 0
    out = capsys.readouterr().out
    assert f"added the Stilo library, {library_file()}" in out
    assert "--name ignored" in out
    assert "change ~/references/stilo.texlz/ to onlabs/stilo/" in out
    assert (home / "stilo.toml").read_text() == f'# mine\n\n[references]\n"onlabs/stilo" = "{library_id().tag}"\n'
    assert (home / "references" / "stilo.texlz").read_bytes() == b"old copy"
    with zipfile.ZipFile(home / library_file()) as library:
        assert library.read("index.texl") == (TEXL_LIB / "index.texl").read_bytes()


def test_init_in_a_complete_package_does_nothing(home, capsys):
    assert main(["init", str(home)]) == 0
    library = (home / library_file()).read_bytes()
    manifest = (home / "stilo.toml").read_text()
    capsys.readouterr()
    assert main(["init", str(home)]) == 0
    assert "nothing to do" in capsys.readouterr().out
    assert (home / library_file()).read_bytes() == library
    assert (home / "stilo.toml").read_text() == manifest


def test_init_keeps_an_existing_library(home, capsys):
    (home / library_file()).parent.mkdir(parents=True)
    (home / library_file()).write_bytes(b"my copy")
    assert main(["init", str(home)]) == 0
    assert (home / library_file()).read_bytes() == b"my copy"
    assert f"{library_file()} already exists: left as it is" in capsys.readouterr().out


def test_the_library_is_packed_the_same_every_time(home):
    main(["init", str(home / "a")])
    main(["init", str(home / "b")])
    library = Path(library_file())
    assert (home / "a" / library).read_bytes() == (home / "b" / library).read_bytes()


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_the_library_is_packed_in_full_inside_a_git_ignored_folder(home, tmp_path, monkeypatch):
    """Stilo installed in a git-ignored virtual environment of a project:
    the project's rules do not apply to the library."""
    main(["init", str(home / "elsewhere")])
    project = tmp_path / "project"
    venv_lib = project / ".venv" / "site-packages" / "stilo" / "texl-lib"
    shutil.copytree(TEXL_LIB, venv_lib)
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    (project / ".gitignore").write_text(".venv/\n")
    monkeypatch.setattr(package_module, "TEXL_LIB", venv_lib)
    main(["init", str(home / "here")])
    library = Path(library_file())
    assert (home / "here" / library).read_bytes() == (home / "elsewhere" / library).read_bytes()


def test_render_imports_the_library(home, capsys):
    main(["init", str(home / "p")])
    doc = home / "p" / "docs" / "deep" / "a.texl"
    doc.parent.mkdir(parents=True)
    doc.write_text(IMPORT + '\n<% stilo.dataframe {columns: ["a"], rows: [[42]]} %>\n')
    assert main(["render", "--strict", str(doc)]) == 0
    assert "| 42 |" in capsys.readouterr().out


def test_render_imports_the_library_by_its_old_path(home, capsys):
    """An import of ~/references/stilo.texlz/ is a plain path: it still
    works where the file is there."""
    main(["init", str(home / "p")])
    (home / "p" / "references" / "stilo.texlz").write_bytes((home / "p" / library_file()).read_bytes())
    (home / "p" / "a.texl").write_text(OLD_IMPORT + '\n<% stilo.dataframe {columns: ["a"], rows: [[42]]} %>\n')
    assert main(["render", "--strict", str(home / "p" / "a.texl")]) == 0


def test_render_without_library_is_an_undefined_value(home, capsys):
    (home / "a.texl").write_text(IMPORT + '\n<% stilo.dataframe {columns: ["a"], rows: [[42]]} %>\n')
    assert main(["render", "--strict", str(home / "a.texl")]) == 1


def test_home_falls_back_to_the_user_home(home):
    doc = home / "docs" / "~" / "references" / "x.texl"
    assert resolve_file(doc.as_uri()) == home / "references" / "x.texl"


def test_home_falls_back_to_the_root_outside_the_user_home(home, tmp_path):
    outside = tmp_path / "elsewhere" / "~" / "references" / "x.texl"
    assert resolve_file(outside.as_uri()) == Path("/references/x.texl")


def test_nearest_manifest_and_several_homes(home):
    (home / "p" / "references" / "own").mkdir(parents=True)
    (home / "p" / "stilo.toml").write_text("")
    path = home / "p" / "docs" / "~" / "references" / "plain" / "~" / "references" / "x.texl"
    assert resolve_file(str(path)) == home / "p" / "references" / "x.texl"
    (home / "p" / "references" / "own" / "stilo.toml").write_text("")
    path = home / "p" / "docs" / "~" / "references" / "own" / "~" / "references" / "x.texl"
    assert resolve_file(str(path)) == home / "p" / "references" / "own" / "references" / "x.texl"


def test_a_library_importing_itself_through_home_ends(home, capsys):
    main(["init", str(home / "p")])
    loop = '<% texl.import "~/references/loop/index.texl" ~> (d -> d) %>'
    (home / "p" / "references" / "loop").mkdir()
    (home / "p" / "references" / "loop" / "index.texl").write_text(loop + "\n<% x = 1 %>\n")
    (home / "p" / "a.texl").write_text(loop + "\ndone\n")
    assert main(["render", str(home / "p" / "a.texl")]) == 0
    assert "done" in capsys.readouterr().out


def test_a_document_through_home_is_the_real_file(home, capsys):
    (home / "p" / "references").mkdir(parents=True)
    (home / "p" / "stilo.toml").write_text("")
    (home / "p" / "references" / "x.texl").write_text("x")
    doc = home / "p" / "docs" / "a.texl"
    doc.parent.mkdir()
    doc.write_text('<% texl.import "~/references/x.texl" ~> (d -> d.uri) %>\n')
    assert main(["render", str(doc)]) == 0
    assert (home / "p" / "references" / "x.texl").as_uri() in capsys.readouterr().out
