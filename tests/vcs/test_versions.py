"""Versions on git: `Repository`, `stilo changes`, `stilo clone`, `stilo
remote` and the server extension `changes` (DECISIONS.md S33)."""

import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from stilo.cli import main
from stilo.server import create_app
from stilo.vcs import (GitFailed, InvalidInput, NoRemote, NotARepository, NotFound, NothingToCommit, Repository,
                       SyncConflict, changes_extension, hide_credentials)

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


@pytest.fixture(autouse=True)
def identity(monkeypatch, tmp_path):
    """Git's author, and no global settings of the machine."""
    for key, value in {"GIT_AUTHOR_NAME": "Ada", "GIT_AUTHOR_EMAIL": "ada@example.com",
                       "GIT_COMMITTER_NAME": "Ada", "GIT_COMMITTER_EMAIL": "ada@example.com",
                       "GIT_CONFIG_GLOBAL": str(tmp_path / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1"}.items():
        monkeypatch.setenv(key, value)
    (tmp_path / "gitconfig").write_text("[init]\n\tdefaultBranch = main\n")


def git(folder, *args):
    return subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def remote(tmp_path):
    """A bare repository with one commit on main: doc.texl."""
    seed = tmp_path / "seed"
    seed.mkdir()
    git(seed, "init", "-q", "-b", "main")
    (seed / "doc.texl").write_text("line 1\nline 2\nline 3\n")
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "First")
    bare = tmp_path / "remote.git"
    git(tmp_path, "clone", "-q", "--bare", str(seed), str(bare))
    return bare


@pytest.fixture
def mine(remote, tmp_path):
    return Repository.clone(str(remote), tmp_path / "mine")


@pytest.fixture
def theirs(remote, tmp_path):
    return Repository.clone(str(remote), tmp_path / "theirs")


def test_clone_sets_up_the_copy(mine):
    assert (mine.folder / "doc.texl").is_file()
    assert ".trash/" in (mine.folder / ".git" / "info" / "exclude").read_text()
    assert "conflict-marker-size=15" in (mine.folder / ".git" / "info" / "attributes").read_text()
    status = mine.status()
    assert status["branch"] == "main"
    assert (status["changed"], status["ahead"], status["behind"], status["merging"]) == ([], 0, 0, False)


def test_commit_and_list(mine):
    (mine.folder / "doc.texl").write_text("changed\n")
    (mine.folder / "new.texl").write_text("new\n")
    (mine.folder / ".trash").mkdir()
    (mine.folder / ".trash" / "old.texl").write_text("deleted earlier")
    assert mine.changed() == [{"path": "doc.texl", "change": "modified"}, {"path": "new.texl", "change": "added"}]
    with pytest.raises(InvalidInput):
        mine.commit("  ")
    done = mine.commit("Change the text")
    assert done["message"] == "Change the text"
    assert mine.changed() == []
    assert mine.ahead() == 1
    with pytest.raises(NothingToCommit):
        mine.commit("Again")
    assert [c["message"] for c in mine.log()] == ["Change the text", "First"]
    assert [c["synced"] for c in mine.log()] == [False, True]
    assert mine.commit_changes(done["commit"]) == [{"path": "doc.texl", "change": "modified"},
                                                   {"path": "new.texl", "change": "added"}]


def test_sync_sends_and_takes(mine, theirs):
    (mine.folder / "a.texl").write_text("a\n")
    assert mine.sync("Add a")["committed"]["message"] == "Add a"
    (theirs.folder / "b.texl").write_text("b\n")
    done = theirs.sync("Add b")
    assert done["merged"] and done["updated"]
    assert (theirs.folder / "a.texl").read_text() == "a\n"
    assert mine.sync() == {"committed": None, "merged": False, "updated": True}
    assert (mine.folder / "b.texl").is_file()
    history = mine.history()
    assert history["local"]["commits"] == []
    assert {c["message"] for c in history["synced"]["commits"]} == {"Add a", "Add b", "First"}
    assert all(c["here"] for c in history["synced"]["commits"])


def test_sync_needs_a_message_for_changes(mine):
    (mine.folder / "a.texl").write_text("a\n")
    with pytest.raises(InvalidInput):
        mine.sync()


def conflict(mine, theirs):
    (theirs.folder / "doc.texl").write_text("line 1\ntheirs\nline 3\n")
    theirs.sync("Theirs")
    (mine.folder / "doc.texl").write_text("line 1\nmine\nline 3\n")
    with pytest.raises(SyncConflict) as stopped:
        mine.sync("Mine")
    assert stopped.value.files == ["doc.texl"]


def test_a_conflict_resolved_by_choices(mine, theirs):
    conflict(mine, theirs)
    assert mine.merging()
    [found] = mine.conflicts()
    assert found["kind"] == "hunks"
    hunk = [s for s in found["segments"] if "mine" in s][0]
    assert (hunk["mine"], hunk["base"], hunk["theirs"]) == ("mine\n", "line 2\n", "theirs\n")
    with pytest.raises(SyncConflict):
        mine.continue_sync()
    mine.resolve("doc.texl", choices=["both"])
    assert mine.conflicted() == []
    done = mine.continue_sync()
    assert done["merged"]
    assert (mine.folder / "doc.texl").read_text() == "line 1\nmine\ntheirs\nline 3\n"
    theirs.sync()
    assert (theirs.folder / "doc.texl").read_text() == "line 1\nmine\ntheirs\nline 3\n"


def test_a_conflict_resolved_by_side_and_aborted(mine, theirs):
    conflict(mine, theirs)
    mine.resolve(str(mine.folder / "doc.texl"), side="theirs")
    assert (mine.folder / "doc.texl").read_text() == "line 1\ntheirs\nline 3\n"
    mine.abort_sync()
    assert not mine.merging()
    assert (mine.folder / "doc.texl").read_text() == "line 1\nmine\nline 3\n"


def test_restore(mine):
    first = mine.log()[0]["commit"]
    (mine.folder / "doc.texl").write_text("second\n")
    mine.commit("Second")
    (mine.folder / "doc.texl").write_text("unsaved idea\n")
    mine.restore("doc.texl")
    assert (mine.folder / "doc.texl").read_text() == "second\n"
    mine.restore("doc.texl", first)
    assert (mine.folder / "doc.texl").read_text() == "line 1\nline 2\nline 3\n"
    with pytest.raises(NotFound):
        mine.restore("nothing.texl")
    with pytest.raises(InvalidInput):
        mine.restore("../outside.texl")


def test_diff(mine, theirs):
    (mine.folder / "doc.texl").write_text("line 1\nchanged\nline 3\n")
    (mine.folder / "new.texl").write_text("new\n")
    text = mine.diff()
    assert "-line 2\n+changed" in text and "+new" in text
    assert "new.texl" not in mine.diff([str(mine.folder / "doc.texl")])
    (theirs.folder / "doc.texl").write_text("remote\n")
    theirs.sync("Remote")
    mine.fetch()
    assert "+remote" in mine.diff(remote=True)


def test_without_a_remote(tmp_path):
    folder = tmp_path / "alone"
    folder.mkdir()
    git(folder, "init", "-q")
    repository = Repository(folder)
    (folder / "a.texl").write_text("a")
    repository.commit("A")
    assert repository.history()["local"]["commits"][0]["message"] == "A"
    with pytest.raises(NoRemote):
        repository.sync()
    remote = tmp_path / "new.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    repository.set_remote(str(remote))
    assert repository.sync() == {"committed": None, "merged": False, "updated": False}
    assert repository.ahead() == 0
    with pytest.raises(NotARepository):
        Repository.around(tmp_path)


# -- the command line ---------------------------------------------------------------

def test_the_commands(mine, theirs, tmp_path, capsys, monkeypatch):
    folder = str(mine.folder)
    assert main(["changes", "--dir", folder]) == 0
    assert "nothing changed" in capsys.readouterr().out
    (mine.folder / "doc.texl").write_text("line 1\nmine\nline 3\n")
    assert main(["changes", "--dir", folder, "list"]) == 0
    assert "modified  doc.texl" in capsys.readouterr().out
    assert main(["changes", "--dir", folder, "diff"]) == 0
    assert "+mine" in capsys.readouterr().out
    assert main(["changes", "--dir", folder, "commit", "-m", "Mine"]) == 0
    assert main(["changes", "--dir", folder, "log"]) == 0
    assert "Mine  (not synced)" in capsys.readouterr().out
    (theirs.folder / "doc.texl").write_text("line 1\ntheirs\nline 3\n")
    theirs.sync("Theirs")
    capsys.readouterr()
    assert main(["changes", "--dir", folder, "sync"]) == 1
    err = capsys.readouterr().err
    assert "conflict  doc.texl" in err and "--keep mine|theirs" in err
    monkeypatch.chdir(mine.folder)
    assert main(["changes", "resolve", "doc.texl", "--keep", "mine"]) == 0
    assert "no conflicts left" in capsys.readouterr().out
    assert main(["changes", "sync", "--continue"]) == 0
    assert main(["changes", "restore", "doc.texl", "--from", "nothing"]) == 1
    assert "Not a commit" in capsys.readouterr().err


def test_clone_and_remote_commands(remote, tmp_path, capsys):
    assert main(["clone", str(remote), str(tmp_path / "copy")]) == 0
    assert (tmp_path / "copy" / "doc.texl").is_file()
    assert main(["remote", "--dir", str(tmp_path / "copy")]) == 0
    assert capsys.readouterr().out.strip().endswith(str(remote))
    assert main(["remote", "--dir", str(tmp_path / "copy"), "set", "https://example.com/x.git"]) == 0
    assert Repository(tmp_path / "copy").remote_url() == "https://example.com/x.git"
    assert main(["changes", "--dir", str(tmp_path)]) == 1
    assert "not under version control" in capsys.readouterr().err


@pytest.mark.parametrize("text, shown", [
    ("https://ada:s3cret@example.com/x.git", "https://example.com/x.git"),
    ("https://s3cret@example.com/x.git", "https://example.com/x.git"),
    ("https://ada:s3@cret@example.com:8443/x.git", "https://example.com:8443/x.git"),
    ("ssh://git:s3cret@example.com/x.git", "ssh://git@example.com/x.git"),
    ("ssh://git@example.com/x.git", "ssh://git@example.com/x.git"),
    ("git@example.com:ada/x.git", "git@example.com:ada/x.git"),
    ("https://example.com/@ada/x.git", "https://example.com/@ada/x.git"),
    ("fatal: 'https://ada:s3cret@a.com/x' and https://b:s3cret@b.com/y failed",
     "fatal: 'https://a.com/x' and https://b.com/y failed"),
])
def test_hide_credentials(text, shown):
    assert hide_credentials(text) == shown


def test_credentials_in_an_address_are_not_shown(remote, tmp_path, monkeypatch, capsys):
    url = "https://ada:s3cret@example.com/x.git"
    # git gets the address as given, and finds the local repository there
    git(tmp_path, "config", "--file", str(tmp_path / "gitconfig"), f"url.{remote}.insteadOf", url)
    monkeypatch.chdir(tmp_path)
    assert main(["clone", url]) == 0
    assert "cloned https://example.com/x.git into" in capsys.readouterr().out
    copy = tmp_path / "x"
    assert git(copy, "config", "remote.origin.url").strip() == url  # kept, so that sync works
    other = "https://ada:s3cret@example.invalid/y.git"
    assert main(["remote", "--dir", str(copy), "set", other]) == 0
    assert main(["remote", "--dir", str(copy)]) == 0
    out = capsys.readouterr().out
    assert "s3cret" not in out and out.count("https://example.invalid/y.git") == 2
    assert Repository(copy).status()["remote"] == "https://example.invalid/y.git"
    assert str(GitFailed(f"git fetch: unable to access '{other}'")).endswith("'https://example.invalid/y.git'")


# -- the server extension -----------------------------------------------------------

def test_the_server_extension(mine, theirs):
    client = TestClient(create_app(mine.folder, extensions=[changes_extension(mine.folder)]))
    info = client.get("/_api/info").json()
    assert {"id": "changes", "version": "1.0",
            "capabilities": ["commit", "sync", "history", "conflicts", "restore"]} in info["extensions"]
    client.put("/_api/files/doc.texl", content="line 1\nmine\nline 3\n",
               headers={"If-Match": client.get("/_api/files/doc.texl").headers["etag"]})
    status = client.get("/_api/x/changes/status").json()
    assert status["changed"] == [{"path": "doc.texl", "change": "modified"}]
    assert client.post("/_api/x/changes/commit", json={"message": ""}).status_code == 400
    assert client.post("/_api/x/changes/commit", json={"message": "Mine"}).json()["message"] == "Mine"
    history = client.get("/_api/x/changes/history?fetch=1").json()
    assert [c["message"] for c in history["local"]["commits"]] == ["Mine"]
    assert history["fetched"] is True
    commit = history["local"]["commits"][0]["commit"]
    assert client.get(f"/_api/x/changes/commits/{commit}").json()["changes"] == [
        {"path": "doc.texl", "change": "modified"}]
    (theirs.folder / "doc.texl").write_text("line 1\ntheirs\nline 3\n")
    theirs.sync("Theirs")
    stopped = client.post("/_api/x/changes/sync", json={})
    assert stopped.status_code == 409 and stopped.json()["conflicts"] == ["doc.texl"]
    [found] = client.get("/_api/x/changes/conflicts").json()["conflicts"]
    assert found["path"] == "doc.texl"
    assert client.post("/_api/x/changes/resolve", json={"path": "doc.texl", "choices": ["theirs"]}).json()["resolved"]
    assert client.post("/_api/x/changes/sync/continue").json()["merged"]
    assert client.post("/_api/x/changes/restore", json={"path": "doc.texl", "from": "zzz"}).status_code == 400


def test_serve_turns_versions_on_in_a_repository(mine, tmp_path):
    from stilo.cli.commands import builtin_extensions
    assert [e.id for e in builtin_extensions(mine.folder)] == ["changes"]
    assert builtin_extensions(tmp_path) == []


def test_a_folder_that_does_not_exist_is_named(tmp_path, capsys, monkeypatch):
    assert main(["changes", "--dir", str(tmp_path / "gone")]) == 1
    assert f"{tmp_path / 'gone'}: no such folder" in capsys.readouterr().err
    (tmp_path / "file.txt").write_text("")
    assert main(["changes", "--dir", str(tmp_path / "file.txt")]) == 1
    assert "no such folder" in capsys.readouterr().err
    # A missing git is still called that
    monkeypatch.setenv("PATH", str(tmp_path))
    assert main(["changes", "--dir", str(tmp_path)]) == 1
    assert "git is not installed" in capsys.readouterr().err
