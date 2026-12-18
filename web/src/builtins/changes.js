// Versions on git (S33), through the `changes` service, registered as an
// extension would be: the commands Commit… and Sync (group Versions), the
// History and Conflicts panels, the navigation pane's marks on changed and
// conflicted files (conflicted ones read-only until resolved), and a line in
// the status bar. Panels, marks and status show only when the server keeps
// versions (its info lists the extension `changes`); the commands are always
// there, greyed out with the reason otherwise.

import { html } from "lit";
import { conflictsIcon, historyIcon } from "../icons.js";
import "../components/history-pane.js";
import "../components/conflicts-pane.js";

export const HISTORY = "changes.history";
export const CONFLICTS = "changes.conflicts";

const panels = [
    { id: HISTORY, label: "History", icon: historyIcon, order: 50, render: () => html`<history-pane></history-pane>` },
    { id: CONFLICTS, label: "Conflicts", icon: conflictsIcon, order: 60, render: () => html`<conflicts-pane></conflicts-pane>` },
];

/** Save the open document first, if the user agrees; false if not. */
async function saveFirst(stilo) {
    if (!stilo.document.unsaved) return true;
    if (!(await stilo.ui.confirm("Save the open document first?", { ok: "Save" }))) return false;
    await stilo.document.save();
    return true;
}

async function commit(stilo) {
    const { changes, ui } = stilo;
    if (!(await saveFirst(stilo))) return;
    await changes.refresh();
    if (!changes.status?.changed.length) return ui.notify("Nothing changed since the last commit");
    const message = await ui.prompt("Commit: what changed?");
    if (!message?.trim()) return;
    try {
        await changes.commit(message);
        ui.notify(changes.status?.remote ? "Committed: Sync sends it to the remote" : "Committed");
    } catch (error) {
        ui.notify(error.message, { level: "error" });
    }
}

async function sync(stilo) {
    const { changes, ui } = stilo;
    if (!(await saveFirst(stilo))) return;
    await changes.refresh();
    let message;
    if (changes.status?.changed.length) {
        message = await ui.prompt("Sync: commit the changes first. What changed?");
        if (!message?.trim()) return;
    }
    try {
        const done = await changes.sync(message);
        ui.notify(done.merged ? "In sync: the remote's changes were merged"
            : done.updated ? "In sync: the remote's changes are here" : "In sync with the remote");
    } catch (error) {
        if (error.body?.conflicts) {
            ui.openPane(CONFLICTS);
            ui.notify("Conflicts: resolve them in the Conflicts panel", { level: "warning" });
        } else ui.notify(error.message, { level: "error" });
    }
}

const commands = [
    { id: "changes-commit", label: "Commit…", group: "Versions", run: commit, enabled: (stilo) => stilo.changes.enabled() },
    {
        id: "changes-sync",
        label: "Sync",
        group: "Versions",
        run: sync,
        enabled: (stilo) => {
            const why = stilo.changes.enabled();
            if (why !== true) return why;
            return stilo.changes.status && !stilo.changes.status.remote ? "No remote: set one with stilo remote set <url>" : true;
        },
    },
    { id: "changes-history", label: "Show history", group: "Versions", run: (stilo) => stilo.ui.togglePane(HISTORY),
        enabled: (stilo) => (stilo.changes.available ? true : "The folder is not under version control") },
];

/** The marks and the status line, once the server is known to keep versions. */
function showVersions(stilo) {
    const { changes } = stilo;
    const disposers = panels.map((panel) => stilo.panels.register(panel));
    disposers.push(
        stilo.tree.decorate((node) => {
            if (node.type === "folder") return null;
            const change = changes.changeOf(node.path);
            if (!change) return null;
            if (change === "conflict") return { badge: "C", tooltip: "A conflict: resolve it in the Conflicts panel", tone: "danger" };
            return { badge: change === "added" ? "A" : change === "deleted" ? "D" : "M", tooltip: `${change} since the last commit`, tone: "accent" };
        }),
        stilo.tree.readOnly((path) => (changes.changeOf(path) === "conflict" ? "A conflict: resolve it in the Conflicts panel" : null)),
        stilo.status.register({
            id: "changes.state",
            order: 10,
            render: () => {
                const status = changes.status;
                if (!status) return "";
                if (status.merging) return html`<span style="color: var(--danger)">Sync in progress: ${status.conflicts.length} conflicts</span>`;
                const parts = [];
                if (status.changed.length) parts.push(`${status.changed.length} changes`);
                if (status.ahead) parts.push(`${status.ahead} not synced`);
                return parts.join(" · ") || (status.remote ? "Committed and synced" : "Committed");
            },
        }),
    );
    // Badges, marks and the status follow the service
    let last = "";
    disposers.push(
        changes.on("change", () => {
            const status = changes.status;
            const count = status?.changed.length ?? 0;
            stilo.panels.setBadge(HISTORY, count ? { text: String(count), label: `History: ${count} change${count === 1 ? "" : "s"}` } : null);
            stilo.panels.setBadge(CONFLICTS, status?.conflicts.length
                ? { text: String(status.conflicts.length), label: `Conflicts: ${status.conflicts.length}`, tone: "danger" } : null);
            const key = JSON.stringify([status?.changed, status?.conflicts]);
            if (key !== last) {
                last = key;
                stilo.tree.invalidate();
            }
            stilo.status.changed();
            stilo.commands.changed?.();
        }),
        // Files changed on disk (a sync, a resolution, a restore)
        changes.on("files", async () => {
            await stilo.tree.refresh();
            if (stilo.document.path && !stilo.document.dirty) {
                try {
                    await stilo.document.reload();
                } catch {
                    /* the document is gone */
                }
            }
        }),
    );
    let timer = null;
    const soon = () => {
        clearTimeout(timer);
        timer = setTimeout(() => changes.refresh(), 300);
    };
    disposers.push(stilo.document.on("save", soon), stilo.document.on("open", soon), stilo.tree.on("change", soon));
    // The History panel opened: ask the remote too
    let pane = null;
    disposers.push(
        stilo.ui.on("change", () => {
            if (stilo.ui.pane === pane) return;
            pane = stilo.ui.pane;
            if (pane === HISTORY) changes.refresh({ fetch: true });
        }),
    );
    changes.refresh();
    return () => {
        clearTimeout(timer);
        disposers.reverse().forEach((dispose) => dispose());
    };
}

/** Register the commands, and the rest once the server's info says it
 * keeps versions. Returns the function that removes them. */
export function activate(stilo) {
    const disposers = commands.map((command) => stilo.commands.register(command));
    let hide = null;
    const follow = () => {
        if (stilo.changes.available && !hide) hide = showVersions(stilo);
    };
    disposers.push(stilo.info.on("change", follow));
    follow();
    return () => {
        hide?.();
        disposers.reverse().forEach((dispose) => dispose());
    };
}
