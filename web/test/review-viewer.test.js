// Validation 12 (S41, docs/extensions.md): a read-only review viewer, as
// Papiro's will be (OnLabs D28): Stilo's interface with nothing that
// changes the folder, only the panels a reviewer needs, its own brand and
// a Threads panel. Built by an extension through the `stilo` object alone.

import { expect } from "@open-wc/testing";
import { startStilo } from "../src/start.js";
import { Transport } from "../src/api.js";

const DOC = `<!--{ aaaa : text }-->
One
<!--{ bbbb : markdown }-->
# Two
`;
const TREE = {
    name: "",
    path: "",
    type: "folder",
    children: [
        { name: "doc.texl", path: "doc.texl", type: "file" },
        { name: "notes", path: "notes", type: "folder", children: [{ name: "n.texl", path: "notes/n.texl", type: "file" }] },
    ],
};
const REASON = "a release under review";
const HIDDEN_COMMANDS = ["save", "new-document", "new-file", "tree-new-folder", "tree-upload", "tree-rename", "tree-duplicate", "tree-move", "tree-delete"];
const HIDDEN_PANELS = ["variables", "changes.history", "changes.conflicts"];

/** The viewer: it imports nothing from Stilo. */
const viewer = {
    id: "viewer",
    apiVersion: "1.1",
    activate(stilo) {
        const { html } = stilo;
        stilo.tree.readOnly(() => REASON);
        for (const id of HIDDEN_COMMANDS) stilo.commands.hide(id);
        // The versions panels too: a server may keep versions, a review shows none
        for (const id of HIDDEN_PANELS) stilo.panels.hide(id);
        stilo.topBar.setBrand(() => html`<a href="/" title="Reviews">Papiro</a>`);
        stilo.panels.register({ id: "viewer.threads", label: "Threads", icon: html`T`, order: 35, render: () => html`<p class="threads">No threads</p>` });
    },
};

function serve(saves) {
    const realFetch = window.fetch;
    window.fetch = async (url, init) => {
        const path = new URL(url, location.href).pathname;
        if (!path.startsWith("/_api/")) return realFetch(url, init);
        if (path === "/_api/info") return new Response(JSON.stringify({ protocol: 1, server: { name: "viewer" }, capabilities: ["files", "tree"], extensions: [{ id: "changes" }] }), { status: 200 });
        if (path === "/_api/x/changes/status")
            return new Response(JSON.stringify({ branch: "main", remote: null, ahead: 0, behind: 0, merging: false, changed: [], conflicts: [] }), { status: 200 });
        if (path.startsWith("/_api/files/") && init?.method && init.method !== "GET") {
            saves.push(path);
            return new Response(null, { status: 403 });
        }
        if (path.startsWith("/_api/files/")) return new Response(DOC, { status: 200, headers: { ETag: '"e"' } });
        if (path.startsWith("/_api/tree")) return new Response(JSON.stringify(TREE), { status: 200 });
        return new Response(JSON.stringify({ error: "not found" }), { status: 404 });
    };
    return () => (window.fetch = realFetch);
}

const shadow = (el, selector) => el.shadowRoot.querySelector(selector);

describe("a read-only review viewer, built as an extension", () => {
    let restore, target, app, stilo;
    const saves = [];
    before(async () => {
        restore = serve(saves);
        target = document.createElement("div");
        document.body.append(target);
        app = await startStilo({ target, transport: new Transport(), extensions: [viewer] });
        stilo = app.stilo;
        await stilo.router.apply({ root: "", doc: "doc.texl" });
        await stilo.tree.refresh();
        await new Promise((resolve) => setTimeout(resolve, 50));
        await app.updateComplete;
    });
    after(() => {
        target.remove();
        restore();
    });

    it("shows the document read-only", async () => {
        expect(stilo.document.readOnly).to.equal(REASON);
        expect(shadow(app, "texl-editor").readonly).to.be.true;
        expect(stilo.tree.addReason("")).to.equal(REASON);
        expect(stilo.tree.lockedReason(TREE.children[1])).to.equal(REASON);
    });

    it("offers nothing that would change the folder", async () => {
        const listed = stilo.commands.list().map((c) => c.id);
        for (const id of HIDDEN_COMMANDS) expect(listed).to.not.include(id);
        for (const menu of ["tree/document", "tree/folder", "tree/pane"]) {
            const shown = stilo.menus.items(menu).filter((id) => id !== "-" && stilo.commands.get(id));
            for (const id of HIDDEN_COMMANDS) expect(shown).to.not.include(id);
        }
        const nav = shadow(app, "nav-pane");
        await nav.updateComplete;
        for (const id of ["new-document", "tree-new-folder"]) expect(!!shadow(nav, `[data-command="${id}"]`), id).to.be.false;
        // What stays and would change something says why it does not apply
        for (const command of stilo.commands.list().filter((c) => c.id.startsWith("make-")))
            expect(stilo.commands.disabledReason(command.id)).to.equal(REASON);
        window.dispatchEvent(new KeyboardEvent("keydown", { key: "s", code: "KeyS", ctrlKey: true, metaKey: true, bubbles: true, cancelable: true }));
        await new Promise((resolve) => setTimeout(resolve, 20));
        expect(saves).to.deep.equal([]);
    });

    it("has the reviewer's panels and brand", async () => {
        const rail = shadow(app, "panel-rail");
        await rail.updateComplete;
        const labels = [...rail.renderRoot.querySelectorAll("button")].map((b) => b.getAttribute("aria-label"));
        expect(labels).to.include("Threads");
        expect(labels).to.include("Comments");
        expect(stilo.changes.available).to.be.true; // so the versions panels are registered
        const ids = [...rail.renderRoot.querySelectorAll("button")].map((b) => b.dataset.id);
        expect(ids).to.include("comments");
        for (const id of HIDDEN_PANELS) {
            expect(stilo.panels.hidden(id), id).to.be.true;
            expect(ids).to.not.include(id);
        }
        const bar = shadow(app, "menu-bar");
        await bar.updateComplete;
        expect(bar.renderRoot.querySelector(".brand").textContent.trim()).to.equal("Papiro");
        stilo.ui.openPane("viewer.threads");
        await app.updateComplete;
        expect(shadow(app, "aside .threads").textContent).to.equal("No threads");
        stilo.ui.openPane("variables"); // hidden: shows nothing
        await app.updateComplete;
        expect(shadow(app, "aside variables-pane")).to.be.null;
    });

    it("greys out the buttons of commands that are not hidden, with the reason", async () => {
        // The same read-only tree, in a front end that hides nothing
        const other = document.createElement("div");
        document.body.append(other);
        let writable = false;
        const readOnly = { id: "frozen", apiVersion: "1.1", activate: (s) => void s.tree.readOnly(() => (writable ? null : REASON)) };
        try {
            const plain = await startStilo({ target: other, transport: new Transport(), extensions: [readOnly] });
            await plain.stilo.router.apply({ root: "", doc: "doc.texl" });
            await plain.stilo.tree.refresh();
            await plain.updateComplete;
            const nav = shadow(plain, "nav-pane");
            await nav.updateComplete;
            const button = (id) => shadow(nav, `[data-command="${id}"]`);
            expect(button("new-document").getAttribute("aria-disabled")).to.equal("true");
            expect(button("new-document").title).to.contain(REASON);
            // This server has no "folders": its reason comes first
            expect(button("tree-new-folder").title).to.contain("cannot create or delete folders");
            button("new-document").click();
            await nav.updateComplete;
            expect(!!shadow(nav, "input")).to.be.false;
            writable = true;
            plain.stilo.tree.invalidate();
            await nav.updateComplete;
            expect(button("new-document").getAttribute("aria-disabled")).to.equal("false");
            expect(button("new-document").title).to.equal("New document");
        } finally {
            other.remove();
        }
    });
});
