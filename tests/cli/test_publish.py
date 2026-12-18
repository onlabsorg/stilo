"""`stilo release`, `stilo publish`, `stilo login` (S37, S40), against a
small fake packages forge (docs/forge-protocol.md). git's configuration,
home and credentials are the test's own: the user's are never read."""

import base64
import hashlib
import io
import json
import subprocess
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

import pytest

from stilo.cli import main
from stilo.cli.forge import stored_credentials
from stilo.server import pack_package

USERS = {"ada": "secret-token"}


class FakeForge(BaseHTTPRequestHandler):
    """The forge protocol, in memory: releases, sites, whoami."""

    releases: dict = {}
    sites: dict = {}

    def log_message(self, *args):
        pass

    def _user(self):
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return None
        user, _, password = base64.b64decode(header[6:]).decode().partition(":")
        return user if USERS.get(user) == password else None

    def _answer(self, status, body=None, raw=None):
        data = raw if raw is not None else json.dumps(body or {}).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _parts(self):
        return [unquote(part) for part in self.path.strip("/").split("/")]

    def do_GET(self):
        parts = self._parts()
        if parts == ["whoami"]:
            user = self._user()
            return self._answer(200, {"user": user}) if user else self._answer(401, {"error": "who are you?"})
        if len(parts) == 5 and parts[0] == "packages" and parts[3] == "releases":
            release = self.releases.get(tuple(parts[1:3] + parts[4:]))
            return self._answer(200, raw=release) if release else self._answer(404, {"error": "no such release"})
        if len(parts) == 4 and parts[0] == "packages" and parts[3] == "releases":
            found = [{"tag": key[2], "sha256": hashlib.sha256(data).hexdigest(), "date": "2026-12-18T00:00:00Z"}
                     for key, data in self.releases.items() if list(key[:2]) == parts[1:3]]
            return self._answer(200, {"releases": found}) if found else self._answer(404, {"error": "none"})
        self._answer(404, {"error": "unknown"})

    def do_PUT(self):
        parts = self._parts()
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if not self._user():
            return self._answer(401, {"error": "who are you?"})
        if len(parts) == 5 and parts[0] == "packages" and parts[3] == "releases":
            key = tuple(parts[1:3] + parts[4:])
            if key in self.releases:
                return self._answer(409, {"error": "that release exists"})
            if hashlib.sha256(body).hexdigest() != self.headers.get("X-Content-SHA256"):
                return self._answer(400, {"error": "wrong sha256"})
            self.releases[key] = body
            return self._answer(201, {"id": f"{key[0]}/{key[1]}@{key[2]}",
                                      "sha256": hashlib.sha256(body).hexdigest()})
        if len(parts) == 3 and parts[0] == "sites":
            self.sites[tuple(parts[1:])] = body
            return self._answer(200, {"url": f"https://sites.example/{parts[1]}/{parts[2]}/"})
        self._answer(404, {"error": "unknown"})


@pytest.fixture
def forge(monkeypatch):
    FakeForge.releases, FakeForge.sites = {}, {}
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeForge)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setenv("STILO_FORGE", url)
    yield url
    server.shutdown()


@pytest.fixture
def home(tmp_path, monkeypatch):
    """git and the user's home folder, the test's own, with a credential
    store in a file and an identity for commits."""
    user = tmp_path / "home"
    user.mkdir()
    config = tmp_path / "gitconfig"
    config.write_text(f"[credential]\n\thelper = store --file {tmp_path / 'credentials'}\n"
                      "[user]\n\tname = Ada\n\temail = ada@example.com\n[init]\n\tdefaultBranch = main\n")
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: user))
    return user


def git(folder, *args):
    return subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True, check=True).stdout


def login(monkeypatch, forge, user="ada", token="secret-token"):
    monkeypatch.setattr("builtins.input", lambda prompt: user)
    monkeypatch.setattr("getpass.getpass", lambda prompt: token)
    return main(["login", forge])


@pytest.fixture
def package(home):
    folder = home / "steel"
    assert main(["init", str(folder)]) == 0
    (folder / "index.texl").write_text("<!--{ aaaa : markdown }-->\n# Steel\n")
    return folder


# -- login -----------------------------------------------------------------------

def test_login_checks_and_keeps_the_credentials_with_git(home, forge, monkeypatch, capsys):
    assert login(monkeypatch, forge, token="wrong") == 1
    assert "refused them" in capsys.readouterr().err
    assert stored_credentials(forge) is None
    assert login(monkeypatch, forge) == 0
    assert f"logged in to {forge} as ada" in capsys.readouterr().out
    assert stored_credentials(forge) == ("ada", "secret-token")
    assert main(["login", forge, "--forget"]) == 0
    assert stored_credentials(forge) is None


def test_login_without_a_credential_helper_says_how_to_set_one(home, forge, monkeypatch, capsys, tmp_path):
    (tmp_path / "gitconfig").write_text("")
    assert login(monkeypatch, forge) == 1
    assert "set a credential helper" in capsys.readouterr().err


# -- release ---------------------------------------------------------------------

def test_a_release_is_sent_without_its_references(home, forge, package, monkeypatch, capsys):
    login(monkeypatch, forge)
    assert main(["release", "kci/steel@revA", "--package", str(package)]) == 0
    out = capsys.readouterr().out
    sent = FakeForge.releases[("kci", "steel", "revA")]
    assert f"sha256 {hashlib.sha256(sent).hexdigest()}" in out
    names = zipfile.ZipFile(io.BytesIO(sent)).namelist()
    assert names == ["index.texl", "package.texl"]
    assert sent == pack_package(package, exclude=list((package / "references").iterdir()))


def test_a_release_never_changes(home, forge, package, monkeypatch, capsys):
    login(monkeypatch, forge)
    assert main(["release", "kci/steel@revA", "--package", str(package)]) == 0
    assert main(["release", "kci/steel@revA", "--package", str(package)]) == 1
    assert "a release never changes" in capsys.readouterr().err


def test_without_login_the_forge_asks_who_you_are(home, forge, package, capsys):
    assert main(["release", "kci/steel@revA", "--package", str(package)]) == 1
    assert f"stilo login {forge}" in capsys.readouterr().err


def test_a_released_package_is_found_by_stilo_refs(home, forge, package, monkeypatch):
    login(monkeypatch, forge)
    assert main(["release", "kci/steel@revA", "--package", str(package)]) == 0
    assert main(["init", str(home / "beam")]) == 0
    assert main(["refs", "--package", str(home / "beam"), "add", "kci/steel@revA"]) == 0
    assert (home / "beam/references/steel@revA.texlz").read_bytes() == FakeForge.releases[("kci", "steel", "revA")]


def test_in_git_the_package_must_be_committed_and_the_commit_is_tagged(home, forge, package, monkeypatch, capsys):
    login(monkeypatch, forge)
    git(package, "init", "-q")
    assert main(["release", "kci/steel@revA", "--package", str(package)]) == 1
    assert "not committed" in capsys.readouterr().err
    assert FakeForge.releases == {}
    git(package, "add", "-A")
    git(package, "commit", "-qm", "First")
    assert main(["release", "kci/steel@revA", "--package", str(package)]) == 0
    assert git(package, "tag").split() == ["steel@revA"]
    assert git(package, "rev-parse", "steel@revA") == git(package, "rev-parse", "HEAD")


def test_ids_that_are_not_releases_are_refused(home, forge, package, capsys):
    assert main(["release", "https://x.org/steel@A.texlz", "--package", str(package)]) == 1
    assert main(["release", "steel", "--package", str(package)]) == 1
    assert main(["release", "kci/steel@A", "--package", str(home)]) == 1
    assert "not a package" in capsys.readouterr().err


# -- publish ---------------------------------------------------------------------

def test_a_site_is_published_on_the_forge(home, forge, package, monkeypatch, capsys):
    login(monkeypatch, forge)
    assert main(["publish", str(package), "--site", "kci/steel"]) == 0
    assert "published 2 pages at https://sites.example/kci/steel/" in capsys.readouterr().out
    names = zipfile.ZipFile(io.BytesIO(FakeForge.sites[("kci", "steel")])).namelist()
    assert "index.html" in names and "_stilo/style.css" in names


def test_a_site_is_pushed_to_a_branch_of_the_remote(home, package, capsys, tmp_path):
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(package, "init", "-q")
    git(package, "add", "-A")
    git(package, "commit", "-qm", "First")
    git(package, "remote", "add", "origin", str(remote))
    status = git(package, "status", "--porcelain")
    assert main(["publish", str(package), "--branch", "pages"]) == 0
    files = git(remote, "ls-tree", "-r", "--name-only", "pages").split()
    assert "index.html" in files and "package.html" in files
    assert git(package, "status", "--porcelain") == status  # the working copy is untouched
    first = git(remote, "rev-parse", "pages")
    assert main(["publish", str(package), "--branch", "pages"]) == 0
    assert git(remote, "rev-parse", "pages^") == first  # on top of what the branch had


def test_publish_strictly_publishes_nothing_with_errors(home, forge, package, monkeypatch, capsys):
    login(monkeypatch, forge)
    (package / "bad.texl").write_text('<% 1 + "a" %>')
    assert main(["publish", str(package), "--site", "kci/steel", "--strict"]) == 1
    assert FakeForge.sites == {}
