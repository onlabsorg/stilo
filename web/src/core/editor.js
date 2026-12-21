// The `editor` service: the `<texl-editor>` of the open document (of another
// file open as text, its `<text-file-editor>`).

import { Service } from "./service.js";
import { parseDocument, renderHtml } from "../editor/index.js";

/** The editor's events the service passes on, under the same names, except
 * `change` (an edit), passed on as `edit`. */
const EVENTS = {
    change: "edit",
    "comments-click": "comments-click",
    "errors-change": "errors-change",
    "data-change": "data-change",
    "error-click": "error-click",
    "selection-change": "selection-change",
    "mark-click": "mark-click",
};

/**
 * @typedef {object} Mark
 * @property {string} cell - The name of the cell it is on.
 * @property {string} text - A short text, shown in the cell's right margin.
 * @property {"accent" | "warning" | "danger"} [tone] - Its colour.
 * @property {string} [title] - Its hover text.
 */

/**
 * Every open document has a `<texl-editor>` of its own, so value, undo
 * history and selection are its own; the one of the document shown is
 * attached here, by the view that makes it (or by `document`, shown again); the
 * service passes on its events (`edit`, `comments-click`, `errors-change`,
 * `error-click`, `selection-change`, `mark-click`, `data-change`, with
 * the editor's
 * `detail`) and lets others use it without holding on to the element.
 * Mark providers (`decorate`) put marks on its cells.
 */
export class Editor extends Service {
    constructor(stilo) {
        super();
        this._stilo = stilo;
        this._element = null;
        this._stops = [];
        /** The mark providers (`decorate`). */
        this._decorators = [];
        this._newWait();
        this.on("edit", () => this.applyMarks());
    }

    /**
     * Add a mark provider: `provider(doc)` returns the marks of the open
     * document, `[{cell, text, tone?, title?}]`, each on a cell by its name,
     * shown in the cell's right margin; a click on one fires `mark-click`
     * (`{line, cell, mark}`). `doc` is `{path, value, cells}`, the cells as
     * the file format reads them (`{name, type, texl, ...}`) with their
     * `line`. Asked when a document opens, after every edit, and on
     * `invalidate()`. Returns the function that removes it.
     * @param {(doc: {path: string, value: string, cells: object[]}) => Mark[]} provider
     * @returns {() => void}
     */
    decorate(provider) {
        const entry = { provider };
        this._decorators.push(entry);
        this.applyMarks();
        return () => {
            const i = this._decorators.indexOf(entry);
            if (i < 0) return;
            this._decorators.splice(i, 1);
            this.applyMarks();
        };
    }

    /** Ask the mark providers again: what they return has changed. */
    invalidate() {
        this.applyMarks();
    }

    /** The marks of the open document from every provider, by cell name
     * (lowercase), as the editor takes them (`marks`). */
    marks() {
        const path = this._stilo.document?.path;
        if (!path || !this._element || !this._decorators.length || !this._hasCells) return {};
        const value = this._element.value;
        const cells = parseDocument(value).map((cell, i) => ({ ...cell, line: i + 1 }));
        const byName = {};
        for (const { provider } of this._decorators) {
            let marks;
            try {
                marks = provider({ path, value, cells }) ?? [];
            } catch (error) {
                console.error("Stilo: a mark provider failed", error);
                continue;
            }
            for (const mark of marks) {
                const name = mark?.cell?.toLowerCase();
                if (name) (byName[name] ??= []).push(mark);
            }
        }
        return byName;
    }

    /** Whether the open file has cells: a text file has none, whatever its
     * text looks like. */
    get _hasCells() {
        return this._stilo.document?.kind !== "text";
    }

    /** Give the editor the marks of the providers. */
    applyMarks() {
        if (this._element) this._element.marks = this.marks();
    }

    _newWait() {
        this._ready = new Promise((resolve) => (this._resolve = resolve));
    }

    /** The editor element, or `null` while there is none. */
    get element() {
        return this._element;
    }

    /** The document's text in the editor, as it would be saved. */
    get value() {
        return this._element?.value ?? "";
    }

    /** The selected line and the name of its cell, with the open
     * document's path, `{path, line, cell}` (the editor's `selection`), or
     * `null` without an editor. `cell` is `null` on a line without a name
     * (past the last cell, or text before the first marker). */
    get selection() {
        const selection = this._element?.selection;
        return selection ? { path: this._stilo.document?.path ?? null, ...selection } : null;
    }

    /** The line (from 1) of the cell named `cell` (without case) in the
     * open document, or `null` if it has none. */
    lineOf(cell) {
        const name = String(cell ?? "").toLowerCase();
        if (!name || !this._element || !this._hasCells) return null;
        const index = parseDocument(this._element.value).findIndex((c) => c.name?.toLowerCase() === name);
        return index < 0 ? null : index + 1;
    }

    /** The open document as rendered, the HTML of its cells (the editor's
     * `renderedHtml`); `""` without an editor. */
    async renderedHtml(options) {
        return this._element ? this._element.renderedHtml(options) : "";
    }

    /**
     * Render the text of a Texl document, not the open one, as Stilo renders
     * documents, and return the HTML its cells show, as `renderedHtml` does
     * (`renderHtml`, docs/component/api.md): for a document shown in a panel
     * or a view (a message, a preview). It renders as the document at `url`,
     * by default the open document's (or the server's root without one), so
     * relative imports resolve from there; imports go through the transport.
     * @param {string} text
     * @param {{url?: string, hidden?: boolean}} [options]
     * @returns {Promise<string>}
     */
    renderHtml(text, { url, hidden = false } = {}) {
        const { transport, document } = this._stilo;
        const base = url ?? transport.documentUrl(document?.path ?? "");
        return renderHtml(text, { url: base, loader: transport.loader, hidden });
    }

    /** Whether a cell is being edited. */
    get editing() {
        return !!this._element?.editing;
    }

    /**
     * Attach the editor element the view made (or `null`).
     * @param {HTMLElement | null} element
     */
    attach(element) {
        if (element === this._element) return;
        for (const stop of this._stops) stop();
        this._stops = [];
        this._element = element ?? null;
        if (this._element) {
            for (const [from, to] of Object.entries(EVENTS)) {
                const listener = (e) => this.emit(to, e.detail);
                this._element.addEventListener(from, listener);
                this._stops.push(() => element.removeEventListener(from, listener));
            }
            this._resolve(this._element);
        }
        this.changed();
    }

    /** Let go of the editor: another document is coming, in its own. Who
     * waits for the old one gets `null`. */
    reset() {
        this.attach(null);
        this._resolve(null);
        this._newWait();
    }

    /** The next editor attached (or the one attached now), or `null` if a
     * new document comes first. */
    whenReady() {
        return this._element ? Promise.resolve(this._element) : this._ready;
    }

    /** The editor once the window shows the latest state (`ui.settled`),
     * or `null`. */
    async settled() {
        await this._stilo.ui.settled();
        return this._element;
    }

    focus() {
        this._element?.focus();
    }

    /** Select a line (from 1), back in the editor view, and focus it. */
    async reveal(line) {
        this._stilo.ui.setSource(null);
        const element = await this.settled();
        element?.select(line);
        element?.focus();
    }

    /**
     * Go to a place: a line or a cell (by name) of a document, opening it
     * first if it is not the open one, as a link does; a document inside a
     * packed package too. The place is `{path?, uri?, line?, cell?}`: the
     * document by its path or its public URL (the open one without either),
     * and in it the cell named `cell` or else line `line`. Resolves to
     * whether it got there: `false` if the document cannot be read or has
     * no such cell.
     * @param {{path?: string, uri?: string, line?: number, cell?: string}} place
     * @returns {Promise<boolean>}
     */
    async goTo({ path, uri, line, cell } = {}) {
        const { router, document, transport } = this._stilo;
        const target = uri ? transport.documentPath(new URL(uri)) : (path ?? document.path);
        if (!target) return false;
        if (target !== document.path) await router.go({ root: router.root, doc: target });
        if (target !== document.path || document.error) return false;
        if (!(await this.whenReady())) return false;
        const found = cell ? this.lineOf(cell) : (line ?? 1);
        if (found === null) return false;
        await this.reveal(found);
        return true;
    }

    /** Run a command of the editor (`runCommand`, docs/component/api.md),
     * back in the editor view. */
    runCommand(name) {
        const element = this._element;
        if (!element) return;
        this._stilo.ui.setSource(null);
        element.focus();
        return element.runCommand(name);
    }
}
