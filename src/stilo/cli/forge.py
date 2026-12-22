"""The packages forge (docs/forge-protocol.md; S37, S49, S50): a web server,
with the credentials git's credential helper keeps for it (`Forge`), or a
plain folder (`FolderForge`); and which one a package uses (`choose_forge`).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import time
import tomllib
import urllib.error
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

import tomlkit

from stilo.server.home import MANIFEST
from stilo.server.refs import TAG

FORGE_ENV = "STILO_FORGE"
TIMEOUT = 120  # seconds, for one request
LOCK_WAIT = 10  # seconds, for another release into the same folder
INDEX = "index.json"  # the list of releases in a folder

NO_FORGE = ("no packages forge set: set the package's with stilo forge set <address or folder>, "
            f"or give one with --forge or ${FORGE_ENV}")


class ForgeError(Exception):
    """A request the forge refused, or that did not reach it, in words for
    the user; `status` is the HTTP status (0 if none came)."""

    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


class NotJson(ForgeError):
    """An answer that is not the protocol's."""


# -- credentials, through git -------------------------------------------------

def _credential_input(url: str, extra: dict[str, str] = ()) -> str:
    parts = urlsplit(url)
    fields = {"protocol": parts.scheme, "host": parts.netloc, **dict(extra)}
    return "".join(f"{key}={value}\n" for key, value in fields.items()) + "\n"


def _git_credential(action: str, url: str, extra: dict[str, str] = ()) -> str | None:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "SSH_ASKPASS": ""}
    try:
        done = subprocess.run(["git", "credential", action], input=_credential_input(url, extra),
                              capture_output=True, text=True, env=env, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def stored_credentials(url: str) -> tuple[str, str] | None:
    """The user name and password git's credential helper keeps for the
    forge at `url`, or None; never asks."""
    out = _git_credential("fill", url)
    if not out:
        return None
    fields = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    if "username" in fields and "password" in fields:
        return fields["username"], fields["password"]
    return None


def store_credentials(url: str, user: str, password: str) -> None:
    _git_credential("approve", url, {"username": user, "password": password})


def forget_credentials(url: str) -> None:
    credentials = stored_credentials(url)
    extra = {"username": credentials[0], "password": credentials[1]} if credentials else {}
    _git_credential("reject", url, extra)


def credential_helper() -> str | None:
    """The credential helper git is set to use, or None (then nothing is
    kept)."""
    try:
        done = subprocess.run(["git", "config", "--get-all", "credential.helper"],
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    helpers = [line for line in done.stdout.splitlines() if line.strip()]
    return helpers[-1] if helpers else None


# -- which forge -----------------------------------------------------------------

def is_web(address: str) -> bool:
    return urlsplit(address).scheme.lower() in ("http", "https") and "://" in address


def check_address(address: str) -> str:
    """`address`, a web address or a folder, without a `/` at its end.
    Raises `ForgeError` if it is neither, or holds credentials."""
    if not address.strip():
        raise ForgeError(NO_FORGE)
    if "://" not in address:
        return address
    parts = urlsplit(address)
    if parts.username is not None or parts.password is not None:
        raise ForgeError("a forge's address holds no user name or password: "
                         "leave them out, and log in with stilo login")
    if parts.scheme.lower() == "file":
        return address
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise ForgeError(f"{address}: a forge is a web address (https://…) or a folder")
    return address.rstrip("/")


def read_forge(manifest: str) -> str | None:
    """The forge a manifest names, `forge` in its table `[package]`."""
    try:
        package = tomllib.loads(manifest).get("package")
    except tomllib.TOMLDecodeError:
        return None
    forge = package.get("forge") if isinstance(package, dict) else None
    return forge if isinstance(forge, str) and forge.strip() else None


def write_forge(manifest: str, address: str) -> str:
    """`manifest` with its forge made `address`, the rest left as it is.
    Raises `ForgeError` if the manifest cannot be read."""
    try:
        document = tomlkit.parse(manifest)
    except tomlkit.exceptions.TOMLKitError as e:
        raise ForgeError(f"{MANIFEST} is not valid TOML: {e}") from None
    if "package" not in document:
        document["package"] = tomlkit.table()
    if not isinstance(document["package"], dict):
        raise ForgeError(f"package in {MANIFEST} is not a table")
    if "forge" not in document["package"]:
        # First in the table: at its end, tomlkit would write it after the
        # comments there, which are about the next table
        header = re.search(r"^[ \t]*\[[ \t]*package[ \t]*\][^\n]*\n", manifest, re.MULTILINE)
        if header:
            text = f"{manifest[:header.end()]}forge = {tomlkit.string(address).as_string()}\n{manifest[header.end():]}"
            if read_forge(text) == address:
                return text
    document["package"]["forge"] = address
    return tomlkit.dumps(document)


def folder_path(address: str, base: Path | None = None) -> Path:
    """The folder `address` stands for, a relative path from `base` (the
    current folder by default)."""
    if "://" in address:
        parts = urlsplit(address)
        host = f"//{parts.netloc}" if parts.netloc not in ("", "localhost") else ""
        return Path(urllib.request.url2pathname(host + parts.path))
    return ((base or Path.cwd()) / Path(address).expanduser()).resolve()


def choose_forge(given: str | None, home: Path | None) -> tuple[str, str]:
    """The forge to use and where it comes from: `given` (`--forge`), else
    the `stilo.toml` of the package at `home`, else `$STILO_FORGE`; there is
    no default (S50). A folder is given as its full path. Raises
    `ForgeError`."""
    named = None
    if not given and home is not None:
        try:
            named = read_forge((home / MANIFEST).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            pass
    for address, source, base in ((given, "--forge", None), (named, MANIFEST, home),
                                  (os.environ.get(FORGE_ENV), f"${FORGE_ENV}", None)):
        if address:
            address = check_address(address)
            return (address if is_web(address) else str(folder_path(address, base))), source
    raise ForgeError(NO_FORGE)


def open_forge(address: str) -> Forge | FolderForge:
    """The forge at `address`, a web address or a folder."""
    address = check_address(address)
    return Forge(address) if is_web(address) else FolderForge(folder_path(address))


def latest_tag(releases: list[dict], package: str) -> str:
    """The tag of the newest of `releases`, a forge's list, newest first.
    Raises `ForgeError` if there is none, or the list cannot tell."""
    if not releases:
        raise ForgeError(f"{package}: no release on the forge", 404)
    if len(releases) > 1 and not all(release.get("date") for release in releases):
        tags = ", ".join(release["tag"] for release in releases)
        raise ForgeError(f"{package}: the forge does not say which release is the latest: "
                         f"give a tag, {package}@<tag> ({tags})")
    return releases[0]["tag"]


def _valid_releases(answer: object) -> list[dict] | None:
    """The releases in a forge's answer, those that can be read; None if it
    is not a list of releases."""
    found = answer.get("releases") if isinstance(answer, dict) else None
    if not isinstance(found, list):
        return None
    return [r for r in found if isinstance(r, dict) and isinstance(r.get("tag"), str) and TAG.match(r["tag"])]


# -- a forge on the web ------------------------------------------------------------

def _origin(url: str) -> tuple:
    parts = urlsplit(url)
    return parts.scheme.lower(), parts.hostname, parts.port or {"http": 80, "https": 443}.get(parts.scheme.lower())


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follows redirects as urllib does, but gives the credentials only to
    the server they are for: urllib sends them on to any other."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and _origin(new.full_url) != _origin(req.full_url):
            new.remove_header("Authorization")
        return new


_opener = urllib.request.build_opener(_Redirects)


@dataclass
class Forge:
    """The forge at `url`, with the credentials git keeps for it (or
    those given)."""

    url: str
    credentials: tuple[str, str] | None = None
    use_stored: bool = True

    def _headers(self) -> dict[str, str]:
        credentials = self.credentials or (stored_credentials(self.url) if self.use_stored else None)
        if not credentials:
            return {}
        token = base64.b64encode(f"{credentials[0]}:{credentials[1]}".encode()).decode()
        return {"Authorization": f"Basic {token}"}

    def request(self, method: str, path: str, body: bytes | None = None,
                headers: dict[str, str] | None = None) -> tuple[int, bytes]:
        request = urllib.request.Request(f"{self.url}{path}", data=body, method=method,
                                         headers={**self._headers(), **(headers or {})})
        try:
            with _opener.open(request, timeout=TIMEOUT) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as e:
            raise ForgeError(self._refusal(e), e.code) from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise ForgeError(f"{self.url}: {getattr(e, 'reason', e)}") from None

    def _refusal(self, error: urllib.error.HTTPError) -> str:
        try:
            message = json.loads(error.read() or b"{}").get("error")
        except (ValueError, AttributeError):
            message = None
        message = message or error.reason
        if error.code == 401:
            return f"{self.url}: {message}: log in with stilo login {self.url}"
        return f"{self.url}: {error.code} {message}"

    def json(self, method: str, path: str, body: bytes | None = None,
             headers: dict[str, str] | None = None) -> dict:
        _, data = self.request(method, path, body, headers)
        try:
            answer = json.loads(data or b"{}")
        except ValueError:
            answer = None
        if not isinstance(answer, dict):
            raise NotJson(f"{self.url}{path}: the answer is not JSON")
        return answer

    # -- the protocol --------------------------------------------------------

    def whoami(self) -> str:
        return self.json("GET", "/whoami").get("user", "")

    @staticmethod
    def release_path(owner: str, name: str, tag: str = "") -> str:
        path = f"/packages/{quote(owner, safe='')}/{quote(name, safe='')}/releases"
        return f"{path}/{quote(tag, safe='')}" if tag else path

    def send_release(self, owner: str, name: str, tag: str, content: bytes) -> dict:
        return self.json("PUT", self.release_path(owner, name, tag), content, {
            "Content-Type": "application/zip",
            "X-Content-SHA256": hashlib.sha256(content).hexdigest(),
        })

    def get_release(self, owner: str, name: str, tag: str) -> bytes:
        return self.request("GET", self.release_path(owner, name, tag))[1]

    def releases(self, owner: str, name: str) -> list[dict]:
        """The releases of a package, newest first. A static web server that
        offers a folder forge has no such answer: there, the list is the
        folder's `index.json`."""
        path = self.release_path(owner, name)
        try:
            found = _valid_releases(self.json("GET", path))
            refused = NotJson(f"{self.url}{path}: the answer is not a list of releases")
        except ForgeError as e:
            if not isinstance(e, NotJson) and e.status not in (403, 404, 405):
                raise
            found, refused = None, e
        if found is None:
            try:
                found = _valid_releases(self.json("GET", f"{path}/{INDEX}"))
            except ForgeError:
                pass
        if found is None:
            raise refused
        return found


# -- a forge in a folder -------------------------------------------------------------

_WINDOWS_NAMES = {"con", "prn", "aux", "nul", *(f"{n}{i}" for n in ("com", "lpt") for i in range(1, 10))}


@dataclass
class FolderForge:
    """A folder as a forge (S49), laid out as the protocol's addresses, so
    that any static web server can offer it: a release is the file
    `packages/<owner>/<name>/releases/<tag>`, and `index.json` beside it
    lists the package's releases."""

    path: Path

    def _releases_folder(self, *names: str) -> Path:
        """The folder of a package's releases, checked to be in the forge."""
        if not self.path.is_dir():
            raise ForgeError(f"{self.path}: no such folder: a forge in a folder needs it to be there "
                             "(make it first, or connect its drive)")
        for name in names:  # they come checked (parse_ref_id): what a folder adds
            if name.endswith(".") or name.split(".")[0].lower() in _WINDOWS_NAMES:
                raise ForgeError(f"{name}: not every computer can have a file of this name: choose another")
        root = self.path.resolve()
        folder = root.joinpath("packages", *names, "releases")
        if any(part in ("", ".", "..") or "/" in part or "\\" in part for part in names) \
                or not folder.resolve().is_relative_to(root):
            raise ForgeError(f"{folder}: outside the forge")
        return folder

    @staticmethod
    def _tags(folder: Path) -> list[str]:
        """The tags in a folder of releases, as their files are named."""
        try:
            return sorted(p.name for p in folder.iterdir()
                          if TAG.match(p.name) and p.name.lower() != INDEX and p.is_file())
        except FileNotFoundError:
            return []
        except OSError as e:
            raise ForgeError(f"{folder}: {e.strerror or e}") from None

    @staticmethod
    def _index(folder: Path) -> list[dict]:
        try:
            return _valid_releases(json.loads((folder / INDEX).read_text(encoding="utf-8"))) or []
        except (OSError, ValueError):
            return []

    def releases(self, owner: str, name: str) -> list[dict]:
        """The releases there are, newest first; after them those the list
        lost (two computers wrote it at once), without a date."""
        folder = self._releases_folder(owner, name)
        tags = self._tags(folder)
        if not tags:
            raise ForgeError(f"{self.path}: no release of {owner}/{name}", 404)
        listed = [release for release in self._index(folder) if release["tag"] in tags]
        known = {release["tag"] for release in listed}
        return listed + [{"tag": tag} for tag in tags if tag not in known]

    def get_release(self, owner: str, name: str, tag: str) -> bytes:
        folder = self._releases_folder(owner, name)
        if tag not in self._tags(folder):  # exactly so, where case does not count
            raise ForgeError(f"{self.path}: no release {owner}/{name}@{tag}", 404)
        try:
            return (folder / tag).read_bytes()
        except OSError as e:
            raise ForgeError(f"{folder / tag}: {e.strerror or e}") from None

    def send_release(self, owner: str, name: str, tag: str, content: bytes) -> dict:
        folder = self._releases_folder(owner, name)
        self._releases_folder(owner, name, tag)  # the tag as a file's name
        if tag.lower() == INDEX:
            raise ForgeError(f"{tag}: the name of the forge's list of releases: choose another tag")
        temporary = folder / f".{secrets.token_hex(8)}.tmp"
        warning = None
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if tag.lower() in (other.lower() for other in self._tags(folder)):
                raise ForgeError(f"{owner}/{name}@{tag} exists already", 409)
            with open(temporary, "xb") as file:
                file.write(content)
                file.flush()
                os.fsync(file.fileno())
            self._place(temporary, folder / tag)
            try:
                with self._lock(folder):
                    self._add_to_index(folder, tag, hashlib.sha256(content).hexdigest())
            except (OSError, ForgeError) as e:
                warning = f"the forge's list of releases was not updated: {e}"
        except FileExistsError:
            raise ForgeError(f"{owner}/{name}@{tag} exists already", 409) from None
        except OSError as e:
            raise ForgeError(f"{folder}: {e.strerror or e}") from None
        finally:
            temporary.unlink(missing_ok=True)
        return {"id": f"{owner}/{name}@{tag}", "url": str(folder / tag), "warning": warning}

    def _place(self, temporary: Path, target: Path) -> None:
        """Gives a written file its name, only if nothing has it: a hard
        link, which the file system refuses if the name exists; where it has
        no links, a look and a rename, one Stilo at a time."""
        try:
            os.link(temporary, target)
            return
        except FileExistsError:
            raise
        except (OSError, NotImplementedError, AttributeError):
            pass
        with self._lock(target.parent):
            if os.path.lexists(target):
                raise FileExistsError(target)
            os.replace(temporary, target)

    @contextmanager
    def _lock(self, folder: Path):
        """Holds the folder's `.lock`, a file that only one can make."""
        lock = folder / ".lock"
        until = time.monotonic() + LOCK_WAIT
        while True:
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                break
            except FileExistsError:
                if time.monotonic() > until:
                    raise ForgeError(f"another release is being written: if none is, delete {lock}") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            lock.unlink(missing_ok=True)

    def _add_to_index(self, folder: Path, tag: str, sha256: str) -> None:
        """Puts a new release first in `index.json`, and those the list
        lacks last, without a date: files' own dates change when a folder is
        synchronised."""
        listed = [release for release in self._index(folder) if release["tag"] != tag]
        known = {tag, *(release["tag"] for release in listed)}
        date = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        lost = [{"tag": t, "sha256": hashlib.sha256((folder / t).read_bytes()).hexdigest()}
                for t in self._tags(folder) if t not in known]
        text = json.dumps({"releases": [{"tag": tag, "sha256": sha256, "date": date}, *listed, *lost]}, indent=2)
        temporary = folder / f".{secrets.token_hex(8)}.tmp"
        try:
            temporary.write_text(text + "\n", encoding="utf-8")
            os.replace(temporary, folder / INDEX)
        finally:
            temporary.unlink(missing_ok=True)
