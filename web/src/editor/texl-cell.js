import { LitElement, html, css } from "lit";
import { unsafeHTML } from "lit/directives/unsafe-html.js";
import { sanitizeOutput } from "./errors.js";

/**
 * Base class of all cells.
 *
 * A cell has two modes:
 * - render mode shows `output`, the text that Texl rendered from the cell's
 *   source, set by the editor;
 * - edit mode shows the cell's own editing widget.
 *
 * The editor owns the document; a cell only receives its Texl source
 * (`texl`) and reports a new one with a `cell-change` event when an edit is
 * committed. Subclasses override:
 * - `fromTexl(texl)`: reads the cell's input from its Texl source;
 * - `toTexl()`: produces the Texl source from the current input;
 * - `renderEditor()`: the editing widget (the base only shows a notice);
 * - the static `viewHtml(output, errorMessages)`, rarely: the HTML a
 *   rendering of the cell shows, sanitised; the base sanitises `output`
 *   (the editor's `renderedHtml()` uses it too, so an export shows what
 *   the cell shows);
 * - `renderView()`, rarely: the view around it (the base shows `viewHtml`).
 * They also set the static `type`, and `label` and `icon`, which the
 * editor shows in the left margin and in the menu of cell types, and may
 * set `key`, the key that changes a selected cell to the type and edits it.
 *
 * A type may need a source of a certain shape (a table, a formula): it
 * overrides the static `accepts(source)` and says what it needs in
 * `needs`. White space and HTML comments around the content never make a
 * source unacceptable. The editor offers a type change only to the types
 * that accept the cell's source, and a cell refuses to commit a changed
 * source its type does not accept: it stays in edit mode and shows why
 * (`inputError(texl)`), as Excel does with an invalid formula.
 *
 * Reactive properties are declared in `static properties` and initialised in
 * the constructor (not as class fields, which would shadow Lit's accessors).
 */
export class TexlCell extends LitElement {
    /** The cell type written in the marker. Subclasses set it. */
    static type = "";

    /** The name of the type shown to the user; the type if empty. */
    static label = "";

    /** The type's icon: a Lit template of a 24×24 SVG drawn with strokes. */
    static icon = html`<svg viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="16" rx="2" /></svg>`;

    /**
     * The key that changes the selected cell to this type and edits it, e.g.
     * "=" for formulas; empty for none. Not inherited: a subclass sets its own.
     */
    static key = "";

    /**
     * The label of the command that changes the selected cell to this type
     * and edits it (`make-<type>`), e.g. "Make it a formula and edit"; if
     * empty, "Change to <label> and edit".
     */
    static commandLabel = "";

    /** What the type needs of a source, e.g. "a table"; empty if it accepts any. */
    static needs = "";

    /**
     * A document the type's cells import, or null: `{url, source}`, the
     * imported path (or the end of it) and the tag that imports it. When a cell of the type is
     * first written with content and no cell's source mentions `url`, the
     * editor adds a formula cell with `source` at the top of the document.
     * @type {{url: string, source: string} | null}
     */
    static requires = null;

    /**
     * Whether the type can edit and show `source`. The base accepts any
     * source; a type that needs a shape overrides it.
     * @param {string} source
     * @returns {boolean}
     */
    static accepts(source) {
        return true;
    }

    static properties = {
        texl: { type: String },
        output: { type: String },
        /** What each tag of the cell output in the last rendering, by its source. */
        tagOutputs: { attribute: false },
        /** The hover text of the errors marked in `output`, by index. */
        errorMessages: { attribute: false },
        mode: { type: String, reflect: true },
        selected: { type: Boolean, reflect: true },
        /** Why the last commit was refused, or empty. */
        _error: { state: true },
    };

    // Lined paper: every cell is at least one line high and ruled below.
    static styles = css`
        :host {
            display: block;
            box-sizing: border-box;
            min-height: var(--texl-line-height, 2rem);
            border-left: 3px solid transparent;
            border-bottom: 1px solid var(--texl-line, #e4e6ea);
            padding: 0.25rem 0.75rem;
            line-height: 1.5rem;
        }
        /* Selected: a light wash and a faint rounded ring */
        :host([selected]) {
            border-radius: 4px;
            background: var(--texl-selected-bg, rgb(37 99 235 / 0.05));
            box-shadow: inset 0 0 0 1px var(--texl-selected-ring, rgb(37 99 235 / 0.35));
        }
        /* Editing: the source takes the place of the output on the line, on a
           faint gray tint with the accent bar */
        :host([mode="edit"]) {
            border-radius: 0;
            border-left-color: var(--texl-accent, #2563eb);
            background: var(--texl-edit-bg, #f8f9fb);
            box-shadow: none;
        }
        /* The document's typography: one open sans font, justified
           paragraphs, tables ruled as in a printed report */
        .view {
            font-family: var(--texl-font, "Atkinson Hyperlegible Next Variable", "Atkinson Hyperlegible Next", Verdana, sans-serif);
            font-size: var(--texl-font-size, 0.97rem);
            font-optical-sizing: auto;
            line-height: 1.6;
            text-rendering: optimizeLegibility;
        }
        .view > :first-child {
            margin-top: 0;
        }
        .view > :last-child {
            margin-bottom: 0;
        }
        .view :is(h1, h2, h3, h4, h5, h6, th) {
            font-family: var(--texl-heading-font, var(--texl-font, "Atkinson Hyperlegible Next Variable", "Atkinson Hyperlegible Next", Verdana, sans-serif));
            font-weight: 700;
        }
        .view :is(h1, h2, h3, h4, h5, h6) {
            line-height: 1.25;
        }
        .view h1 {
            font-size: 1.7em;
            margin: 0.9em 0 0.4em;
        }
        .view h2 {
            font-size: 1.25em;
            margin: 1.2em 0 0.45em;
        }
        .view h3 {
            font-size: 1.04em;
            margin: 1.1em 0 0.35em;
        }
        .view :is(h4, h5, h6) {
            font-size: 1em;
            margin: 1em 0 0.3em;
        }
        /* A title that starts a cell keeps some room from the text of the
           cell above */
        .view > :is(h1, h2, h3, h4, h5, h6):first-child {
            margin-top: 0.5em;
        }
        .view :is(p, ul, ol, blockquote, pre) {
            margin: 0 0 0.7em;
        }
        /* Paragraphs justified; hyphenation (where the browser has it for
           the page's language) keeps narrow lines from opening gaps */
        .view :is(p, li) {
            text-align: justify;
            hyphens: auto;
            -webkit-hyphens: auto;
        }
        .view :is(ul, ol) {
            padding-left: 1.5em;
        }
        .view li {
            margin: 0.15em 0;
        }
        .view li::marker {
            color: var(--texl-text-muted, #687085);
        }
        .view strong {
            font-weight: 700;
        }
        .view a {
            color: var(--texl-accent, #2563eb);
            text-decoration-thickness: 1px;
            text-underline-offset: 0.18em;
            text-decoration-color: color-mix(in srgb, currentColor 45%, transparent);
        }
        /* Sub- and superscripts do not open up the line */
        .view :is(sub, sup) {
            position: relative;
            font-size: 0.72em;
            line-height: 0;
            vertical-align: baseline;
        }
        .view sub {
            bottom: -0.25em;
        }
        .view sup {
            top: -0.45em;
        }
        /* Tables: full width less a small margin on each side; a strong rule
           above and below, a thin one under the header, hairlines between
           rows. A table wider than the cell (on a phone) scrolls sideways
           in its box (sanitizeOutput), rather than breaking its words */
        .view .table-box {
            margin: 0.6em var(--texl-table-inset, 1em) 1em;
            overflow-x: auto;
            overscroll-behavior-x: contain;
        }
        .view table {
            width: calc(100% - 2 * var(--texl-table-inset, 1em));
            border-collapse: collapse;
            margin: 0.6em var(--texl-table-inset, 1em) 1em;
            font-size: 0.92em;
            line-height: 1.35;
            font-variant-numeric: tabular-nums lining-nums;
            border-top: 1.5px solid var(--texl-rule, #1d2330);
            border-bottom: 1.5px solid var(--texl-rule, #1d2330);
        }
        .view .table-box > table {
            width: 100%;
            margin: 0;
        }
        /* Words stay whole: a long one makes the table wider, not broken */
        .view :is(th, td) {
            padding: 0.32em 0.9em;
            overflow-wrap: break-word;
        }
        .view :is(th, td):first-child {
            padding-left: 0.15em;
        }
        .view :is(th, td):last-child {
            padding-right: 0.15em;
        }
        .view th {
            vertical-align: bottom;
        }
        .view td {
            vertical-align: top;
        }
        .view th:not([align]) {
            text-align: left;
        }
        .view thead tr:last-child th {
            border-bottom: 1px solid var(--texl-rule, #1d2330);
        }
        .view tbody tr + tr td {
            border-top: 1px solid var(--texl-line, #e4e6ea);
        }
        /* Captions (HTML only for now) below, left-aligned with the table,
           in the text colour */
        .view caption {
            caption-side: bottom;
        }
        .view :is(caption, figcaption) {
            padding-top: 0.5em;
            text-align: left;
            font-size: 0.88em;
            line-height: 1.4;
        }
        .view figure {
            margin: 0.6em var(--texl-table-inset, 1em) 1em;
        }
        /* A returned undefined value: an error */
        .view .undefined-value {
            padding: 0 0.2em;
            border-radius: 3px;
            background: var(--texl-error-bg, rgb(220 38 38 / 0.1));
            color: var(--texl-error, #b91c1c);
            cursor: pointer;
        }
        .view code {
            font-family: var(--texl-mono, ui-monospace, monospace);
            font-size: 0.88em;
            background: var(--texl-edit-bg, #f8f9fb);
            padding: 0.1em 0.3em;
            border-radius: 4px;
        }
        .view pre code {
            padding: 0;
            background: none;
        }
        .view blockquote {
            margin-left: 0;
            padding-left: 0.9em;
            border-left: 3px solid var(--texl-line, #e4e6ea);
            color: var(--texl-text-muted, #687085);
        }
        .no-editor {
            color: #999;
        }
        .input-error {
            margin: 0.25rem 0 0;
            font-size: 0.85em;
            color: var(--texl-error, #c2410c);
        }
    `;

    constructor() {
        super();
        this.texl = "";
        this.output = "";
        this.tagOutputs = new Map();
        this.errorMessages = [];
        /**
         * Set by the editor: why a new source cannot be committed given the
         * rest of the document, or an empty string.
         * @type {((texl: string) => string) | null}
         */
        this.commitError = null;
        this.mode = "render";
        this.selected = false;
        this._error = "";
    }

    willUpdate(changed) {
        if (changed.has("mode")) this._error = "";
        if (changed.has("mode") && this.mode === "edit") this.fromTexl(this.texl);
    }

    updated(changed) {
        if (changed.has("mode") && this.mode === "edit") this.focusEditor();
    }

    /** Reads the cell's input from its Texl source. */
    fromTexl(texl) {
        this.input = texl;
    }

    /** Returns the Texl source for the current input. */
    toTexl() {
        return this.input ?? "";
    }

    /**
     * Why `texl`, the source of the current input, cannot be committed, or
     * an empty string. The base refuses a source its type does not accept.
     * @param {string} texl
     * @returns {string}
     */
    inputError(texl) {
        const cellType = /** @type {typeof TexlCell} */ (this.constructor);
        if (cellType.accepts(texl)) return "";
        const { needs, label, type } = cellType;
        return `A ${(label || type).toLowerCase()} cell needs ${needs}: correct it, or press Escape to discard the changes.`;
    }

    /**
     * Leaves edit mode; reports the new source if `commit` and it changed.
     * A changed source that `inputError` or `commitError` refuses is not
     * committed: the cell stays in edit mode and shows the error.
     */
    exitEdit(commit = true) {
        if (this.mode !== "edit") return;
        if (commit) {
            const texl = this.toTexl();
            const error = texl !== this.texl ? this.inputError(texl) || (this.commitError?.(texl) ?? "") : "";
            if (error) {
                this._error = error;
                return;
            }
            if (texl !== this.texl) {
                this.dispatchEvent(
                    new CustomEvent("cell-change", {
                        detail: { texl },
                        bubbles: true,
                        composed: true,
                    }),
                );
            }
        }
        this.dispatchEvent(new CustomEvent("cell-exit", { bubbles: true, composed: true }));
    }

    /** Moves the keyboard focus into the editing widget. */
    focusEditor() {
        this.renderRoot.querySelector("textarea, input")?.focus();
    }

    render() {
        if (this.mode !== "edit") return this.renderView();
        const error = this._error ? html`<p class="input-error" role="alert">${this._error}</p>` : "";
        return html`${this.renderEditor()}${error}`;
    }

    /** The editing widget. Subclasses override it. */
    renderEditor() {
        return html`<p class="no-editor">No editor is defined for this cell type.</p>`;
    }

    /**
     * The HTML a cell of this type shows for `output`, sanitised: documents
     * are untrusted. `errorMessages` are the hover texts of the errors marked
     * in it. A type that shows its output differently (as Markdown, say)
     * overrides it; the result must go through `sanitizeOutput`.
     * @param {string} output
     * @param {string[]} [errorMessages]
     * @returns {string}
     */
    static viewHtml(output, errorMessages = []) {
        return sanitizeOutput(output, errorMessages);
    }

    /** Shows the cell's `viewHtml`. */
    renderView() {
        const content = /** @type {typeof TexlCell} */ (this.constructor).viewHtml(this.output, this.errorMessages);
        return html`<div class="view">${unsafeHTML(content)}</div>`;
    }
}
