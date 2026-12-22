"""`stilo refs` and references found by their name in `stilo render` (DECISIONS.md S32, S51)."""

import zipfile
from pathlib import Path

import pytest

from stilo.cli import main
from stilo.cli.package import library_file, library_id
from stilo.server import pack_package
from stilo.server.refs import read_list


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A user's home directory, in the temporary folder, with a package `p`."""
    user = tmp_path / "home"
    user.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: user))
    monkeypatch.delenv("STILO_FORGE", raising=False)
    assert main(["init", str(user / "p")]) == 0
    return user


@pytest.fixture
def releases(tmp_path, static_server):
    """A folder of releases: steel@A (lists units@1), steel@B, units@1, units@2."""
    folder = tmp_path / "releases"
    folder.mkdir()
    base = static_server(folder)

    def release(name, tag, files):
        source = tmp_path / "sources" / f"{name}@{tag}"
        for path, text in files.items():
            (source / path).parent.mkdir(parents=True, exist_ok=True)
            (source / path).write_text(text)
        (folder / f"{name}@{tag}.texlz").write_bytes(pack_package(source))

    release("units", "1", {"stilo.toml": "", "index.texl": "<% mm = 1 %>"})
    release("units", "2", {"stilo.toml": "", "index.texl": "<% mm = 2 %>"})
    release("steel", "A", {
        "stilo.toml": f'[references]\nunits = "{base}/units@1.texlz"\n',
        "index.texl": '<% texl.import "units" ~> (u -> bind "units" u.data) %><% fy = 355 * units.mm %>',
    })
    release("steel", "B", {"stilo.toml": "", "index.texl": "<% fy = 460 %>"})
    return Releases(folder, base)


class Releases:
    """The releases, by their URLs on a web server, or as files."""

    def __init__(self, folder, base):
        self.folder, self.base = folder, base

    def url(self, name):
        return f"{self.base}/{name}.texlz"

    def file(self, name):
        return (self.folder / f"{name}.texlz").as_uri()


def refs(home, *args):
    return main(["refs", "--package", str(home / "p"), *args])


def listed(home):
    return {name: str(ref) for name, ref in read_list((home / "p" / "stilo.toml").read_text()).items()}


def installed(home):
    folder = home / "p" / "references"
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file())


LIBRARY = library_file().removeprefix("references/")
HOST = "127.0.0.1"


def render(home, capsys, text):
    doc = home / "p" / "docs" / "a.texl"
    doc.parent.mkdir(exist_ok=True)
    doc.write_text(text)
    capsys.readouterr()
    status = main(["render", "--strict", str(doc)])
    return status, capsys.readouterr().out


def test_add_installs_a_reference_and_its_own(home, releases, capsys):
    assert refs(home, "add", releases.url("steel@A")) == 0
    assert f"import it as {HOST}/steel/…" in capsys.readouterr().out
    assert listed(home) == {"onlabs/stilo": str(library_id()), f"{HOST}/steel": releases.url("steel@A")}
    assert installed(home) == sorted([LIBRARY, f"{HOST}/steel@A.texlz", f"{HOST}/units@1.texlz"])
    assert render(home, capsys, f'<% texl.import "{HOST}/steel" ~> (s -> s.data.fy) %>') == (0, "355")


def test_adding_another_tag_replaces_it_and_deletes_what_nothing_uses(home, releases, capsys):
    refs(home, "add", releases.url("steel@A"))
    assert refs(home, "add", releases.url("steel@B")) == 0
    assert f"changed {HOST}/steel from" in capsys.readouterr().out
    assert installed(home) == sorted([LIBRARY, f"{HOST}/steel@B.texlz"])
    assert refs(home, "add", releases.url("steel@B")) == 0
    assert "is already" in capsys.readouterr().out


def test_what_another_reference_uses_stays(home, releases, capsys):
    refs(home, "add", releases.url("steel@A"))
    refs(home, "add", releases.url("units@1"))
    refs(home, "add", releases.url("units@2"))
    assert f"{HOST}/units@1.texlz" in installed(home)  # steel's
    assert refs(home, "remove", f"{HOST}/units") == 0
    assert installed(home) == sorted([LIBRARY, f"{HOST}/steel@A.texlz", f"{HOST}/units@1.texlz"])


def test_a_failed_change_changes_nothing(home, releases, capsys):
    refs(home, "add", releases.url("steel@A"))
    manifest, files = (home / "p/stilo.toml").read_text(), installed(home)
    assert refs(home, "add", releases.url("steel@C")) == 1
    (releases.folder / "units@1.texlz").rename(releases.folder / "gone")
    (home / "p/references" / HOST / "units@1.texlz").unlink()
    assert refs(home, "add", releases.url("steel@A")) == 1  # its own reference is not there
    assert (home / "p/stilo.toml").read_text() == manifest
    assert set(installed(home)) == set(files) - {f"{HOST}/units@1.texlz"}


def test_remove(home, releases, capsys):
    refs(home, "add", releases.url("steel@A"))
    assert refs(home, "remove", f"{HOST}/steel") == 0
    assert list(listed(home)) == ["onlabs/stilo"]
    assert installed(home) == [LIBRARY]
    assert not (home / "p/references" / HOST).exists()
    assert refs(home, "remove", "kci/steel") == 1
    assert "lists no reference kci/steel" in capsys.readouterr().err


def test_install_fetches_what_is_missing_or_damaged(home, releases, capsys):
    refs(home, "add", releases.url("steel@A"))
    files = installed(home)
    (home / "p/references" / files[0]).unlink()
    (home / "p/references" / files[1]).write_bytes(b"damaged")
    (home / "p/references" / files[2]).unlink()
    capsys.readouterr()
    assert refs(home, "install") == 0
    assert capsys.readouterr().out.count("installed references/") == 3
    assert installed(home) == files
    assert refs(home, "install") == 0
    assert "every reference is installed" in capsys.readouterr().out


def test_list(home, releases, capsys):
    refs(home, "add", releases.url("steel@A"))
    (home / "p/references" / HOST / "steel@A.texlz").unlink()
    capsys.readouterr()
    assert refs(home) == 0
    out = capsys.readouterr().out
    assert f"onlabs/stilo  {library_id()}  {library_file()}\n" in out
    assert f"references/{HOST}/steel@A.texlz  (not installed: stilo refs install)" in out


def test_refusals(home, tmp_path, capsys):
    assert refs(home, "add", "kci/steel@A") == 1
    assert "no packages forge set" in capsys.readouterr().err
    assert refs(home, "add", "nonsense") == 1
    assert "a reference id is" in capsys.readouterr().err
    assert refs(home, "add", "ftp://x.org/steel@A.texlz") == 1
    assert "only https://, http:// and file://" in capsys.readouterr().err
    (tmp_path / "bad@1.texlz").write_bytes(b"not a zip")
    assert refs(home, "add", (tmp_path / "bad@1.texlz").as_uri()) == 1
    assert "not a packed package" in capsys.readouterr().err
    assert main(["refs", "--package", str(tmp_path)]) == 1
    assert "not in a package" in capsys.readouterr().err


def test_the_library_needs_no_forge(home, capsys):
    assert refs(home, "remove", "onlabs/stilo") == 0
    assert installed(home) == []
    assert refs(home, "add", "onlabs/stilo") == 0
    assert (listed(home), installed(home)) == ({"onlabs/stilo": str(library_id())}, [LIBRARY])


# -- where a reference's own references come from ----------------------------------

def test_two_releases_with_one_name_are_refused(home, releases, tmp_path, capsys):
    other = tmp_path / "other"
    other.mkdir()
    (other / "steel@B.texlz").write_bytes((releases.folder / "units@1.texlz").read_bytes())
    assert refs(home, "add", releases.file("steel@B")) == 0
    # A change of the package's own entry is no clash: the file is replaced
    assert refs(home, "add", (other / "steel@B.texlz").as_uri()) == 0
    assert (home / "p/references/file/steel@B.texlz").read_bytes() == (other / "steel@B.texlz").read_bytes()


def forged(home, put_release, static_server, *, named=None):
    """A forge `a` with kci/lib@1, which lists kci/steel 1 and, if given,
    the forge `named`; and a forge `b`; each has its own kci/steel@1."""
    a, b = home / "a", home / "b"
    named = static_server(b) if named == "b" else named
    package = f'[package]\nforge = "{named}"\n' if named else ""
    put_release(a, "kci/lib@1", {"stilo.toml": f'{package}[references]\n"kci/steel" = "1"\n',
                                 "index.texl": '<% texl.import "kci/steel" ~> (s -> s.text) %>'})
    put_release(a, "kci/steel@1", {"stilo.toml": "", "index.texl": "from a"})
    put_release(home / "b_", "kci/steel@1", {"stilo.toml": "", "index.texl": "from a"})
    (b / "packages/kci/steel/releases").mkdir(parents=True, exist_ok=True)
    source = home / "b_source"
    source.mkdir()
    (source / "stilo.toml").write_text("")
    (source / "index.texl").write_text("from b")
    (b / "packages/kci/steel/releases/1").write_bytes(pack_package(source))
    return a, b


def test_from_the_forge_the_reference_names_if_on_the_web(home, put_release, static_server, capsys):
    a, _ = forged(home, put_release, static_server, named="b")
    assert refs(home, "--forge", str(a), "add", "kci/lib@1") == 0
    assert render(home, capsys, '<% texl.import "kci/lib" ~> (l -> l.text) %>') == (0, "from b")
    # The same name on the package's own forge is another release
    assert refs(home, "--forge", str(a), "add", "kci/steel@1") == 1
    assert "two different releases have this name" in capsys.readouterr().err
    assert "kci/steel" not in listed(home)


def test_a_folder_a_reference_names_is_not_opened(home, put_release, static_server, capsys):
    a, _ = forged(home, put_release, static_server, named=str(home / "b"))
    assert refs(home, "--forge", str(a), "add", "kci/lib@1") == 0
    assert render(home, capsys, '<% texl.import "kci/lib" ~> (l -> l.text) %>') == (0, "from a")


def test_a_file_a_reference_lists_is_not_opened_but_can_be_added(home, releases, tmp_path, capsys):
    source = tmp_path / "lib"
    source.mkdir()
    (source / "stilo.toml").write_text(f'[references]\n"file/units" = "{releases.file("units@1")}"\n')
    (tmp_path / "lib@1.texlz").write_bytes(pack_package(source))
    lib = (tmp_path / "lib@1.texlz").as_uri()
    assert refs(home, "add", lib) == 1
    assert "add it yourself with stilo refs add file://" in capsys.readouterr().err
    copy = tmp_path / "mine"
    copy.mkdir()
    (copy / "units@1.texlz").write_bytes((releases.folder / "units@1.texlz").read_bytes())
    assert refs(home, "add", (copy / "units@1.texlz").as_uri()) == 0
    assert refs(home, "add", lib) == 0
    assert installed(home) == sorted([LIBRARY, "file/lib@1.texlz", "file/units@1.texlz"])


# -- packages made with Stilo 0.13 -------------------------------------------------

@pytest.fixture
def old_package(home, put_release):
    """`p` as Stilo 0.13 made it, with its files; and its forge."""
    forge = home / "forge"
    put_release(forge, "kci/units@1", {"stilo.toml": "", "index.texl": "<% mm = 1 %>"})
    put_release(forge, "kci/steel@A", {
        "stilo.toml": '[references]\nunits = "kci/units@1"\n',
        "index.texl": '<% texl.import "units" ~> (u -> bind "units" u.data) %><% fy = 355 * units.mm %>'})
    (home / "p/references/onlabs").rename(home / "moved")
    (home / "p/stilo.toml").write_text(
        '# mine\n[references]\nstilo = "onlabs/stilo@0.13.0"\nacciaio = "kci/steel@A"  # as agreed\n')
    for name in ("stilo@0.13.0", "acciaio@A", "units@1", "by-hand@1"):
        (home / f"p/references/{name}.texlz").write_bytes(b"what 0.13 installed")
    return forge


OLD_IMPORT = '<% texl.import "stilo/index.texl" ~> (l -> "") %><% texl.import "acciaio" ~> (s -> s.data.fy) %>'


def test_an_old_package_is_installed_in_the_new_place(home, old_package, capsys):
    manifest = (home / "p/stilo.toml").read_text()
    assert render(home, capsys, OLD_IMPORT)[0] == 1
    assert refs(home, "--forge", str(old_package), "install") == 0
    assert installed(home) == sorted(["by-hand@1.texlz", "kci/steel@A.texlz", "kci/units@1.texlz",
                                      "onlabs/stilo@0.13.0.texlz"])
    assert (home / "p/stilo.toml").read_text() == manifest
    assert render(home, capsys, OLD_IMPORT) == (0, "355")
    new = OLD_IMPORT.replace("acciaio", "kci/steel").replace("stilo/index", "onlabs/stilo/index")
    assert render(home, capsys, new) == (0, "355")


def test_an_old_file_stays_until_nothing_needs_it(home, old_package, capsys):
    assert refs(home, "install") == 1  # no forge: nothing changes
    assert "units@1.texlz" in installed(home) and "onlabs/stilo@0.13.0.texlz" not in installed(home)
    (home / "p/index.texl").write_text('<% texl.import "~/references/units@1.texlz/index.texl" ~> (u -> u) %>')
    assert refs(home, "--forge", str(old_package), "install") == 0
    assert "units@1.texlz" in installed(home) and "acciaio@A.texlz" not in installed(home)


def test_add_and_remove_in_an_old_list(home, old_package, put_release, capsys):
    put_release(old_package, "kci/steel@B", {"stilo.toml": "", "index.texl": "<% fy = 460 %>"})
    assert refs(home, "--forge", str(old_package), "install") == 0
    assert refs(home, "--forge", str(old_package), "add", "kci/steel@B") == 0
    assert 'acciaio = "kci/steel@B"  # as agreed' in (home / "p/stilo.toml").read_text()
    assert installed(home) == sorted(["by-hand@1.texlz", "kci/steel@B.texlz", "onlabs/stilo@0.13.0.texlz"])
    assert refs(home, "remove", "acciaio") == 0
    assert refs(home, "remove", "onlabs/stilo") == 0
    assert installed(home) == ["by-hand@1.texlz"]


def test_a_broken_manifest_is_refused_and_kept(home, releases, capsys):
    manifest = home / "p" / "stilo.toml"
    manifest.write_text("[references\n")
    assert refs(home, "add", releases.url("steel@B")) == 1
    assert "not valid TOML" in capsys.readouterr().err
    assert manifest.read_text() == "[references\n"
    assert installed(home) == [LIBRARY]


def test_a_release_of_an_older_stilo_is_refused(home, tmp_path, capsys):
    with zipfile.ZipFile(tmp_path / "old@1.texlz", "w") as archive:
        archive.writestr("package.texl", "")
    assert refs(home, "add", (tmp_path / "old@1.texlz").as_uri()) == 1
    assert "no stilo.toml at its root, but a package.texl: an older Stilo made it" in capsys.readouterr().err
