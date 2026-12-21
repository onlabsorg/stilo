"""`stilo serve report.texlz`: editing a packed package (S35)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from stilo.cli import main
from stilo.cli.package import library_file
from stilo.server import PackedStorage, pack_package


@pytest.fixture
def home(tmp_path, monkeypatch):
    user = tmp_path / "home"
    user.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: user))
    return user


@pytest.fixture
def served(monkeypatch):
    """What `stilo serve` runs: the app, kept instead of being served."""
    apps = []
    monkeypatch.setattr("stilo.cli.commands.run_server", lambda app, host, port: apps.append(app))
    return apps


def test_a_packed_package_is_served_with_the_library_it_lists(home, served, capsys):
    assert main(["init", str(home / "p")]) == 0
    (home / "p/report.texl").write_text('<% texl.import "stilo/index.texl" ~> (s -> "ok") %>')
    assert main(["build", str(home / "p"), "--format", "texlz"]) == 0
    file = home / "p.texlz"
    assert main(["serve", str(file)]) == 0
    assert f"editing {file}" in capsys.readouterr().out
    storage = served[0].state.storage
    assert isinstance(storage, PackedStorage)
    assert not storage.folder.exists()  # closed when the server stopped


def test_the_library_and_neighbour_references_are_brought_in(home, monkeypatch):
    kept = []
    monkeypatch.setattr("stilo.cli.commands.run_server",
                        lambda app, host, port: kept.append(TestClient(app).get(
                            "/_api/files/" + library_file()).status_code)
                        or kept.append(TestClient(app).get(
                            "/_api/files/references/units@1.texlz/index.texl").status_code))
    assert main(["init", str(home / "p")]) == 0
    units = home / "units"
    units.mkdir()
    (units / "stilo.toml").write_text("")
    (units / "index.texl").write_text("<% mm = 1 %>")
    (home / "p/references/units@1.texlz").write_bytes(pack_package(units))
    manifest = home / "p/stilo.toml"
    manifest.write_text(manifest.read_text().replace("{stilo:", '{units: "acme/units@1", stilo:'))
    assert main(["build", str(home / "p"), "-o", str(home / "p/report.texlz"), "--format", "texlz"]) == 0
    assert main(["serve", str(home / "p/report.texlz")]) == 0
    assert kept == [200, 200]


def test_a_file_that_is_not_a_packed_package_is_refused(home, served, capsys):
    (home / "x.texlz").write_bytes(b"nope")
    assert main(["serve", str(home / "x.texlz")]) == 1
    assert "not a zip file" in capsys.readouterr().err
    assert served == []


def test_references_not_found_are_named(home, served, capsys, monkeypatch):
    monkeypatch.delenv("STILO_FORGE", raising=False)
    assert main(["init", str(home / "p")]) == 0
    manifest = home / "p/stilo.toml"
    manifest.write_text(manifest.read_text().replace("[references]", '[references]\nsteel = "acme/steel@A"'))
    assert main(["build", str(home / "p"), "-o", str(home / "elsewhere.texlz"), "--format", "texlz"]) == 0
    assert main(["serve", str(home / "elsewhere.texlz")]) == 0
    assert "references not found, their imports fail: steel" in capsys.readouterr().err
