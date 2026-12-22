"""Two packages with the same name and tag, from different owners (S51)."""

from pathlib import Path

import pytest

from stilo.cli import main


@pytest.mark.parametrize("listed, imported", [
    ('steel = "bob/steel@r1"', "steel"),            # a release made with Stilo 0.13
    ('"bob/steel" = "r1"', "bob/steel"),
])
def test_a_reference_reads_its_own_reference_not_a_namesake(tmp_path, monkeypatch, capsys, static_server,
                                                            put_release, listed, imported):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.delenv("STILO_FORGE", raising=False)
    forge = tmp_path / "forge"
    put_release(forge, "alice/steel@r1", {"stilo.toml": "", "index.texl": '<% who = "alice" %>'})
    put_release(forge, "bob/steel@r1", {"stilo.toml": "", "index.texl": '<% who = "bob" %>'})
    put_release(forge, "bob/lib@r1", {
        "stilo.toml": f"[references]\n{listed}\n",
        "index.texl": f'<% texl.import "{imported}" ~> (s -> bind "who" s.data.who) %>'})
    package = tmp_path / "p"
    assert main(["init", str(package)]) == 0
    url = static_server(forge)
    for ref in ("alice/steel@r1", "bob/lib@r1"):
        assert main(["refs", "--package", str(package), "--forge", url, "add", ref]) == 0
    for name, who in (("bob/lib", "bob"), ("alice/steel", "alice")):
        (package / "d.texl").write_text(f'<% texl.import "{name}" ~> (s -> s.data.who) %>')
        capsys.readouterr()
        assert main(["render", "--strict", str(package / "d.texl")]) == 0
        assert capsys.readouterr().out == who
