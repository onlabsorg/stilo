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

/** The viewer: it imports nothing from Stilo. */
const viewer = {
    id: "viewer",
    apiVersion: "1.1",
    activate(stilo) {
        const { html } = stilo;
        stilo.tree.readOnly(() => REASON);
        for (const id of HIDDEN_COMMANDS) stilo.commands.hide(id);
        stilo.panels.hide("variables");
        stilo.panels.hide("history"); // with versions: none to show in a review
        stilo.topBar.setBrand(() => html`<a href="/" title="Reviews">Papiro</a>`);
        stilo.panels.register({ id: "viewer.threads", label: "Threads", icon: html`T`, order: 35, render: () => html`<p class="threads">No threads</p>` });
    },
};

function serve(saves) {
    const realFetch = window.fetch;
    window.fetch = async (url, init) => {
        const path = new URL(url, location.href).pathname;
        if (!path.startsWith("/_api/")) return realFetch(url, init);
        if (path === "/_api/info") return new Response(JSON.stringify({ protocol: 1, server: { name: "viewer" }, capabilities: ["files", "tree"], extensions: [] }), { status: 200 });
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
        expect(labels).to.not.include("Variables");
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
});
