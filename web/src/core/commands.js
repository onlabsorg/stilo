// The `commands` service: every command of the app, by id.

import { Service } from "./service.js";

/**
 * @typedef {object} Command
 * @property {string} id - Unique; an extension's are `<extension-id>.<name>`.
 * @property {string} label - As the user sees it, in the menus.
 * @property {string} group - The menu of the menu bar it is in.
 * @property {string} [section] - Its section of that menu: a line parts the
 *   sections, in the order they were first used.
 * @property {(stilo: object, context: {node?: object, line?: number, cell?: string | null}) => any} [run] -
 *   What it does; `context.node` is the tree item it was called on, if any;
 *   from the menu on a cell (`editor/cell`), `context.line` and
 *   `context.cell` are the line and its cell's name (the selection). A
 *   command without `run` is listed for reference (a key a cell handles
 *   itself).
 * @property {(stilo: object) => boolean} [checked] - For an option: whether it
 *   is on, shown as a check mark in menus.
 * @property {(stilo: object, context: {node?: object, line?: number, cell?: string | null}) => boolean | string} [enabled] -
 *   Whether it applies now: `true`, or why not (a text, shown with it greyed
 *   out), or `false`. Without it, a command always applies.
 */

export class Commands extends Service {
    constructor(stilo) {
        super();
        this._stilo = stilo;
        /** @type {Map<string, Command>} */
        this._commands = new Map();
        /** @type {Map<string, Set<object>>} ids hidden, each by its hide() calls */
        this._hidden = new Map();
    }

    /**
     * Add a command. Returns the function that removes it. An id already
     * taken is refused.
     * @param {Command} command
     * @returns {() => void}
     */
    register(command) {
        if (this._commands.has(command.id)) throw new Error(`a command with the id "${command.id}" exists already`);
        this._commands.set(command.id, command);
        this.changed();
        return () => {
            if (this._commands.get(command.id) !== command) return;
            this._commands.delete(command.id);
            this.changed();
        };
    }

    /** The command with this id, if any and not hidden. @returns {Command | undefined} */
    get(id) {
        return this._hidden.has(id) ? undefined : this._commands.get(id);
    }

    /** Every command not hidden, in the order they were added. @returns {Command[]} */
    list() {
        return [...this._commands.values()].filter((command) => !this._hidden.has(command.id));
    }

    /**
     * Hide the command with the id `id`, Stilo's own too, now or when it is
     * registered: it is not listed (menu bar, menus), nor found by `get`, and
     * neither it nor its keys run, until every `hide`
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

    /** Whether the command with this id is hidden. */
    hidden(id) {
        return this._hidden.has(id);
    }

    /**
     * Why a command does not apply now, in a context (`{node}`): `null` if it
     * does, else the reason, `""` if it gives none. A command whose `enabled`
     * throws does not apply.
     * @returns {string | null}
     */
    disabledReason(id, context = {}) {
        const command = this.get(id);
        if (!command?.enabled) return null;
        let enabled;
        try {
            enabled = command.enabled(this._stilo, context);
        } catch (error) {
            console.error(`Stilo: enabled() of the command "${id}" failed`, error);
            return "";
        }
        return enabled === true ? null : typeof enabled === "string" ? enabled : "";
    }

    /** Run a command, with a context (`{node}`). Returns what it returns. A
     * command that does not apply now does not run: the status says why. */
    run(id, context = {}) {
        const command = this.get(id);
        if (!command?.run) return;
        const reason = this.disabledReason(id, context);
        if (reason !== null) {
            this._stilo.ui?.notify(`${command.label.replace(/…$/, "")} is not available${reason ? `: ${reason}` : " now"}`);
            return;
        }
        return command.run(this._stilo, context);
    }
}
