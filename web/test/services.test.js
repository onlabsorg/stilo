import { expect } from "@open-wc/testing";
import { createStilo, Router } from "../src/core/index.js";
import { ApiError } from "../src/api.js";
import { activateBuiltins } from "../src/builtins/index.js";

const TEXT = "<!--{ aaaa : text }-->\nOne\n<!--[ A comment ]-->\n";

/** A stand-in for the server: files by path, and the requests made. */
function fakeTransport(files = { "a/b.texl": TEXT, "c.texl": "C" }) {
    const calls = [];
    return {
        calls,
        files,
        documentUrl: (path) => `https://example.com/${path}`,
        documentPath: (url) => (url.pathname.endsWith(".texl") ? url.pathname.slice(1) : null),
        async readFile(path) {
            calls.push(["read", path]);
            if (!(path in files)) throw new ApiError(404, "not found");
            return { text: files[path], etag: `"${path}"` };
        },
        async updateFile(path, text, etag) {
            calls.push(["update", path, text, etag]);
            if (etag === '"stale"') throw new ApiError(412, "changed");
            files[path] = text;
            return '"new"';
        },
    };
}

/** A stand-in for <texl-editor>. */
class FakeEditor extends EventTarget {
    constructor() {
        super();
        this.value = "";
        this.editing = false;
        this.commits = true;
        this.selected = null;
        this.focused = 0;
        this.commands = [];
        this.refreshed = 0;
        this.errors = [];
        this.data = {};
    }
    focus() {
        this.focused++;
    }
    resume() {
        this.focused++;
    }
    refresh() {
        this.refreshed++;
    }
    select(line) {
        this.selected = line;
    }
    async runCommand(name) {
        this.commands.push(name);
        if (name === "commit") {
            if (this.commits) this.editing = false;
            return this.commits;
        }
    }
    fire(name, detail) {
        this.dispatchEvent(new CustomEvent(name, { detail }));
    }
}

/** The services on a fake server and a fake browser at `address`; every
 * new document gets a new fake editor, as the app does. */
function setUp(address = "/a/b.texl?root=a") {
    const transport = fakeTransport();
    const stilo = createStilo({ transport });
    const url = new URL(address, "https://example.com");
    const history = { entries: [], pushState: (_, __, to) => history.entries.push(["push", to]), replaceState: (_, __, to) => history.entries.push(["replace", to]) };
    stilo.router = new Router(stilo, { history, location: url, window: new EventTarget() });
    const editors = [];
    stilo.document.on("change", () => {
        if (stilo.document.path && !stilo.editor.element) {
            const editor = new FakeEditor();
            editors.push(editor);
            stilo.editor.attach(editor);
        }
    });
    let answer = true;
    const questions = [];
    stilo.ui.confirm = async (question) => (questions.push(question), answer);
    return { stilo, transport, history, editors, questions, answer: (a) => (answer = a), editor: () => editors.at(-1) };
}

describe("router and document", () => {
    it("open the document and the root of the address", async () => {
        const { stilo, editor } = setUp();
        await stilo.router.start();
        expect(stilo.router.root).to.equal("a");
        expect(stilo.document.path).to.equal("a/b.texl");
        expect(editor().value).to.equal(TEXT);
        expect(editor().focused).to.equal(1);
        expect(stilo.comments.list.map((c) => c.comments)).to.deep.equal([["A comment"]]);
    });

    it("say when a document cannot be read", async () => {
        const { stilo } = setUp("/missing.texl");
        await stilo.router.start();
        expect(stilo.document.error).to.equal("Document /missing.texl not found.");
    });

    it("mark the document dirty on an edit, and read its comments again", async () => {
        const { stilo, editor } = setUp();
        await stilo.router.start();
        stilo.ui.notify("Saved");
        editor().value = "<!--{ aaaa : text }-->\nOne\n";
        editor().fire("change");
        expect(stilo.document.dirty).to.equal(true);
        expect(stilo.ui.status).to.equal("");
        expect(stilo.comments.list.map((c) => c.comments)).to.deep.equal([[]]);
    });

    it("go to another document with a history entry, the first staying open with its unsaved changes", async () => {
        const { stilo, history, questions, editor } = setUp();
        await stilo.router.start();
        editor().fire("change");
        await stilo.router.go({ root: "a", doc: "c.texl" });
        expect(questions).to.deep.equal([]);
        expect(history.entries).to.deep.equal([["push", "/c.texl?root=a"]]);
        expect([stilo.document.path, stilo.document.dirty, editor().value]).to.deep.equal(["c.texl", false, "C"]);
        expect(stilo.document.anyUnsaved).to.equal(true);
        expect(stilo.document.list.map((doc) => [doc.path, doc.dirty])).to.deep.equal([["a/b.texl", true], ["c.texl", false]]);
    });

    it("replace the history entry without asking", async () => {
        const { stilo, history, questions, editor } = setUp();
        await stilo.router.start();
        editor().fire("change");
        stilo.document.discard();
        await stilo.router.replace({ root: "", doc: null });
        expect(questions).to.deep.equal([]);
        expect(history.entries).to.deep.equal([["replace", "/"]]);
        expect([stilo.router.root, stilo.document.path]).to.deep.equal(["", null]);
    });

    it("save with the ETag of the last read, and say so", async () => {
        const { stilo, transport, editor } = setUp();
        await stilo.router.start();
        const saved = [];
        stilo.document.on("save", (detail) => saved.push(detail));
        editor().value = "changed";
        editor().fire("change");
        await stilo.document.save();
        expect(transport.calls.at(-1)).to.deep.equal(["update", "a/b.texl", "changed", '"a/b.texl"']);
        expect([stilo.document.dirty, stilo.ui.status]).to.deep.equal([false, "Saved"]);
        expect(saved).to.deep.equal([{ path: "a/b.texl" }]);
    });

    it("do not overwrite a document changed on the server", async () => {
        const { stilo } = setUp();
        await stilo.router.start();
        stilo.document.list[0].etag = '"stale"';
        await stilo.document.save();
        expect([stilo.ui.status, stilo.ui.level]).to.deep.equal(["Not saved: changed on the server, reload it", "error"]);
    });

    it("save the cell being edited too, and not save when it refuses its edit", async () => {
        const { stilo, transport, editor } = setUp();
        await stilo.router.start();
        editor().editing = true;
        editor().commits = false;
        await stilo.document.save();
        expect([stilo.ui.status, stilo.ui.level]).to.deep.equal(["Not saved: correct the cell being edited", "warning"]);
        expect(transport.calls.filter((c) => c[0] === "update")).to.have.length(0);
        editor().commits = true;
        await stilo.document.save();
        expect(editor().commands).to.deep.equal(["commit", "commit"]);
        expect([stilo.ui.status, stilo.ui.level]).to.deep.equal(["Saved", "info"]);
    });

    it("reload in a new editor, asking first if there are unsaved changes", async () => {
        const { stilo, questions, answer, editors, editor } = setUp();
        await stilo.router.start();
        editor().fire("change");
        answer(false);
        await stilo.document.reload();
        expect(editors).to.have.length(1);
        answer(true);
        await stilo.document.reload();
        expect(questions).to.have.length(2);
        expect(editors).to.have.length(2);
        expect(stilo.document.dirty).to.equal(false);
    });
});

describe("open documents", () => {
    /** Two documents open, `a/b.texl` with unsaved changes, `c.texl` shown. */
    async function twoOpen() {
        const all = setUp();
        activateBuiltins(all.stilo);
        await all.stilo.router.start();
        all.editor().value += "Two";
        all.editor().fire("change");
        await all.stilo.router.go({ root: "a", doc: "c.texl" });
        const paths = () => all.stilo.document.list.map((doc) => doc.path);
        return { ...all, paths, reads: () => all.transport.calls.filter((c) => c[0] === "read").map((c) => c[1]) };
    }

    it("are shown again in the editor they have, rendered again, with their errors, names and comments", async () => {
        const { stilo, editors, reads } = await twoOpen();
        editors[0].errors = [{ key: "k", count: 1 }];
        editors[0].data = { x: 1 };
        const opened = [];
        stilo.document.on("open", ({ path }) => opened.push(path));
        expect([stilo.errors.count, stilo.variables.list.length, stilo.comments.list[0].comments.length]).to.deep.equal([0, 0, 0]);
        await stilo.router.go({ root: "a", doc: "a/b.texl" });
        expect(editors).to.have.length(2);
        expect(reads()).to.deep.equal(["a/b.texl", "c.texl"]);
        expect(stilo.editor.element).to.equal(editors[0]);
        expect(stilo.editor.value).to.contain("Two");
        expect(stilo.document.dirty).to.equal(true);
        expect(editors[0].refreshed).to.equal(1);
        expect(opened).to.deep.equal(["a/b.texl"]);
        expect([stilo.errors.count, stilo.variables.list[0].name, stilo.comments.list[0].comments]).to.deep.equal([1, "x", ["A comment"]]);
    });

    it("left before they are read are read when they are shown again", async () => {
        const { stilo, editor, paths } = setUpPaths();
        stilo.router.go({ root: "", doc: "a/b.texl" });
        await stilo.router.go({ root: "", doc: "c.texl" });
        expect([stilo.document.path, editor().value]).to.deep.equal(["c.texl", "C"]);
        await stilo.router.go({ root: "", doc: "a/b.texl" });
        expect([stilo.document.path, editor().value]).to.deep.equal(["a/b.texl", TEXT]);
        expect(paths()).to.deep.equal(["a/b.texl", "c.texl"]);
    });

    it("close, asking first if there are unsaved changes; the next one is shown", async () => {
        const { stilo, history, questions, answer, paths } = await twoOpen();
        answer(false);
        expect(await stilo.document.close("a/b.texl")).to.equal(false);
        expect(questions).to.deep.equal(["Discard unsaved changes to b?"]);
        expect(paths()).to.deep.equal(["a/b.texl", "c.texl"]);
        // The one shown has no changes: no question, and its address is replaced
        expect(await stilo.document.close()).to.equal(true);
        expect(questions).to.have.length(1);
        expect(stilo.document.path).to.equal("a/b.texl");
        expect(history.entries.at(-1)).to.deep.equal(["replace", "/a/b.texl?root=a"]);
        answer(true);
        await stilo.document.close();
        expect([stilo.document.path, paths()]).to.deep.equal([null, []]);
        expect(history.entries.at(-1)).to.deep.equal(["replace", "/?root=a"]);
    });

    it("close in the background without changing what is shown", async () => {
        const { stilo, history, paths } = await twoOpen();
        const before = history.entries.length;
        await stilo.document.close("a/b.texl");
        expect([stilo.document.path, paths(), history.entries.length]).to.deep.equal(["c.texl", ["c.texl"], before]);
        expect(stilo.commands.disabledReason("next-document")).to.equal("no other document is open");
    });

    it("are gone through by the commands, around the end", async () => {
        const { stilo } = await twoOpen();
        await stilo.commands.run("next-document");
        expect(stilo.document.path).to.equal("a/b.texl");
        await stilo.commands.run("previous-document");
        expect(stilo.document.path).to.equal("c.texl");
    });

    it("are all saved, a cell being edited in a hidden one included, or it says which was not", async () => {
        const { stilo, transport, editors } = await twoOpen();
        editors[0].editing = true;
        editors[0].commits = false;
        expect(await stilo.document.saveAll()).to.equal(false);
        expect(stilo.ui.status).to.equal("b: Not saved: correct the cell being edited");
        editors[0].commits = true;
        expect(await stilo.document.saveAll()).to.equal(true);
        expect(transport.files["a/b.texl"]).to.equal(`${TEXT}Two`);
        expect(stilo.document.anyUnsaved).to.equal(false);
    });

    it("saved while another is shown keep their own state", async () => {
        const { stilo, transport, editors } = await twoOpen();
        await stilo.router.go({ root: "a", doc: "a/b.texl" });
        let finish;
        transport.updateFile = () => new Promise((resolve) => (finish = resolve));
        const saving = stilo.document.save();
        await stilo.router.go({ root: "a", doc: "c.texl" });
        editors[1].fire("change");
        finish('"later"');
        await saving;
        expect(stilo.document.list.map((doc) => [doc.path, doc.dirty, doc.etag])).to.deep.equal([["a/b.texl", false, '"later"'], ["c.texl", true, '"c.texl"']]);
    });

    it("are read again when the files changed, but for unsaved changes", async () => {
        const { stilo, transport, editor, reads } = await twoOpen();
        await stilo.document.refresh();
        expect(reads()).to.deep.equal(["a/b.texl", "c.texl", "c.texl"]);
        await stilo.router.go({ root: "a", doc: "a/b.texl" });
        expect(reads()).to.have.length(3);
        // The one not shown is read again when it is shown
        transport.files["c.texl"] = "C2";
        await stilo.document.refresh();
        expect(reads()).to.have.length(3);
        await stilo.router.go({ root: "a", doc: "c.texl" });
        expect(editor().value).to.equal("C2");
    });

    it("follow a folder that is renamed or moved, and close when it is deleted", async () => {
        const { stilo, transport, questions, history, paths } = await twoOpen();
        const { rename, deleteItem } = await import("../src/builtins/files.js");
        transport.readTree = async () => ({ name: "", path: "", type: "folder", children: [] });
        transport.moveItem = async (from, to) => {
            transport.files["z/b.texl"] = transport.files["a/b.texl"];
            delete transport.files["a/b.texl"];
        };
        stilo.tree.attachView({ askName: async ({ submit }) => !(await submit("z")) });
        await rename(stilo, { name: "a", path: "a", type: "folder" });
        expect(questions[0]).to.equal("Unsaved changes in b. Save them first?");
        expect(paths()).to.deep.equal(["z/b.texl", "c.texl"]);
        expect(stilo.document.path).to.equal("c.texl");
        expect(history.entries.at(-1)).to.deep.equal(["replace", "/c.texl?root=z"]);
        await stilo.router.go({ root: "z", doc: "z/b.texl" });
        expect(stilo.editor.value).to.equal(`${TEXT}Two`);
        transport.deleteFolder = async () => {};
        await deleteItem(stilo, { name: "z", path: "z", type: "folder", children: [] });
        expect([stilo.document.path, paths()]).to.deep.equal(["c.texl", ["c.texl"]]);
    });

    function setUpPaths() {
        const all = setUp("/");
        return { ...all, paths: () => all.stilo.document.list.map((doc) => doc.path) };
    }
});

describe("editor service", () => {
    it("passes on the editor's errors and comment clicks to their services", async () => {
        const { stilo, editor } = setUp();
        await stilo.router.start();
        editor().fire("errors-change", { errors: [{ key: "k", count: 2 }] });
        expect(stilo.errors.count).to.equal(2);
        editor().fire("error-click", { error: { key: "k" } });
        expect([stilo.errors.current, stilo.ui.pane]).to.deep.equal(["k", "errors"]);
        editor().fire("comments-click", { line: 1 });
        expect([stilo.comments.line, stilo.ui.pane]).to.deep.equal([1, "comments"]);
    });

    it("lets go of an old editor: its events no longer count, and who waits for it gets null", async () => {
        const { stilo, editor } = setUp();
        await stilo.router.start();
        const old = editor();
        stilo.editor.reset();
        const waiting = stilo.editor.whenReady();
        stilo.editor.reset();
        expect(await waiting).to.equal(null);
        old.fire("change");
        expect(stilo.document.dirty).to.equal(false);
    });

    it("runs editor commands and goes to a line back in the editor view", async () => {
        const { stilo, editor } = setUp();
        activateBuiltins(stilo);
        await stilo.router.start();
        stilo.ui.setSource("text");
        stilo.commands.run("undo");
        expect(editor().commands).to.deep.equal(["undo"]);
        expect(stilo.ui.source).to.equal(null);
        stilo.ui.setSource("text");
        stilo.comments.goTo(1);
        await stilo.editor.settled();
        await new Promise((r) => setTimeout(r));
        expect(editor().selected).to.equal(1);
        expect(stilo.ui.source).to.equal(null);
    });

    it("goes to an error in another document, opening it first", async () => {
        const { stilo, editor } = setUp();
        activateBuiltins(stilo);
        await stilo.router.start();
        stilo.errors.goTo({ uri: "https://example.com/c.texl", line: 2 });
        await new Promise((r) => setTimeout(r, 10));
        expect(stilo.document.path).to.equal("c.texl");
        expect(editor().selected).to.equal(2);
    });
});

describe("tree service", () => {
    const shown = {
        name: "",
        path: "",
        type: "folder",
        children: [{ name: "p", path: "p", type: "folder", children: [{ name: "x.texl", path: "p/x.texl", type: "file" }] }],
    };

    /** The services with a tree read from `trees` by root, and a navigation
     * pane stand-in that answers `askName` with `answer(request)`. */
    function treeSetUp(trees = { "": shown, p: shown.children[0] }) {
        const stilo = createStilo();
        stilo.transport.readTree = async (root) => {
            if (!(root in trees)) throw new ApiError(404, "not found");
            return trees[root];
        };
        const requests = [];
        stilo.tree.attachView({ askName: async (request) => (requests.push(request), true) });
        return { stilo, requests };
    }

    it("checks names as the protocol's paths need", async () => {
        const { checkName } = await import("../src/core/index.js");
        expect(checkName("report.texl", "p", "file")).to.deep.equal({ name: "report", problem: "" });
        expect(checkName("a/b", "p", "file").problem).to.equal("A name cannot contain / or \\.");
        expect(checkName("_x", "", "folder").problem).to.equal("A name here cannot start with _.");
        expect(checkName("_x", "p", "folder").problem).to.equal("");
        expect(checkName("x.texl", "p", "other").problem).to.equal("Only documents end in .texl.");
    });

    it("reads the tree of a new root, and says when it is not there", async () => {
        const { stilo } = treeSetUp();
        await stilo.router.apply({ root: "", doc: null });
        await new Promise((r) => setTimeout(r));
        expect(stilo.tree.tree).to.equal(shown);
        await stilo.router.apply({ root: "gone", doc: null });
        await new Promise((r) => setTimeout(r));
        expect(stilo.tree.error).to.equal("Folder /gone not found.");
    });

    it("keeps the current item through a new tree, and acts on it or the open document", async () => {
        const { stilo } = treeSetUp();
        await stilo.tree.refresh();
        expect(stilo.tree.target).to.equal(null);
        stilo.tree.setCurrent("p/x.texl");
        await stilo.tree.refresh();
        expect(stilo.tree.current.path).to.equal("p/x.texl");
        expect(stilo.tree.folderFor()).to.equal("p");
        expect(stilo.tree.folderFor(shown.children[0])).to.equal("p");
        stilo.tree.setCurrent(null);
        expect(stilo.tree.folderFor()).to.equal("");
    });

    it("asks for names through its view, the navigation pane opened", async () => {
        const { stilo, requests } = treeSetUp();
        stilo.ui.setNavOpen(false);
        expect(await stilo.tree.askName({ folder: "p", label: "Name" })).to.equal(true);
        expect(stilo.ui.navOpen).to.equal(true);
        expect(requests.map((r) => r.folder)).to.deep.equal(["p"]);
    });

    it("creates a folder with the name asked for, and makes it the current item", async () => {
        const { newFolder } = await import("../src/builtins/files.js");
        const { stilo } = treeSetUp();
        const created = [];
        stilo.transport.createFolder = async (path) => {
            created.push(path);
            shown.children.push({ name: "new", path: "p/new", type: "folder", children: [] });
        };
        stilo.tree.attachView({ askName: async ({ submit }) => !(await submit("_ok")) && !(await submit("new")) });
        await stilo.tree.refresh();
        stilo.tree.setCurrent("p");
        await newFolder(stilo);
        shown.children.pop();
        expect(created).to.deep.equal(["p/_ok", "p/new"]);
    });

    it("opens the Move to… dialog, shows a failure there, and closes it", async () => {
        const { moveTo } = await import("../src/builtins/files.js");
        const { stilo } = treeSetUp();
        stilo.transport.moveItem = async () => {
            throw new ApiError(409, "exists");
        };
        const node = shown.children[0].children[0];
        await moveTo(stilo, node);
        expect(stilo.tree.moving.node).to.equal(node);
        await stilo.tree.chooseMove("q");
        expect(stilo.tree.moving.error).to.equal("x already exists in that folder.");
        stilo.tree.endMove();
        expect(stilo.tree.moving).to.equal(null);
    });
});
