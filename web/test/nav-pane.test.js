import { expect, fixture, html } from "@open-wc/testing";
import "../src/components/nav-pane.js";
import "../src/components/move-dialog.js";
import { relativeLink } from "../src/route.js";
import { createStilo } from "../src/core/index.js";
import { activateBuiltins } from "../src/builtins/index.js";

const tree = {
    name: "",
    path: "",
    type: "folder",
    children: [
        {
            name: "projects",
            path: "projects",
            type: "folder",
            children: [{ name: "beam.texl", path: "projects/beam.texl", type: "file" }],
        },
    ],
};

const row = (el, text) => [...el.renderRoot.querySelectorAll(".row")].find((r) => r.querySelector(".name").textContent === text);

/** A navigation pane on Stilo's services, showing `shown`, with the folders
 * named in `open` opened by a click, in order; the commands it runs are
 * recorded in `el.fired` ({id, node}) instead of running. */
async function pane(shown = tree, { showOther = true, open = [] } = {}) {
    const stilo = createStilo();
    activateBuiltins(stilo);
    stilo.transport.readTree = async () => shown;
    stilo.tree.setShowOther(showOther);
    await stilo.tree.refresh();
    const fired = [];
    stilo.commands.run = (id, context = {}) => void fired.push({ id, node: context.node });
    const host = await fixture(html`<stilo-provider .stilo=${stilo}><nav-pane></nav-pane></stilo-provider>`);
    const el = host.querySelector("nav-pane");
    await el.updateComplete;
    el.fired = fired;
    el.stilo = stilo;
    for (const name of open) {
        row(el, name).querySelector(".item").click();
        await el.updateComplete;
    }
    return el;
}

/** Show another tree in the pane, as after reading it again. */
async function showTree(el, shown) {
    el.stilo.transport.readTree = async () => shown;
    await el.stilo.tree.refresh();
    await el.updateComplete;
}

const menu = (el) => el.renderRoot.querySelector("context-menu");
const labels = (el) => [...menu(el).renderRoot.querySelectorAll("button .label")].map((l) => l.textContent);

async function rightClick(el, target) {
    target.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, composed: true, cancelable: true, clientX: 20, clientY: 30 }));
    await el.updateComplete;
    await menu(el)?.updateComplete;
}

function press(target, key, init = {}) {
    target.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, composed: true, cancelable: true, ...init }));
}

describe("nav-pane menus", () => {
    it("offers the document commands on a document", async () => {
        const el = await pane(tree, { open: ["projects"] });
        await rightClick(el, row(el, "beam").querySelector(".item"));
        expect(labels(el)).to.deep.equal(["Rename", "Duplicate", "Move to…", "Copy relative path", "Copy package path", "Delete"]);
    });

    it("offers the folder commands on a folder", async () => {
        const el = await pane();
        await rightClick(el, row(el, "projects").querySelector(".item"));
        expect(labels(el)).to.deep.equal(["New document…", "New file…", "New folder…", "Upload files…", "Open as root", "Rename", "Move to…", "Copy relative path", "Copy package path", "Delete"]);
    });

    it("offers the pane commands on the empty area", async () => {
        const el = await pane();
        await rightClick(el, el.renderRoot.querySelector(".tree"));
        expect(labels(el)).to.deep.equal(["New document…", "New file…", "New folder…", "Upload files…", "Refresh", "Show other files"]);
    });

    it("runs the chosen command on the node of the menu, and closes", async () => {
        const el = await pane(tree, { open: ["projects"] });
        await rightClick(el, row(el, "beam").querySelector(".item"));
        menu(el).renderRoot.querySelector("button").click();
        await el.updateComplete;
        expect(el.fired).to.have.length(1);
        expect(el.fired[0].id).to.equal("tree-rename");
        expect(el.fired[0].node.path).to.equal("projects/beam.texl");
        expect(menu(el)).to.equal(null);
    });

    it("opens from the ⋯ button, and a second click closes it", async () => {
        const el = await pane(tree, { open: ["projects"] });
        const more = row(el, "beam").querySelector(".more");
        more.click();
        await el.updateComplete;
        expect(menu(el)).to.not.equal(null);
        more.click();
        await el.updateComplete;
        expect(menu(el)).to.equal(null);
    });

    it("closes on Escape and gives the focus back", async () => {
        const el = await pane(tree, { open: ["projects"] });
        const item = row(el, "beam").querySelector(".item");
        item.focus();
        await rightClick(el, item);
        press(menu(el).renderRoot.querySelector("button"), "Escape");
        await el.updateComplete;
        expect(menu(el)).to.equal(null);
        expect(el.renderRoot.activeElement).to.equal(item);
    });

    it("moves through the items with the arrow keys, skipping separators", async () => {
        const el = await pane(tree, { open: ["projects"] });
        await rightClick(el, row(el, "beam").querySelector(".item"));
        const root = menu(el).renderRoot;
        press(root.activeElement, "ArrowUp");
        expect(root.activeElement.textContent).to.include("Delete");
        press(root.activeElement, "ArrowDown");
        expect(root.activeElement.textContent).to.include("Rename");
    });
});

describe("nav-pane keys", () => {
    it("F2 renames and Delete deletes the focused item", async () => {
        const el = await pane(tree, { open: ["projects"] });
        const item = row(el, "beam").querySelector(".item");
        press(item, "F2");
        press(item, "Delete");
        expect(el.fired.map((f) => f.id)).to.deep.equal(["tree-rename", "tree-delete"]);
        expect(el.fired[0].node.path).to.equal("projects/beam.texl");
    });

    it("leaves Shift+F2 alone", async () => {
        const el = await pane(tree, { open: ["projects"] });
        press(row(el, "beam").querySelector(".item"), "F2", { shiftKey: true });
        expect(el.fired).to.have.length(0);
    });

    it("remembers the last focused item as the current one", async () => {
        const el = await pane();
        expect(el.stilo.tree.current).to.equal(null);
        row(el, "projects").querySelector(".item").focus();
        expect(el.stilo.tree.current.path).to.equal("projects");
    });
});

describe("nav-pane folding", () => {
    const nested = {
        name: "",
        path: "",
        type: "folder",
        children: [
            {
                name: "a",
                path: "a",
                type: "folder",
                children: [
                    { name: "b", path: "a/b", type: "folder", children: [{ name: "c.texl", path: "a/b/c.texl", type: "file" }] },
                    { name: "d.texl", path: "a/d.texl", type: "file" },
                ],
            },
            { name: "e", path: "e", type: "folder", children: [{ name: "f.texl", path: "e/f.texl", type: "file" }] },
        ],
    };
    const names = (el) => [...el.renderRoot.querySelectorAll(".name")].map((n) => n.textContent);

    it("shows every folder folded at first", async () => {
        const el = await pane(nested);
        expect(names(el)).to.deep.equal(["a", "e"]);
    });

    it("opens a folder with its subfolders folded", async () => {
        const el = await pane(nested, { open: ["a"] });
        expect(names(el)).to.deep.equal(["a", "b", "d", "e"]);
        expect(row(el, "b").querySelector("[aria-expanded]").getAttribute("aria-expanded")).to.equal("false");
    });

    it("folds a folder again, and keeps what was opened inside it", async () => {
        const el = await pane(nested, { open: ["a", "b", "a"] });
        expect(names(el)).to.deep.equal(["a", "e"]);
        row(el, "a").querySelector(".item").click();
        await el.updateComplete;
        expect(names(el)).to.deep.equal(["a", "b", "c", "d", "e"]);
    });

    it("opens the folders of the open document", async () => {
        const el = await pane(nested);
        el.stilo.transport.readFile = () => new Promise(() => {});
        el.stilo.document.load("a/b/c.texl");
        await el.updateComplete;
        expect(names(el)).to.deep.equal(["a", "b", "c", "d", "e"]);
    });

    it("opens the folders of the item shown in the tree", async () => {
        const el = await pane(nested);
        await el.stilo.tree.showInTree("a/b/c.texl");
        await el.updateComplete;
        expect(names(el)).to.deep.equal(["a", "b", "c", "d", "e"]);
    });
});

describe("nav-pane other files", () => {
    const withOthers = {
        name: "",
        path: "",
        type: "folder",
        children: [
            { name: "empty", path: "empty", type: "folder", children: [] },
            {
                name: "images",
                path: "images",
                type: "folder",
                children: [
                    { name: "raw", path: "images/raw", type: "folder", children: [{ name: "a.png", path: "images/raw/a.png", type: "file" }] },
                    { name: "b.png", path: "images/b.png", type: "file" },
                ],
            },
            { name: "c", path: "c", type: "folder", children: [{ name: "data", path: "c/data", type: "folder", children: [{ name: "d.csv", path: "c/data/d.csv", type: "file" }] }, { name: "d.texl", path: "c/d.texl", type: "file" }] },
            { name: "report.pdf", path: "report.pdf", type: "file" },
        ],
    };
    const names = (el) => [...el.renderRoot.querySelectorAll(".name")].map((n) => n.textContent);
    const muted = (el) => [...el.renderRoot.querySelectorAll(".item.other .name")].map((n) => n.textContent);

    it("shows every file by default, and mutes the other files and the folders of only other files", async () => {
        const el = await pane(withOthers, { open: ["images", "raw", "c", "data"] });
        expect(names(el)).to.deep.equal(["empty", "images", "raw", "a.png", "b.png", "c", "data", "d.csv", "d", "report.pdf"]);
        expect(muted(el)).to.deep.equal(["images", "raw", "a.png", "b.png", "data", "d.csv", "report.pdf"]);
    });

    it("hides them when other files are hidden, and keeps empty folders", async () => {
        const el = await pane(withOthers, { showOther: false, open: ["c"] });
        expect(names(el)).to.deep.equal(["empty", "c", "d"]);
    });

    it("opens another file by its public URL in a new tab", async () => {
        const el = await pane(withOthers);
        const link = row(el, "report.pdf").querySelector("a.item");
        expect(new URL(link.href).pathname).to.equal("/report.pdf");
        expect(link.target).to.equal("_blank");
        expect(link.rel).to.equal("noopener");
    });

    it("opens a text file in the editor, and leaves a click with Ctrl to the browser", async () => {
        const el = await pane(withOthers, { open: ["c", "data"] });
        const link = row(el, "d.csv").querySelector("a.item");
        expect(link.getAttribute("href")).to.equal("/?file=c/data/d.csv");
        expect(link.target).to.equal("");
        const click = (init) => {
            const event = new MouseEvent("click", { bubbles: true, cancelable: true, composed: true, ...init });
            // The page must not follow the link
            el.addEventListener("click", (e) => ((event.left = !e.defaultPrevented), e.preventDefault()), { once: true });
            link.dispatchEvent(event);
            return event.left;
        };
        expect(click({ ctrlKey: true })).to.equal(true);
        expect(click()).to.equal(false);
    });

    it("offers the commands for other files", async () => {
        const el = await pane(withOthers);
        await rightClick(el, row(el, "report.pdf").querySelector(".item"));
        expect(labels(el)).to.deep.equal(["Edit as text", "Open in a new browser tab", "Rename", "Move to…", "Download", "Copy relative path", "Copy package path", "Delete"]);
    });

    it("says there are no documents when nothing is left", async () => {
        const tree = { ...withOthers, children: [withOthers.children[1]] };
        const el = await pane(tree, { showOther: false });
        expect(el.renderRoot.querySelector(".empty")).to.not.equal(null);
    });

    it("marks the option in the menu when on", async () => {
        const el = await pane(withOthers);
        await rightClick(el, el.renderRoot.querySelector(".tree"));
        const option = menu(el).renderRoot.querySelector('[role="menuitemcheckbox"]');
        expect(option.getAttribute("aria-checked")).to.equal("true");
        expect(option.textContent).to.include("✓");
    });
});

describe("nav-pane askName", () => {
    const type = (input, value) => {
        input.value = value;
        input.dispatchEvent(new Event("input"));
    };
    const input = (el) => el.renderRoot.querySelector(".naming input");

    it("opens a collapsed folder and offers the value, selected", async () => {
        const el = await pane();
        expect(row(el, "beam")).to.equal(undefined);
        el.askName({ folder: "projects", value: "untitled", label: "Name", submit: async () => {} });
        await el.updateComplete;
        await el.updateComplete;
        expect(input(el).value).to.equal("untitled");
        expect(el.renderRoot.activeElement).to.equal(input(el));
        expect(input(el).selectionEnd - input(el).selectionStart).to.equal(8);
        expect(row(el, "beam")).to.not.equal(undefined);
    });

    it("submits the trimmed name on Enter", async () => {
        const el = await pane();
        const names = [];
        const answer = el.askName({ folder: "", label: "Name", submit: async (name) => void names.push(name) });
        await el.updateComplete;
        type(input(el), "  new doc ");
        press(input(el), "Enter");
        expect(await answer).to.equal(true);
        expect(names).to.deep.equal(["new doc"]);
        expect(input(el)).to.equal(null);
    });

    it("stays and shows the message when the name cannot be used", async () => {
        const el = await pane();
        let error = "already exists";
        const answer = el.askName({ folder: "", label: "Name", submit: async () => error });
        await el.updateComplete;
        type(input(el), "x");
        press(input(el), "Enter");
        await new Promise((resolve) => setTimeout(resolve));
        await el.updateComplete;
        expect(el.renderRoot.querySelector(".naming-error").textContent).to.equal("already exists");
        expect(input(el).value).to.equal("x");
        error = undefined;
        press(input(el), "Enter");
        expect(await answer).to.equal(true);
    });

    it("gives up on Escape and on an empty name", async () => {
        const el = await pane();
        let answer = el.askName({ folder: "", label: "Name", submit: async () => {} });
        await el.updateComplete;
        press(input(el), "Escape");
        expect(await answer).to.equal(false);
        answer = el.askName({ folder: "", value: "", label: "Name", submit: async () => {} });
        await el.updateComplete;
        press(input(el), "Enter");
        expect(await answer).to.equal(false);
    });
});

describe("nav-pane rename row", () => {
    const input = (el) => el.renderRoot.querySelector(".naming input");

    it("takes the place of the item, keeping a folder's contents", async () => {
        const el = await pane(tree, { open: ["projects"] });
        el.askName({ folder: "", replaces: "projects", value: "projects", label: "Name", submit: async () => {} });
        await el.updateComplete;
        await el.updateComplete;
        expect(input(el).value).to.equal("projects");
        expect(row(el, "projects")).to.equal(undefined);
        expect(row(el, "beam")).to.not.equal(undefined);
    });

    it("gives up when submit returns false", async () => {
        const el = await pane();
        const answer = el.askName({ folder: "", replaces: "projects", value: "projects", label: "Name", submit: async () => false });
        await el.updateComplete;
        press(input(el), "Enter");
        expect(await answer).to.equal(false);
        expect(row(el, "projects")).to.not.equal(undefined);
    });

    it("finds the current item again in a new tree", async () => {
        const el = await pane();
        el.stilo.tree.setCurrent("projects/beam.texl");
        expect(el.stilo.tree.current.name).to.equal("beam.texl");
        await showTree(el, JSON.parse(JSON.stringify(tree)));
        expect(el.stilo.tree.current.path).to.equal("projects/beam.texl");
        await showTree(el, { ...tree, children: [] });
        expect(el.stilo.tree.current).to.equal(null);
    });
});

describe("move-dialog", () => {
    const full = {
        name: "",
        path: "",
        type: "folder",
        children: [
            { name: "a", path: "a", type: "folder", children: [{ name: "b", path: "a/b", type: "folder", children: [] }] },
            { name: "c", path: "c", type: "folder", children: [{ name: "d.texl", path: "c/d.texl", type: "file" }] },
        ],
    };
    const dialog = (node) => fixture(html`<move-dialog .tree=${full} .node=${node}></move-dialog>`);
    const folders = (el) => [...el.renderRoot.querySelectorAll(".folder")];
    const enabled = (el) => folders(el).filter((f) => !f.disabled).map((f) => f.textContent.trim());
    const moveButton = (el) => el.renderRoot.querySelector(".buttons .primary");

    it("lists folders only, and not a document's own folder", async () => {
        const el = await dialog(full.children[1].children[0]);
        expect(folders(el).map((f) => f.textContent.trim())).to.deep.equal(["/", "a", "b", "c"]);
        expect(enabled(el)).to.deep.equal(["/", "a", "b"]);
    });

    it("does not offer a folder itself, what is inside it, or its parent", async () => {
        const el = await dialog(full.children[0]);
        expect(enabled(el)).to.deep.equal(["c"]);
    });

    it("confirms the chosen folder, not before one is chosen", async () => {
        const el = await dialog(full.children[1].children[0]);
        expect(moveButton(el).disabled).to.equal(true);
        let chosen;
        el.addEventListener("choose", (e) => (chosen = e.detail.folder));
        folders(el)[2].click();
        await el.updateComplete;
        moveButton(el).click();
        expect(chosen).to.equal("a/b");
    });

    it("warns about links", async () => {
        const el = await dialog(full.children[1].children[0]);
        expect(el.renderRoot.querySelector(".warning").textContent).to.include("will stop");
    });
});

describe("relativeLink", () => {
    it("goes from the open document's folder", () => {
        expect(relativeLink("projects/beam/check.texl", "library/steel.texl")).to.equal("../../library/steel.texl");
        expect(relativeLink("projects/beam/check.texl", "projects/beam/other.texl")).to.equal("other.texl");
        expect(relativeLink("projects/check.texl", "projects/beam/other.texl")).to.equal("beam/other.texl");
    });

    it("goes from the root when no document is open", () => {
        expect(relativeLink(null, "library/steel.texl")).to.equal("library/steel.texl");
    });

    it("encodes what a link cannot hold", () => {
        expect(relativeLink(null, "my lib/a b.texl")).to.equal("my%20lib/a%20b.texl");
    });
});
