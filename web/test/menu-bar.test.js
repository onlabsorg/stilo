// The menu bar (S42): the commands by group, what does not fit in ⋮.

import { expect, fixture, html } from "@open-wc/testing";
import { createStilo } from "../src/core/index.js";
import { activateBuiltins } from "../src/builtins/index.js";
import "../src/components/menu-bar.js";

const frames = async (bar) => {
    for (let i = 0; i < 2; i++) await new Promise((resolve) => requestAnimationFrame(resolve));
    await bar.updateComplete;
};

async function setUp({ width = 1200, compact = false, commands } = {}) {
    const stilo = createStilo();
    if (commands) for (const command of commands) stilo.commands.register(command);
    else activateBuiltins(stilo);
    const host = await fixture(html`<stilo-provider .stilo=${stilo}>
        <input class="before" />
        <div style="width: ${width}px"><menu-bar ?compact=${compact}></menu-bar></div>
    </stilo-provider>`);
    const bar = host.querySelector("menu-bar");
    await frames(bar);
    return { stilo, host, bar };
}

const titles = (bar) => [...bar.renderRoot.querySelectorAll(".bar > button")].map((b) => b.getAttribute("aria-label"));
const title = (bar, label) => [...bar.renderRoot.querySelectorAll(".bar > button")].find((b) => b.getAttribute("aria-label") === label);
const menu = (bar) => bar.renderRoot.querySelector("context-menu");
const items = (bar) => [...menu(bar).renderRoot.querySelectorAll("button")];
const labels = (bar) => items(bar).map((b) => b.querySelector(".label").textContent);
async function open(bar, label) {
    title(bar, label).click();
    await bar.updateComplete;
    await menu(bar).updateComplete;
}
const key = (el, name) => el.dispatchEvent(new KeyboardEvent("keydown", { key: name, bubbles: true, composed: true, cancelable: true }));

describe("the menu bar", () => {
    it("has a menu per group, with every command of it", async () => {
        const { stilo, bar } = await setUp();
        const groups = [...new Set(stilo.commands.list().map((c) => c.group))];
        expect(titles(bar)).to.deep.equal(groups);
        expect(groups).to.deep.equal(["File", "Navigation pane", "View", "Document", "While editing a cell", "Versions"]);
        for (const group of groups) {
            await open(bar, group);
            const commands = stilo.commands.list().filter((c) => c.group === group);
            expect(labels(bar), group).to.have.members(commands.map((c) => c.label));
        }
    });

    it("runs a command with the focus back where it was, and closes", async () => {
        let at = null;
        const input = () => document.querySelector("input.before");
        const { stilo, bar } = await setUp({
            commands: [{ id: "a", label: "A", group: "One", run: () => (at = document.activeElement) }],
        });
        input().focus();
        await open(bar, "One");
        expect(document.activeElement).to.not.equal(input());
        items(bar)[0].click();
        await bar.updateComplete;
        expect(at).to.equal(input());
        expect(stilo.ui.menuOpen).to.be.false;
        expect(menu(bar)).to.be.null;
    });

    it("greys out what does not apply, parts sections and marks options", async () => {
        const { bar } = await setUp({
            commands: [
                { id: "a", label: "A", group: "One", section: "x", run() {}, enabled: () => "not now" },
                { id: "b", label: "B", group: "One", section: "y", run() {}, checked: () => true },
                { id: "c", label: "C", group: "One", section: "x" },
            ],
        });
        await open(bar, "One");
        expect(labels(bar)).to.deep.equal(["A", "C", "B"]);
        expect(menu(bar).renderRoot.querySelectorAll("hr").length).to.equal(1);
        const [a, c, b] = items(bar);
        expect(a.getAttribute("aria-disabled")).to.equal("true");
        expect(a.title).to.equal("not now");
        expect(c.title).to.equal("Use the keyboard shortcut");
        expect(b.getAttribute("aria-checked")).to.equal("true");
    });

    it("puts the menus that do not fit in the ⋮ menu, as sub-menus", async () => {
        const { bar } = await setUp({ width: 260 });
        const shown = titles(bar);
        expect(shown[0]).to.equal("File");
        expect(shown.at(-1)).to.equal("Menu");
        const all = ["File", "Navigation pane", "View", "Document", "While editing a cell", "Versions"];
        const edge = bar.getBoundingClientRect().right;
        for (const label of shown) expect(title(bar, label).getBoundingClientRect().right).to.be.at.most(edge);
        await open(bar, "Menu");
        expect([...shown.slice(0, -1), ...labels(bar)]).to.deep.equal(all);
        // One unfolds at a time
        items(bar).find((b) => b.textContent.includes("Document")).click();
        await menu(bar).updateComplete;
        expect(labels(bar)).to.include("Undo");
        items(bar).find((b) => b.textContent.includes("Versions")).click();
        await menu(bar).updateComplete;
        expect(labels(bar)).to.include("Commit…").and.not.include("Undo");
        // Wider: they come back
        bar.parentElement.style.width = "1200px";
        await frames(bar);
        expect(titles(bar)).to.deep.equal(all);
    });

    it("is only the ⋮ menu when compact, however wide", async () => {
        const { bar } = await setUp({ compact: true });
        expect(titles(bar)).to.deep.equal(["Menu"]);
        await open(bar, "Menu");
        expect(labels(bar)).to.include("File").and.include("View");
    });

    it("works from the keyboard", async () => {
        const { stilo, bar } = await setUp();
        const input = document.querySelector("input.before");
        input.focus();
        stilo.commands.run("open-menu");
        await bar.updateComplete;
        expect(title(bar, "File").getAttribute("aria-expanded")).to.equal("true");
        await menu(bar).updateComplete;
        key(items(bar)[0], "ArrowRight");
        await bar.updateComplete;
        expect(title(bar, "Navigation pane").getAttribute("aria-expanded")).to.equal("true");
        await menu(bar).updateComplete;
        key(items(bar)[0], "ArrowLeft");
        await bar.updateComplete;
        await menu(bar).updateComplete;
        expect(labels(bar)).to.include("Save");
        key(items(bar)[0], "Escape");
        await bar.updateComplete;
        expect(menu(bar)).to.be.null;
        expect(document.activeElement).to.equal(input);
    });

    it("folds and unfolds sub-menus with the arrow keys", async () => {
        const { bar } = await setUp({ compact: true });
        await open(bar, "Menu");
        key(items(bar)[0], "ArrowRight");
        await menu(bar).updateComplete;
        expect(labels(bar)).to.include("Save");
        items(bar)[1].focus();
        key(items(bar)[1], "ArrowLeft");
        await menu(bar).updateComplete;
        expect(labels(bar)).to.not.include("Save");
        expect(menu(bar).renderRoot.activeElement).to.equal(items(bar)[0]);
    });

    it("keeps a menu open, and the focus in it, when a service changes", async () => {
        const { stilo, bar } = await setUp();
        await open(bar, "File");
        items(bar)[1].focus();
        stilo.commands.changed();
        await bar.updateComplete;
        await menu(bar).updateComplete;
        expect(menu(bar).renderRoot.activeElement).to.equal(items(bar)[1]);
    });

    it("offers the window's commands in File, inside `stilo edit` only", async () => {
        const { stilo, bar } = await setUp();
        expect(stilo.commands.get("desktop-quit")).to.be.undefined;
        const calls = [];
        window.pywebview = { api: Object.fromEntries(["open_folder", "open_file", "open_in_browser", "quit"].map((n) => [n, () => calls.push(n)])) };
        try {
            window.dispatchEvent(new CustomEvent("pywebviewready"));
            await bar.updateComplete;
            await open(bar, "File");
            expect(labels(bar).slice(-4)).to.deep.equal(["Open folder…", "Open file (.texlz)…", "Open in browser", "Quit"]);
            items(bar).at(-1).click();
            expect(calls).to.deep.equal(["quit"]);
        } finally {
            delete window.pywebview;
        }
    });
});
