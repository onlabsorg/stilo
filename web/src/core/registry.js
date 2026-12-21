// The base of the registries of visible contributions (S17): panels, top-bar
// items, status-line items, views. Any of them can be hidden (S41).

import { Service } from "./service.js";

/**
 * Items by id, each `{id, order?, ...}`, listed by `order`. `register` adds
 * one; `replace` puts another in the place of one, until disposed. An id
 * holds a stack: the latest registration or replacement shows, and disposing
 * it brings back the one before. Every registration returns `dispose()`.
 */
export class Registry extends Service {
    constructor() {
        super();
        /** @type {Map<string, object[]>} ids in the order first added, each a stack */
        this._stacks = new Map();
        /** @type {Map<string, Set<object>>} ids hidden, each by its hide() calls */
        this._hidden = new Map();
    }

    /**
     * Add an item. Returns the function that removes it. An id already taken
     * is refused.
     * @returns {() => void}
     */
    register(item) {
        if (this._stacks.has(item.id)) throw new Error(`an item with the id "${item.id}" exists already`);
        return this._push(item);
    }

    /**
     * Put `item` in place of the item with the id `id` (its own id becomes
     * `id`). Returns the function that brings the one before back.
     * @returns {() => void}
     */
    replace(id, item) {
        if (!this._stacks.has(id)) throw new Error(`there is no item with the id "${id}" to replace`);
        return this._push({ ...item, id });
    }

    _push(item) {
        const entry = { order: 0, ...item };
        const stack = this._stacks.get(entry.id) ?? [];
        stack.push(entry);
        this._stacks.set(entry.id, stack);
        this.changed();
        return () => {
            const i = stack.indexOf(entry);
            if (i < 0) return;
            stack.splice(i, 1);
            if (!stack.length && this._stacks.get(entry.id) === stack) {
                this._stacks.delete(entry.id);
                this.removed(entry.id);
            }
            this.changed();
        };
    }

    /**
     * Hide the item with the id `id`, Stilo's own too, now or when it is
     * registered: it is not listed, nor found by `get`, until every `hide`
     * of it is disposed. Returns the function that shows it again.
     * @returns {() => void}
     */
    hide(id) {
        const token = {};
        const tokens = this._hidden.get(id) ?? new Set();
        tokens.add(token);
        this._hidden.set(id, tokens);
        this.changed();
        return () => {
            if (!tokens.delete(token)) return;
            if (!tokens.size) this._hidden.delete(id);
            this.changed();
        };
    }

    /** Whether the item with this id is hidden. */
    hidden(id) {
        return this._hidden.has(id);
    }

    /** Called when the last item of an id is gone. */
    removed(id) {}

    /** The item with this id, if any and not hidden. */
    get(id) {
        return this._hidden.has(id) ? undefined : this._stacks.get(id)?.at(-1);
    }

    /** The items, by `order`, then in the order their ids were added. */
    list() {
        return [...this._stacks.values()]
            .map((stack, i) => ({ item: stack.at(-1), i }))
            .filter(({ item }) => !this._hidden.has(item.id))
            .sort((a, b) => a.item.order - b.item.order || a.i - b.i)
            .map(({ item }) => item);
    }
}

/**
 * @typedef {object} BarItem
 * @property {string} id - Unique; an extension's are `<extension-id>.<name>`.
 * @property {number} [order] - Place among the items, left to right.
 * @property {(stilo: object) => unknown} render - Its content, a Lit template
 *   or an element. Rendered again when the registry changes: call its
 *   `changed()`, or render an element that follows the services itself.
 */

/**
 * @typedef {object} View
 * @property {string} id - Unique; an extension's are `<extension-id>.<name>`.
 *   Its address is `/?view=<id>`.
 * @property {string} label - Its name, on its tab in the top bar while it is open.
 * @property {(stilo: object, params: Record<string, string>) => unknown} render -
 *   Its content, a Lit template or an element, shown in place of the editor;
 *   `params` are the other parameters of the address.
 */

/** The `views` service: pages that are not a document, addressed by
 * `?view=<id>` (`router`), shown in place of the editor. */
export class Views extends Registry {
    constructor(stilo) {
        super();
        this._stilo = stilo;
    }

    /** Open a view, with parameters, as a new history entry (`router.go`). */
    open(id, params = {}) {
        const { router } = this._stilo;
        return router.go({ root: router.root ?? "", view: id, params });
    }
}

/** The `topBar` service: items on the right of the top bar, and the brand
 * at its left, after the navigation button. */
export class TopBar extends Registry {
    constructor() {
        super();
        /** @type {{render: (stilo: object) => unknown}[]} the brands set, the latest shows */
        this._brands = [];
    }

    /**
     * Show `render(stilo)` as the brand, in place of the "Stilo" label: a
     * Lit template or an element, like an item's `render`, e.g. a link to
     * the home page of the product that embeds Stilo. Returns the function
     * that takes it away; the brand set before it (or the "Stilo" label)
     * shows again.
     * @param {(stilo: object) => unknown} render
     * @returns {() => void}
     */
    setBrand(render) {
        if (typeof render !== "function") throw new Error("setBrand takes a function rendering the brand");
        const entry = { render };
        this._brands.push(entry);
        this.changed();
        return () => {
            const i = this._brands.indexOf(entry);
            if (i < 0) return;
            this._brands.splice(i, 1);
            this.changed();
        };
    }

    /** The brand's `render`, or `null` for the "Stilo" label. */
    get brand() {
        return this._brands.at(-1)?.render ?? null;
    }
}

/** The `status` service: items in the status line at the bottom of the
 * window, which shows only while it has items. */
export class Status extends Registry {}
