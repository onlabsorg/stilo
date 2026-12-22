"""`Repository`: the versions of a folder, on git (DECISIONS.md S33).

Ported from Papiro 0.2.0's `Scratch` (its P4, P6), with plain git remotes
(OnLabs D27): the folder is a git working tree, its remote is `origin`, its
branch the one checked out.

- **commit** records every change in the working tree with a message; a
  commit has a message only.
- **sync** commits what changed (a message is then needed), fetches the
  remote, merges it (never a rebase, so that release tags stay on the
  commits they name) and pushes the branch. A conflict stops it in the
  middle of the merge, with nothing pushed: the user resolves each conflict
  (`conflicts`, `resolve`) and then continues (`continue_sync`) or aborts
  (`abort_sync`).
- **restore** brings a file back as it was in the last commit, or in any.

Git does the work, through `subprocess`; it never stops to ask for a
password (credentials come from git's own helpers).
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

REMOTE = "origin"
# Stilo moves deleted files there; never part of the history
EXCLUDE = ".trash/"
# Conflict markers longer than git's 7 characters, so that a Markdown
# heading underlined with "=======" is never taken for one
MARKER_SIZE = 15
ATTRIBUTE = f"* conflict-marker-size={MARKER_SIZE}"
OURS, BASE, SEP, THEIRS = ("<" * MARKER_SIZE, "|" * MARKER_SIZE, "=" * MARKER_SIZE, ">" * MARKER_SIZE)
UNMERGED = {"DD", "AU", "UD", "UA", "DU", "AA", "UU"}
COMMIT_ID = re.compile(r"[0-9a-f]{4,64}")
# In http(s) addresses a token may stand alone, as the user name
HTTP_USERINFO = re.compile(r"(https?://)[^/?#\s]*@", re.IGNORECASE)
PASSWORD = re.compile(r"([a-z][a-z0-9+.-]*://[^/?#\s:@]*):[^/?#\s]*@", re.IGNORECASE)


def hide_credentials(text: str) -> str:
    """`text` (an address, or a message with some in it) without the
    credentials in its addresses: `https://user:token@host/x` becomes
    `https://host/x`; the user of `ssh://git@host/x` stays, a password
    goes."""
    return PASSWORD.sub(r"\1@", HTTP_USERINFO.sub(r"\1", text))


class VersionError(Exception):
    """An operation that cannot be done, with a message for the user."""

    status = 409

    def payload(self) -> dict:
        return {"error": str(self)}


class InvalidInput(VersionError):
    status = 400


class NotFound(VersionError):
    status = 404


class NotARepository(VersionError):
    status = 404


class NothingToCommit(VersionError):
    pass


class NoRemote(VersionError):
    pass


class SyncConflict(VersionError):
    def __init__(self, files: list[str]):
        super().__init__("The same lines changed here and on the remote: " + ", ".join(files)
                         + ". Resolve the conflicts, then finish the sync.")
        self.files = files

    def payload(self) -> dict:
        return {"error": str(self), "conflicts": self.files}


class GitFailed(VersionError):
    """Git's own message, which may quote the remote's address."""

    status = 502

    def __init__(self, message: str):
        super().__init__(hide_credentials(message))


def run_git(args: list[str], cwd: Path | None = None, config: list[str] = (),
            input: str | None = None) -> subprocess.CompletedProcess:
    options = [item for pair in config for item in ("-c", pair)]
    try:
        return subprocess.run(["git", *options, *args], cwd=cwd, capture_output=True, text=True,
                              input=input, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except (FileNotFoundError, NotADirectoryError):
        # Python says the same of a missing git and of a missing folder to run it in
        if cwd is not None and not Path(cwd).is_dir():
            raise NotFound(f"{cwd}: no such folder") from None
        raise GitFailed("git is not installed: Stilo keeps versions with git") from None


def find_repository(folder: Path) -> Path | None:
    """The top of the git working tree `folder` is in, or None."""
    result = run_git(["rev-parse", "--show-toplevel"], cwd=folder)
    return Path(result.stdout.strip()).resolve() if result.returncode == 0 else None


@dataclass
class Repository:
    """The git working tree at `folder` (its top). `config` is given to
    every git command as `-c` options."""

    folder: Path
    config: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.folder = Path(self.folder).resolve()
        if not (self.folder / ".git").exists():
            raise NotARepository(f"{self.folder} is not under version control (no git repository): "
                                 "run git init there, or get a package with stilo clone")
        self.setup()

    @classmethod
    def around(cls, folder: Path) -> "Repository":
        """The repository `folder` is in."""
        top = find_repository(Path(folder))
        if top is None:
            raise NotARepository(f"{Path(folder).resolve()} is not under version control (no git "
                                 "repository): run git init there, or get a package with stilo clone")
        return cls(top)

    # -- git -----------------------------------------------------------------

    def git(self, *args: str, check: bool = True, input: str | None = None) -> subprocess.CompletedProcess:
        result = run_git(list(args), self.folder, self.config, input)
        if check and result.returncode != 0:
            raise GitFailed(f"git {args[0]}: {(result.stderr or result.stdout).strip()}")
        return result

    def out(self, *args: str) -> str:
        return self.git(*args).stdout

    @classmethod
    def clone(cls, remote: str, folder: Path, config: list[str] = ()) -> "Repository":
        """A new working copy of the repository at `remote`, in `folder`."""
        folder = Path(folder)
        if folder.exists() and any(folder.iterdir()):
            raise InvalidInput(f"{folder} is not empty")
        folder.parent.mkdir(parents=True, exist_ok=True)
        result = run_git(["clone", "--quiet", remote, str(folder)], config=config)
        if result.returncode != 0:
            raise GitFailed(f"git clone: {(result.stderr or result.stdout).strip()}")
        return cls(folder, list(config))

    def _git_path(self, name: str) -> Path:
        """A file of the repository's git folder (`.git` may be a file)."""
        return (self.folder / self.out("rev-parse", "--git-path", name).strip()).resolve()

    def setup(self) -> None:
        """Keeps `.trash/` out of the history and makes conflict markers
        longer than any Markdown underline, in the repository's own
        settings (`info/exclude`, `info/attributes`): added once, never
        over what is there."""
        for name, line in (("info/exclude", EXCLUDE), ("info/attributes", ATTRIBUTE)):
            path = self._git_path(name)
            text = path.read_text() if path.exists() else ""
            if line not in text.splitlines():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text + ("" if not text or text.endswith("\n") else "\n") + line + "\n")

    # -- what is there -------------------------------------------------------

    def branch(self) -> str:
        result = self.git("symbolic-ref", "--quiet", "--short", "HEAD", check=False)
        if result.returncode != 0:
            raise VersionError("Not on a branch (git's detached HEAD): check out a branch first")
        return result.stdout.strip()

    def remote_url(self) -> str | None:
        result = self.git("remote", "get-url", REMOTE, check=False)
        return result.stdout.strip() if result.returncode == 0 else None

    def set_remote(self, url: str) -> None:
        if not url.strip():
            raise InvalidInput("Give the address of the remote")
        self.git("remote", "set-url" if self.remote_url() else "add", REMOTE, url.strip())

    def _remote_branch(self) -> str:
        return f"refs/remotes/{REMOTE}/{self.branch()}"

    def _porcelain(self) -> list[tuple[str, str]]:
        """(XY, path) of every changed file, untracked ones one by one."""
        raw = self.out("status", "--porcelain=v1", "-z", "--untracked-files=all")
        items, entries = [], raw.split("\0")
        i = 0
        while i < len(entries):
            entry = entries[i]
            i += 1
            if not entry:
                continue
            code, path = entry[:2], entry[3:]
            if code[0] in "RC":
                i += 1  # the old name follows
            items.append((code, path))
        return items

    def merging(self) -> bool:
        return self._git_path("MERGE_HEAD").exists()

    def conflicted(self) -> list[str]:
        return sorted(path for code, path in self._porcelain() if code in UNMERGED)

    def changed(self) -> list[dict]:
        """The files changed since the last commit: `{path, change}`, the
        change being `added`, `modified`, `deleted` or `conflict`."""
        result = []
        for code, path in self._porcelain():
            if code in UNMERGED:
                change = "conflict"
            elif code == "??" or "A" in code:
                change = "added"
            elif "D" in code:
                change = "deleted"
            else:
                change = "modified"
            result.append({"path": path, "change": change})
        return sorted(result, key=lambda item: item["path"])

    def _has(self, ref: str) -> bool:
        return self.git("rev-parse", "--verify", "--quiet", ref, check=False).returncode == 0

    def ahead(self) -> int:
        """How many commits the remote (as last fetched) does not have."""
        if not self._has("HEAD"):
            return 0
        if not self._has(self._remote_branch()):
            return int(self.out("rev-list", "--count", "HEAD").strip() or 0)
        return int(self.out("rev-list", "--count", f"{self._remote_branch()}..HEAD").strip())

    def behind(self) -> int:
        """How many commits of the remote (as last fetched) are not here."""
        if not self._has(self._remote_branch()):
            return 0
        if not self._has("HEAD"):
            return int(self.out("rev-list", "--count", self._remote_branch()).strip())
        return int(self.out("rev-list", "--count", f"HEAD..{self._remote_branch()}").strip())

    def status(self) -> dict:
        remote = self.remote_url()
        return {
            "branch": self.branch(),
            "remote": hide_credentials(remote) if remote else None,
            "changed": self.changed(),
            "merging": self.merging(),
            "conflicts": self.conflicted(),
            "ahead": self.ahead(),
            "behind": self.behind(),
        }

    # -- history -------------------------------------------------------------

    def _commits(self, revs: list[str], limit: int) -> tuple[list[dict], bool]:
        """The commits of `revs` (git's `A ^B …`), newest first, merges left
        out: at most `limit`, and whether there are more."""
        out = self.out("log", "--no-merges", f"-n{limit + 1}", "--format=%H%x00%an%x00%aI%x00%s%x1e",
                       *revs, "--")
        commits = []
        for record in out.split("\x1e"):
            record = record.strip("\n")
            if record:
                commit, author, date, message = record.split("\0")
                commits.append({"commit": commit, "author": author, "date": date, "message": message})
        return commits[:limit], len(commits) > limit

    def history(self, limit: int = 30) -> dict:
        """The history as the History panel shows it, each group `{commits,
        more}` with at most `limit` commits, merges left out:

        - `local`: the commits here that the remote (as last fetched) lacks;
        - `synced`: the remote's commits, each with `here` (in this working
          copy already, or to be got by a sync); without a remote, none.
        """
        remote = self._remote_branch()
        has_head, has_remote = self._has("HEAD"), self._has(remote)
        empty = {"commits": [], "more": False}

        def group(revs: list[str]) -> dict:
            commits, more = self._commits(revs, limit)
            return {"commits": commits, "more": more}

        local = group(["HEAD"] + ([f"^{remote}"] if has_remote else [])) if has_head else empty
        synced = empty
        if has_remote:
            synced = group([remote])
            missing = set(self.out("rev-list", remote, "^HEAD").split()) if has_head else set()
            for commit in synced["commits"]:
                commit["here"] = commit["commit"] not in missing
        return {"local": local, "synced": synced}

    def log(self, limit: int = 30) -> list[dict]:
        """The latest commits here, newest first, merges left out: `{commit,
        author, date, message, synced}`."""
        commits, _ = self._commits(["HEAD"], limit) if self._has("HEAD") else ([], False)
        remote = self._remote_branch()
        on_remote = set(self.out("rev-list", remote).split()) if self._has(remote) else set()
        return [{**c, "synced": c["commit"] in on_remote} for c in commits]

    def _check_commit(self, commit: str) -> str:
        if not COMMIT_ID.fullmatch(commit or ""):
            raise InvalidInput(f"Not a commit: {commit}")
        if self.git("cat-file", "-e", f"{commit}^{{commit}}", check=False).returncode != 0:
            raise NotFound(f"No commit {commit}")
        return commit

    def commit_changes(self, commit: str) -> list[dict]:
        """The files `commit` changed: `{path, change}` (`added`,
        `modified`, `deleted`, `renamed` with `from`)."""
        self._check_commit(commit)
        out = self.out("diff-tree", "--root", "-r", "-M", "--no-commit-id", "--name-status", "-z", commit)
        items, entries, i = [], out.split("\0"), 0
        while i < len(entries) - 1:
            code = entries[i]
            if code[:1] in "RC":
                old, path = entries[i + 1], entries[i + 2]
                i += 3
                items.append({"path": path, "change": "renamed", "from": old} if code[0] == "R"
                             else {"path": path, "change": "added"})
                continue
            path = entries[i + 1]
            i += 2
            change = {"A": "added", "D": "deleted"}.get(code[:1], "modified")
            items.append({"path": path, "change": change})
        return sorted(items, key=lambda item: item["path"])

    def diff(self, paths: list[str] = (), remote: bool = False, color: bool = False) -> str:
        """The differences, as text: the working copy against the last
        commit (new files included), or, with `remote`, from this working
        copy's last commit to the remote's (as last fetched): what a sync
        would bring."""
        color_option = "--color=always" if color else "--no-color"
        paths = [self._relative(path) for path in paths]
        if remote:
            target = self._remote_branch()
            if not self._has(target):
                raise NoRemote("The remote has nothing to compare with: sync first")
            base = "HEAD" if self._has("HEAD") else self.out("hash-object", "-t", "tree", "/dev/null").strip()
            return self.out("diff", color_option, base, target, "--", *paths)
        if not self._has("HEAD"):
            text = ""
        else:
            text = self.out("diff", color_option, "HEAD", "--", *paths)
        untracked = self.out("ls-files", "--others", "--exclude-standard", "-z", "--", *paths).split("\0")
        for path in filter(None, untracked):
            result = self.git("diff", color_option, "--no-index", "--", "/dev/null", path, check=False)
            text += result.stdout
        return text

    # -- commit and restore --------------------------------------------------

    @staticmethod
    def check_message(message: str | None) -> str:
        message = (message or "").strip()
        if not message:
            raise InvalidInput("A commit needs a message")
        return message

    def _not_merging(self) -> None:
        if self.merging():
            raise VersionError("A sync is in progress: resolve its conflicts and finish it, or abort it")

    def commit(self, message: str) -> dict:
        """Commits the working tree with `message`."""
        self._not_merging()
        message = self.check_message(message)
        self.git("add", "--all")
        if not self.out("status", "--porcelain"):
            raise NothingToCommit("Nothing changed since the last commit")
        self.git("commit", "--quiet", "-m", message)
        return {"commit": self.out("rev-parse", "HEAD").strip(), "message": message}

    def restore(self, path: str, source: str | None = None) -> dict:
        """Brings the file `path` back as it was in the last commit, or in
        the commit `source`. A file that is not in that commit is refused."""
        self._not_merging()
        path = self._relative(path)
        source = self._check_commit(source) if source else "HEAD"
        if not self._has("HEAD"):
            raise NotFound("Nothing is committed yet")
        if self.git("cat-file", "-e", f"{source}:{path}", check=False).returncode != 0:
            where = "the last commit" if source == "HEAD" else f"commit {source}"
            raise NotFound(f"{path} is not in {where}")
        self.git("restore", f"--source={source}", "--staged", "--worktree", "--", path)
        return {"path": path, "from": source}

    def _relative(self, path: str) -> str:
        """`path` relative to the top, refusing one outside it."""
        target = (self.folder / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
        if not target.is_relative_to(self.folder) or target == self.folder:
            raise InvalidInput(f"{path}: not a file of {self.folder}")
        return target.relative_to(self.folder).as_posix()

    # -- sync ----------------------------------------------------------------

    def fetch(self) -> None:
        """The remote's branches, as git's `origin/…`."""
        if not self.remote_url():
            raise NoRemote("No remote to sync with: set one with stilo remote set <url>")
        self.git("fetch", "--quiet", "--prune", "--no-tags", REMOTE,
                 f"+refs/heads/*:refs/remotes/{REMOTE}/*")

    def sync(self, message: str | None = None) -> dict:
        """Commits what changed (a message is then needed), merges the
        remote and pushes. Raises `SyncConflict` with the working copy left
        in the middle of the merge."""
        self._not_merging()
        if not self.remote_url():
            raise NoRemote("No remote to sync with: set one with stilo remote set <url>")
        self.git("add", "--all")
        committed = None
        if self.out("status", "--porcelain"):
            if not (message or "").strip():
                raise InvalidInput("There are changes to commit: give a message")
            committed = self.commit(message)
        return {"committed": committed, **self._merge_and_push()}

    def _is_ancestor(self, older: str, newer: str) -> bool:
        return self.git("merge-base", "--is-ancestor", older, newer, check=False).returncode == 0

    def _merge_and_push(self, attempts: int = 3) -> dict:
        """Merges the remote (`merged`: a merge commit was needed;
        `updated`: this copy got the remote's commits) and pushes."""
        merged = updated = False
        for _ in range(attempts):
            self.fetch()
            remote = self._remote_branch()
            if not self._has(remote):
                pass  # the remote has no such branch yet: the push makes it
            elif not self._has("HEAD"):
                self.git("merge", "--ff-only", "--quiet", remote)
                updated = True
            elif self._is_ancestor(remote, "HEAD"):
                pass  # the remote has nothing new
            elif self._is_ancestor("HEAD", remote):
                self.git("merge", "--ff-only", "--quiet", remote)
                updated = True
            else:
                result = self.git("-c", "merge.conflictStyle=diff3", "merge", "--no-edit", "--quiet",
                                  "-m", "Merge the remote's changes", remote, check=False)
                if result.returncode != 0:
                    if self.merging():
                        raise SyncConflict(self.conflicted())
                    raise GitFailed(f"git merge: {(result.stderr or result.stdout).strip()}")
                merged = updated = True
            if not self._has("HEAD") or self._push():
                return {"merged": merged, "updated": updated}
        raise VersionError("The remote kept changing while syncing: sync again")

    def _push(self) -> bool:
        """Pushes the branch; False if the remote moved in the meantime (to
        try again)."""
        branch = self.branch()
        result = self.git("push", "--quiet", "--porcelain", "--set-upstream", REMOTE,
                          f"HEAD:refs/heads/{branch}", check=False)
        if result.returncode != 0:
            text = result.stdout + result.stderr
            if "fetch first" in text or "non-fast-forward" in text or "stale info" in text:
                return False
            raise GitFailed("The remote refused the sync: " + text.strip())
        self.fetch()
        return True

    # -- conflicts -----------------------------------------------------------

    def _stage(self, stage: int, path: str) -> str | None:
        result = self.git("show", f":{stage}:{path}", check=False)
        return result.stdout if result.returncode == 0 else None

    def conflicts(self) -> list[dict]:
        """Each conflicted file: `{path, kind, ...}`. For a text file with
        git's markers, `kind` is `hunks` and `segments` the file cut into
        `{text}` (the same on both sides) and `{mine, base, theirs}` (a
        conflict). Otherwise (a file deleted on one side, or binary) `kind`
        is `file`, with `mine` and `theirs` (null where deleted)."""
        result = []
        for path in self.conflicted():
            file = self.folder / path
            text = None
            if file.is_file():
                try:
                    text = file.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    text = None
            segments = split_conflicts(text) if text is not None else None
            if segments and any("mine" in s for s in segments):
                result.append({"path": path, "kind": "hunks", "segments": segments})
            else:
                result.append({"path": path, "kind": "file",
                               "mine": self._stage(2, path), "theirs": self._stage(3, path)})
        return result

    def resolve(self, path: str, choices: list[str] | None = None, content: str | None = None,
                side: str | None = None) -> dict:
        """Resolves one conflicted file: `choices` (`mine`, `theirs` or `both`,
        one per conflict), the whole new `content`, or the file of one `side`
        (`mine` or `theirs`, null where deleted). Then marks it resolved."""
        path = self._relative(path)
        if path not in self.conflicted():
            raise InvalidInput(f"{path} has no conflict")
        file = self.folder / path
        if side is not None:
            if side not in ("mine", "theirs"):
                raise InvalidInput("side is mine or theirs")
            kept = self.git("show", f":{2 if side == 'mine' else 3}:{path}", check=False)
            if kept.returncode != 0:
                file.unlink(missing_ok=True)
                self.git("rm", "--quiet", "--cached", "--ignore-unmatch", "--", path)
                return {"path": path, "resolved": True}
            self.git("checkout", f"--{'ours' if side == 'mine' else 'theirs'}", "--", path)
        elif content is not None:
            if has_markers(content):
                raise InvalidInput(f"{path} still holds conflict markers")
            file.write_text(content, encoding="utf-8")
        elif choices is not None:
            segments = split_conflicts(file.read_text(encoding="utf-8"))
            conflicts = [s for s in segments if "mine" in s]
            if len(choices) != len(conflicts) or any(c not in ("mine", "theirs", "both") for c in choices):
                raise InvalidInput(f"{path} has {len(conflicts)} conflicts: give mine, theirs or both for each")
            file.write_text(join_resolved(segments, choices), encoding="utf-8")
        else:
            raise InvalidInput("Give choices, content or side")
        self.git("add", "--", path)
        return {"path": path, "resolved": True}

    def continue_sync(self) -> dict:
        """After the conflicts are resolved: commits the merge and pushes."""
        if not self.merging():
            raise VersionError("No sync is in progress")
        for path in self.conflicted():
            file = self.folder / path
            try:
                still = file.is_file() and has_markers(file.read_text(encoding="utf-8"))
            except UnicodeDecodeError:
                still = True
            if still:
                raise SyncConflict(self.conflicted())
            self.git("add", "--all", "--", path)
        self.git("add", "--all")
        self.git("commit", "--quiet", "--no-edit")
        return {"committed": None, **self._merge_and_push(), "merged": True, "updated": True}

    def abort_sync(self) -> dict:
        if not self.merging():
            raise VersionError("No sync is in progress")
        self.git("merge", "--abort")
        return {"aborted": True}


# -- conflict markers ---------------------------------------------------------

def _is(line: str, marker: str) -> bool:
    return line == marker or line.startswith(marker + " ")


def has_markers(text: str) -> bool:
    return any(_is(line.rstrip("\r\n"), OURS) or _is(line.rstrip("\r\n"), THEIRS)
               for line in text.splitlines())


def split_conflicts(text: str) -> list[dict]:
    """`text` with git's diff3 markers, as segments: `{text}` or
    `{mine, base, theirs}`."""
    segments, plain = [], []
    lines = text.splitlines(keepends=True)
    i = 0
    while i < len(lines):
        line = lines[i]
        if _is(line.rstrip("\r\n"), OURS):
            parts, part, j = {"mine": [], "base": [], "theirs": []}, "mine", i + 1
            closed = False
            while j < len(lines):
                bare = lines[j].rstrip("\r\n")
                if _is(bare, BASE) and part == "mine":
                    part = "base"
                elif bare == SEP and part in ("mine", "base"):
                    part = "theirs"
                elif _is(bare, THEIRS) and part == "theirs":
                    closed = True
                    break
                else:
                    parts[part].append(lines[j])
                j += 1
            if closed:
                if plain:
                    segments.append({"text": "".join(plain)})
                    plain = []
                segments.append({k: "".join(v) for k, v in parts.items()})
                i = j + 1
                continue
        plain.append(line)
        i += 1
    if plain:
        segments.append({"text": "".join(plain)})
    return segments


def join_resolved(segments: list[dict], choices: list[str]) -> str:
    out, chosen = [], iter(choices)
    for segment in segments:
        if "text" in segment:
            out.append(segment["text"])
            continue
        choice = next(chosen)
        if choice in ("mine", "both"):
            out.append(segment["mine"])
        if choice in ("theirs", "both"):
            out.append(segment["theirs"])
    return "".join(out)
