"""`stilo refs` and references found by their name in `stilo render` (DECISIONS.md S32)."""

import functools
import http.server
import threading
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
def releases(tmp_path):
    """A folder of releases: steel@A (lists units@1), steel@B, units@1."""
    folder = tmp_path / "releases"
    folder.mkdir()

    def release(name, tag, files):
        source = tmp_path / "sources" / f"{name}@{tag}"
        for path, text in files.items():
            (source / path).parent.mkdir(parents=True, exist_ok=True)
            (source / path).write_text(text)
        (folder / f"{name}@{tag}.texlz").write_bytes(pack_package(source))

    release("units", "1", {"stilo.toml": "", "index.texl": "<% mm = 1 %>"})
    release("steel", "A", {
        "stilo.toml": f'[references]\nunits = "{(folder / "units@1.texlz").as_uri()}"\n',
        "index.texl": '<% texl.import "units" ~> (u -> bind "units" u.data) %><% fy = 355 * units.mm %>',
    })
    release("steel", "B", {"stilo.toml": "", "index.texl": "<% fy = 460 %>"})
    return folder


def refs(home, *args):
    return main(["refs", "--package", str(home / "p"), *args])


def listed(home):
    return {name: str(ref) for name, ref in read_list((home / "p" / "stilo.toml").read_text()).items()}


def installed(home):
    return sorted(path.name for path in (home / "p" / "references").iterdir())


def test_add_installs_a_reference_and_its_own(home, releases, capsys):
    assert refs(home, "add", (releases / "steel@A.texlz").as_uri()) == 0
    assert listed(home) == {"stilo": str(library_id()), "steel": (releases / "steel@A.texlz").as_uri()}
    assert installed(home) == sorted([Path(library_file()).name, "steel@A.texlz", "units@1.texlz"])
    doc = home / "p" / "docs" / "a.texl"
    doc.parent.mkdir()
    doc.write_text('<% texl.import "steel" ~> (s -> s.data.fy) %>\n')
    capsys.readouterr()
    assert main(["render", "--strict", str(doc)]) == 0
    assert capsys.readouterr().out.strip() == "355"


def test_changing_a_tag_deletes_what_nothing_uses(home, releases, capsys):
    refs(home, "add", (releases / "steel@A.texlz").as_uri())
    assert refs(home, "add", (releases / "steel@B.texlz").as_uri()) == 0
    out = capsys.readouterr().out
    assert "changed steel from" in out
    assert installed(home) == sorted([Path(library_file()).name, "steel@B.texlz"])


def test_remove(home, releases, capsys):
    refs(home, "add", (releases / "steel@A.texlz").as_uri())
    assert refs(home, "remove", "steel") == 0
    assert "steel" not in listed(home)
    assert installed(home) == [Path(library_file()).name]
    assert refs(home, "remove", "steel") == 1
    assert "lists no reference steel" in capsys.readouterr().err


def test_install_fetches_what_is_missing(home, releases, capsys):
    refs(home, "add", (releases / "steel@A.texlz").as_uri(), "--as", "acciaio")
    for name in installed(home):
        (home / "p" / "references" / name).unlink()
    capsys.readouterr()
    assert refs(home, "install") == 0
    assert installed(home) == sorted([Path(library_file()).name, "acciaio@A.texlz", "units@1.texlz"])
    assert refs(home, "install") == 0
    assert "every reference is installed" in capsys.readouterr().out


def test_list(home, releases, capsys):
    refs(home, "add", (releases / "steel@A.texlz").as_uri())
    (home / "p" / "references" / "steel@A.texlz").unlink()
    capsys.readouterr()
    assert refs(home) == 0
    out = capsys.readouterr().out
    assert f"stilo  {library_id()}  {library_file()}\n" in out
    assert "references/steel@A.texlz  (not installed: stilo refs install)" in out


def test_refusals(home, tmp_path, capsys):
    assert refs(home, "add", "kci/steel@A") == 1
    assert "no packages forge set" in capsys.readouterr().err
    assert refs(home, "add", "nonsense") == 1
    assert "a reference id is" in capsys.readouterr().err
    assert refs(home, "--forge", "http://127.0.0.1:9", "add", "kci/steel-lib@A") == 1
    assert "choose one with --as" in capsys.readouterr().err
    (tmp_path / "bad@1.texlz").write_bytes(b"not a zip")
    assert refs(home, "add", (tmp_path / "bad@1.texlz").as_uri()) == 1
    assert "not a packed package" in capsys.readouterr().err
    assert main(["refs", "--package", str(tmp_path)]) == 1
    assert "not in a package" in capsys.readouterr().err


def test_add_from_a_forge(home, releases, capsys):
    """A forge serves a release at /packages/<owner>/<name>/releases/<tag>
    (docs/forge-protocol.md)."""
    forge = releases.parent / "forge"
    (forge / "packages" / "kci" / "steel" / "releases").mkdir(parents=True)
    (forge / "packages" / "kci" / "steel" / "releases" / "B").write_bytes((releases / "steel@B.texlz").read_bytes())
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(forge))
    handler.log_message = lambda *args: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}"
        assert refs(home, "--forge", url, "add", "kci/steel@B") == 0
        assert listed(home)["steel"] == "kci/steel@B"
        assert refs(home, "--forge", url, "add", "kci/steel@C") == 1
        assert "404" in capsys.readouterr().err
    finally:
        server.shutdown()


def test_a_broken_manifest_is_refused_and_kept(home, releases, capsys):
    manifest = home / "p" / "stilo.toml"
    manifest.write_text("[references\n")
    assert refs(home, "add", (releases / "steel@B.texlz").as_uri()) == 1
    assert "not valid TOML" in capsys.readouterr().err
    assert manifest.read_text() == "[references\n"
    assert installed(home) == [Path(library_file()).name]


def test_a_release_of_an_older_stilo_is_refused(home, tmp_path, capsys):
    with zipfile.ZipFile(tmp_path / "old@1.texlz", "w") as archive:
        archive.writestr("package.texl", "")
    assert refs(home, "add", (tmp_path / "old@1.texlz").as_uri()) == 1
    assert "no stilo.toml at its root, but a package.texl: an older Stilo made it" in capsys.readouterr().err
