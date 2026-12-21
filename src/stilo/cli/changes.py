"""`stilo changes`, `stilo clone`, `stilo remote`: versions on git
(DECISIONS.md S33, docs/cli.md). The work is done by `stilo.vcs.Repository`,
on the git repository around the current folder (or `--dir`).
"""

from __future__ import annotations

import sys
from pathlib import Path

from stilo.vcs import Repository, SyncConflict, VersionError, hide_credentials

ACTIONS = "{list,commit,diff,sync,log,resolve,restore}"


def changes_arguments(parser):
    parser.add_argument("--dir", type=Path, default=Path("."),
                        help="a folder in the repository (default: the current folder)")
    actions = parser.add_subparsers(dest="action", metavar=ACTIONS)
    actions.add_parser("list", help="the files changed since the last commit (the default)")
    commit = actions.add_parser("commit", help="record the changes, with a message")
    commit.add_argument("-m", "--message", required=True, help="what changed")
    diff = actions.add_parser("diff", help="the differences since the last commit, or with the remote")
    diff.add_argument("files", nargs="*", type=Path, help="only these files")
    diff.add_argument("--remote", action="store_true",
                      help="compare the last commit with the remote's (as last synced)")
    sync = actions.add_parser("sync", help="commit, take the remote's changes and send yours")
    sync.add_argument("-m", "--message", help="the commit's message, if there are changes")
    stop = sync.add_mutually_exclusive_group()
    stop.add_argument("--continue", dest="continue_", action="store_true",
                      help="finish a sync stopped by conflicts, once they are resolved")
    stop.add_argument("--abort", action="store_true", help="give up a sync stopped by conflicts")
    log = actions.add_parser("log", help="the history: commits, by whom, when")
    log.add_argument("-n", "--limit", type=int, default=30, help="how many commits (default: 30)")
    log.add_argument("--files", action="store_true", help="list the files each commit changed")
    resolve = actions.add_parser("resolve", help="pick a side in a conflict")
    resolve.add_argument("file", type=Path)
    resolve.add_argument("--keep", required=True, choices=["mine", "theirs"],
                         help="mine: this copy's version; theirs: the remote's")
    restore = actions.add_parser("restore", help="bring a file back as it was")
    restore.add_argument("file", type=Path)
    restore.add_argument("--from", dest="source", metavar="COMMIT",
                         help="the commit to take it from (default: the last one)")


def changes(args) -> int:
    """Lists, commits, compares and syncs the changes of a repository."""
    try:
        repository = Repository.around(args.dir)
        action = args.action or "list"
        return ACTION_RUNNERS[action](repository, args)
    except SyncConflict as e:
        print(f"stilo: {e}", file=sys.stderr)
        for path in e.files:
            print(f"  conflict  {path}", file=sys.stderr)
        print("stilo: resolve each with stilo changes resolve <file> --keep mine|theirs (or edit it), "
              "then stilo changes sync --continue; or stilo changes sync --abort", file=sys.stderr)
        return 1
    except VersionError as e:
        print(f"stilo: {e}", file=sys.stderr)
        return 1


def say(line: str) -> None:
    print(f"Stilo: {line}")


def list_changes(repository: Repository, args) -> int:
    status = repository.status()
    if status["merging"]:
        say(f"a sync is in progress, with {len(status['conflicts'])} conflicts: resolve them, then "
            "stilo changes sync --continue (or --abort)")
    for item in status["changed"]:
        print(f"{item['change']:<9} {item['path']}")
    if not status["changed"]:
        say("nothing changed since the last commit")
    if status["ahead"]:
        say(f"{status['ahead']} commit{'s' if status['ahead'] != 1 else ''} not synced")
    if not status["remote"]:
        say("no remote: stilo remote set <url> to sync")
    return 0


def commit(repository: Repository, args) -> int:
    done = repository.commit(args.message)
    say(f"committed {done['commit'][:10]}: {done['message']}")
    return 0


def diff(repository: Repository, args) -> int:
    paths = [str(path.resolve()) for path in args.files]
    text = repository.diff(paths, remote=args.remote, color=sys.stdout.isatty())
    if not text:
        say("no differences")
    sys.stdout.write(text)
    return 0


def sync(repository: Repository, args) -> int:
    if args.abort:
        repository.abort_sync()
        say("sync aborted: back to before it; your commits stay")
        return 0
    if args.continue_:
        repository.continue_sync()
        say("sync finished: the merge is on the remote")
        return 0
    done = repository.sync(args.message)
    if done["committed"]:
        say(f"committed {done['committed']['commit'][:10]}: {done['committed']['message']}")
    say("in sync: the remote's changes were merged" if done["merged"]
        else "in sync: the remote's changes are here" if done["updated"] else "in sync with the remote")
    return 0


def log(repository: Repository, args) -> int:
    commits = repository.log(max(1, args.limit))
    if not commits:
        say("no commits yet")
    for c in commits:
        mark = "" if c["synced"] else "  (not synced)"
        print(f"{c['commit'][:10]}  {c['date'][:10]}  {c['author']}  {c['message']}{mark}")
        if args.files:
            for item in repository.commit_changes(c["commit"]):
                old = f"{item['from']} -> " if "from" in item else ""
                print(f"    {item['change']:<9} {old}{item['path']}")
    return 0


def resolve(repository: Repository, args) -> int:
    done = repository.resolve(str(args.file.resolve()), side=args.keep)
    left = repository.conflicted()
    say(f"{done['path']}: kept {'this copy' if args.keep == 'mine' else 'the remote'}'s version"
        + (f"; {len(left)} conflicts left" if left else "; no conflicts left: stilo changes sync --continue"))
    return 0


def restore(repository: Repository, args) -> int:
    done = repository.restore(str(args.file.resolve()), args.source)
    where = "the last commit" if done["from"] == "HEAD" else f"commit {done['from'][:10]}"
    say(f"{done['path']} is back as in {where}")
    return 0


ACTION_RUNNERS = {"list": list_changes, "commit": commit, "diff": diff, "sync": sync, "log": log,
                  "resolve": resolve, "restore": restore}


def clone_arguments(parser):
    parser.add_argument("url", help="the address of the git repository")
    parser.add_argument("folder", type=Path, nargs="?",
                        help="where to put it (default: a new folder named after the repository)")


def clone(args) -> int:
    """Gets a working copy of a remote repository."""
    address = hide_credentials(args.url)  # what is shown, and may name the folder
    folder = args.folder or Path(address.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git") or "package")
    try:
        repository = Repository.clone(args.url, folder)
    except VersionError as e:
        print(f"stilo: {e}", file=sys.stderr)
        return 1
    say(f"cloned {address} into {repository.folder}")
    return 0


def remote_arguments(parser):
    parser.add_argument("--dir", type=Path, default=Path("."),
                        help="a folder in the repository (default: the current folder)")
    actions = parser.add_subparsers(dest="action", metavar="{show,set}")
    actions.add_parser("show", help="the remote this repository syncs with (the default)")
    set_ = actions.add_parser("set", help="set the remote to sync with")
    set_.add_argument("url", help="the address of a git repository (Papiro, GitHub, any git host)")


def remote(args) -> int:
    """Shows or sets the remote a repository syncs with."""
    try:
        repository = Repository.around(args.dir)
        if args.action == "set":
            repository.set_remote(args.url)
            say(f"the remote is {hide_credentials(args.url)}: stilo changes sync sends your commits there")
        else:
            url = repository.remote_url()
            print(hide_credentials(url)) if url else say("no remote: stilo remote set <url>")
        return 0
    except VersionError as e:
        print(f"stilo: {e}", file=sys.stderr)
        return 1
