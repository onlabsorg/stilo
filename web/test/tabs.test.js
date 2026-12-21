// The tabs of the top bar, one per open document.

import { expect, fixture, html } from "@open-wc/testing";
import { createStilo, Router } from "../src/core/index.js";
import { activateBuiltins } from "../src/builtins/index.js";
import "../src/core/context.js";
import "../src/components/top-bar.js";

async function setUp(...paths) {
    const stilo = createStilo({ transport: { readFile: async (path) => ({ text: path, etag: '"e"' }), documentUrl: (p) => `/${p}`, readTree: async () => ({ path: "", name: "", type: "folder", children: [] }) } });
    activateBuiltins(stilo);
    stilo.router = new Router(stilo, { history: { pushState() {}, replaceState() {} }, location: new URL("https://example.com/"), window: new EventTarget() });
    stilo.document.on("change", () => {
        if (stilo.document.path && !stilo.editor.element)
            stilo.editor.attach(Object.assign(new EventTarget(), { value: "", editing: false, errors: [], data: {}, focus() {}, resume() {}, refresh() {} }));
    });
    await stilo.router.start();
    for (const path of paths) await stilo.router.go({ root: "", doc: path });
    const host = await fixture(html`<stilo-provider .stilo=${stilo}><top-bar style="width: 700px"></top-bar></stilo-provider>`);
    const bar = host.querySelector("top-bar");
    await bar.updateComplete;
    return { stilo, bar, tabs: () => [...bar.renderRoot.querySelectorAll(".tab")], settle: async () => (await new Promise((r) => setTimeout(r, 10)), bar.updateComplete) };
}
const text = (tab) => tab.querySelector('[role="tab"]').textContent.replace(/\s+/g, " ").trim();

describe("tabs", () => {
    it("show the navigation root without open documents", async () => {
        const { bar, tabs } = await setUp();
        expect(tabs()).to.have.length(0);
        expect(bar.renderRoot.querySelector(".title").textContent).to.equal("Documents");
    });

    it("show the open documents, the one shown selected, • on unsaved changes", async () => {
        const { stilo, tabs, settle } = await setUp("a.texl", "p/b.texl");
        stilo.editor.emit("edit");
        await settle();
        expect(tabs().map(text)).to.deep.equal(["a", "b •"]);
        expect(tabs().map((t) => t.title)).to.deep.equal(["/a.texl", "/p/b.texl"]);
        expect(tabs().map((t) => t.querySelector('[role="tab"]').getAttribute("aria-selected"))).to.deep.equal(["false", "true"]);
    });

    it("tell documents of the same name apart by their folder", async () => {
        const { tabs } = await setUp("index.texl", "x/steel/index.texl", "b.texl");
        expect(tabs().map(text)).to.deep.equal(["index /", "index steel", "b"]);
    });

    it("show a document on a click, and close it with × or a middle click", async () => {
        const { stilo, tabs, settle } = await setUp("a.texl", "b.texl", "c.texl");
        tabs()[0].querySelector('[role="tab"]').click();
        await settle();
        expect(stilo.document.path).to.equal("a.texl");
        tabs()[1].dispatchEvent(new MouseEvent("auxclick", { button: 1, bubbles: true, cancelable: true }));
        await settle();
        expect(tabs().map(text)).to.deep.equal(["a", "c"]);
        tabs()[0].querySelector(".close").click();
        await settle();
        expect(tabs().map(text)).to.deep.equal(["c"]);
        expect(stilo.document.path).to.equal("c.texl");
    });

    it("scroll to the one shown, and leave the status its place", async () => {
        const { stilo, bar, tabs, settle } = await setUp(...Array.from({ length: 20 }, (_, i) => `document-${i}.texl`));
        stilo.ui.notify("Saved");
        await settle();
        const inSight = (tab) => {
            const strip = bar.renderRoot.querySelector(".tabs").getBoundingClientRect();
            const box = tab.getBoundingClientRect();
            return box.left >= strip.left - 1 && box.right <= strip.right + 1;
        };
        const status = bar.renderRoot.querySelector(".status").getBoundingClientRect();
        expect(status.right).to.be.at.most(bar.getBoundingClientRect().right);
        expect(status.width).to.be.greaterThan(0);
        await stilo.router.go({ root: "", doc: "document-0.texl" });
        await settle();
        expect(inSight(tabs()[0])).to.equal(true);
        expect(inSight(tabs()[19])).to.equal(false);
    });

    it("go along with the arrow keys", async () => {
        const { bar, tabs } = await setUp("a.texl", "b.texl");
        const second = tabs()[1].querySelector('[role="tab"]');
        second.focus();
        second.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft", bubbles: true, cancelable: true }));
        expect(bar.renderRoot.activeElement).to.equal(tabs()[0].querySelector('[role="tab"]'));
    });
});
