import { LitElement, html, css } from "lit";
import { base } from "./shared.js";
import { archiveIcon, folderIcon, fileIcon, otherFileIcon, chevronIcon, backIcon, upIcon, moreIcon, newFileIcon, newFolderIcon, lockIcon } from "../icons.js";
import { ARCHIVE_SUFFIX, isDocument } from "../api.js";
import { ARCHIVE_REASON } from "../core/tree.js";
import { StiloController } from "../core/context.js";
import { isTextFile } from "../editor/languages.js";
import { routeUrl } from "../route.js";

/** The menu of the `menus` service each kind of row opens. */
const MENUS = { file: "tree/document", other: "tree/other", folder: "tree/folder", archive: "tree/archive", pane: "tree/pane" };
import "./context-menu.js";

/** The document a folder or a packed package reads as (S25). */
const INDEX = "index.texl";

/** Whether a tree node is a document or has one somewhere inside. */
const hasDocuments = (node) => (node.type === "file" ? isDocument(node.path) : !!node.children?.some(hasDocuments));

/** Whether a tree node is a file or has one somewhere inside. */
const hasFiles = (node) => node.type === "file" || !!node.children?.some(hasFiles);

/** The paths of the folders holding `path`, outermost first: `a/b/c` gives
 * `a`, `a/b`. */
function parentPaths(path) {
    const segments = path.split("/").slice(0, -1);
    return segments.map((_, i) => segments.slice(0, i + 1).join("/"));
}

/** The packed package whose index is the document at `path` (`a/x.texlz`
 * for `a/x.texlz/index.texl`), or `null`. */
function archiveIndex(path) {
    const suffix = `${ARCHIVE_SUFFIX}/${INDEX}`;
    return path.endsWith(suffix) ? path.slice(0, -INDEX.length - 1) : null;
}

/** Whether a tree node is another file, or a folder with files but no
 * documents at any depth: shown muted, and hidden with the other files. An
 * empty folder is not one: it is a place for documents. */
const isOther = (node) => !hasDocuments(node) && hasFiles(node);

/** The element that has the focus, inside shadow roots too. */
function focusedElement() {
    let element = document.activeElement;
    while (element?.shadowRoot?.activeElement) element = element.shadowRoot.activeElement;
    return element;
}

/**
 * The navigation pane: the tree of folders and files under the navigation
 * root, from the `tree` service. Documents open in the editor (`router.go`);
 * other files are muted: text files open in the text editor, the rest by
 * their public URL in a new tab.
 *
 * Each item has a menu, opened by a right click or its `⋯` button; so has the
 * pane, from the empty area of the tree or the header's `⋯` button. The menus
 * come from the `menus` service (`tree/document`, `tree/other`,
 * `tree/folder`, `tree/pane`), and their entries run commands on the item.
 * When an item has the focus, its keys (bound `when: "tree"`: F2, Delete)
 * run their commands on it. With `tree.showOther` off, other files and
 * folders holding only other files are left out. The pane is the `tree`
 * service's view for `askName()`, which asks for a name in a row of the
 * tree: a new one, or in place of the item being renamed.
 */
export class NavPane extends LitElement {
    static properties = {
        _expanded: { state: true },
        _menu: { state: true },
        _naming: { state: true },
    };

    static styles = [
        base,
        css`
            :host {
                display: flex;
                flex-direction: column;
                min-height: 0;
                background: var(--surface);
                border-right: 1px solid var(--border);
            }
            /* In line with the top bar, and as high */
            .pane-header {
                flex: none;
                gap: 0.25rem;
                height: var(--bar-height);
                padding: 0 0.5rem;
                border-bottom: 1px solid var(--border);
            }
            .pane-header .icon-button {
                flex: none;
            }
            .root {
                overflow: hidden;
                text-overflow: ellipsis;
                white-space: nowrap;
                text-transform: none;
                letter-spacing: 0;
                font-size: 12px;
            }
            ul {
                list-style: none;
                margin: 0;
                padding: 0;
            }
            .tree {
                flex: 1;
                overflow: auto;
                padding: 0.5rem 0 1rem;
            }
            .item {
                display: flex;
                align-items: center;
                gap: 0.375rem;
                width: 100%;
                height: 1.875rem;
                padding: 0 0.75rem 0 calc(0.5rem + var(--depth) * 0.875rem);
                border: 0;
                background: none;
                color: var(--text);
                font: inherit;
                text-align: left;
                cursor: pointer;
                white-space: nowrap;
            }
            .item:hover {
                background: var(--hover);
            }
            a.item {
                text-decoration: none;
            }
            .item.other,
            .item.other .icon,
            .item.muted,
            .item.muted .icon {
                color: var(--text-faint);
            }
            .item .lock {
                display: inline-flex;
                flex: none;
            }
            .item .lock .icon {
                width: 13px;
                height: 13px;
                color: var(--text-faint);
            }
            .badge {
                flex: none;
                padding: 0 0.3rem;
                border-radius: 4px;
                background: var(--surface-2);
                color: var(--text-muted);
                font-size: 11px;
                font-weight: 600;
                line-height: 1.4;
            }
            .badge.accent {
                color: var(--accent);
            }
            .badge.warning {
                color: var(--warning);
            }
            .badge.danger {
                color: var(--danger);
            }
            .item[aria-current="true"] {
                background: var(--active);
                color: var(--accent);
            }
            .item .icon {
                width: 16px;
                height: 16px;
                color: var(--text-muted);
            }
            .item[aria-current="true"] .icon {
                color: var(--accent);
            }
            .chevron {
                transition: transform var(--transition);
            }
            .chevron.open {
                transform: rotate(90deg);
            }
            .spacer-chevron {
                width: 16px;
                flex: none;
            }
            .name {
                overflow: hidden;
                text-overflow: ellipsis;
            }
            .row {
                position: relative;
            }
            .row:hover .item,
            .row:focus-within .item,
            .row.target .item {
                padding-right: 2rem;
            }
            .row.target .item {
                background: var(--hover);
            }
            button.more {
                position: absolute;
                top: 0.1875rem;
                right: 0.25rem;
                width: 1.5rem;
                height: 1.5rem;
                visibility: hidden;
            }
            .row:hover .more,
            .row:focus-within .more,
            .row.target .more {
                visibility: visible;
            }
            .naming {
                display: flex;
                align-items: center;
                gap: 0.375rem;
                height: 1.875rem;
                padding: 0 0.5rem 0 calc(0.5rem + var(--depth) * 0.875rem);
            }
            .naming .icon {
                width: 16px;
                height: 16px;
                color: var(--text-muted);
            }
            .naming input {
                flex: 1;
                min-width: 0;
                height: 1.5rem;
                padding: 0 0.25rem;
                border: 1px solid var(--accent);
                border-radius: 4px;
                outline: none;
                background: var(--surface);
                color: var(--text);
                font: inherit;
            }
            .naming-error {
                padding: 0.125rem 0.5rem 0.25rem calc(0.5rem + var(--depth) * 0.875rem + 2.375rem);
                font-size: 12px;
                white-space: normal;
                color: var(--danger);
            }
            .error {
                padding: 0.5rem 1rem;
                color: var(--danger);
            }
        `,
    ];

    constructor() {
        super();
        this._expanded = new Set();
        this._shownDocument = null;
        this._shownCurrent = null;
        this._menu = null;
        this._naming = null;
        this._shownTree = null;
        this._stilo = new StiloController(this, (stilo) => [stilo.tree, stilo.router, stilo.document, stilo.menus, stilo.commands, stilo.keys, stilo.info]);
    }

    get _services() {
        return this._stilo.stilo;
    }

    willUpdate() {
        // A new tree closes the menu, whose node may be gone
        const tree = this._services?.tree.tree ?? null;
        if (tree !== this._shownTree) this._menu = null;
        this._shownTree = tree;
        // Folders start folded; the folders of the open document and of the
        // current item open when they change, so that they show
        const doc = this._services?.document.path ?? null;
        if (doc !== this._shownDocument) {
            this._shownDocument = doc;
            // A packed package's index stays inside it, folded: it is the
            // package's own item that shows it
            const index = doc && archiveIndex(doc);
            if (index) this._expand(parentPaths(index));
            else if (doc) this._expand(parentPaths(doc));
        }
        const current = this._services?.tree.current?.path ?? null;
        if (current !== this._shownCurrent) {
            this._shownCurrent = current;
            if (current) this._expand(parentPaths(current));
        }
    }

    updated() {
        const tree = this._services?.tree;
        if (tree && tree._view !== this) tree.attachView(this);
    }

    disconnectedCallback() {
        this._services?.tree.detachView(this);
        super.disconnectedCallback();
    }

    /** Run a command, on a node if given. */
    _run(id, node) {
        this._services.commands.run(id, { node });
    }

    /** Show a route, with a new history entry. */
    _go(route) {
        this._services.router.go(route);
    }

    _setCurrent(node) {
        this._services.tree.setCurrent(node?.path ?? null);
    }

    /** Open or fold a folder; its subfolders keep their own state, folded
     * unless opened before. */
    _toggle(path) {
        const expanded = new Set(this._expanded);
        expanded.has(path) ? expanded.delete(path) : expanded.add(path);
        this._expanded = expanded;
    }

    /** Open the folders at `paths`. */
    _expand(paths) {
        if (paths.every((p) => this._expanded.has(p))) return;
        this._expanded = new Set([...this._expanded, ...paths]);
    }

    /** Open the menu `kind` (`file`, `other`, `folder`, `pane`) on `node`, at a point or below `origin`. */
    _openMenu(kind, node, origin, point) {
        const stilo = this._services;
        const box = origin.getBoundingClientRect();
        const items = stilo.menus
            .items(MENUS[kind])
            .map((id) => {
                if (id === "-") return id;
                const command = stilo.commands.get(id);
                if (!command) return null;
                const disabled = stilo.commands.disabledReason(id, { node });
                return { id, label: command.label, keys: stilo.keys.keysFor(id), checked: command.checked?.(stilo), disabled };
            })
            .filter(Boolean);
        this._menu = { items, node, origin, x: point?.x ?? box.left, y: point?.y ?? box.bottom };
    }

    _closeMenu() {
        const origin = this._menu?.origin;
        this._menu = null;
        origin?.focus();
    }

    _onContextMenu(e, kind, node) {
        e.preventDefault();
        e.stopPropagation();
        if (kind !== "pane") this._setCurrent(node);
        // A menu key or Shift+F10 can report no position: then open at the item
        const point = e.clientX || e.clientY ? { x: e.clientX, y: e.clientY } : null;
        this._openMenu(kind, node, e.target, point);
    }

    /** The `⋯` button: open its menu, or close it if open. */
    _onMoreClick(e, kind, node) {
        const origin = e.currentTarget;
        if (this._menu?.origin === origin) return this._closeMenu();
        if (kind !== "pane") this._setCurrent(node);
        this._openMenu(kind, node, origin);
    }

    _onRowKeyDown(e, node) {
        const id = this._services.keys.match(e, "tree");
        if (!id || !this._services.commands.get(id)) return;
        e.preventDefault();
        this._run(id, node);
    }

    /** What every row has around its item button: the menu, the keys, the `⋯` button. */
    _renderRow(kind, node, depth, item) {
        if (this._naming?.replaces === node.path) return this._renderNaming(depth);
        return html`<div
            class="row ${this._menu?.node === node ? "target" : ""}"
            @focusin=${() => this._setCurrent(node)}
            @pointerdown=${() => this._setCurrent(node)}
            @contextmenu=${(e) => this._onContextMenu(e, kind, node)}
            @keydown=${(e) => this._onRowKeyDown(e, node)}
        >
            ${item}${this._moreButton(kind, node, `More actions for ${node.name}`, "more")}
        </div>`;
    }

    _moreButton(kind, node, label, extraClass = "") {
        // A press on it does not count as outside the open menu: its click decides
        return html`<button
            class="icon-button ${extraClass}"
            tabindex=${extraClass ? -1 : 0}
            title="More actions"
            aria-label=${label}
            aria-haspopup="menu"
            @pointerdown=${(e) => e.stopPropagation()}
            @click=${(e) => this._onMoreClick(e, kind, node)}
        >
            ${moreIcon}
        </button>`;
    }

    /**
     * Ask for a name in a new row of `folder`, opened if needed, or in place of
     * the item at the path `replaces`. `submit(name)` does the work and returns a
     * message if the name cannot be used: the row stays and shows it. It returns
     * `false` to give up. Resolves to `true` when done, `false` if given up
     * (also Escape, leaving the row, no name).
     *
     * @param {{folder: string, replaces?: string, value?: string, label: string,
     *   icon?: unknown, submit: (name: string) => Promise<string | false | void>}} request
     */
    async askName(request) {
        this._endNaming(false);
        if (request.folder) this._expand([...parentPaths(request.folder), request.folder]);
        const back = focusedElement();
        const answer = new Promise((resolve) => (this._naming = { ...request, back, resolve, error: "" }));
        await this.updateComplete;
        const input = this.renderRoot.querySelector(".naming input");
        input?.focus();
        input?.select();
        return answer;
    }

    _endNaming(done) {
        const naming = this._naming;
        if (!naming) return;
        this._naming = null;
        naming.resolve(done);
    }

    async _submitName(value) {
        const naming = this._naming;
        if (!naming || naming.busy) return;
        const name = value.trim();
        if (!name) return this._endNaming(false);
        naming.busy = true;
        const error = await naming.submit(name);
        naming.busy = false;
        if (this._naming !== naming) return;
        if (error === false) this._endNaming(false);
        else if (error) this._naming = { ...naming, error };
        else this._endNaming(true);
    }

    _onNamingKeyDown(e) {
        e.stopPropagation();
        if (e.key === "Enter") {
            e.preventDefault();
            this._submitName(e.target.value);
        } else if (e.key === "Escape") {
            e.preventDefault();
            const { back } = this._naming;
            this._endNaming(false);
            back?.focus();
        }
    }

    _onNamingBlur() {
        // Switching to another window is not leaving the row
        if (document.hasFocus() && !this._naming?.busy) this._endNaming(false);
    }

    _renderNaming(depth) {
        const { value = "", label, icon = fileIcon, error } = this._naming;
        return html`<div style="--depth: ${depth}">
            <div class="naming">
                <span class="spacer-chevron"></span>${icon}<input
                    type="text"
                    value=${value}
                    aria-label=${label}
                    aria-invalid=${!!error}
                    spellcheck="false"
                    @keydown=${this._onNamingKeyDown}
                    @blur=${this._onNamingBlur}
                    @input=${() => {
                        if (this._naming.error) this._naming = { ...this._naming, error: "" };
                    }}
                />
            </div>
            ${error ? html`<div class="naming-error" role="alert">${error}</div>` : ""}
        </div>`;
    }

    /** Whether to show a tree node: another file, or a folder of them, may be
     * left out, unless a name is being asked for inside it. */
    _visible(node) {
        if (!this._services.tree.shows(node)) return false;
        if (this._services.tree.showOther || !isOther(node)) return true;
        const folder = this._naming?.folder;
        return folder !== undefined && (folder === node.path || folder.startsWith(`${node.path}/`));
    }

    /** The children of a folder: folders, the row asking for a name, files. */
    _renderChildren(folder, depth) {
        const children = folder.children.filter((c) => this._visible(c));
        const render = (type) => children.filter((c) => c.type === type).map((c) => this._renderNode(c, depth));
        return html`<ul>
            ${render("folder")}${this._naming?.folder === folder.path && !this._naming.replaces
                ? html`<li>${this._renderNaming(depth)}</li>`
                : ""}${render("file")}
        </ul>`;
    }

    /** A button of the header, for a command: none if it is hidden, greyed
     * out with the reason if it does not apply now (a click tells it in the
     * status). No node: the command chooses from the current item. */
    _headerButton(id, label, icon) {
        const { commands } = this._services;
        if (!commands.get(id)) return "";
        const reason = commands.disabledReason(id, { node: null });
        return html`<button
            class="icon-button"
            data-command=${id}
            title=${reason ? `${label}: ${reason}` : label}
            aria-label=${label}
            aria-disabled=${reason !== null ? "true" : "false"}
            @click=${() => this._run(id, null)}
        >
            ${icon}
        </button>`;
    }

    /** What the providers of the `tree` service add to a node's item: its
     * hover text, whether it is muted, the marks after its name (a lock if
     * it is read-only, the decorations' badges), and its icon if a
     * decoration gives one. */
    _marks(node) {
        const { tree } = this._services;
        const decoration = tree.decoration(node);
        // A packed package itself can move, but nothing in it can change
        const reason = tree.readOnlyReason(node.path) ?? (node.archive ? ARCHIVE_REASON : null);
        const title = [node.path, reason !== null ? `Read-only: ${reason}` : "", decoration?.tooltip ?? ""].filter(Boolean).join("\n");
        const marks = html`${reason !== null ? html`<span class="lock" aria-label="read-only">${lockIcon}</span>` : ""}${(decoration?.badges ?? []).map(
            (badge) => html`<span class="badge ${badge.tone ?? ""}">${badge.text}</span>`,
        )}`;
        return { title, muted: !!decoration?.muted, marks, icon: decoration?.icon ?? null };
    }

    _renderNode(node, depth) {
        const { title, muted, marks, icon } = this._marks(node);
        if (node.type === "file" && !isDocument(node.path)) {
            // A link, so that the browser's own ways to open it work too
            if (isTextFile(node.path)) {
                const route = { root: this._services.router.root, doc: node.path };
                const onClick = (e) => {
                    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
                    e.preventDefault();
                    this._go(route);
                };
                return html`<li>
                    ${this._renderRow("other", node, depth, html`<a
                        class="item other"
                        style="--depth: ${depth}"
                        href=${routeUrl(route)}
                        aria-current=${node.path === this._services.document.path}
                        title=${title}
                        @click=${onClick}
                    >
                        <span class="spacer-chevron"></span>${icon ?? otherFileIcon}<span class="name">${node.name}</span>${marks}
                    </a>`)}
                </li>`;
            }
            return html`<li>
                ${this._renderRow("other", node, depth, html`<a
                    class="item other"
                    style="--depth: ${depth}"
                    href=${this._services.transport.documentUrl(node.path)}
                    target="_blank"
                    rel="noopener"
                    title=${title}
                >
                    <span class="spacer-chevron"></span>${icon ?? otherFileIcon}<span class="name">${node.name}</span>${marks}
                </a>`)}
            </li>`;
        }
        if (node.type === "file") {
            return html`<li>
                ${this._renderRow("file", node, depth, html`<button
                    class="item ${muted ? "muted" : ""}"
                    style="--depth: ${depth}"
                    aria-current=${node.path === this._services.document.path}
                    title=${title}
                    @click=${() => this._go({ root: this._services.router.root, doc: node.path })}
                >
                    <span class="spacer-chevron"></span>${icon ?? fileIcon}<span class="name">${node.name.replace(/\.texl$/, "")}</span>${marks}
                </button>`)}
            </li>`;
        }
        const open = this._expanded.has(node.path);
        if (node.archive === true) return this._renderArchive(node, depth, open, { title, muted, marks, icon });
        return html`<li>
            ${this._renderRow("folder", node, depth, html`<button
                class="item ${isOther(node) ? "other" : ""} ${muted ? "muted" : ""}"
                style="--depth: ${depth}"
                aria-expanded=${open}
                title=${title}
                @click=${() => this._toggle(node.path)}
                @dblclick=${() => this._go({ root: node.path, doc: this._services.document.path })}
            >
                <span class="chevron ${open ? "open" : ""}">${chevronIcon}</span>${icon ?? folderIcon}<span class="name">${node.name}</span>${marks}
            </button>`)}
            ${open && node.children ? this._renderChildren(node, depth + 1) : ""}
        </li>`;
    }

    /** A packed package reads as a file: a click opens its index, a
     * double-click or its chevron unfolds it. One without an index only
     * unfolds. */
    _renderArchive(node, depth, open, { title, muted, marks, icon }) {
        const index = `${node.path}/${INDEX}`;
        const hasIndex = (node.children ?? []).some((c) => c.path === index && c.type === "file");
        const onChevron = (e) => e.target.closest?.(".chevron");
        const onClick = (e) => {
            if (!hasIndex || onChevron(e)) return this._toggle(node.path);
            const { router, document } = this._services;
            // The second click of a double-click adds no history entry
            if (document.path !== index) this._go({ root: router.root, doc: index });
        };
        const onDblClick = (e) => {
            if (hasIndex && !onChevron(e)) this._toggle(node.path);
        };
        return html`<li>
            ${this._renderRow("archive", node, depth, html`<button
                class="item archive ${muted ? "muted" : ""}"
                style="--depth: ${depth}"
                aria-expanded=${open}
                aria-current=${index === this._services.document.path}
                title=${title}
                @click=${onClick}
                @dblclick=${onDblClick}
            >
                <span class="chevron ${open ? "open" : ""}">${chevronIcon}</span>${icon ?? archiveIcon}<span class="name">${node.name}</span>${marks}
            </button>`)}
            ${open && node.children ? this._renderChildren(node, depth + 1) : ""}
        </li>`;
    }

    render() {
        const stilo = this._services;
        if (!stilo) return "";
        const { tree: service, document } = stilo;
        const { root, tree, error } = service;
        const parent = root.includes("/") ? root.slice(0, root.lastIndexOf("/")) : "";
        return html`
            <div class="pane-header">
                <button
                    class="icon-button nav-close"
                    title="Close the navigation pane"
                    aria-label="Close the navigation pane"
                    @click=${() => stilo.ui.setNavOpen(false)}
                >
                    ${backIcon}
                </button>
                <span class="root" title=${"/" + root}>/${root}</span>
                <span class="spacer"></span>
                ${this._headerButton("new-document", "New document", newFileIcon)}
                ${this._headerButton("tree-new-folder", "New folder", newFolderIcon)}
                ${this._moreButton("pane", tree, "More actions for the navigation pane")}
                ${root
                    ? html`<button
                          class="icon-button"
                          title="Parent folder"
                          aria-label="Parent folder"
                          @click=${() => this._go({ root: parent, doc: document.path })}
                      >
                          ${upIcon}
                      </button>`
                    : ""}
            </div>
            <div
                class="tree"
                @contextmenu=${(e) => this._onContextMenu(e, "pane", tree)}
                @scroll=${() => (this._menu = null)}
            >
                ${error
                    ? html`<div class="error">${error}</div>`
                    : !tree
                      ? html`<div class="empty">Loading…</div>`
                      : this._naming || tree.children?.some((c) => this._visible(c))
                        ? this._renderChildren(tree, 0)
                        : html`<div class="empty">No documents here.</div>`}
            </div>
            ${this._menu
                ? html`<context-menu
                      .items=${this._menu.items}
                      .x=${this._menu.x}
                      .y=${this._menu.y}
                      @close=${this._closeMenu}
                      @pick=${(e) => {
                          const { node } = this._menu;
                          this._closeMenu();
                          this._run(e.detail.id, node);
                      }}
                  ></context-menu>`
                : ""}
        `;
    }
}
customElements.define("nav-pane", NavPane);
