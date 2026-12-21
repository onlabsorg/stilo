import { LitElement, html, css } from "lit";
import { ifDefined } from "lit/directives/if-defined.js";
import { base } from "./shared.js";
import { chevronIcon } from "../icons.js";
import { formatKeys } from "../core/keys.js";

/**
 * A menu at a point of the window, kept inside it. Takes the focus; arrow
 * keys move through the items.
 *
 * `items` holds commands (`{id, label, keys?}`) and `"-"` for a separator. An item
 * with a boolean `checked` is an option, with a check mark when on. An item
 * whose `disabled` is a text (the reason, maybe empty) is greyed out, with
 * the reason as its hover text, and cannot be picked; `tone: "danger"`
 * colours it. An item with `items` is a sub-menu (`{label, items}`): it
 * unfolds in place, one at a time, so that it works by touch and on a
 * narrow screen; → unfolds it too, and ← folds it.
 *
 * With `drop`, the menu hangs from the point (a menu bar's title): one too
 * long for the room below scrolls, instead of moving up over it. A press on
 * `anchor`, the button that opened it, does not close it: the button does.
 *
 * Fires `pick` ({id}) when an item is chosen, `close` on Escape, Tab, a press
 * outside the menu, or when the window loses focus or changes size.
 */
export class ContextMenu extends LitElement {
    static properties = {
        items: { attribute: false },
        x: { type: Number },
        y: { type: Number },
        drop: { type: Boolean },
        anchor: { attribute: false },
        /** The index of the sub-menu unfolded, or -1. */
        _unfolded: { state: true },
    };

    static styles = [
        base,
        css`
            :host {
                position: fixed;
                z-index: 10;
                display: block;
                min-width: 13rem;
                max-width: 100vw;
                overflow: hidden auto;
                overscroll-behavior: contain;
                padding: 0.25rem;
                border: 1px solid var(--border);
                border-radius: var(--radius);
                background: var(--surface);
                box-shadow: var(--shadow);
            }
            button {
                display: flex;
                align-items: center;
                gap: 1.5rem;
                width: 100%;
                height: 1.875rem;
                padding: 0 0.625rem;
                border: 0;
                border-radius: 4px;
                background: none;
                color: var(--text);
                font: inherit;
                text-align: left;
                white-space: nowrap;
                cursor: pointer;
            }
            button:hover,
            button:focus {
                background: var(--hover);
                outline: none;
            }
            button[aria-disabled="true"]:not(.danger) {
                color: var(--text-faint);
                cursor: default;
            }
            button.danger {
                color: var(--danger);
            }
            .label {
                flex: 1;
                overflow: hidden;
                text-overflow: ellipsis;
            }
            .chevron {
                display: flex;
                color: var(--text-muted);
                transition: transform var(--transition);
            }
            .chevron .icon {
                width: 14px;
                height: 14px;
            }
            [aria-expanded="true"] > .chevron {
                transform: rotate(90deg);
            }
            [role="group"] {
                margin: 0 0 0.25rem 0.75rem;
                padding-left: 0.25rem;
                border-left: 1px solid var(--border);
            }
            @media (pointer: coarse) {
                button {
                    height: 2.75rem;
                }
            }
            .keys {
                font-size: 11px;
                color: var(--text-muted);
            }
            hr {
                margin: 0.25rem 0;
                border: 0;
                border-top: 1px solid var(--border);
            }
        `,
    ];

    constructor() {
        super();
        this.items = [];
        this.x = 0;
        this.y = 0;
        this.drop = false;
        this.anchor = null;
        this._unfolded = -1;
        this._close = () => this.dispatchEvent(new CustomEvent("close"));
        this._onPointerDown = (e) => {
            const path = e.composedPath();
            if (!path.includes(this) && !(this.anchor && path.includes(this.anchor))) this._close();
        };
    }

    connectedCallback() {
        super.connectedCallback();
        window.addEventListener("pointerdown", this._onPointerDown);
        window.addEventListener("blur", this._close);
        window.addEventListener("resize", this._close);
    }

    disconnectedCallback() {
        window.removeEventListener("pointerdown", this._onPointerDown);
        window.removeEventListener("blur", this._close);
        window.removeEventListener("resize", this._close);
        super.disconnectedCallback();
    }

    firstUpdated() {
        this.renderRoot.querySelector("button")?.focus();
    }

    updated() {
        const top = this.drop ? this.y : 0;
        this.style.maxHeight = `${Math.max(0, innerHeight - top)}px`;
        const { width, height } = this.getBoundingClientRect();
        this.style.left = `${Math.max(0, Math.min(this.x, innerWidth - width))}px`;
        this.style.top = `${Math.max(0, Math.min(this.y, innerHeight - height))}px`;
    }

    /** Unfold the sub-menu `index`, or fold it if it is unfolded. */
    async _unfold(index) {
        this._unfolded = this._unfolded === index ? -1 : index;
        await this.updateComplete;
        // Its items in sight, its own line too
        const button = this.renderRoot.querySelector('button[aria-expanded="true"]');
        button?.nextElementSibling.scrollIntoView({ block: "nearest" });
        button?.scrollIntoView({ block: "nearest" });
    }

    /** → on a folded sub-menu unfolds it; ← on an unfolded one, or inside
     * it, folds it. Returns whether the key did something. */
    _foldKey(key, button) {
        if (key === "ArrowRight" && button?.getAttribute("aria-expanded") === "false") button.click();
        else if (key === "ArrowLeft" && this._unfolded >= 0) {
            const title = this.renderRoot.querySelector('button[aria-expanded="true"]');
            if (button !== title && !title.nextElementSibling.contains(button)) return false;
            title.focus();
            title.click();
        } else return false;
        return true;
    }

    _onKeyDown(e) {
        const buttons = [...this.renderRoot.querySelectorAll("button")];
        const index = buttons.indexOf(this.renderRoot.activeElement);
        const target = {
            ArrowDown: buttons[(index + 1) % buttons.length],
            ArrowUp: buttons[(index - 1 + buttons.length) % buttons.length],
            Home: buttons[0],
            End: buttons.at(-1),
        }[e.key];
        if (target) target.focus();
        else if (this._foldKey(e.key, this.renderRoot.activeElement)) {
            // done
        } else if (e.key === "Escape" || e.key === "Tab") this._close();
        else return;
        e.preventDefault();
    }

    _renderItem(item, index) {
        if (item === "-") return html`<hr />`;
        if (item.items) {
            const open = this._unfolded === index;
            return html`<button role="menuitem" aria-haspopup="menu" aria-expanded=${open} @click=${() => this._unfold(index)}>
                    <span class="label">${item.label}</span><span class="chevron">${chevronIcon}</span>
                </button>
                ${open ? html`<div role="group" aria-label=${item.label}>${item.items.map((child) => this._renderItem(child))}</div>` : ""}`;
        }
        return html`<button
            class=${item.tone ?? ""}
            role=${item.checked === undefined ? "menuitem" : "menuitemcheckbox"}
            aria-checked=${ifDefined(item.checked)}
            aria-disabled=${item.disabled != null ? "true" : "false"}
            title=${ifDefined(item.disabled || undefined)}
            @click=${() => item.disabled == null && this.dispatchEvent(new CustomEvent("pick", { detail: { id: item.id } }))}
        >
            <span class="label">${item.label}</span>${item.keys ? html`<span class="keys">${formatKeys(item.keys)}</span>` : ""}${item.checked
                ? html`<span class="keys" aria-hidden="true">✓</span>`
                : ""}
        </button>`;
    }

    render() {
        return html`<div role="menu" @keydown=${this._onKeyDown}>${this.items.map((item, i) => this._renderItem(item, i))}</div>`;
    }
}
customElements.define("context-menu", ContextMenu);
