import { LitElement, html, css } from "lit";
import { repeat } from "lit/directives/repeat.js";
import { base } from "./shared.js";
import { brandStyles, renderBrand } from "./brand.js";
import { closeIcon, menuIcon } from "../icons.js";
import { StiloController } from "../core/context.js";
import { baseName, parentFolder } from "../core/tree.js";
import "./menu-bar.js";

/**
 * The bar over the content. On the left the button that opens the navigation
 * pane, while it is closed (open, the pane has its own to close it), and on
 * a touch screen (`touch`) the brand, in the menu bar otherwise. In the
 * middle the tabs, one per open document (`document.list`), with • while it
 * has unsaved changes, and one for the view shown, if any (`router.view`);
 * without tabs, the navigation root. On the right "Read-only" with the
 * reason, if the document shown is (`document.readOnly`), the status (`ui`),
 * the items of the `topBar` service and, on a touch screen, the menu (⋮,
 * `<menu-bar compact>`). The panels' buttons are in the panel rail
 * (`<panel-rail>`), at the right edge of the window.
 *
 * A click on a tab shows its document; its × or a middle click closes it.
 * On a tab with the focus, ← and → go along the tabs.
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
                grid-template-columns: auto minmax(0, 1fr) auto;
                align-items: center;
                gap: 0.5rem;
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
            .brand {
                margin-left: 0.25rem;
            }
            .title {
                overflow: hidden;
                white-space: nowrap;
                text-overflow: ellipsis;
                font-weight: 500;
            }
            .tabs {
                display: flex;
                align-self: stretch;
                overflow-x: auto;
                /* Scrolled by the wheel, and to the tab shown */
                scrollbar-width: none;
            }
            .tab {
                position: relative;
                display: flex;
                flex: none;
                align-items: center;
                max-width: 16rem;
                padding-right: 0.25rem;
                border-right: 1px solid var(--border);
                color: var(--text-muted);
            }
            .tab:hover {
                background: var(--hover);
            }
            .tab.shown {
                background: var(--active);
                box-shadow: inset 0 -2px var(--accent);
                color: var(--text);
            }
            .tab [role="tab"] {
                display: flex;
                align-items: center;
                gap: 0.375rem;
                align-self: stretch;
                min-width: 0;
                padding: 0 0.25rem 0 0.75rem;
                border: 0;
                background: none;
                color: inherit;
                font: inherit;
                font-weight: 500;
                white-space: nowrap;
                cursor: pointer;
            }
            .tab [role="tab"]:focus-visible {
                outline-offset: -2px;
            }
            .name {
                overflow: hidden;
                text-overflow: ellipsis;
            }
            .folder {
                overflow: hidden;
                text-overflow: ellipsis;
                font-size: 12px;
                font-weight: 400;
                color: var(--text-muted);
            }
            .tab .close {
                width: 1.5rem;
                height: 1.5rem;
            }
            .tab .close .icon {
                width: 14px;
                height: 14px;
            }
            .status {
                max-width: 30vw;
                overflow: hidden;
                white-space: nowrap;
                text-overflow: ellipsis;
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
                white-space: nowrap;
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
        /** The tab last scrolled to: its key. */
        this._scrolledTo = null;
        this._stilo = new StiloController(this, (stilo) => [stilo.ui, stilo.topBar, stilo.document, stilo.router, stilo.tree, stilo.views]);
    }

    /** The tabs: `{key, name, folder, title, shown, dirty, show, close}`.
     * `folder` tells apart documents of the same name (`index`). */
    _tabs({ document, router, views, commands }) {
        const { list } = document;
        const tabs = list.map((doc) => ({
            key: `/${doc.path}`,
            name: doc.name,
            folder: list.some((other) => other !== doc && other.name === doc.name) ? baseName(parentFolder(doc.path)) || "/" : "",
            title: `/${doc.path}`,
            shown: doc.path === document.path,
            dirty: doc.dirty,
            show: () => (doc.path === document.path ? this._stilo.stilo.editor.focus() : router.go({ root: router.root, doc: doc.path })),
            close: () => document.close(doc.path),
        }));
        if (router.view) {
            const label = views.get(router.view)?.label ?? router.view;
            tabs.push({ key: "view", name: label, folder: "", title: label, shown: true, dirty: false, show: () => {}, close: () => commands.run("close-document") });
        }
        return tabs;
    }

    /** ← and → move the focus along the tabs; Enter or Space shows one. */
    _onKeyDown(e) {
        const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
        if (!step || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
        const tabs = [...this.renderRoot.querySelectorAll('[role="tab"]')];
        const next = tabs[tabs.indexOf(e.target) + step];
        if (!next) return;
        e.preventDefault();
        next.focus();
    }

    /** A mouse wheel, which turns up and down, scrolls the tabs. */
    _onWheel(e) {
        if (!e.deltaX) e.currentTarget.scrollLeft += e.deltaY;
    }

    _renderTab(tab, focusable) {
        return html`<div
            class="tab ${tab.shown ? "shown" : ""}"
            role="presentation"
            title=${tab.title}
            @mousedown=${(e) => e.button === 1 && e.preventDefault()}
            @auxclick=${(e) => e.button === 1 && (e.preventDefault(), tab.close())}
        >
            <button role="tab" aria-selected=${tab.shown} tabindex=${focusable ? 0 : -1} @click=${tab.show}>
                <span class="name">${tab.name}${tab.dirty ? " •" : ""}</span>
                ${tab.folder ? html`<span class="folder">${tab.folder}</span>` : ""}
            </button>
            <button class="icon-button close" tabindex=${focusable ? 0 : -1} title="Close" aria-label="Close ${tab.name}" @click=${tab.close}>${closeIcon}</button>
        </div>`;
    }

    _renderTabs(stilo) {
        const tabs = this._tabs(stilo);
        const { root } = stilo.router;
        if (!tabs.length) return html`<div class="title">${root ? `/${root}` : "Documents"}</div>`;
        // One tab takes the focus: the one shown, or the first
        const first = tabs.find((tab) => tab.shown) ?? tabs[0];
        return html`<div class="tabs" role="tablist" aria-label="Open documents" @keydown=${this._onKeyDown} @wheel=${this._onWheel}>
            ${repeat(
                tabs,
                (tab) => tab.key,
                (tab) => this._renderTab(tab, tab === first),
            )}
        </div>`;
    }

    /** Keep the tab shown in sight, when another is shown. */
    updated() {
        const { document, router } = this._stilo.stilo ?? {};
        const shown = router?.view ?? document?.path ?? null;
        if (shown === this._scrolledTo) return;
        this._scrolledTo = shown;
        this.renderRoot.querySelector(".tab.shown")?.scrollIntoView({ block: "nearest", inline: "nearest" });
    }

    render() {
        const stilo = this._stilo.stilo;
        if (!stilo) return "";
        const { ui, topBar } = stilo;
        const { readOnly } = stilo.document;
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
            ${this._renderTabs(stilo)}
            <div class="right">
                ${ui.status ? html`<span class="status ${ui.level}" role="status" title=${ui.status}>${ui.status}</span>` : ""}
                ${readOnly !== null ? html`<span class="read-only" title=${readOnly}>Read-only</span>` : ""}
                ${topBar.list().map((item) => html`<span class="item" data-id=${item.id}>${item.render(stilo)}</span>`)}
                ${this.touch ? html`<menu-bar compact></menu-bar>` : ""}
            </div>
        `;
    }
}
customElements.define("top-bar", TopBar);
