// The `changes` service: the versions of the served folder, on git (S33),
// through the server extension `changes` (`/_api/x/changes/`, see
// docs/protocol.md). The History and Conflicts panels show it; the commands
// Commit…, Sync and the tree's marks use it (`builtins/changes.js`).

import { Service } from "./service.js";

/** The extension's id, in `/_api/info` and in its URLs. */
export const CHANGES = "changes";

/** How many commits a group of the history shows, and "Show more" adds. */
const PAGE = 30;

/**
 * State: `available` (the server has the extension), `status` (`{branch,
 * remote, changed: [{path, change}], merging, conflicts: [path], ahead,
 * behind}`, or `null` until read or if it cannot be), `history` (`{local,
 * synced}`, each `{commits, more}`), `conflicts` (each conflicted file's
 * details while a sync is stopped), `fetchError` (the last fetch of the
 * remote failed: the history is as of the last one), `busy` (what is being
 * done, or `""`), `error` (why the status cannot be read). Fires `change`.
 * Events: `files` after an operation that changed files on disk (a sync, a
 * resolution, a restore).
 */
export class Changes extends Service {
    constructor(stilo) {
        super();
        this._stilo = stilo;
        this.status = null;
        this.history = null;
        this.conflicts = null;
        this.fetchError = "";
        this.busy = "";
        this.error = "";
        this.limit = PAGE;
        /** commit -> its files, "loading", or `{error}` */
        this._commitFiles = new Map();
        this._asked = 0;
    }

    /** Whether the server keeps versions (`/_api/info` lists `changes`). */
    get available() {
        return this._stilo.info.hasExtension(CHANGES);
    }

    /** A request to the extension; throws an `ApiError` (with the body,
     * `conflicts` included) if it fails. */
    async api(op, { method = "GET", body } = {}) {
        const { transport } = this._stilo;
        const url = new URL(`/_api/x/${CHANGES}/${op}`, transport.origin).href;
        const response = await transport.fetch(url, {
            method,
            cache: "no-store",
            headers: { accept: "application/json", ...(body ? { "content-type": "application/json" } : {}) },
            body: body ? JSON.stringify(body) : undefined,
        });
        return response.json();
    }

    /** Read the status and the history again; with `fetch`, ask the
     * remote first (the server does it at most every few seconds). A later
     * call wins over an earlier one that ends after it. */
    async refresh({ fetch = false } = {}) {
        if (!this.available) return;
        const turn = ++this._asked;
        try {
            const status = await this.api("status");
            const history = await this.api(`history?limit=${this.limit}${fetch ? "&fetch=1" : ""}`);
            const conflicts = status.merging ? (await this.api("conflicts")).conflicts : null;
            if (turn !== this._asked) return;
            Object.assign(this, { status, history, conflicts, error: "" });
            if (fetch) this.fetchError = history.fetch_error ?? "";
        } catch (error) {
            if (turn !== this._asked) return;
            Object.assign(this, { status: null, history: null, conflicts: null, error: error.message });
        }
        this.changed();
    }

    /** How a file of the folder stands: `"added"`, `"modified"`,
     * `"deleted"`, `"conflict"` or `null`. */
    changeOf(path) {
        if (!this.status) return null;
        if (this.status.conflicts.includes(path)) return "conflict";
        return this.status.changed.find((item) => item.path === path)?.change ?? null;
    }

    /** Why the commands cannot run now, or `true` when they can. */
    enabled() {
        if (!this.available) return "The folder is not under version control";
        if (this.busy) return this.busy;
        if (this.status?.merging) return "A sync is in progress: resolve its conflicts in the Conflicts panel";
        return true;
    }

    /** Show more commits in each group of the history. */
    async showMore() {
        this.limit += PAGE;
        await this.refresh();
    }

    /** The files a commit changed: an array, `"loading"`, `{error}`, or
     * `undefined` until asked (`loadCommit`). */
    commitFiles(commit) {
        return this._commitFiles.get(commit);
    }

    async loadCommit(commit) {
        if (this._commitFiles.has(commit)) return;
        this._commitFiles.set(commit, "loading");
        this.changed();
        try {
            this._commitFiles.set(commit, (await this.api(`commits/${commit}`)).changes);
        } catch (error) {
            this._commitFiles.set(commit, { error: error.message });
        }
        this.changed();
    }

    /** Run an operation as `label`, one at a time, then read the state
     * again. Rethrows its error. */
    async _run(label, operation, { files = false, fetch = false } = {}) {
        if (this.busy) throw new Error(this.busy);
        this.busy = label;
        this.changed();
        try {
            return await operation();
        } finally {
            this.busy = "";
            if (files) this.emit("files");
            await this.refresh({ fetch });
        }
    }

    /** Commit every change, with `message`. */
    commit(message) {
        return this._run("Committing…", () => this.api("commit", { method: "POST", body: { message } }));
    }

    /** Commit (with `message`, needed if something changed), merge the
     * remote's commits and send these. A conflict throws an `ApiError`
     * whose `body.conflicts` lists the files, the sync left in progress. */
    sync(message) {
        return this._run("Syncing…", () => this.api("sync", { method: "POST", body: message ? { message } : {} }),
            { files: true, fetch: true });
    }

    /** Resolve one conflicted file: `{path, choices | content | side}`. */
    resolve(body) {
        return this._run("Resolving…", () => this.api("resolve", { method: "POST", body }), { files: true });
    }

    /** Finish a sync whose conflicts are resolved. */
    finish() {
        return this._run("Finishing the sync…", () => this.api("sync/continue", { method: "POST" }),
            { files: true, fetch: true });
    }

    /** Give up a sync stopped by conflicts. */
    abort() {
        return this._run("Aborting the sync…", () => this.api("sync/abort", { method: "POST" }), { files: true });
    }

    /** Bring a file back as in the last commit, or in `from`. */
    restore(path, from) {
        return this._run("Restoring…", () => this.api("restore", { method: "POST", body: from ? { path, from } : { path } }),
            { files: true });
    }
}
