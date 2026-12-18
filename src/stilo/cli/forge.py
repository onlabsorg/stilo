"""A client of a packages forge (docs/forge-protocol.md; S37): credentials
kept by git's credential helper, and the requests of the protocol.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import quote, urlsplit

FORGE_ENV = "STILO_FORGE"
TIMEOUT = 120  # seconds, for one request


class ForgeError(Exception):
    """A request the forge refused, or that did not reach it, in words for
    the user; `status` is the HTTP status (0 if none came)."""

    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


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


# -- the forge -----------------------------------------------------------------

def forge_url(given: str | None) -> str:
    """The forge: `given`, or `$STILO_FORGE`. Raises `ForgeError`."""
    url = given or os.environ.get(FORGE_ENV)
    if not url:
        raise ForgeError(f"no packages forge set: use --forge <url> or set ${FORGE_ENV}")
    return url.rstrip("/")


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
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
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
            return json.loads(data or b"{}")
        except ValueError:
            raise ForgeError(f"{self.url}{path}: the answer is not JSON") from None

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

    def releases(self, owner: str, name: str) -> list[dict]:
        return self.json("GET", self.release_path(owner, name)).get("releases", [])

    def publish_site(self, owner: str, name: str, content: bytes) -> str:
        answer = self.json("PUT", f"/sites/{quote(owner, safe='')}/{quote(name, safe='')}", content,
                           {"Content-Type": "application/zip"})
        return answer.get("url", "")
