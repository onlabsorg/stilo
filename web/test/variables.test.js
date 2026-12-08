import { expect, fixture, html, oneEvent } from "@open-wc/testing";
import "../src/editor/index.js";
import "../src/components/variables-pane.js";
import { createStilo, valueKind, children, describeValue } from "../src/core/index.js";
import { createEngine } from "../src/editor/engine.js";

const marker = (name, type = "text") => `<!--{ ${name} : ${type} }-->\n`;

/** The names a Texl source binds, as the engine gives them. */
async function dataOf(source) {
    const engine = await createEngine();
    try {
        return (await engine.render("http://localhost/doc.texl", source)).data;
    } finally {
        engine.free();
    }
}

describe("variables", () => {
    describe("values", () => {
        it("tells each kind of value and describes it in one line", async () => {
            const data = await dataOf(
                '<% a = 1.5, b = "hi", c = TRUE, l = [1, 2], n = {x: 1}, t = (1, 2, 3), f = x -> x, u = 1 - "a", e = () %>',
            );
            const seen = Object.fromEntries(Object.entries(data).map(([k, v]) => [k, [valueKind(v), describeValue(v)]]));
            expect(seen).to.deep.include({
                a: ["number", "1.5"],
                b: ["text", '"hi"'],
                c: ["boolean", "TRUE"],
                l: ["list", "List of 2"],
                n: ["namespace", "Namespace of 1"],
                t: ["tuple", "Tuple of 3"],
                f: ["function", "Function"],
                u: ["undefined", "Undefined"],
                e: ["nothing", "Nothing"],
            });
        });

        it("gives the values a container holds: items by index, members by name", async () => {
            const data = await dataOf("<% l = [10, 20], n = {b: 2, a10: 3, a2: 1} %>");
            expect(children(data.l)).to.deep.equal([
                { name: "0", value: 10 },
                { name: "1", value: 20 },
            ]);
            expect(children(data.n).map((c) => c.name)).to.deep.equal(["a2", "a10", "b"]);
            expect(children(1)).to.deep.equal([]);
        });
    });

    describe("the editor", () => {
        it("gives the names the document bound after every rendering", async () => {
            const editor = await fixture(html`<texl-editor url="/docs/doc.texl"></texl-editor>`);
            const event = oneEvent(editor, "data-change");
            editor.value = marker("aaaa") + "<% x = 2 %>\n" + marker("bbbb") + "<% y = x * 3 %>\n";
            expect((await event).detail.data).to.include({ x: 2, y: 6 });
            expect(editor.data).to.include({ x: 2, y: 6 });
        });
    });

    describe("service", () => {
        it("holds the names by name, without the document's texl, and forgets them", async () => {
            const stilo = createStilo();
            stilo.variables.set(await dataOf("<% zeta = 1, Alpha = 2, beta = 3 %>"));
            expect(stilo.variables.list.map((v) => v.name)).to.deep.equal(["Alpha", "beta", "zeta"]);
            stilo.variables.clear();
            expect(stilo.variables.list).to.deep.equal([]);
        });

        it("follows the editor's data-change", () => {
            const stilo = createStilo();
            stilo.editor.emit("data-change", { data: { x: 1 } });
            expect(stilo.variables.list).to.deep.equal([{ name: "x", value: 1 }]);
        });
    });

    describe("pane", () => {
        async function paneWith(source) {
            const stilo = createStilo();
            stilo.variables.set(await dataOf(source));
            const el = await fixture(html`<stilo-provider .stilo=${stilo}><variables-pane></variables-pane></stilo-provider>`);
            const pane = el.querySelector("variables-pane");
            await pane.updateComplete;
            return { stilo, pane };
        }
        const rows = (pane) =>
            [...pane.renderRoot.querySelectorAll(".row")].map((row) =>
                [...row.querySelectorAll(".name, .value")].map((e) => e.textContent).join(" "),
            );
        const button = (pane, name) =>
            [...pane.renderRoot.querySelectorAll("button.row")].find((b) => b.querySelector(".name > span").textContent === name);

        it("lists the names and values, with containers folded", async () => {
            const { pane } = await paneWith('<% n = {a: 1, b: [1, 2]}, s = "x", t = (1, 2) %>');
            expect(rows(pane)).to.deep.equal(["n: Namespace of 2", 's: "x"', "t: Tuple of 2"]);
            expect(button(pane, "n").getAttribute("aria-expanded")).to.equal("false");
        });

        it("unfolds and folds a container on a click, its own containers folded", async () => {
            const { pane } = await paneWith("<% n = {a: 1, b: [1, 2]} %>");
            button(pane, "n").click();
            await pane.updateComplete;
            expect(rows(pane)).to.deep.equal(["n: Namespace of 2", "a: 1", "b: List of 2"]);
            button(pane, "b").click();
            await pane.updateComplete;
            expect(rows(pane)).to.deep.equal(["n: Namespace of 2", "a: 1", "b: List of 2", "0: 1", "1: 2"]);
            button(pane, "n").click();
            await pane.updateComplete;
            expect(rows(pane)).to.deep.equal(["n: Namespace of 2"]);
        });

        it("shows an undefined value with its description, and says when there are none", async () => {
            const { stilo, pane } = await paneWith('<% u = 1 - "a" %>');
            const value = pane.renderRoot.querySelector(".value");
            expect(value.classList.contains("danger")).to.equal(true);
            expect(value.title).to.contain("subtract");
            stilo.variables.clear();
            await pane.updateComplete;
            expect(pane.renderRoot.querySelector(".empty").textContent).to.contain("No variables");
            pane.renderRoot.querySelector("[aria-label=Close]").click();
            expect(stilo.ui.pane).to.equal(null);
        });
    });
});
