import { LitElement, html, css } from "lit";
import { keyed } from "lit/directives/keyed.js";
import { base } from "./shared.js";
import { brandStyles, renderBrand } from "./brand.js";
import { ellipsisIcon } from "../icons.js";
import { StiloController } from "../core/context.js";
import "./context-menu.js";

/** The ids of the Extensions menu and of the ⋮ menu, apart from the
 * commands' groups, which may have any name. */
const EXTENSIONS = Symbol("extensions");
const MORE = Symbol("more");

/** The element that has the focus, through shadow roots. */
function focused() {
    let element = document.activeElement;
    while (element?.shadowRoot?.activeElement) element = element.shadowRoot.activeElement;
    return element;
}

/**
 * The menu bar: the brand ("¶stilo", or what `topBar.setBrand` renders; not
 * with `compact`, where the top bar has it), then a menu per group of the `commands` service, in the order
 * the groups were first used, each listing its commands with their
 * shortcuts (`keys`), a line between their sections. A command that does
 * not apply now (`enabled`) is greyed out, with the reason as hover text.
 *
 * The menus that do not fit in the width are in a last menu, ⋮, as
 * sub-menus. With `compact` (touch screens) all of them are.
 *
 * Last, an Extensions menu lists the extensions that are active
 * (`extensions`) and those that could not be activated, with why; only
 * while there is one.
 *
 * Whether a menu is open is the `ui` service's (`menuOpen`); which one is
 * the bar's. Closing a menu gives the focus back to where it was, before
 * the picked command runs.
 */
export class MenuBar extends LitElement {
    static properties = {
        compact: { type: Boolean, reflect: true },
        /** How many menus fit, from the left. */
        _fit: { state: true },
        /** The id of the menu open, or `null`. */
        _open: { state: true },
    };

    static styles = [
        base,
        brandStyles,
        css`
            :host {
                position: relative;
                display: flex;
                align-items: center;
                min-width: 0;
                padding: 0 0.5rem;
                overflow: hidden;
                background: var(--surface);
                border-bottom: 1px solid var(--border);
                color: var(--text);
            }
            .brand {
                margin: 0 0.625rem 0 0.5rem;
            }
            :host([compact]) {
                padding: 0;
                border: 0;
            }
            .bar {
                flex: 1;
                display: flex;
                align-items: center;
                min-width: 0;
            }
            .title {
                flex: none;
                height: 1.625rem;
                padding: 0 0.625rem;
                border: 0;
                border-radius: 4px;
                background: none;
                color: var(--text);
                font: inherit;
                line-height: 1.625rem;
                white-space: nowrap;
                cursor: pointer;
            }
            .title:hover,
            .more:hover {
                background: var(--hover);
            }
            .title[aria-expanded="true"],
            .more[aria-expanded="true"] {
                background: var(--active);
                color: var(--accent);
            }
            button:focus-visible {
                outline-offset: -2px;
            }
            .more.icon-button {
                flex: none;
                width: 2rem;
                height: 1.625rem;
            }
            :host([compact]) .more.icon-button {
                width: 2.5rem;
                height: 2.5rem;
            }
            /* The titles at their natural width, never seen: what fits is
               computed from them */
            .measure {
                position: absolute;
                top: 0;
                left: 0;
                display: flex;
                visibility: hidden;
                pointer-events: none;
            }
        `,
    ];

    constructor() {
        super();
        this.compact = false;
        this._fit = Infinity;
        this._open = null;
        /** What had the focus before a menu opened. */
        this._before = null;
        this._stilo = new StiloController(this, (stilo) => [stilo.ui, stilo.topBar, stilo.commands, stilo.keys, stilo.extensions, stilo.document, stilo.tree]);
        this._resize = new ResizeObserver(() => this._measure());
    }

    connectedCallback() {
        super.connectedCallback();
        if (this.hasUpdated) this._observe();
    }

    disconnectedCallback() {
        this._resize.disconnect();
        super.disconnectedCallback();
    }

    firstUpdated() {
        this._observe();
    }

    /** Follow the width of the bar, and of its titles (a menu added, the
     * font loaded). */
    _observe() {
        for (const selector of [".bar", ".measure"]) this._resize.observe(this.renderRoot.querySelector(selector));
    }

    /** Count the menus that fit, leaving room for ⋮ if some do not. */
    _measure() {
        const room = this.renderRoot.querySelector(".bar").clientWidth;
        const widths = [...this.renderRoot.querySelectorAll(".measure > *")].map((title) => title.getBoundingClientRect().width);
        const more = widths.pop();
        const total = widths.reduce((sum, width) => sum + width, 0);
        let fit = widths.length;
        if (total > room) for (let used = total + more; fit > 0 && used > room; ) used -= widths[--fit];
        this._fit = fit;
    }

    // -- the menus -------------------------------------------------------------

    /** The menus, `{id, label, items}`, in order. */
    _menus() {
        const stilo = this._stilo.stilo;
        if (!stilo) return [];
        const menus = [...Map.groupBy(stilo.commands.list(), (command) => command.group)].map(([group, commands]) => ({
            id: group,
            label: group,
            items: this._items(commands),
        }));
        const active = stilo.extensions?.list() ?? [];
        const failed = stilo.extensions?.failures ?? [];
        if (active.length || failed.length)
            menus.push({
                id: EXTENSIONS,
                label: "Extensions",
                items: [
                    ...active.map(({ id }) => ({ label: id, disabled: "Active" })),
                    ...failed.map(({ id, reason }) => ({ label: `${id}: not activated`, disabled: reason, tone: "danger" })),
                ],
            });
        return menus;
    }

    /** The items of a menu: its commands by section, `"-"` between them. */
    _items(list) {
        const { commands, keys } = this._stilo.stilo;
        const items = [];
        for (const section of Map.groupBy(list, (command) => command.section ?? "").values()) {
            if (items.length) items.push("-");
            for (const command of section) {
                const reason = command.run ? commands.disabledReason(command.id) : "Use the keyboard shortcut";
                items.push({
                    id: command.id,
                    label: command.label,
                    keys: keys.keysFor(command.id),
                    checked: command.checked?.(this._stilo.stilo),
                    disabled: reason === null ? null : reason || "Does not apply now",
                });
            }
        }
        return items;
    }

    // -- opening and closing ---------------------------------------------------

    get _ui() {
        return this._stilo.stilo?.ui;
    }

    willUpdate() {
        const open = !!this._ui?.menuOpen;
        if (!open) this._open = null;
        else if (this._open === null) {
            // Opened by the Open the menu command
            this._before ??= focused();
            this._open = (this.compact || this._fit === 0 ? undefined : this._menus()[0]?.id) ?? MORE;
        }
    }

    updated() {
        if (this._open === null) this._restoreFocus();
    }

    _restoreFocus() {
        const before = this._before;
        this._before = null;
        if (before?.isConnected && before !== document.body) before.focus();
    }

    /** Open the menu `id`, or close it if it is the one open. */
    _toggle(id) {
        if (this._open === id) return this._close();
        this._before ??= focused();
        this._open = id;
        this._ui.setMenuOpen(true);
    }

    _close() {
        this._ui?.setMenuOpen(false);
    }

    /** Run the command picked, with the focus back where it was: the
     * editor, for one of its commands. */
    _pick(id) {
        this._close();
        this._restoreFocus();
        this._stilo.stilo.commands.run(id);
    }

    /** With a menu open, the mouse over another title opens that one. */
    _onEnter(e, id) {
        if (e.pointerType === "mouse" && this._open !== null) this._open = id;
    }

    /** ← and → go to the menu, or the title, beside; ↓ opens the menu. */
    _onKeyDown(e) {
        if (e.defaultPrevented || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return;
        const buttons = [...this.renderRoot.querySelectorAll(".bar > button")];
        const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
        const open = this._open !== null;
        const at = open ? buttons.findIndex((b) => b.menu === this._open) : buttons.indexOf(this.renderRoot.activeElement);
        if (at < 0) return;
        if (step) {
            const next = buttons[(at + step + buttons.length) % buttons.length];
            if (open) this._open = next.menu;
            else next.focus();
        } else if (e.key === "ArrowDown" && !open) this._toggle(buttons[at].menu);
        else return;
        e.preventDefault();
    }

    // -- render ----------------------------------------------------------------

    /** A menu's title. A press on it leaves the focus where it is. */
    _title(menu, first) {
        const more = menu.id === MORE;
        return html`<button
            class=${more ? "more icon-button" : "title"}
            role="menuitem"
            aria-haspopup="menu"
            aria-expanded=${this._open === menu.id}
            aria-label=${more ? "Menu" : menu.label}
            title=${more ? "Menu" : ""}
            tabindex=${first ? 0 : -1}
            .menu=${menu.id}
            @mousedown=${(e) => e.preventDefault()}
            @click=${() => this._toggle(menu.id)}
            @pointerenter=${(e) => this._onEnter(e, menu.id)}
        >
            ${more ? ellipsisIcon : menu.label}
        </button>`;
    }

    /** The open menu, under its title. */
    _renderOpen(menu) {
        const button = [...this.renderRoot.querySelectorAll(".bar > button")].find((b) => b.menu === menu.id);
        if (!button) return "";
        const { left, bottom } = button.getBoundingClientRect();
        return keyed(
            menu.id,
            html`<context-menu
                drop
                .items=${menu.items}
                .x=${left}
                .y=${bottom}
                .anchor=${button}
                @close=${this._close}
                @pick=${(e) => this._pick(e.detail.id)}
            ></context-menu>`,
        );
    }

    render() {
        const menus = this._menus();
        const fit = this.compact ? 0 : this._fit;
        const shown = menus.slice(0, fit);
        const rest = menus.slice(fit);
        // Alone in ⋮, a menu is a sub-menu all the same: its name shows
        if (rest.length) shown.push({ id: MORE, label: "Menu", items: rest.map(({ label, items }) => ({ label, items })) });
        const open = shown.find((menu) => menu.id === this._open);
        const stilo = this._stilo.stilo;
        return html`${stilo && !this.compact ? renderBrand(stilo) : ""}
            <div class="bar" role="menubar" aria-label="Menu" @keydown=${this._onKeyDown}>
                ${shown.map((menu, i) => this._title(menu, i === 0))} ${open ? this._renderOpen(open) : ""}
            </div>
            <div class="measure" aria-hidden="true">
                ${menus.map((menu) => html`<span class="title">${menu.label}</span>`)}<span class="more icon-button"></span>
            </div>`;
    }
}
customElements.define("menu-bar", MenuBar);
