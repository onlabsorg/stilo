// Text files that are not Texl documents: the languages, the editor, and
// the services with one open.

import { expect, fixture, html } from "@open-wc/testing";
import { EditorView } from "@codemirror/view";
import { createStilo, Router } from "../src/core/index.js";
import { Transport } from "../src/api.js";
import { readRoute, routeUrl } from "../src/route.js";
import { activateBuiltins } from "../src/builtins/index.js";
import { isTextFile, languageOf } from "../src/editor/languages.js";
import "../src/editor/text-file-editor.js";

const view = (el) => EditorView.findFromDOM(el.renderRoot.querySelector(".cm-editor"));
const type = (el, insert, from = view(el).state.doc.length) => view(el).dispatch({ changes: { from, insert }, userEvent: "input" });

async function editorOf(value, path = "notes.txt", readonly = false) {
    const el = await fixture(html`<text-file-editor path=${path} ?readonly=${readonly}></text-file-editor>`);
    el.value = value;
    return el;
}

describe("text files by name", () => {
    it("are those with a language, and plain ones", () => {
        for (const name of ["a/b.py", "README.MD", "x.json", "style.css", "data.csv", "notes.txt", "LICENSE", "stilo.toml", "Dockerfile"])
            expect(isTextFile(name), name).to.equal(true);
        for (const name of ["a.pdf", "b.png", "beam.svg", "steel@revA.texlz", "report.docx", "unknown", "my.py/photo"])
            expect(isTextFile(name), name).to.equal(false);
    });

    it("have the language of their extension", () => {
        expect(languageOf("a/b.py").name).to.equal("Python");
        expect(languageOf("README.MD").name).to.equal("Markdown");
        expect(languageOf("notes.txt")).to.equal(null);
    });
});

describe("text file editor", () => {
    it("gives back the text it was given, whatever its line breaks", async () => {
        for (const text of ["", "a\nb", "a\r\nb\r\n", "\uFEFFa\r\n", "a\nb\r\nc\rd"]) expect((await editorOf(text)).value).to.equal(text);
    });

    it("keeps the line breaks and the byte order mark of an edited text", async () => {
        const el = await editorOf("\uFEFFa\r\nb\r\n");
        type(el, "c\nd");
        expect(el.value).to.equal("\uFEFFa\r\nb\r\nc\r\nd");
    });

    it("fires change on an edit, not when the value is set, and undoes it", async () => {
        const el = await editorOf("a");
        let changes = 0;
        el.addEventListener("change", () => changes++);
        el.value = "b";
        expect(changes).to.equal(0);
        expect(el.runCommand("undo")).to.equal(false);
        type(el, "c");
        expect([changes, el.value]).to.deep.equal([1, "bc"]);
        expect(el.runCommand("undo")).to.equal(true);
        expect(el.value).to.equal("b");
        expect(el.runCommand("redo")).to.equal(true);
        expect(el.value).to.equal("bc");
        expect(el.runCommand("insert-below")).to.equal(false);
    });

    it("highlights the language, of a new name too", async () => {
        const el = await editorOf("def f(): pass");
        const spans = () => el.renderRoot.querySelectorAll(".cm-line span").length;
        expect(spans()).to.equal(0);
        el.path = "f.py";
        for (let i = 0; i < 100 && !spans(); i++) await new Promise((r) => setTimeout(r, 20));
        expect(spans()).to.be.greaterThan(0);
    });

    it("takes no edits when read-only", async () => {
        const el = await editorOf("a", "a.txt", true);
        expect(view(el).state.readOnly).to.equal(true);
        el.readonly = false;
        await el.updateComplete;
        expect(view(el).state.readOnly).to.equal(false);
    });

    it("indents with Tab as the file does", async () => {
        for (const [text, expected] of [["all:\n\tmake\nx", "\tx"], ["a:\n  b\nx", "  x"], ["x", "    x"]]) {
            const el = await editorOf(text);
            el.select(99);
            view(el).contentDOM.dispatchEvent(new KeyboardEvent("keydown", { key: "Tab", keyCode: 9, bubbles: true, cancelable: true }));
            expect(el.value.split("\n").at(-1)).to.equal(expected);
        }
    });

    it("goes to a line", async () => {
        const el = await editorOf("a\nb\nc");
        const lines = [];
        el.addEventListener("selection-change", (e) => lines.push(e.detail));
        el.select(2);
        expect(el.selection).to.deep.equal({ line: 2, cell: null });
        expect(lines).to.deep.equal([{ line: 2, cell: null }]);
    });
});

describe("the address of a text file", () => {
    it("is in the query, as its path is the file itself", () => {
        for (const [route, url] of [
            [{ root: "", doc: "a b/n&1.md" }, "/?file=a%20b/n%261.md"],
            [{ root: "a", doc: "a/50%.txt" }, "/?file=a/50%25.txt&root=a"],
            [{ root: "", doc: "c.texl" }, "/c.texl"],
        ]) {
            expect(routeUrl(route)).to.equal(url);
            expect(readRoute(new URL(url, "https://example.com"))).to.deep.equal({ ...route, view: null, params: {} });
        }
    });
});

describe("reading a text file", () => {
    const read = (bytes, options) => {
        const transport = new Transport({ origin: "https://example.com" });
        transport.use(async () => new Response(new Uint8Array(bytes)));
        return transport.readFile("a", options).then(({ text }) => text, (error) => error);
    };

    it("keeps the byte order mark", async () => {
        expect(await read([0xef, 0xbb, 0xbf, 0x61], { strict: true })).to.equal("\uFEFFa");
    });

    it("refuses what is not text in UTF-8", async () => {
        expect((await read([0x63, 0xe9], { strict: true })).message).to.include("not text in UTF-8"); // "cé" in Latin-1
        expect((await read([0x61, 0x00], { strict: true })).message).to.include("not text in UTF-8");
    });
});

describe("the services with a text file open", () => {
    // It looks like a document, but its cells and comments are not Stilo's
    const TEXT = "<!--{ aaaa : text }-->\n<!--[ A comment ]-->\n";

    async function setUp({ capabilities } = {}) {
        const files = { "a.md": TEXT };
        const transport = {
            documentUrl: (path) => `/${path}`,
            readTree: async () => ({ path: "", name: "", type: "folder", children: [] }),
            readFile: async (path) => ({ text: files[path], etag: '"e"' }),
            updateFile: async (path, text) => ((files[path] = text), '"f"'),
            ...(capabilities ? { info: async () => ({ protocol: 1, capabilities }) } : {}),
        };
        const stilo = createStilo({ transport });
        activateBuiltins(stilo);
        await stilo.info.load();
        stilo.router = new Router(stilo, { history: { pushState() {}, replaceState() {} }, location: new URL("https://example.com/?file=a.md"), window: new EventTarget() });
        const el = await fixture(html`<text-file-editor path="a.md"></text-file-editor>`);
        stilo.document.on("change", () => stilo.document.path && !stilo.editor.element && stilo.editor.attach(el));
        await stilo.router.start();
        return { stilo, el, files };
    }

    it("opens, edits and saves it", async () => {
        const { stilo, el, files } = await setUp();
        expect([stilo.document.path, stilo.document.kind, stilo.document.list[0].name]).to.deep.equal(["a.md", "text", "a.md"]);
        type(el, "x");
        expect(stilo.document.dirty).to.equal(true);
        await stilo.commands.run("save");
        expect([stilo.document.dirty, files["a.md"]]).to.deep.equal([false, `${TEXT}x`]);
    });

    it("finds no cells, comments or marks in it", async () => {
        const { stilo, el } = await setUp();
        let asked = 0;
        stilo.editor.decorate(() => (asked++, []));
        type(el, "x");
        expect([stilo.comments.list, stilo.editor.lineOf("aaaa"), asked]).to.deep.equal([[], null, 0]);
    });

    it("offers undo and redo, and no command on cells or on the source", async () => {
        const { stilo, el } = await setUp();
        const why = (id) => stilo.commands.disabledReason(id);
        for (const id of ["undo", "redo", "save"]) expect(why(id), id).to.equal(null);
        for (const id of ["insert-below", "make-text", "copy", "show-hidden", "show-source"]) expect(why(id), id).to.equal("the open file is not a Texl document");
        type(el, "x");
        stilo.commands.run("undo");
        expect(el.value).to.equal(TEXT);
    });

    it("is read-only on a server that updates documents only", async () => {
        expect((await setUp({ capabilities: ["files"] })).stilo.document.readOnly).to.equal("the server changes Texl documents only");
        expect((await setUp({ capabilities: ["files", "rewrite"] })).stilo.document.readOnly).to.equal(null);
    });
});
