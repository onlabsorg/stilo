// The `variables` service: the names the open document binds, and their values.

import { Service } from "./service.js";
import { isUndefined, Tuple } from "@onlabsorg/texl";

/** How names are ordered: as a person reads them, `x2` before `x10`. */
const byName = (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: "base" });

/**
 * The kind of a value as Texl's JavaScript conversion gives it:
 * `"undefined"` (a `TexlUndefined`), `"nothing"`, `"tuple"`, `"list"`,
 * `"namespace"`, `"function"`, `"promise"`, `"text"`, `"number"`,
 * `"boolean"`, or `"other"`.
 * @param {any} value
 * @returns {string}
 */
export function valueKind(value) {
    if (value === null || value === undefined) return "nothing";
    if (isUndefined(value)) return "undefined";
    if (value instanceof Tuple) return "tuple";
    if (Array.isArray(value)) return "list";
    if (value instanceof Promise) return "promise";
    switch (typeof value) {
        case "function":
            return "function";
        case "string":
            return "text";
        case "number":
        case "bigint":
            return "number";
        case "boolean":
            return "boolean";
    }
    return Object.getPrototypeOf(value) === Object.prototype ? "namespace" : "other";
}

/** Whether a value holds others: a namespace, a list or a tuple. */
export function isContainer(value) {
    return ["namespace", "list", "tuple"].includes(valueKind(value));
}

/**
 * The values a namespace, list or tuple holds, `[{name, value}]`: the
 * members of a namespace by name, the items of a list or tuple by their
 * index (from 0, as Swan indexes them). `[]` for any other value.
 * @param {any} value
 * @returns {{name: string, value: any}[]}
 */
export function children(value) {
    const kind = valueKind(value);
    if (kind === "list" || kind === "tuple") return value.map((item, i) => ({ name: String(i), value: item }));
    if (kind === "namespace") return Object.entries(value).map(([name, value]) => ({ name, value })).sort(byName);
    return [];
}

/**
 * A value in one line, as the variables panel shows it: a text in quotes,
 * a number, `TRUE` or `FALSE`, `Nothing`, `Undefined`, `Function`,
 * `Promise`, or for a container what it is and how many values it holds
 * (`List of 3`, as Texl renders it).
 * @param {any} value
 * @returns {string}
 */
export function describeValue(value) {
    const kind = valueKind(value);
    switch (kind) {
        case "text":
            return `"${value}"`;
        case "number":
            return String(value);
        case "boolean":
            return value ? "TRUE" : "FALSE";
        case "nothing":
            return "Nothing";
        case "undefined":
            return "Undefined";
        case "function":
            return "Function";
        case "promise":
            return "Promise";
        case "namespace":
            return `Namespace of ${Object.keys(value).length}`;
        case "list":
            return `List of ${value.length}`;
        case "tuple":
            return `Tuple of ${value.length}`;
    }
    return String(value);
}

/**
 * The editor gives the names the document bound on every rendering (its
 * `data`, `data-change`); this service holds the latest ones, by name.
 * The `texl` namespace every document binds is left out.
 */
export class Variables extends Service {
    constructor(stilo) {
        super();
        this._list = [];
        stilo.editor.on("data-change", ({ data }) => this.set(data));
    }

    /** `[{name, value}]`: the names the document bound, in order of name,
     * with their values as Texl converts them to JavaScript. */
    get list() {
        return this._list;
    }

    /** Take the names of a new rendering (Texl's `data`). */
    set(data) {
        this._list = Object.entries(data ?? {})
            .filter(([name, value]) => !(name === "texl" && valueKind(value) === "namespace"))
            .map(([name, value]) => ({ name, value }))
            .sort(byName);
        this.changed();
    }

    /** Forget the names (no document, or a new one). */
    clear() {
        this._list = [];
        this.changed();
    }
}
