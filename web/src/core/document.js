// The `document` service: the open documents, read from and saved to the
// server, and which of them is shown.

import { Service } from "./service.js";
import { baseName, isIn } from "./tree.js";
import { isDocument } from "../api.js";

/** Each reading of a document gets a number of its own, and with it a new
 * editor. */
let readings = 0;

/** One open document, or another file open as text, a tab of the top bar. Read-only for others: the
 * `document` service changes it. */
export class OpenDocument {
    constructor(stilo, path) {
        this._stilo = stilo;
        this.path = path;
        /** Changes when the document is read again: the app makes a new
         * editor for each. */
        this.id = ++readings;
        /** Its `<texl-editor>` (or `<text-file-editor>`), once it has the text, or `null`. It is kept,
         * hidden, while another document is shown. */
        this.element = null;
        /** Why it could not be read, or `""`. */
        this.error = "";
        /** Whether it has changes not saved yet (not counting a cell being edited). */
        this.dirty = false;
        /** Whether to read it again when it is next shown. */
        this.stale = false;
        this.etag = null;
    }

    /** What it is: a Texl document (`"document"`), or another file, edited
     * as text (`"text"`). */
    get kind() {
        return isDocument(this.path) ? "document" : "text";
    }

    /** Its name: the file's, without `.texl`. */
    get name() {
        return baseName(this.path).replace(/\.texl$/, "");
    }

    /** Whether it has changes not saved yet, a cell being edited included. */
    get unsaved() {
        return this.dirty || !!this.element?.editing;
    }

    /** Why it cannot be changed (the `tree` service's read-only providers;
     * a server that updates documents only), or `null` if it can. */
    get readOnly() {
        const reason = this._stilo.tree?.readOnlyReason(this.path) ?? null;
        if (reason !== null || this.kind === "document" || this._stilo.info.has("rewrite")) return reason;
        return "the server changes Texl documents only";
    }
}

/**
 * The documents open in the app (`list`), one of them shown, "the open
 * document" of the other services: its path, whether it has unsaved changes,
 * the error if it could not be read. Fires `open` ({path, text}) when a
 * document is shown and its text is in the editor, the first time and every
 * time it is shown again, and `save` ({path}) when one was saved. The router
 * shows documents (`load`); commands save, reload and close them.
 */
export class Document extends Service {
    constructor(stilo) {
        super();
        this._stilo = stilo;
        /** @type {OpenDocument[]} */
        this._list = [];
        /** @type {OpenDocument | null} the one shown */
        this._shown = null;
        /** @type {OpenDocument | null} the last one shown */
        this._recent = null;
        stilo.editor.on("edit", () => {
            if (!this._shown) return;
            this._shown.dirty = true;
            this._shown.stale = false;
            this.changed();
            stilo.ui.notify("");
        });
    }

    /** The open documents, in the order they were opened. */
    get list() {
        return [...this._list];
    }

    /** The path of the document shown last, still open, or `null`: where to
     * go back to from a view. */
    get recent() {
        return (this._list.includes(this._recent) ? this._recent : this._list.at(-1))?.path ?? null;
    }

    /** The shown document's path, or `null`. */
    get path() {
        return this._shown?.path ?? null;
    }

    /** What the shown document is, `"document"` or `"text"`
     * (`OpenDocument.kind`), or `null` if none is shown. */
    get kind() {
        return this._shown?.kind ?? null;
    }

    /** Why the document could not be read, or `""`. */
    get error() {
        return this._shown?.error ?? "";
    }

    /** Whether it has changes not saved yet (not counting a cell being edited). */
    get dirty() {
        return !!this._shown?.dirty;
    }

    /** Why the shown document cannot be changed (the `tree` service's
     * read-only providers), or `null` if it can, or if none is shown. The
     * editor shows it in read-only mode; it cannot be saved. It follows the
     * providers: views showing it watch `tree` too. */
    get readOnly() {
        return this._shown?.readOnly ?? null;
    }

    /** Whether it has changes not saved yet, a cell being edited included. */
    get unsaved() {
        return !!this._shown && (this._shown.dirty || this._stilo.editor.editing);
    }

    /** Whether any open document has changes not saved yet, a cell being
     * edited included. */
    get anyUnsaved() {
        return this.unsaved || this._list.some((doc) => doc.unsaved);
    }

    /** The open documents that are the item at `path` of the tree, or in it. */
    within(path) {
        return this._list.filter((doc) => isIn(doc.path, path));
    }

    /**
     * Show the document at `path` (`null`: none), opened if it is not yet.
     * The others stay open, each with its editor: unsaved changes, undo
     * history and selection are there when they are shown again. Used by the
     * router: open documents with `router.go`, so the address follows.
     */
    async load(path) {
        let doc = path ? this._list.find((d) => d.path === path) : null;
        if (path && !doc) this._list.push((doc = new OpenDocument(this._stilo, path)));
        this._shown = doc ?? null;
        if (!doc) {
            this._reset();
            this.changed();
        } else {
            this._recent = doc;
            if (doc.element && !doc.stale) await this._showAgain(doc);
            else await this._read(doc);
        }
    }

    /** Forget what the services hold of the document shown before. */
    _reset() {
        const { editor, ui, comments, errors, variables } = this._stilo;
        editor.reset();
        ui.notify("");
        comments.clear();
        errors.clear();
        variables.clear();
        ui.setSource(null);
    }

    /** Read the shown document from the server, in a new editor. */
    async _read(doc) {
        const { editor, transport } = this._stilo;
        const id = (doc.id = ++readings);
        doc.element = null;
        doc.error = "";
        doc.dirty = false;
        doc.stale = false;
        doc.etag = null;
        this._reset();
        this.changed();
        // Another document may be shown meanwhile, or this one read again
        const current = () => this._shown === doc && doc.id === id;
        try {
            const { text, etag } = await transport.readFile(doc.path, { strict: doc.kind === "text" });
            if (!current()) return;
            const element = await editor.whenReady();
            if (!element || !current()) return;
            doc.etag = etag;
            doc.element = element;
            element.value = text;
            this.emit("open", { path: doc.path, text });
            element.focus();
        } catch (error) {
            if (!current()) return;
            doc.error = error.status === 404 ? `${doc.kind === "text" ? "File" : "Document"} /${doc.path} not found.` : error.message;
            this.changed();
        }
    }

    /** Show a document again in the editor it has. It is rendered again,
     * as the documents it imports may have changed. */
    async _showAgain(doc) {
        const { editor, ui, errors, variables } = this._stilo;
        const { element } = doc;
        this._reset();
        editor.attach(element);
        errors.set(element.errors);
        variables.set(element.data);
        this.changed();
        this.emit("open", { path: doc.path, text: element.value });
        element.refresh();
        await ui.settled(); // a hidden element cannot take the focus
        if (this._shown === doc && doc.element === element) element.resume();
    }

    /** Save a document, by default the one shown, the cell being edited
     * included. A cell that refuses its edit stops the save; a document
     * changed on the server meanwhile is not overwritten. The status says how
     * it went: a save that did not happen is a warning when the user can fix
     * it here (a read-only document, a cell to correct), an error when the
     * server refused it or could not be reached. */
    async save(path = this.path) {
        const { editor, ui, transport } = this._stilo;
        const doc = this._list.find((d) => d.path === path);
        const element = doc === this._shown ? editor.element : doc?.element;
        if (!doc || !element) return;
        // The status is about the document shown: of another, say which
        const notify = (message, options) => ui.notify(doc === this._shown ? message : `${doc.name}: ${message}`, options);
        const readOnly = doc.readOnly;
        if (readOnly !== null) {
            notify(`Not saved: read-only (${readOnly})`, { level: "warning" });
            return;
        }
        if (element.editing) {
            if (!(await element.runCommand("commit"))) {
                if (doc === this._shown) ui.setSource(null);
                notify("Not saved: correct the cell being edited", { level: "warning" });
                return;
            }
            doc.dirty = true; // the edits of a hidden editor are not heard
        }
        notify("Saving…");
        try {
            doc.etag = await transport.updateFile(doc.path, element.value, doc.etag);
            doc.dirty = false;
            this.changed();
            notify("Saved");
            this.emit("save", { path: doc.path });
        } catch (error) {
            this.changed();
            notify(error.status === 412 ? "Not saved: changed on the server, reload it" : `Not saved: ${error.message}`, {
                level: "error",
            });
        }
    }

    /** Save every open document, or those of `docs`, that has unsaved
     * changes. Resolves to whether none is left; the first that is not saved
     * stops it, with the reason in the status. */
    async saveAll(docs = this._list) {
        for (const doc of [...docs]) {
            if (!doc.unsaved) continue;
            await this.save(doc.path);
            if (doc.unsaved) return false;
        }
        return true;
    }

    /** Read the document again, after confirming if it has unsaved changes. */
    async reload() {
        const doc = this._shown;
        if (!doc) return;
        if (doc.dirty && !(await this._stilo.ui.confirm("Discard unsaved changes?", { ok: "Discard", danger: true }))) return;
        if (doc === this._shown) await this._read(doc);
    }

    /** The files changed on the server: read the open documents again, those
     * not shown when they are next shown. One with unsaved changes stays as
     * it is. */
    async refresh() {
        for (const doc of this._list) if (doc !== this._shown && !doc.unsaved) doc.stale = true;
        if (this._shown && !this.unsaved) await this._read(this._shown);
    }

    /** Close a document, by default the one shown, after confirming if it has
     * unsaved changes. Resolves to whether it was closed. */
    async close(path = this.path) {
        const doc = this._list.find((d) => d.path === path);
        if (!doc) return false;
        if (doc.unsaved && !(await this._stilo.ui.confirm(`Discard unsaved changes to ${doc.name}?`, { ok: "Discard", danger: true }))) return false;
        await this.drop([doc]);
        return true;
    }

    /** Close documents of the list without asking. In place of the one shown
     * comes the next one, or else the one before, or none. */
    async drop(docs) {
        const { router } = this._stilo;
        const i = this._list.indexOf(this._shown);
        const kept = (doc) => !docs.includes(doc);
        const next = this._list.slice(i + 1).find(kept) ?? this._list.slice(0, Math.max(i, 0)).findLast(kept) ?? null;
        this._list = this._list.filter(kept);
        // The address of a closed document is replaced, not kept behind
        if (this._shown && !kept(this._shown)) await router.replace({ root: router.root, doc: next?.path ?? null });
        else this.changed();
    }

    /** An item of the tree moved from `from` to `to`: follow it with the open
     * documents in it, which are read again. The router's address is the
     * caller's to replace. */
    async follow(from, to) {
        const moved = this.within(from);
        if (!moved.length) return;
        const paths = moved.map((doc) => to + doc.path.slice(from.length));
        // A document that was open at a new path was not there: it gives way
        this._list = this._list.filter((doc) => moved.includes(doc) || !paths.includes(doc.path));
        moved.forEach((doc, i) => {
            doc.path = paths[i];
            doc.stale = true;
        });
        if (moved.includes(this._shown)) await this._read(this._shown);
        else this.changed();
    }

    /** Forget the unsaved changes of the document shown (it is going away):
     * shown again, it is read again. */
    discard() {
        if (!this._shown?.dirty) return;
        this._shown.dirty = false;
        this._shown.stale = true;
        this.changed();
    }
}
