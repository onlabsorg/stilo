import { LitElement, html, css } from "lit";
import { base } from "./shared.js";
import { closeIcon, chevronIcon } from "../icons.js";
import { StiloController } from "../core/context.js";
import { valueKind, isContainer, children, describeValue } from "../core/variables.js";

/** The most values of one namespace, list or tuple shown; a note says how
 * many more there are. */
const MAX_CHILDREN = 200;

/** The key of a value in the pane's set of unfolded ones: the names that
 * lead to it. */
const keyOf = (path) => path.join("\u0000");

/**
 * Right pane: the names the open document binds and their values, by name,
 * from the `variables` service. A namespace, list or tuple shows what it is
 * and how many values it holds, and unfolds on a click to show them, each
 * folded again; everything starts folded. What is unfolded stays so while
 * the document is edited, and folds again when another one opens. An
 * undefined value shows its description as hover text.
 */
export class VariablesPane extends LitElement {
    static properties = {
        _expanded: { state: true },
    };

    static styles = [
        base,
        css`
            :host {
                display: flex;
                flex-direction: column;
                min-height: 0;
            }
            .list {
                flex: 1;
                overflow: auto;
                padding-bottom: 1rem;
            }
            .row {
                display: flex;
                align-items: baseline;
                gap: 0.5rem;
                width: 100%;
                min-height: 1.75rem;
                padding: 0.25rem 1rem 0.25rem calc(0.5rem + var(--depth, 0) * 1rem);
                border: 0;
                background: none;
                color: var(--text);
                font: inherit;
                text-align: left;
            }
            button.row {
                cursor: pointer;
            }
            button.row:hover {
                background: var(--hover);
            }
            .chevron,
            .spacer {
                display: flex;
                flex: none;
                align-self: center;
                width: 14px;
                transition: transform var(--transition);
            }
            .chevron .icon {
                width: 14px;
                height: 14px;
            }
            .chevron.open {
                transform: rotate(90deg);
            }
            .name {
                display: flex;
                flex: none;
                max-width: 50%;
                white-space: nowrap;
                font-weight: 500;
            }
            .name > span {
                overflow: hidden;
                text-overflow: ellipsis;
            }
            .value {
                flex: 1;
                min-width: 0;
                overflow: hidden;
                text-overflow: ellipsis;
                white-space: nowrap;
                font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
                font-size: 0.92em;
            }
            .value.muted {
                font-family: inherit;
                font-size: inherit;
                color: var(--text-muted);
            }
            .value.danger {
                font-family: inherit;
                font-size: inherit;
                color: var(--danger);
            }
            .more {
                color: var(--text-muted);
            }
        `,
    ];

    constructor() {
        super();
        this._expanded = new Set();
        this._path = null;
        this._stilo = new StiloController(this, (stilo) => [stilo.variables, stilo.document]);
    }

    willUpdate() {
        // Another document starts folded
        const path = this._stilo.stilo?.document.path ?? null;
        if (path !== this._path) this._expanded = new Set();
        this._path = path;
    }

    _toggle(key) {
        const expanded = new Set(this._expanded);
        expanded.has(key) ? expanded.delete(key) : expanded.add(key);
        this._expanded = expanded;
    }

    /** One value, and, unfolded, the values it holds. */
    _renderEntry({ name, value }, path) {
        const kind = valueKind(value);
        const text = describeValue(value);
        const tone = kind === "undefined" ? "danger" : ["text", "number", "boolean"].includes(kind) ? "" : "muted";
        const title = kind === "undefined" ? value.description : text;
        // The colon stays in view when a long name is cut short
        const label = html`<span class="name" title=${name}><span>${name}</span>:</span
            ><span class="value ${tone}" title=${title}>${text}</span>`;
        const style = `--depth: ${path.length - 1}`;
        if (!isContainer(value)) return html`<div class="row" style=${style}><span class="spacer"></span>${label}</div>`;
        const key = keyOf(path);
        const open = this._expanded.has(key);
        return html`<button class="row" style=${style} aria-expanded=${open} @click=${() => this._toggle(key)}>
                <span class="chevron ${open ? "open" : ""}">${chevronIcon}</span>${label}
            </button>
            ${open ? this._renderChildren(value, path) : ""}`;
    }

    _renderChildren(value, path) {
        const items = children(value);
        const more = items.length - MAX_CHILDREN;
        return html`${items.slice(0, MAX_CHILDREN).map((item) => this._renderEntry(item, [...path, item.name]))}
        ${more > 0
            ? html`<div class="row more" style="--depth: ${path.length}">
                  <span class="spacer"></span>… and ${more} more
              </div>`
            : ""}`;
    }

    render() {
        const variables = this._stilo.stilo?.variables.list ?? [];
        return html`
            <div class="pane-header">
                <span>Variables</span><span class="spacer"></span>
                <button
                    class="icon-button"
                    aria-label="Close"
                    title="Close"
                    @click=${() => this._stilo.stilo?.ui.openPane(null)}
                >
                    ${closeIcon}
                </button>
            </div>
            <div class="list">
                ${variables.length
                    ? variables.map((entry) => this._renderEntry(entry, [entry.name]))
                    : html`<div class="empty">No variables in this document.</div>`}
            </div>
        `;
    }
}
customElements.define("variables-pane", VariablesPane);
