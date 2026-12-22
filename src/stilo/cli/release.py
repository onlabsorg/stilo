"""`stilo release`, `stilo forge`, `stilo login` (S37, S40, S49, S50): a
package's releases sent to a packages forge, the forge a package uses, and
the credentials for one (docs/forge-protocol.md).
"""

from __future__ import annotations

import getpass
import hashlib
import os
import subprocess
import sys
from pathlib import Path

from stilo.server import ArchiveError, pack_package
from stilo.server.home import MANIFEST
from stilo.server.refs import RefIdError, parse_ref_id
from stilo.vcs import find_repository, hide_credentials

from .forge import (Forge, ForgeError, FolderForge, check_address, choose_forge, credential_helper, folder_path,
                    forget_credentials, is_web, open_forge, store_credentials, write_forge)
from .refs import Package, find_package


def _fail(message: str) -> int:
    print(f"stilo: {hide_credentials(message)}", file=sys.stderr)
    return 1


def _git(folder: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def _package(path: Path) -> Path | None:
    folder = path.resolve()
    return folder if (folder / MANIFEST).is_file() else None


# -- stilo release ---------------------------------------------------------------

def release_arguments(parser):
    parser.add_argument("id", help="the release: <owner>/<name>@<tag>, e.g. kci/steel@revB")
    parser.add_argument("--package", type=Path, default=Path("."),
                        help="folder of the package (default: the current folder)")
    parser.add_argument("--forge", help="the packages forge, a web address or a folder "
                                        "(default: the package's, stilo forge)")
    parser.add_argument("--no-tag", action="store_true",
                        help="do not tag the commit in git")


def release(args) -> int:
    """Packs the package (without its references) and sends it to the forge
    as a release that never changes; in a git repository, the package must
    be committed, and the commit is tagged `<name>@<tag>` (and the tag
    pushed, if there is a remote)."""
    try:
        ref = parse_ref_id(args.id)
    except RefIdError as e:
        return _fail(str(e))
    if ref.url:
        return _fail(f"{args.id}: a release is named <owner>/<name>@<tag>, not by a URL")
    folder = _package(args.package)
    if folder is None:
        return _fail(f"{args.package}: not a package (no {MANIFEST})")
    try:
        forge = open_forge(choose_forge(args.forge, folder)[0])
    except ForgeError as e:
        return _fail(str(e))
    if isinstance(forge, FolderForge) and forge.path.is_relative_to(folder):
        return _fail(IN_PACKAGE.format(forge.path))
    package = Package(folder)
    local = [name for name, other in package.listed().items() if other.url and not is_web(other.url)]
    if local:
        print(f"stilo: {', '.join(local)}: a file on this computer: who uses the release must add it themselves",
              file=sys.stderr)
    git_tag = f"{ref.name}@{ref.tag}"
    top = None if args.no_tag else find_repository(folder)
    if top is not None:
        changed = _git(folder, "status", "--porcelain", "--", ".").stdout.strip()
        if changed:
            return _fail("the package has changes not committed: commit them first "
                         "(stilo changes commit -m \"…\"), so the release is a commit")
        if _git(folder, "rev-parse", "--verify", "--quiet", f"refs/tags/{git_tag}").returncode == 0:
            return _fail(f"the git tag {git_tag} exists already: a release is made once")
    try:
        content = pack_package(folder, exclude=package.reference_files())
    except ArchiveError as e:
        return _fail(str(e))
    try:
        answer = forge.send_release(ref.owner, ref.name, ref.tag, content)
    except ForgeError as e:
        if e.status == 409:
            return _fail(f"{ref}: this release exists already: a release never changes, give a new tag")
        return _fail(str(e))
    print(f"Stilo: released {answer.get('id', str(ref))} ({len(content)} bytes)")
    print(f"sha256 {hashlib.sha256(content).hexdigest()}")
    if answer.get("url"):
        print(f"at {answer['url']}")
    if answer.get("warning"):
        print(f"stilo: {answer['warning']}", file=sys.stderr)
    if top is not None:
        if _git(folder, "tag", git_tag).returncode != 0:
            print(f"stilo: the git tag {git_tag} could not be made", file=sys.stderr)
        elif _git(folder, "remote", "get-url", "origin").returncode == 0:
            pushed = _git(folder, "push", "origin", f"refs/tags/{git_tag}")
            if pushed.returncode != 0:
                print(f"stilo: the git tag {git_tag} was not pushed: "
                      f"{hide_credentials(pushed.stderr.strip())}",
                      file=sys.stderr)
        print(f"Stilo: tagged the commit {git_tag}")
    return 0


# -- stilo forge ------------------------------------------------------------------

IN_PACKAGE = "{}: in the package itself, whose releases would then hold it: use a folder outside the package"


def forge_arguments(parser):
    parser.add_argument("--package", type=Path, default=Path("."),
                        help="a folder in the package (default: the current folder)")
    actions = parser.add_subparsers(dest="action", metavar="{show,set}")
    actions.add_parser("show", help="the forge in use, and where it is set (the default)")
    set_ = actions.add_parser("set", help=f"write the package's forge in {MANIFEST}")
    set_.add_argument("address", help="a web address, or a folder")


def forge(args) -> int:
    """Shows or sets the packages forge a package uses."""
    home = find_package(args.package)
    try:
        if args.action != "set":
            address, source = choose_forge(None, home)
            print(f"{address} (from {source})")
            return 0
        if home is None:
            return _fail(f"{args.package}: not in a package (no {MANIFEST}): run stilo init first")
        address = check_address(args.address)
        notes = []
        if not is_web(address):
            folder = folder_path(address)
            if not folder.is_dir():
                return _fail(f"{folder}: no such folder: make it first")
            if folder.is_relative_to(home):
                return _fail(IN_PACKAGE.format(folder))
            if "://" not in address:
                # A relative path stays so, but from the package's folder
                address = folder.as_posix() if Path(address).expanduser().is_absolute() \
                    else Path(os.path.relpath(folder, home)).as_posix()
            notes = ["a folder on this computer: it works only for who has it at the same place",
                     f"it is written in {MANIFEST}, which goes into every release: who gets one can read it"]
        path = home / MANIFEST
        path.write_text(write_forge(path.read_text(encoding="utf-8"), address), encoding="utf-8")
    except (ForgeError, OSError) as e:
        return _fail(str(e))
    print(f"Stilo: the forge of {home} is {address} (in {MANIFEST})")
    for note in notes:
        print(f"Stilo: note: {note}")
    return 0


# -- stilo login -----------------------------------------------------------------

def login_arguments(parser):
    parser.add_argument("forge", nargs="?",
                        help="the packages forge, a web address (default: the current package's, stilo forge)")
    parser.add_argument("--user", help="your user name on the forge (asked if not given)")
    parser.add_argument("--forget", action="store_true", help="forget the credentials kept for it")


def login(args) -> int:
    """Asks for a user name and a token for the forge, checks them, and
    has git's credential helper keep them (S37)."""
    try:
        url = choose_forge(args.forge, find_package(Path(".")))[0]
    except ForgeError as e:
        return _fail(str(e))
    if not is_web(url):
        print(f"Stilo: {url} is a folder: no login is needed")
        return 0
    if args.forget:
        forget_credentials(url)
        print(f"Stilo: forgot the credentials for {url}")
        return 0
    if credential_helper() is None:
        return _fail("git keeps no credentials, so there is nowhere to keep them: set a credential "
                     "helper, e.g. git config --global credential.helper libsecret (Linux), "
                     "osxkeychain (macOS) or manager (Windows); 'store' keeps them in plain text")
    try:
        user = args.user or input("User name: ").strip()
        password = getpass.getpass("Token (from your account on the forge): ")
    except (EOFError, KeyboardInterrupt):
        print()
        return _fail("login cancelled")
    if not user or not password:
        return _fail("a user name and a token are needed")
    try:
        who = Forge(url, credentials=(user, password), use_stored=False).whoami()
    except ForgeError as e:
        if e.status == 404:
            who = user  # the forge does not say who: keep them unchecked
            print(f"stilo: {url} does not check credentials (no /whoami): kept unchecked", file=sys.stderr)
        elif e.status in (401, 403):
            return _fail(f"{url} refused them: check the user name and the token")
        else:
            return _fail(str(e))
    store_credentials(url, user, password)
    print(f"Stilo: logged in to {url} as {who or user}")
    return 0
