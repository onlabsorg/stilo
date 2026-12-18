"""The server extension `changes` (DECISIONS.md S33): the versions of the
served folder, for the web app's History and Conflicts panels. Given to
`create_app()` by `stilo serve` when the served folder is the top of a git
repository. Its endpoints, under `/_api/x/changes/` (docs/protocol.md,
"Version control"):

    GET  status              branch, remote, changed files, conflicts, ahead, behind
    GET  history             ?limit=30&fetch=1: local and synced commits; fetch
                             first (at most every FETCH_EVERY seconds)
    GET  commits/<id>        {commit, changes}: the files it changed
    POST commit              {message}
    POST sync                {message?}
    GET  conflicts           the conflicts of a sync in progress
    POST resolve             {path, choices? | content? | side?}
    POST sync/continue
    POST sync/abort
    POST restore             {path, from?}

Paths are relative to the served folder, the top of the repository. A
refusal is `{error, …}` with the status of its `VersionError`.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

import anyio
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from stilo.server import ServerExtension

from .repository import Repository, VersionError

ID = "changes"
VERSION = "1.0"
LOCK_TIMEOUT = 30
FETCH_EVERY = 5  # seconds between two fetches by the history
# A fetch over the network gives up when nothing comes for this long
FETCH_CONFIG = ["http.lowSpeedLimit=1", "http.lowSpeedTime=15"]


class Busy(VersionError):
    pass


class CommitBody(BaseModel):
    message: str = ""


class SyncBody(BaseModel):
    message: str | None = None


class ResolveBody(BaseModel):
    path: str
    choices: list[str] | None = None
    content: str | None = None
    side: str | None = None


class RestoreBody(BaseModel):
    path: str
    source: str | None = Field(None, alias="from")


def changes_extension(root: Path | str) -> ServerExtension:
    """The extension for the repository whose top is `root`."""
    repository = Repository(Path(root))
    lock = threading.Lock()
    last_fetch = [-FETCH_EVERY]
    router = APIRouter()

    async def run(operation):
        def locked():
            if not lock.acquire(timeout=LOCK_TIMEOUT):
                raise Busy("The repository is busy: try again")
            try:
                return operation(repository)
            finally:
                lock.release()

        try:
            return await anyio.to_thread.run_sync(locked)
        except VersionError as e:
            return JSONResponse(e.payload(), status_code=e.status)

    def fetch_for_history(repo: Repository) -> dict:
        """Fetches the remote unless done in the last `FETCH_EVERY` seconds,
        a sync is in progress or there is no remote: `{fetched, fetch_error}`."""
        if repo.merging() or not repo.remote_url():
            return {"fetched": False, "fetch_error": None}
        if time.monotonic() - last_fetch[0] < FETCH_EVERY:
            return {"fetched": True, "fetch_error": None}
        try:
            Repository(repo.folder, [*repo.config, *FETCH_CONFIG]).fetch()
        except VersionError as e:
            return {"fetched": False, "fetch_error": str(e)}
        last_fetch[0] = time.monotonic()
        return {"fetched": True, "fetch_error": None}

    @router.get("/status")
    async def status():
        return await run(lambda r: r.status())

    @router.get("/history")
    async def history(limit: int = 30, fetch: bool = False):
        limit = max(1, min(limit, 1000))

        def operation(r: Repository):
            fetched = fetch_for_history(r) if fetch else {"fetched": False, "fetch_error": None}
            return {**r.history(limit), **fetched}
        return await run(operation)

    @router.get("/commits/{commit}")
    async def commit_changes(commit: str):
        return await run(lambda r: {"commit": commit, "changes": r.commit_changes(commit)})

    @router.post("/commit")
    async def commit(body: CommitBody):
        return await run(lambda r: r.commit(body.message))

    @router.post("/sync")
    async def sync(body: SyncBody):
        return await run(lambda r: r.sync(body.message))

    @router.get("/conflicts")
    async def conflicts():
        return await run(lambda r: {"conflicts": r.conflicts()})

    @router.post("/resolve")
    async def resolve(body: ResolveBody):
        return await run(lambda r: r.resolve(body.path, body.choices, body.content, body.side))

    @router.post("/sync/continue")
    async def continue_sync():
        return await run(lambda r: r.continue_sync())

    @router.post("/sync/abort")
    async def abort_sync():
        return await run(lambda r: r.abort_sync())

    @router.post("/restore")
    async def restore(body: RestoreBody):
        return await run(lambda r: r.restore(body.path, body.source))

    return ServerExtension(id=ID, router=router, version=VERSION,
                           capabilities=["commit", "sync", "history", "conflicts", "restore"])
