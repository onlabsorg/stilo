"""`stilo release`, `stilo publish`, `stilo login` (S37, S40): a package's
releases sent to a packages forge, its HTML build published, and the
credentials for a forge (docs/forge-protocol.md).
"""

from __future__ import annotations

import asyncio
import getpass
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from stilo.server import ArchiveError, pack_package
from stilo.server.home import MANIFEST
from stilo.server.refs import RefIdError, parse_ref_id
from stilo.vcs import find_repository, hide_credentials

from .builders.site import BuildError, _build_site
from .builders.texlz import reference_files
from .forge import (FORGE_ENV, Forge, ForgeError, credential_helper, forge_url, forget_credentials,
                    store_credentials)


def _fail(message: str) -> int:
    print(f"stilo: {hide_credentials(message)}", file=sys.stderr)
    return 1


def _git(folder: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})})


def _package(path: Path) -> Path | None:
    folder = path.resolve()
    return folder if (folder / MANIFEST).is_file() else None


# -- stilo release ---------------------------------------------------------------

def release_arguments(parser):
    parser.add_argument("id", help="the release: <owner>/<name>@<tag>, e.g. kci/steel@revB")
    parser.add_argument("--package", type=Path, default=Path("."),
                        help="folder of the package (default: the current folder)")
    parser.add_argument("--forge", default=os.environ.get(FORGE_ENV),
                        help=f"the packages forge, a URL (default: ${FORGE_ENV})")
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
        forge = Forge(forge_url(args.forge))
    except ForgeError as e:
        return _fail(str(e))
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
        content = pack_package(folder, exclude=reference_files(folder))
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


# -- stilo publish ---------------------------------------------------------------

def publish_arguments(parser):
    parser.add_argument("folder", type=Path, nargs="?", default=Path("."),
                        help="the folder to publish (default: the current folder)")
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--site", metavar="OWNER/NAME",
                       help="publish on the packages forge, as the site OWNER/NAME")
    where.add_argument("--branch", metavar="BRANCH",
                       help="push to this branch of the git remote (e.g. gh-pages)")
    parser.add_argument("--forge", default=os.environ.get(FORGE_ENV),
                        help=f"the packages forge, a URL (default: ${FORGE_ENV})")
    parser.add_argument("--strict", action="store_true",
                        help="publish nothing if a document returns undefined values")


def site_zip(folder: Path) -> bytes:
    """The files of a built site as a zip, sorted, with fixed dates."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            info = zipfile.ZipInfo(path.relative_to(folder).as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
    return buffer.getvalue()


def push_to_branch(folder: Path, site: Path, branch: str) -> str:
    """Commits the files of `site` as the whole content of `branch` of the
    remote `origin` of the repository around `folder`, on top of what the
    branch had, and pushes it; the working tree and the index are not
    touched. Returns the commit. Raises `BuildError`."""
    if find_repository(folder) is None:
        raise BuildError(f"{folder}: not in a git repository: --branch pushes to its remote")
    if _git(folder, "remote", "get-url", "origin").returncode != 0:
        raise BuildError("the repository has no remote: set one with stilo remote set <url>")
    with tempfile.TemporaryDirectory(prefix="stilo-publish-") as scratch:
        env = {"GIT_INDEX_FILE": str(Path(scratch) / "index")}
        added = _git(folder, f"--work-tree={site}", "add", "--all", "--force", ".", env=env)
        if added.returncode != 0:
            raise BuildError(f"git add: {added.stderr.strip()}")
        tree = _git(folder, "write-tree", env=env).stdout.strip()
    fetched = _git(folder, "fetch", "--quiet", "origin", f"refs/heads/{branch}")
    parent = ["-p", "FETCH_HEAD"] if fetched.returncode == 0 else []
    source = _git(folder, "rev-parse", "--short", "HEAD").stdout.strip() or "no commit"
    commit = _git(folder, "commit-tree", tree, *parent, "-m", f"Publish {folder.name} (from {source})")
    if commit.returncode != 0:
        raise BuildError(f"git commit-tree: {commit.stderr.strip()}")
    sha = commit.stdout.strip()
    pushed = _git(folder, "push", "--quiet", "origin", f"{sha}:refs/heads/{branch}")
    if pushed.returncode != 0:
        raise BuildError(f"git push: {pushed.stderr.strip()}")
    return sha


def publish(args) -> int:
    """Builds the folder's site (`stilo build --format html`) and publishes it: on
    the forge (`--site`), or on a branch of the git remote (`--branch`)."""
    folder = args.folder.resolve()
    if not folder.is_dir():
        return _fail(f"{args.folder}: not a folder")
    forge = None
    if args.site:
        owner, _, name = args.site.partition("/")
        if not owner or not name or "/" in name:
            return _fail(f"{args.site}: a site is named OWNER/NAME")
        try:
            forge = Forge(forge_url(args.forge))
        except ForgeError as e:
            return _fail(str(e))
    with tempfile.TemporaryDirectory(prefix="stilo-site-") as scratch:
        site = Path(scratch) / "site"
        try:
            pages, errors, failed = asyncio.run(_build_site(folder, site))
        except (BuildError, OSError) as e:
            return _fail(str(e))
        if failed or (errors and args.strict):
            return _fail("nothing published: fix the documents above first")
        try:
            if forge:
                url = forge.publish_site(owner, name, site_zip(site))
                print(f"Stilo: published {pages} page{'' if pages == 1 else 's'} at {url or args.site}")
            else:
                commit = push_to_branch(folder, site, args.branch)
                print(f"Stilo: published {pages} page{'' if pages == 1 else 's'} to the branch "
                      f"{args.branch} ({commit[:8]})")
        except (ForgeError, BuildError) as e:
            return _fail(str(e))
    return 0


# -- stilo login -----------------------------------------------------------------

def login_arguments(parser):
    parser.add_argument("forge", nargs="?", default=os.environ.get(FORGE_ENV),
                        help=f"the packages forge, a URL (default: ${FORGE_ENV})")
    parser.add_argument("--user", help="your user name on the forge (asked if not given)")
    parser.add_argument("--forget", action="store_true", help="forget the credentials kept for it")


def login(args) -> int:
    """Asks for a user name and a token for the forge, checks them, and
    has git's credential helper keep them (S37)."""
    try:
        url = forge_url(args.forge)
    except ForgeError as e:
        return _fail(str(e))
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
