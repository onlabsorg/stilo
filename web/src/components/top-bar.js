import { LitElement, html, css } from "lit";
import { base } from "./shared.js";
import { brandStyles, renderBrand } from "./brand.js";
import { menuIcon } from "../icons.js";
import { StiloController } from "../core/context.js";
import "./menu-bar.js";

/**
 * The title/tool bar, over the content: on the left the button that opens
 * the navigation pane, while it is closed (open, the pane has its own to
 * close it), and on a touch screen (`touch`) the brand, in the menu bar
 * otherwise; in the middle the open
 * document's name, with • while it has unsaved changes (`document`), or else
 * the navigation root (`router`), "Read-only" with the reason if the
 * document is (`document.readOnly`), and the status (`ui`); on the right the
 * items of the `topBar` service and, on a touch screen, the menu
 * (⋮, `<menu-bar compact>`). The panels' buttons are in the panel rail
 * (`<panel-rail>`), at the right edge of the window.
 */
export class TopBar extends LitElement {
    static properties = {
        touch: { type: Boolean },
    };

    static styles = [
        base,
        brandStyles,
        css`
            :host {
                display: grid;
                grid-template-columns: 1fr auto 1fr;
                align-items: center;
                height: var(--bar-height);
                padding: 0 0.5rem;
                background: var(--surface);
                border-bottom: 1px solid var(--border);
            }
            .left,
            .right {
                display: flex;
                align-items: center;
                gap: 0.25rem;
            }
            .right {
                justify-content: flex-end;
            }
            .brand {
                margin-left: 0.25rem;
            }
            .title {
                display: flex;
                align-items: baseline;
                gap: 0.5rem;
                min-width: 0;
                max-width: 50vw;
                overflow: hidden;
                white-space: nowrap;
                text-overflow: ellipsis;
                font-weight: 500;
            }
            .status {
                font-size: 12px;
                color: var(--text-muted);
            }
            .status.warning {
                color: var(--warning);
            }
            .status.error {
                color: var(--danger);
            }
            .read-only {
                padding: 0 0.375rem;
                border: 1px solid var(--border);
                border-radius: 4px;
                font-size: 11px;
                font-weight: 500;
                color: var(--text-muted);
            }
            .item {
                display: inline-flex;
                align-items: center;
            }
        `,
    ];

    constructor() {
        super();
        this.touch = false;
        this._stilo = new StiloController(this, (stilo) => [stilo.ui, stilo.topBar, stilo.document, stilo.router, stilo.tree, stilo.views]);
    }

    /** The open view's label, or the open document's name, or else the navigation root. */
    _heading({ document, router, views }) {
        if (router.view) return views.get(router.view)?.label ?? router.view;
        const path = document.path;
        if (!path) return router.root ? `/${router.root}` : "Documents";
        const name = path.slice(path.lastIndexOf("/") + 1).replace(/\.texl$/, "");
        return `${name}${document.dirty ? " •" : ""}`;
    }

    render() {
        const stilo = this._stilo.stilo;
        if (!stilo) return "";
        const { ui, topBar } = stilo;
        return html`
            <div class="left">
                ${ui.navOpen
                    ? ""
                    : html`<button
                          class="icon-button nav-open"
                          title="Open the navigation pane"
                          aria-label="Open the navigation pane"
                          @click=${() => ui.setNavOpen(true)}
                      >
                          ${menuIcon}
                      </button>`}
                ${this.touch ? renderBrand(stilo) : ""}
            </div>
            <div class="title">
                <span>${this._heading(stilo)}</span>
                ${stilo.document.readOnly !== null
                    ? html`<span class="read-only" title=${stilo.document.readOnly}>Read-only</span>`
                    : ""}
                ${ui.status ? html`<span class="status ${ui.level}">${ui.status}</span>` : ""}
            </div>
            <div class="right">
                ${topBar.list().map((item) => html`<span class="item" data-id=${item.id}>${item.render(stilo)}</span>`)}
                ${this.touch ? html`<menu-bar compact></menu-bar>` : ""}
            </div>
        `;
    }
}
customElements.define("top-bar", TopBar);
