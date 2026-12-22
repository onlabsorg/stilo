"""A folder as a packages forge, and `stilo forge` (S49, S50)."""

import json
import os
import subprocess
import threading
from pathlib import Path

import pytest

import stilo.cli.forge as forge_module
from stilo.cli import main
from stilo.cli.forge import FolderForge, ForgeError, choose_forge, latest_tag
from stilo.server import pack_package


@pytest.fixture
def home(tmp_path, monkeypatch):
    user = tmp_path / "home"
    user.mkdir()
    config = tmp_path / "gitconfig"
    config.write_text("[user]\n\tname = Ada\n\temail = ada@example.com\n[init]\n\tdefaultBranch = main\n")
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("STILO_FORGE", raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: user))
    return user


@pytest.fixture
def forge(home):
    (home / "forge").mkdir()
    return FolderForge(home / "forge")


def releases_folder(forge, package="kci/steel"):
    return forge.path / "packages" / package / "releases"


def package(folder, text):
    assert main(["init", str(folder)]) == 0
    (folder / "index.texl").write_text(text)
    return folder


def test_the_full_cycle_with_no_server(home, forge, monkeypatch, capsys, static_server):
    """init, forge set, commit, release, refs add in a second package, a new
    release, render."""
    steel = package(home / "steel", "<% fy = 355 %>")
    git = lambda *args: subprocess.run(["git", *args], cwd=steel, check=True, capture_output=True)  # noqa: E731
    git("init", "-q")
    monkeypatch.chdir(steel)
    assert main(["changes", "commit", "-m", "First"]) == 0
    assert main(["forge", "set", "../forge"]) == 0
    assert 'forge = "../forge"' in (steel / "stilo.toml").read_text()
    assert main(["release", "kci/steel@r1"]) == 1  # stilo.toml changed
    assert main(["changes", "commit", "-m", "The forge"]) == 0
    assert main(["release", "kci/steel@r1"]) == 0
    assert (releases_folder(forge) / "r1").is_file()

    beam = package(home / "beam", '<% texl.import "kci/steel" ~> (s -> s.data.fy) %>')
    monkeypatch.chdir(beam)
    assert main(["forge", "set", str(forge.path)]) == 0
    assert main(["refs", "add", "kci/steel"]) == 0
    assert main(["refs"]) == 0
    capsys.readouterr()
    assert main(["render", "--strict", "index.texl"]) == 0
    assert capsys.readouterr().out == "355"

    monkeypatch.chdir(steel)
    (steel / "index.texl").write_text("<% fy = 460 %>")
    assert main(["changes", "commit", "-m", "S460"]) == 0
    assert main(["release", "kci/steel@r2"]) == 0
    monkeypatch.chdir(beam)
    assert main(["refs", "add", "kci/steel"]) == 0
    assert '"kci/steel" = "r2"' in (beam / "stilo.toml").read_text()
    assert [p.name for p in (beam / "references/kci").iterdir()] == ["steel@r2.texlz"]
    capsys.readouterr()
    assert main(["render", "--strict", "index.texl"]) == 0
    assert capsys.readouterr().out == "460"

    # A chosen version, and the same folder offered by a static web server
    assert main(["refs", "--forge", static_server(forge.path), "add", "kci/steel@r1"]) == 0
    assert main(["refs", "--forge", static_server(forge.path), "add", "kci/steel"]) == 0
    assert '"kci/steel" = "r2"' in (beam / "stilo.toml").read_text()


def test_a_release_is_never_written_over(forge):
    forge.send_release("kci", "steel", "r1", b"one")
    for tag in ("r1", "R1"):  # a folder may ignore case
        with pytest.raises(ForgeError) as e:
            forge.send_release("kci", "steel", tag, b"two")
        assert e.value.status == 409
    assert forge.get_release("kci", "steel", "r1") == b"one"
    with pytest.raises(ForgeError, match="no release"):
        forge.get_release("kci", "steel", "R1")
    assert sorted(p.name for p in releases_folder(forge).iterdir()) == ["index.json", "r1"]


@pytest.mark.parametrize("links", [True, False])
def test_of_two_at_once_one_wins(forge, monkeypatch, links):
    if not links:  # as on FAT, or some network drives
        def no_links(*args, **kwargs):
            raise OSError(95, "Operation not supported")
        monkeypatch.setattr(forge_module.os, "link", no_links)
    monkeypatch.setattr(FolderForge, "_tags", staticmethod(  # none sees the others' release beforehand
        lambda folder, real=FolderForge._tags: [] if threading.current_thread().name.startswith("r-") else real(folder)))
    done, refused = [], []
    start = threading.Barrier(8)

    def release(n):
        start.wait()
        try:
            forge.send_release("kci", "steel", "r1", str(n).encode())
            done.append(n)
        except ForgeError as e:
            refused.append(e.status)

    threads = [threading.Thread(target=release, args=(n,), name=f"r-{n}") for n in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(done) == 1 and refused == [409] * 7
    assert forge.get_release("kci", "steel", "r1") == str(done[0]).encode()
    assert sorted(p.name for p in releases_folder(forge).iterdir()) == ["index.json", "r1"]


def test_a_lock_left_behind_is_named(forge, monkeypatch):
    monkeypatch.setattr(forge_module, "LOCK_WAIT", 0)
    releases_folder(forge).mkdir(parents=True)
    (releases_folder(forge) / ".lock").touch()
    answer = forge.send_release("kci", "steel", "r1", b"one")  # made: only the list waits
    assert ".lock" in answer["warning"]
    assert forge.get_release("kci", "steel", "r1") == b"one"


def test_the_list_is_newest_first_whatever_the_files_dates(forge):
    for tag in ("r2", "r10", "r1"):
        forge.send_release("kci", "steel", tag, tag.encode())
    os.utime(releases_folder(forge) / "r2", (2e9, 2e9))
    listed = forge.releases("kci", "steel")
    assert [r["tag"] for r in listed] == ["r1", "r10", "r2"]
    assert latest_tag(listed, "kci/steel") == "r1"
    assert set(listed[0]) == {"tag", "sha256", "date"}


def test_a_release_the_list_lost_is_not_guessed_about(forge):
    forge.send_release("kci", "steel", "r1", b"one")
    lost = json.loads((releases_folder(forge) / "index.json").read_text())
    forge.send_release("kci", "steel", "r2", b"two")
    (releases_folder(forge) / "index.json").write_text(json.dumps(lost))
    with pytest.raises(ForgeError, match="does not say which release is the latest: give a tag"):
        latest_tag(forge.releases("kci", "steel"), "kci/steel")
    forge.send_release("kci", "steel", "r3", b"three")
    assert [r["tag"] for r in forge.releases("kci", "steel")] == ["r3", "r1", "r2"]
    # A damaged list is no list
    (releases_folder(forge) / "index.json").write_text("{")
    assert len(forge.releases("kci", "steel")) == 3


def test_nothing_lands_outside_the_folder(home, forge, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (forge.path / "packages").mkdir()
    (forge.path / "packages/evil").symlink_to(outside)
    for owner, name, tag in (("evil", "steel", "r1"), ("..", "steel", "r1"), ("a", "..", "r1"),
                             ("a", "b/../../..", "r1"), ("a", "b", "../r1"), ("a", "b", "index.json"),
                             ("a", "b", "INDEX.JSON"), ("a", "b", "r1."), ("con", "b", "r1"), ("a", "b", "nul.x")):
        with pytest.raises(ForgeError):
            forge.send_release(owner, name, tag, b"x")
    assert list(outside.iterdir()) == []
    assert not any(p.is_file() for p in tmp_path.rglob("*") if p.name in ("r1", "x"))


def test_a_missing_folder_is_not_made(home, capsys):
    steel = package(home / "steel", "x")
    assert main(["release", "kci/steel@r1", "--package", str(steel), "--forge", str(home / "drive")]) == 1
    assert "no such folder" in capsys.readouterr().err
    assert main(["forge", "--package", str(steel), "set", str(home / "drive")]) == 1
    assert not (home / "drive").exists()


def test_the_order_of_the_forges(home, forge, monkeypatch, capsys):
    steel = package(home / "steel", "x")
    monkeypatch.chdir(steel)
    with pytest.raises(ForgeError, match="stilo forge set"):
        choose_forge(None, steel)
    for command in (["release", "a/b@1"], ["refs", "add", "a/b@1"], ["refs", "add", "a/b"], ["login"], ["forge"]):
        assert main(command) == 1
        assert "stilo forge set" in capsys.readouterr().err
    monkeypatch.setenv("STILO_FORGE", "https://env.example/")
    assert choose_forge(None, steel) == ("https://env.example", "$STILO_FORGE")
    assert main(["forge", "set", "https://set.example/f/"]) == 0
    capsys.readouterr()
    assert main(["forge"]) == 0
    assert capsys.readouterr().out == "https://set.example/f (from stilo.toml)\n"
    assert choose_forge(str(forge.path), steel) == (str(forge.path), "--forge")
    (steel / "stilo.toml").write_text(f'[package]\nforge = "{forge.path.as_uri()}"\n')
    assert choose_forge(None, steel) == (str(forge.path), "stilo.toml")


def test_forge_set_keeps_the_manifest_and_says_what_a_folder_means(home, forge, monkeypatch, capsys):
    (home / "p/sub").mkdir(parents=True)
    (home / "p/stilo.toml").write_text('# mine\n[package]\nname = "p"  # its name\n\n[other]\nx = 1\n')
    monkeypatch.chdir(home / "p/sub")
    assert main(["forge", "set", "../../forge"]) == 0  # from here, but written from the package's folder
    out = capsys.readouterr().out
    assert "only for who has it at the same place" in out and "every release" in out
    assert (home / "p/stilo.toml").read_text() == (
        '# mine\n[package]\nforge = "../forge"\nname = "p"  # its name\n\n[other]\nx = 1\n')
    assert choose_forge(None, home / "p")[0] == str(forge.path)
    assert main(["forge", "set", "https://forge.example"]) == 0
    assert (home / "p/stilo.toml").read_text().startswith('# mine\n[package]\nforge = "https://forge.example"\nname')
    (home / "p/inside").mkdir()
    assert main(["forge", "set", str(home / "p/inside")]) == 1
    assert "outside the package" in capsys.readouterr().err


@pytest.mark.parametrize("address, problem", [
    ("https://ada:secret@forge.example", "no user name or password"),
    ("https://ada@forge.example", "no user name or password"),
    ("ftp://forge.example", "a web address"),
])
def test_addresses_refused(home, monkeypatch, capsys, address, problem):
    steel = package(home / "steel", "x")
    monkeypatch.chdir(steel)
    for command in (["forge", "set", address], ["refs", "--forge", address, "add", "a/b@1"], ["login", address]):
        assert main(command) == 1
        err = capsys.readouterr().err
        assert problem in err and "secret" not in err


def test_login_to_a_folder_is_not_needed(forge, capsys):
    assert main(["login", str(forge.path)]) == 0
    assert "no login is needed" in capsys.readouterr().out


def test_a_static_server_without_the_list(home, forge, static_server, capsys):
    steel = package(home / "steel", "x")
    releases_folder(forge).mkdir(parents=True)
    (releases_folder(forge) / "r1").write_bytes(pack_package(steel))
    beam = package(home / "beam", "x")
    url = static_server(forge.path)
    assert main(["refs", "--package", str(beam), "--forge", url, "add", "kci/steel"]) == 1
    assert "the answer is not JSON" in capsys.readouterr().err
    assert main(["refs", "--package", str(beam), "--forge", url, "add", "kci/none"]) == 1
    assert "404" in capsys.readouterr().err
    assert main(["refs", "--package", str(beam), "--forge", url, "add", "kci/steel@r1"]) == 0
