import { LitElement, html, css } from "lit";
import { Compartment, EditorSelection, EditorState } from "@codemirror/state";
import { EditorView, keymap, lineNumbers } from "@codemirror/view";
import { indentWithTab, redo, undo } from "@codemirror/commands";
import { indentUnit } from "@codemirror/language";
import { codeEditor } from "./code-editor.js";
import { codeHighlighting } from "./code-theme.js";
import { languageOf } from "./languages.js";

const BOM = "\uFEFF";

/** The line break most lines of `text` end with. */
function lineBreakOf(text) {
    const all = text.match(/\r\n?|\n/g) ?? [];
    const count = (lineBreak) => all.filter((b) => b === lineBreak).length;
    return ["\n", "\r\n", "\r"].reduce((best, b) => (count(b) > count(best) ? b : best));
}

/**
 * The editor of a text file that is not a Texl document: the source editor
 * of the cells on the whole file, with line numbers and the highlighting of
 * the file's language, known from its name (`path`).
 *
 * It has the part of `<texl-editor>`'s interface that the app's services
 * use, so that a text file opens, saves and closes as a document does;
 * what is about cells and rendering is empty. It fires `change` on an edit
 * and `selection-change` (`{line, cell: null}`) when the cursor changes line.
 *
 * `value` is the text as it was set until it is edited. An edited text keeps
 * its byte order mark and its line breaks (the most frequent one, if they
 * are mixed).
 */
export class TextFileEditor extends LitElement {
    static properties = {
        path: { type: String },
        readonly: { type: Boolean },
    };

    /** The commands `runCommand` takes. */
    static commands = { undo, redo };

    static styles = css`
        :host {
            display: flex;
            flex-direction: column;
            min-height: 0;
            overflow: hidden;
        }
        .editor {
            flex: 1;
            min-height: 0;
        }
        .cm-editor {
            height: 100%;
        }
        .cm-editor.cm-focused {
            outline: none;
        }
        .cm-scroller {
            font-family: var(--texl-mono, ui-monospace, monospace);
            font-size: 13px;
            line-height: 1.5;
        }
        .cm-content {
            padding: 0.75rem 0;
        }
        .cm-editor .cm-line {
            padding: 0 1rem 0 0.5rem;
        }
        .cm-editor .cm-gutters {
            background: var(--texl-paper, transparent);
            border: none;
            color: var(--texl-line-number, #9097a6);
        }
        .cm-editor .cm-lineNumbers .cm-gutterElement {
            min-width: 2.5rem;
            padding: 0 0.5rem 0 0.75rem;
        }
    `;

    constructor() {
        super();
        this.path = "";
        this.readonly = false;
        this._language = new Compartment();
        this._readonly = new Compartment();
        this._line = 1;
        /** @type {EditorView | null} */
        this._view = null;
        this.value = "";
    }

    /** The text of the file, as it would be saved. */
    get value() {
        const { doc } = this._state;
        if (doc.eq(this._saved)) return this._text;
        const text = doc.sliceString(0, doc.length, this._lineBreak);
        return this._text.startsWith(BOM) ? BOM + text : text;
    }

    /** Setting it starts a new undo history. */
    set value(text) {
        this._text = text ?? "";
        const content = this._text.startsWith(BOM) ? this._text.slice(1) : this._text;
        this._lineBreak = lineBreakOf(content);
        const state = EditorState.create({ doc: content, extensions: this._extensions(content) });
        this._saved = state.doc;
        this._line = 1;
        if (this._view) this._view.setState(state);
        else this._initial = state;
        this._loadLanguage();
    }

    get _state() {
        return this._view?.state ?? this._initial;
    }

    _extensions(content) {
        return [
            lineNumbers(),
            this._readonly.of(EditorState.readOnly.of(this.readonly)),
            // Tab indents as the file's first indented line (a Makefile needs tabs)
            indentUnit.of(/^(\t| {2,8})\S/m.exec(content)?.[1] ?? "    "),
            keymap.of([indentWithTab]),
            codeEditor({
                language: [this._language.of([]), codeHighlighting],
                onUpdate: (update) => this._onUpdate(update),
            }),
        ];
    }

    _onUpdate(update) {
        if (update.docChanged) this._fire("change");
        const { selection } = this;
        if (selection.line === this._line) return;
        this._line = selection.line;
        this._fire("selection-change", { line: selection.line, cell: null });
    }

    _fire(name, detail) {
        this.dispatchEvent(new CustomEvent(name, { detail, bubbles: true, composed: true }));
    }

    /** Highlight the file in its language, once that is loaded; without
     * one, or if it cannot be loaded, it stays plain text. */
    async _loadLanguage() {
        const { path } = this;
        const language = languageOf(path ?? "");
        let support = [];
        try {
            support = language ? await language.load() : [];
        } catch (error) {
            console.warn(`Stilo: no highlighting for ${language.name}`, error);
        }
        if (path === this.path) this._reconfigure(this._language, support);
    }

    _reconfigure(compartment, extension) {
        const spec = { effects: compartment.reconfigure(extension) };
        if (this._view) this._view.dispatch(spec);
        else this._initial = this._initial.update(spec).state;
    }

    render() {
        return html`<div class="editor"></div>`;
    }

    firstUpdated() {
        this._view = new EditorView({
            state: this._initial,
            parent: this.renderRoot.querySelector(".editor"),
            root: this.renderRoot,
        });
        if (this._focus) this._view.focus();
    }

    updated(changed) {
        if (changed.has("readonly")) this._reconfigure(this._readonly, EditorState.readOnly.of(this.readonly));
        if (changed.has("path")) this._loadLanguage();
    }

    focus() {
        this._focus = true; // once there is a view
        this._view?.focus();
    }

    /** Shown again after being hidden: measure the lines again. */
    refresh() {
        this._view?.requestMeasure();
    }

    resume() {
        this.focus();
    }

    /** The line of the cursor (from 1); a text file has no cells. */
    get selection() {
        const { doc, selection } = this._state;
        return { line: doc.lineAt(selection.main.head).number, cell: null };
    }

    /** Put the cursor at the start of a line (from 1), in view. */
    select(line) {
        const { doc } = this._state;
        const { from } = doc.line(Math.min(Math.max(1, line), doc.lines));
        this._view?.dispatch({ selection: EditorSelection.cursor(from), scrollIntoView: true });
    }

    /** Run `undo` or `redo`; `false` for any other command, or if there is
     * nothing to undo or redo. */
    runCommand(name) {
        const command = Object.hasOwn(TextFileEditor.commands, name) ? TextFileEditor.commands[name] : null;
        return !!(command && this._view && command(this._view));
    }

    // What the services ask of an editor and a text file does not have: a
    // cell being edited, a rendering with its errors and names

    get editing() {
        return false;
    }

    get errors() {
        return [];
    }

    get data() {
        return {};
    }

    get rendered() {
        return Promise.resolve();
    }

    async renderedHtml() {
        return "";
    }
}
if (!customElements.get("text-file-editor")) customElements.define("text-file-editor", TextFileEditor);
