// Smoke tests of the app shell: a few quick checks that the whole app starts
// and its main paths work at all, against a real `stilo serve` in a headless
// Chrome. Run with `npm run smoke` after `npm run build` (the server serves
// the built web app). Details are tested elsewhere: the editor in test/, the
// server and CLI in ../tests/.
//
// The server serves a copy of examples/, so saving changes nothing in the
// repository; the copy is a git repository with one commit, so versions
// (S33) are on. STILO sets the command that runs the server (default:
// `uv run stilo`, at the repository root); CI sets it to the installed one.

import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFile, spawn } from "node:child_process";
import { cp, mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Launcher } from "chrome-launcher";
import puppeteer from "puppeteer-core";

const REPO = resolve(fileURLToPath(import.meta.url), "../../..");
const EDIT = "Smoke test: an edited line.";

let folder, server, browser, page, base;
/** Git's author for the copy's commits, wherever the tests run. */
const GIT_ENV = { ...process.env, GIT_AUTHOR_NAME: "Smoke", GIT_AUTHOR_EMAIL: "smoke@example.com",
    GIT_COMMITTER_NAME: "Smoke", GIT_COMMITTER_EMAIL: "smoke@example.com" };

/** Runs git in the served copy and gives its standard output. */
function git(...args) {
    return new Promise((done, fail) =>
        execFile("git", args, { cwd: folder, env: GIT_ENV }, (error, stdout, stderr) =>
            error ? fail(new Error(`git ${args.join(" ")}: ${stderr || error.message}`)) : done(stdout),
        ),
    );
}
/** Errors the page threw or logged; any one fails the test that saw it. */
const pageErrors = [];

/** A free TCP port on localhost. */
function freePort() {
    return new Promise((done, fail) => {
        const probe = createServer().listen(0, "127.0.0.1", () => {
            const { port } = probe.address();
            probe.close(() => done(port));
        });
        probe.on("error", fail);
    });
}

/** Waits until `url` answers, or fails after `ms`. */
async function waitForServer(url, ms = 30000) {
    const end = Date.now() + ms;
    while (Date.now() < end) {
        if (server.exitCode !== null) throw new Error(`stilo serve exited with ${server.exitCode}`);
        try {
            if ((await fetch(url)).ok) return;
        } catch {}
        await new Promise((r) => setTimeout(r, 200));
    }
    throw new Error(`No answer from ${url} within ${ms} ms`);
}

before(async () => {
    try {
        await readFile(join(REPO, "src/stilo/web/index.html"));
    } catch {
        if (!process.env.STILO) throw new Error("No built web app: run `npm run build` first");
    }
    folder = await mkdtemp(join(tmpdir(), "stilo-smoke-"));
    await cp(join(REPO, "examples"), folder, { recursive: true });
    await git("init", "-q");
    await git("add", "-A");
    await git("commit", "-qm", "The examples");
    const port = await freePort();
    base = `http://127.0.0.1:${port}`;
    const [command, ...args] = (process.env.STILO ?? "uv run stilo").split(" ");
    server = spawn(command, [...args, "serve", folder, "--port", String(port)], {
        cwd: REPO,
        env: GIT_ENV,
        stdio: ["ignore", "ignore", "inherit"],
    });
    await waitForServer(`${base}/_api/tree/`);

    const [chrome] = Launcher.getInstallations();
    if (!chrome) throw new Error("No local Chrome found");
    browser = await puppeteer.launch({ executablePath: chrome, headless: true, timeout: 120000 });
    page = await browser.newPage();
    await page.setViewport({ width: 1280, height: 900 });
    page.on("pageerror", (error) => pageErrors.push(error.message));
    page.on("console", (message) => {
        if (message.type() === "error") pageErrors.push(`${message.text()} ${message.location()?.url ?? ""}`);
    });
    // Leaving with unsaved changes asks: that would be a failure, not a wait
    page.on("dialog", (dialog) => {
        pageErrors.push(`Unexpected dialog: ${dialog.message()}`);
        dialog.dismiss();
    });
});

after(async () => {
    await browser?.close();
    server?.kill();
    if (folder) await rm(folder, { recursive: true, force: true });
});

/** Runs `stilo <args>` (the command STILO sets) and gives its standard output. */
function stilo(args) {
    const [command, ...rest] = (process.env.STILO ?? "uv run stilo").split(" ");
    return new Promise((done, fail) =>
        execFile(command, [...rest, ...args], { cwd: REPO }, (error, stdout, stderr) =>
            error ? fail(new Error(`stilo ${args.join(" ")}: ${stderr || error.message}`)) : done(stdout),
        ),
    );
}

/** Writes files, `{path: text}` under `base`, with their folders. */
async function writeFiles(base, files) {
    for (const [path, text] of Object.entries(files)) {
        await mkdir(join(base, path, ".."), { recursive: true });
        await writeFile(join(base, path), text);
    }
}

// -- helpers that run in the page --------------------------------------------

/** The text of the editor's rendered cells, once rendered, through shadow roots. */
async function renderedText() {
    return page.evaluate(async () => {
        const editor = document.querySelector("stilo-app")?.shadowRoot?.querySelector("texl-editor[data-shown]");
        if (!editor) return "";
        await editor.updateComplete;
        await editor.rendered;
        const texts = [];
        const walk = (root) => {
            for (const element of root.querySelectorAll("*")) {
                if (element.classList.contains("view")) texts.push(element.innerText);
                if (element.shadowRoot) walk(element.shadowRoot);
            }
        };
        walk(editor.shadowRoot);
        return texts.join("\n");
    });
}

/** Waits until the rendered document contains `text`. */
async function waitForText(text, timeout = 30000) {
    const end = Date.now() + timeout;
    let last = "";
    while (Date.now() < end) {
        last = await renderedText();
        if (last.includes(text)) return last;
        await new Promise((r) => setTimeout(r, 100));
    }
    assert.fail(`"${text}" not rendered within ${timeout} ms; rendered:\n${last.slice(0, 500)}`);
}

/** The errors of the open document's rendering (undefined values returned). */
const renderErrors = () =>
    page.evaluate(() => document.querySelector("stilo-app").shadowRoot.querySelector("texl-editor[data-shown]").errors.length);

/** The status message shown in the top bar, or "". */
const topBarStatus = () =>
    document.querySelector("stilo-app").shadowRoot.querySelector("top-bar").shadowRoot.querySelector(".status")?.textContent ?? "";

const status = () => page.evaluate(topBarStatus);

/** Clicks the item of the navigation pane whose path is `path`: the first
 * line of its hover text (a package's has more). */
async function clickTreeItem(path) {
    const item = await page.waitForSelector(`stilo-app >>> nav-pane >>> :is(.item[title="${path}"], .item[title^="${path}\\a "])`, { timeout: 10000 });
    await item.click();
}

function assertNoPageErrors() {
    assert.deepEqual(pageErrors.splice(0), [], "the page reported errors");
}

// -- the paths ---------------------------------------------------------------

test("opens a document and shows it rendered", async () => {
    await page.goto(`${base}/sample.texl`);
    // Text, and values that tags computed, an imported one among them
    const text = await waitForText("Beam check");
    assert.match(text, /Span: 6 m/);
    assert.match(text, /Section: IPE ?300/);
    assert.equal(await renderErrors(), 0);
    assertNoPageErrors();
});

test("edits a cell and saves it", async () => {
    // The first cell is selected: Enter edits it, Ctrl+Enter commits it
    await page.keyboard.press("Enter");
    await page.waitForSelector("stilo-app >>> texl-editor >>> .cm-content", { timeout: 10000 });
    await page.keyboard.down("Control");
    await page.keyboard.press("End");
    await page.keyboard.up("Control");
    await page.keyboard.type(`\n\n${EDIT}`);
    await page.keyboard.down("Control");
    await page.keyboard.press("Enter");
    await page.keyboard.up("Control");
    await waitForText(EDIT);

    await page.keyboard.down("Control");
    await page.keyboard.press("s");
    await page.keyboard.up("Control");
    await page.waitForFunction(`(${topBarStatus})() === "Saved"`, { timeout: 10000 });
    assert.match(await readFile(join(folder, "sample.texl"), "utf8"), new RegExp(EDIT));
    assertNoPageErrors();
});

test("shows the saved change after a reload", async () => {
    await page.reload();
    await waitForText(EDIT);
    assert.equal(await status(), "");
    assertNoPageErrors();
});

test("opens another document from the navigation pane", async () => {
    // Folders start folded: open them, then a click on a document opens it
    await clickTreeItem("packages");
    await clickTreeItem("packages/beam");
    await clickTreeItem("packages/beam/beam-check.texl");
    await page.waitForFunction(() => location.pathname === "/packages/beam/beam-check.texl", { timeout: 10000 });
    // Its figures come from the documents it imports, through the package home
    const text = await waitForText("Mezzanine floor beam");
    assert.match(text, /S355/);
    assert.equal(await renderErrors(), 0);
    assertNoPageErrors();
});

test("keeps the documents open in tabs, each as it was left", async () => {
    const tabs = () =>
        page.evaluate(() =>
            [...document.querySelector("stilo-app").shadowRoot.querySelector("top-bar").shadowRoot.querySelectorAll(".tab")].map(
                (tab) => `${tab.title}${tab.classList.contains("shown") ? " (shown)" : ""}${tab.textContent.includes("•") ? " •" : ""}`,
            ),
        );
    const waitForTabs = async (expected) => {
        const end = Date.now() + 10000;
        while (Date.now() < end && JSON.stringify(await tabs()) !== JSON.stringify(expected)) await new Promise((r) => setTimeout(r, 50));
        assert.deepEqual(await tabs(), expected);
    };
    await waitForTabs(["/sample.texl", "/packages/beam/beam-check.texl (shown)"]);
    // Leave an edit unfinished in one, and look at the other
    await page.click('stilo-app >>> top-bar >>> .tab[title="/sample.texl"] [role="tab"]');
    await waitForText(EDIT);
    await page.keyboard.press("Enter");
    await page.waitForSelector("stilo-app >>> texl-editor[data-shown] >>> .cm-content", { timeout: 10000 });
    await page.keyboard.down("Control");
    await page.keyboard.press("End");
    await page.keyboard.up("Control");
    await page.keyboard.type(" Half");
    await page.keyboard.down("Alt");
    await page.keyboard.press("PageDown");
    await page.keyboard.up("Alt");
    await waitForTabs(["/sample.texl", "/packages/beam/beam-check.texl (shown)"]);
    await waitForText("Mezzanine floor beam");
    // Back: the cell is still being edited, and takes the keys
    await page.goBack();
    await waitForTabs(["/sample.texl (shown)", "/packages/beam/beam-check.texl"]);
    await page.waitForFunction(
        () => {
            let active = document.activeElement;
            while (active?.shadowRoot?.activeElement) active = active.shadowRoot.activeElement;
            return active?.classList.contains("cm-content");
        },
        { timeout: 10000 },
    );
    await page.keyboard.type("way");
    await page.keyboard.down("Control");
    await page.keyboard.press("Enter");
    await page.keyboard.up("Control");
    await waitForText("Halfway");
    await waitForTabs(["/sample.texl (shown) •", "/packages/beam/beam-check.texl"]);
    // Closing it asks, as it has unsaved changes
    await page.click('stilo-app >>> top-bar >>> .tab[title="/sample.texl"] .close');
    await (await page.waitForSelector("stilo-app >>> stilo-dialog >>> button.danger", { timeout: 10000 })).click();
    await waitForTabs(["/packages/beam/beam-check.texl (shown)"]);
    assert.equal(new URL(page.url()).pathname, "/packages/beam/beam-check.texl");
    assert.doesNotMatch(await readFile(join(folder, "sample.texl"), "utf8"), /Half/);
    assertNoPageErrors();
});

test("edits a text file, with its language highlighted, and saves only the edit", async () => {
    // Windows line breaks and a byte order mark, which must stay
    await writeFile(join(folder, "script.py"), "\uFEFFdef span():\r\n    return 6\r\n");
    await writeFile(join(folder, "photo.dat"), Buffer.from([0xff, 0xd8, 0x00, 0x01]));
    await page.goto(`${base}/packages/beam/beam-check.texl`);
    await waitForText("Mezzanine floor beam");
    await clickTreeItem("script.py");
    const content = await page.waitForSelector("stilo-app >>> text-file-editor[data-shown] >>> .cm-content", { timeout: 10000 });
    await page.waitForFunction(() => location.search === "?file=script.py", { timeout: 10000 });
    // The language is loaded when it is needed: then the keyword has a colour
    await page.waitForFunction((e) => [...e.querySelectorAll("span")].some((s) => s.textContent === "def"), { timeout: 10000 }, content);
    await content.click();
    await page.keyboard.down("Control");
    await page.keyboard.press("End");
    await page.keyboard.up("Control");
    await page.keyboard.type("# metres");
    await page.keyboard.down("Control");
    await page.keyboard.press("s");
    await page.keyboard.up("Control");
    await page.waitForFunction(`(${topBarStatus})() === "Saved"`, { timeout: 10000 });
    assert.equal(await readFile(join(folder, "script.py"), "utf8"), "\uFEFFdef span():\r\n    return 6\r\n# metres");
    // The address opens it again; a file that is not text is refused
    await page.reload();
    await page.waitForSelector("stilo-app >>> text-file-editor[data-shown] >>> .cm-content", { timeout: 10000 });
    await page.goto(`${base}/?file=photo.dat`);
    const refusal = await page.waitForSelector("stilo-app >>> .placeholder.error", { timeout: 10000 });
    assert.match(await refusal.evaluate((e) => e.textContent), /not text in UTF-8/);
    await page.goto(`${base}/packages/beam/beam-check.texl`);
    await waitForText("Mezzanine floor beam");
    assertNoPageErrors();
});

test("creates a text file from a folder's menu", async () => {
    const folderItem = await page.waitForSelector('stilo-app >>> nav-pane >>> .item[title="library"]', { timeout: 10000 });
    await folderItem.click({ button: "right" });
    const items = await page.$$("stilo-app >>> nav-pane >>> context-menu >>> button");
    for (const item of items) if ((await item.evaluate((e) => e.textContent)).includes("New file…")) await item.click();
    await page.waitForSelector("stilo-app >>> nav-pane >>> .naming input", { timeout: 10000 });
    await page.keyboard.type("loads.csv"); // over the selected suggestion
    await page.keyboard.press("Enter");
    await page.waitForFunction(() => location.search === "?file=library/loads.csv", { timeout: 10000 });
    await page.waitForSelector("stilo-app >>> text-file-editor[data-shown] >>> .cm-focused", { timeout: 10000 });
    await page.keyboard.type("case,kN");
    await page.keyboard.down("Control");
    await page.keyboard.press("s");
    await page.keyboard.up("Control");
    await page.waitForFunction(`(${topBarStatus})() === "Saved"`, { timeout: 10000 });
    assert.equal(await readFile(join(folder, "library/loads.csv"), "utf8"), "case,kN");
    await rm(join(folder, "library/loads.csv"));
    await page.goto(`${base}/packages/beam/beam-check.texl`);
    await waitForText("Mezzanine floor beam");
    assertNoPageErrors();
});

test("opens and closes a panel from the panel rail", async () => {
    // The rail is always shown, a click opens the panel
    // in the right pane, a second click closes it
    const ids = await page.evaluate(() =>
        [...document.querySelector("stilo-app").shadowRoot.querySelector("panel-rail").shadowRoot.querySelectorAll("button")].map((b) =>
            b.dataset.id,
        ),
    );
    assert.deepEqual(ids, ["errors", "comments", "variables", "changes.history", "changes.conflicts"]);
    await page.click('stilo-app >>> panel-rail >>> button[data-id="variables"]');
    await page.waitForSelector("stilo-app >>> variables-pane", { timeout: 10000 });
    await page.click('stilo-app >>> panel-rail >>> button[data-id="variables"]');
    await page.waitForFunction(() => document.querySelector("stilo-app").shadowRoot.querySelector("aside").hidden, { timeout: 10000 });
    assertNoPageErrors();
});

test("closes the navigation pane from its own bar, and opens it again from the top bar", async () => {
    const box = (path) => page.$eval(path, (e) => { const { x, y, width, height } = e.getBoundingClientRect(); return { x, y, width, height }; });
    const pane = await box("stilo-app >>> nav-pane >>> .pane-header");
    const bar = await box("stilo-app >>> top-bar");
    const menu = await box("stilo-app >>> menu-bar");
    assert.deepEqual([pane.y, pane.height], [bar.y, bar.height]);
    assert.equal(pane.y, menu.y + menu.height);
    assert.equal(await page.$("stilo-app >>> top-bar >>> .nav-open"), null);
    await page.click("stilo-app >>> nav-pane >>> .nav-close");
    const open = await page.waitForSelector("stilo-app >>> top-bar >>> .nav-open", { timeout: 10000 });
    assert.equal((await box("stilo-app >>> top-bar")).x, 0);
    await open.click();
    await page.waitForSelector("stilo-app >>> nav-pane >>> .nav-close", { visible: true, timeout: 10000 });
    assertNoPageErrors();
});

test("runs a command from the menu bar, and from ⋮ on a touch screen", async () => {
    const theme = () => page.evaluate(() => document.documentElement.dataset.theme);
    const click = async (selector, text) => {
        const handle = await page.waitForFunction(
            (path, wanted) => {
                let roots = [document];
                for (const tag of path) roots = roots.flatMap((r) => [...r.querySelectorAll(tag)].map((e) => e.shadowRoot));
                return roots.flatMap((r) => [...r.querySelectorAll("button")]).find((b) => (b.querySelector(".label") ?? b).textContent.trim() === wanted);
            },
            { timeout: 10000 }, selector, text,
        );
        await handle.click();
    };
    const first = await theme();
    await click(["stilo-app", "menu-bar"], "View");
    await click(["stilo-app", "menu-bar", "context-menu"], "Switch light / dark theme");
    assert.notEqual(await theme(), first);
    const viewport = page.viewport();
    try {
        await page.setViewport({ width: 390, height: 800, isMobile: true, hasTouch: true });
        await page.reload();
        const more = await page.waitForSelector("stilo-app >>> top-bar >>> menu-bar >>> button.more", { timeout: 10000 });
        assert.equal(await page.$("stilo-app >>> menu-bar:not([compact])"), null);
        await more.click();
        const touch = ["stilo-app", "top-bar", "menu-bar", "context-menu"];
        await click(touch, "View");
        await click(touch, "Switch light / dark theme");
        assert.equal(await theme(), first);
    } finally {
        await page.setViewport(viewport);
        await page.reload();
    }
    assertNoPageErrors();
});

test("reads a packed package as `stilo render` does, and opens it read-only", async () => {
    // A package packed with `stilo pack`, imported by a package served here:
    // a relative import and `~` resolve inside the archive
    const source = await mkdtemp(join(tmpdir(), "stilo-smoke-pack-"));
    try {
        await writeFiles(source, {
            "stilo.toml": "",
            "about.texl": '<% name = "demo" %>\n',
            "docs/data.texl": "<% x = 42 %>\n",
            "index.texl": '<% texl.import "docs/data.texl" ~> (d -> bind "d" d.data) %><% texl.import "~/about.texl" ~> (h -> bind "h" h.data) %>value <% d.x %> of <% h.name %>\n',
        });
        await writeFiles(folder, {
            "packed/stilo.toml": '[package]\nname = "packed"\n',
            "packed/report.texl": '<% texl.import "~/references/demo.texlz/index.texl" ~> (l -> bind "l" l.text) %>Report: <% l %>',
        });
        await stilo(["build", source, "-o", join(folder, "packed/references/demo.texlz")]);
    } finally {
        await rm(source, { recursive: true, force: true });
    }
    const local = await stilo(["render", "--strict", join(folder, "packed/report.texl")]);
    assert.equal(local, "Report: value 42 of demo\n");

    // The browser's engine, reading through the server, gives the same text
    await page.goto(`${base}/packed/report.texl`);
    const text = await waitForText("Report:");
    assert.equal(text.trim(), local.trim());
    assert.equal(await renderErrors(), 0);

    // A click on the archive in the navigation pane opens its index,
    // read-only
    const archive = 'stilo-app >>> nav-pane >>> .item.archive[title^="packed/references/demo.texlz"]';
    await page.goto(`${base}/packed/report.texl?root=packed`);
    await waitForText("Report:");
    await (await page.waitForSelector('stilo-app >>> nav-pane >>> .item[title="packed/references"]', { timeout: 10000 })).click();
    await (await page.waitForSelector(archive, { timeout: 10000 })).click();
    await waitForText("value 42 of demo");
    await page.waitForSelector("stilo-app >>> top-bar >>> .read-only", { timeout: 10000 });
    assert.match(page.url(), /\/packed\/references\/demo\.texlz\/index\.texl/);
    assertNoPageErrors();
});

test("commits a change from the History panel", async () => {
    // sample.texl was saved changed by an earlier test
    await page.goto(`${base}/sample.texl`);
    await waitForText(EDIT);
    await page.click('stilo-app >>> panel-rail >>> button[data-id="changes.history"]');
    const pane = await page.waitForSelector("stilo-app >>> history-pane", { timeout: 10000 });
    await page.waitForFunction((p) => p.shadowRoot.textContent.includes("sample.texl"), { timeout: 10000 }, pane);
    const commit = await page.waitForSelector('stilo-app >>> history-pane >>> button[title^="Commit…"]', { timeout: 10000 });
    await commit.click();
    const input = await page.waitForSelector("stilo-app >>> stilo-dialog >>> input", { timeout: 10000 });
    await input.type("Smoke test commit");
    await page.keyboard.press("Enter");
    await page.waitForFunction((p) => p.shadowRoot.textContent.includes("Smoke test commit"), { timeout: 10000 }, pane);
    assert.match(await git("log", "-1", "--format=%s"), /^Smoke test commit/);
    assert.equal(await git("status", "--porcelain"), "");
    assertNoPageErrors();
});
