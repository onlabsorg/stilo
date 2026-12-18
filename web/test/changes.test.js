// Versions on git in the web app (S33): the `changes` service, its commands,
// the navigation pane's marks and the History and Conflicts panels, against
// a fake server extension `changes`.

import { expect, fixture, html } from "@open-wc/testing";
import { createStilo } from "../src/core/index.js";
import { Transport } from "../src/api.js";
import { activateBuiltins } from "../src/builtins/index.js";
import { HISTORY, CONFLICTS } from "../src/builtins/changes.js";
import "../src/core/context.js";
import "../src/components/history-pane.js";
import "../src/components/conflicts-pane.js";

const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

/** A fake server: its info lists `changes` (unless `versions` is false);
 * the extension answers from `state`, and records the requests. */
function fakeServer({ versions = true } = {}) {
    const state = {
        status: { branch: "main", remote: "https://example.com/p.git", changed: [{ path: "a.texl", change: "modified" }], merging: false, conflicts: [], ahead: 1, behind: 0 },
        history: {
            local: { commits: [{ commit: "c2".padEnd(40, "0"), author: "Ada", date: "2026-12-18T10:00:00Z", message: "Second" }], more: false },
            synced: { commits: [{ commit: "c1".padEnd(40, "0"), author: "Bob", date: "2026-12-17T10:00:00Z", message: "First", here: true }], more: false },
        },
        conflicts: [],
        requests: [],
        answers: {},
    };
    const transport = new Transport();
    transport.use(async (url, init) => {
        const path = new URL(url, location.href).pathname;
        if (path === "/_api/info") return json({ protocol: 1, capabilities: ["files", "tree"], extensions: versions ? [{ id: "changes" }] : [] });
        if (path.startsWith("/_api/tree/")) return json({ path: "", name: "", type: "folder", children: [{ path: "a.texl", name: "a.texl", type: "file" }, { path: "b.texl", name: "b.texl", type: "file" }] });
        const op = path.replace("/_api/x/changes/", "");
        state.requests.push({ op, method: init?.method ?? "GET", body: init?.body ? JSON.parse(init.body) : undefined });
        if (state.answers[op]) return state.answers[op]();
        if (op === "status") return json(state.status);
        if (op.startsWith("history")) return json({ ...state.history, fetched: true, fetch_error: null });
        if (op === "conflicts") return json({ conflicts: state.conflicts });
        if (op.startsWith("commits/")) return json({ commit: op.slice(8), changes: [{ path: "a.texl", change: "modified" }] });
        return json({ committed: null, merged: false, updated: false, commit: "c3", message: "x", resolved: true });
    });
    return { state, transport };
}

async function started(options) {
    const server = fakeServer(options);
    const stilo = createStilo({ transport: server.transport });
    activateBuiltins(stilo);
    await stilo.info.load();
    await stilo.tree.refresh();
    await stilo.changes.refresh();
    return { stilo, ...server };
}

describe("versions (the changes service)", () => {
    it("reads the status and history, and marks changed files in the tree", async () => {
        const { stilo } = await started();
        expect(stilo.changes.available).to.be.true;
        expect(stilo.changes.changeOf("a.texl")).to.equal("modified");
        expect(stilo.changes.changeOf("b.texl")).to.be.null;
        expect(stilo.tree.decoration({ path: "a.texl", type: "file" }).badges).to.deep.equal([{ text: "M", tone: "accent" }]);
        expect(stilo.panels.get(HISTORY)).to.exist;
        expect(stilo.panels.badge(HISTORY).text).to.equal("1");
        expect(stilo.commands.disabledReason("changes-commit")).to.be.null;
    });

    it("leaves the panels out, and greys out the commands, without the extension", async () => {
        const { stilo } = await started({ versions: false });
        expect(stilo.changes.available).to.be.false;
        expect(stilo.panels.get(HISTORY)).to.not.exist;
        expect(stilo.commands.disabledReason("changes-commit")).to.equal("The folder is not under version control");
    });

    it("commits with the message asked for", async () => {
        const { stilo, state } = await started();
        stilo.ui.prompt = async () => "Fix the loads";
        await stilo.commands.run("changes-commit");
        expect(state.requests.find((r) => r.op === "commit").body).to.deep.equal({ message: "Fix the loads" });
    });

    it("opens the Conflicts panel when a sync stops on conflicts, and makes conflicted files read-only", async () => {
        const { stilo, state } = await started();
        state.status = { ...state.status, changed: [] };
        await stilo.changes.refresh();
        state.answers.sync = () => {
            state.status = { ...state.status, merging: true, conflicts: ["a.texl"], changed: [{ path: "a.texl", change: "conflict" }] };
            state.conflicts = [{ path: "a.texl", kind: "hunks", segments: [{ text: "x\n" }, { mine: "mine\n", base: "", theirs: "theirs\n" }] }];
            return json({ error: "conflicts", conflicts: ["a.texl"] }, 409);
        };
        await stilo.commands.run("changes-sync");
        expect(stilo.ui.pane).to.equal(CONFLICTS);
        expect(stilo.changes.status.merging).to.be.true;
        expect(stilo.tree.readOnlyReason("a.texl")).to.equal("A conflict: resolve it in the Conflicts panel");
        expect(stilo.commands.disabledReason("changes-commit")).to.include("sync is in progress");
        expect(stilo.panels.badge(CONFLICTS).tone).to.equal("danger");

        const pane = await fixture(html`<stilo-provider .stilo=${stilo}><conflicts-pane></conflicts-pane></stilo-provider>`);
        const conflicts = pane.querySelector("conflicts-pane");
        await conflicts.updateComplete;
        const buttons = () => [...conflicts.shadowRoot.querySelectorAll("button")];
        buttons().find((b) => b.textContent.trim() === "Keep both").click();
        await conflicts.updateComplete;
        buttons().find((b) => b.textContent.trim() === "Apply").click();
        await new Promise((r) => setTimeout(r, 50));
        expect(state.requests.find((r) => r.op === "resolve").body).to.deep.equal({ path: "a.texl", choices: ["both"] });
    });

    it("shows the history, and a commit's files on opening it", async () => {
        const { stilo, state } = await started();
        const pane = await fixture(html`<stilo-provider .stilo=${stilo}><history-pane></history-pane></stilo-provider>`);
        const history = pane.querySelector("history-pane");
        await history.updateComplete;
        const text = history.shadowRoot.textContent;
        expect(text).to.include("Changes since the last commit");
        expect(text).to.include("Second");
        expect(text).to.include("First");
        const commit = [...history.shadowRoot.querySelectorAll("details.commit")].find((d) => d.textContent.includes("Second"));
        commit.open = true;
        await new Promise((r) => setTimeout(r, 50));
        await history.updateComplete;
        expect(state.requests.some((r) => r.op.startsWith("commits/c2"))).to.be.true;
        expect(commit.textContent).to.include("restore");
    });
});
