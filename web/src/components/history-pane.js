import { LitElement, html, css } from "lit";
import { base } from "./shared.js";
import { closeIcon, commitIcon, saveIcon, syncIcon } from "../icons.js";
import { StiloController } from "../core/context.js";
import { isDocument } from "../api.js";
import { isTextFile } from "../editor/languages.js";

const day = (iso) => (iso ?? "").slice(0, 10);

/**
 * Right pane: the versions of the folder (S33), from the `changes` service,
 * as a tree: the changes since the last commit, the commits not synced yet,
 * the commits on the remote (those not here yet marked); each commit opens
 * to the files it changed, each of which can be brought back as it was
 * there. Buttons: Save, Commit…, Sync. Ported from Papiro 0.2.0's History
 * panel, without releases.
 */
export class HistoryPane extends LitElement {
    static properties = {
        _open: { state: true },
    };

    static styles = [
        base,
        css`
            :host {
                display: flex;
                flex-direction: column;
                min-height: 0;
            }
            .body {
                flex: 1;
                overflow: auto;
                padding: 0 1rem 1rem;
                font-size: 0.875rem;
            }
            .toolbar {
                display: flex;
                gap: 0.35rem;
                margin: 0.25rem 0 0.75rem;
            }
            .toolbar button {
                flex: 1 1 0;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                gap: 0.35rem;
                height: 2rem;
                font: inherit;
                border: 1px solid var(--border);
                border-radius: var(--radius);
                background: var(--surface);
                color: var(--text);
                cursor: pointer;
            }
            .toolbar button:not(:disabled):hover {
                background: var(--hover);
            }
            button:disabled {
                opacity: 0.5;
                cursor: default;
            }
            .muted {
                color: var(--text-muted);
            }
            .error,
            .conflict {
                color: var(--danger);
            }
            ul {
                list-style: none;
                margin: 0;
                padding: 0;
            }
            li {
                display: flex;
                gap: 0.5rem;
                align-items: baseline;
                padding: 0.2rem 0;
            }
            .change {
                width: 4.5rem;
                flex: none;
                color: var(--text-muted);
            }
            .path {
                flex: 1;
                min-width: 0;
                overflow-wrap: anywhere;
            }
            a {
                color: inherit;
                cursor: pointer;
                text-decoration: underline dotted;
            }
            a.action {
                flex: none;
                color: var(--accent);
                text-decoration: none;
                font-size: 0.8rem;
            }
            details > summary {
                cursor: pointer;
                padding: 0.2rem 0;
            }
            details > summary::marker {
                color: var(--text-muted);
            }
            details.group {
                margin-top: 0.4rem;
            }
            details.group > summary {
                font-weight: 600;
            }
            .children {
                padding-left: 1.1rem;
            }
            .tag {
                font-size: 0.75rem;
                padding: 0 0.3rem;
                border: 1px solid var(--border);
                border-radius: 4px;
                color: var(--text-muted);
            }
            button.more {
                font: inherit;
                font-size: 0.8rem;
                padding: 0.1rem 0.5rem;
                margin: 0.2rem 0;
                border: 1px solid var(--border);
                border-radius: var(--radius);
                background: var(--surface);
                color: var(--text);
                cursor: pointer;
            }
        `,
    ];

    constructor() {
        super();
        /** The open nodes of the tree. */
        this._open = new Set(["changes", "local", "synced"]);
        this._stilo = new StiloController(this, (stilo) => [stilo.changes, stilo.document]);
    }

    get stilo() {
        return this._stilo.stilo;
    }

    _toggle(id, event) {
        if (event.target !== event.currentTarget || event.target.open === this._open.has(id)) return;
        const open = new Set(this._open);
        if (event.target.open) {
            open.add(id);
            if (id.startsWith("commit:")) this.stilo.changes.loadCommit(id.slice(7));
        } else open.delete(id);
        this._open = open;
    }

    /** A node of the tree, its children rendered only while open. */
    _node(id, cls, summary, children) {
        const open = this._open.has(id);
        return html`<details class=${cls} .open=${open} @toggle=${(e) => this._toggle(id, e)}>
            <summary>${summary}</summary>
            ${open ? html`<div class="children">${children()}</div>` : ""}
        </details>`;
    }

    _openFile(path) {
        const { router } = this.stilo;
        if (isDocument(path) || isTextFile(path)) router.go({ root: router.root, doc: path });
        else window.open(this.stilo.transport.documentUrl(path), "_blank", "noopener");
    }

    async _restore(path, commit) {
        const { ui, changes } = this.stilo;
        const where = commit ? `as it was in "${commit.message}"` : "as it was at the last commit";
        const ok = await ui.confirm(`Bring back ${path} ${where}? Its changes since then are lost.`, { ok: "Restore", danger: true });
        if (!ok) return;
        try {
            await changes.restore(path, commit?.commit);
            ui.notify(`${path} is back ${where}`);
        } catch (error) {
            ui.notify(error.message, { level: "error" });
        }
    }

    _changes(items) {
        if (!items.length) return html`<p class="muted">Nothing changed.</p>`;
        return html`<ul>
            ${items.map(
                (c) => html`<li>
                    <span class="change ${c.change === "conflict" ? "conflict" : ""}">${c.change}</span>
                    <span class="path">${c.change === "deleted" ? c.path : html`<a @click=${() => this._openFile(c.path)}>${c.path}</a>`}</span>
                    ${c.change === "modified" || c.change === "deleted"
                        ? html`<a class="action" title="Bring it back as it was at the last commit" @click=${() => this._restore(c.path)}>undo</a>`
                        : ""}
                </li>`,
            )}
        </ul>`;
    }

    _commitFiles(commit) {
        const found = this.stilo.changes.commitFiles(commit.commit);
        if (found === undefined || found === "loading") return html`<p class="muted">Loading…</p>`;
        if (found.error) return html`<p class="error">${found.error}</p>`;
        return html`<ul>
            ${found.map(
                (c) => html`<li>
                    <span class="change">${c.change}</span>
                    <span class="path">${c.from ? `${c.from} → ` : ""}${c.path}</span>
                    ${c.change === "deleted"
                        ? ""
                        : html`<a class="action" title="Bring this file back as it was in this commit" @click=${() => this._restore(c.path, commit)}>restore</a>`}
                </li>`,
            )}
        </ul>`;
    }

    _commit(c, extra = "") {
        return this._node(
            `commit:${c.commit}`,
            "commit",
            html`<span title=${`Commit ${c.commit.slice(0, 10)}`}>${c.message}</span>
                <span class="muted">${c.author} · ${day(c.date)}</span>${extra}`,
            () => this._commitFiles(c),
        );
    }

    _more(group) {
        return group.more ? html`<button class="more" @click=${() => this.stilo.changes.showMore()}>Show more</button>` : "";
    }

    _tree() {
        const { status, history, fetchError } = this.stilo.changes;
        const remote = status.remote;
        return html`
            ${this._node(
                "changes",
                "group",
                html`Changes since the last commit ${status.changed.length ? html`<span class="muted">(${status.changed.length})</span>` : ""}`,
                () => this._changes(status.changed),
            )}
            ${this._node(
                "local",
                "group",
                remote ? html`Not synced <span class="muted">· your commits, not on the remote yet</span>` : html`Commits`,
                () => html`${history.local.commits.length ? "" : html`<p class="muted">None.</p>`}
                    ${history.local.commits.map((c) => this._commit(c))}${this._more(history.local)}`,
            )}
            ${remote
                ? this._node(
                      "synced",
                      "group",
                      html`On the remote${fetchError ? html` <span class="muted" title=${fetchError}>· as of the last sync</span>` : ""}`,
                      () => html`${history.synced.commits.length ? "" : html`<p class="muted">None yet: Sync sends your commits.</p>`}
                          ${history.synced.commits.map((c) =>
                              this._commit(c, c.here ? "" : html` <span class="tag" title="On the remote, not here yet: Sync gets it">not here yet</span>`),
                          )}${this._more(history.synced)}`,
                  )
                : html`<p class="muted">No remote to sync with. Set one with <code>stilo remote set &lt;url&gt;</code>.</p>`}
        `;
    }

    render() {
        const stilo = this.stilo;
        if (!stilo) return "";
        const { changes, document: doc, commands } = stilo;
        const stopped = !!changes.busy || !!changes.status?.merging || !changes.status;
        return html`
            <div class="pane-header">
                <span>History</span><span class="spacer"></span>
                <button class="icon-button" aria-label="Close" title="Close" @click=${() => stilo.ui.openPane(null)}>${closeIcon}</button>
            </div>
            <div class="body">
                <div class="toolbar">
                    <button title="Save the open document" ?disabled=${!doc.path || !doc.unsaved || !!doc.readOnly} @click=${() => doc.save()}>
                        ${saveIcon} Save
                    </button>
                    <button title="Commit… the changes since the last commit, with a message" ?disabled=${stopped}
                        @click=${() => commands.run("changes-commit")}>${commitIcon} Commit…</button>
                    <button title="Sync: take the remote's changes and send yours" ?disabled=${stopped || !changes.status?.remote}
                        @click=${() => commands.run("changes-sync")}>${syncIcon} Sync</button>
                </div>
                ${changes.busy ? html`<p class="muted">${changes.busy}</p>` : ""}
                ${changes.status?.merging
                    ? html`<p class="conflict">Sync in progress: ${changes.status.conflicts.length} conflicts.
                          <a @click=${() => stilo.ui.openPane("changes.conflicts")}>Conflicts…</a></p>`
                    : ""}
                ${changes.error ? html`<p class="error">${changes.error}</p>` : changes.status && changes.history ? this._tree() : html`<p class="muted">Loading…</p>`}
            </div>
        `;
    }
}
customElements.define("history-pane", HistoryPane);
