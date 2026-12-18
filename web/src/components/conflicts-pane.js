import { LitElement, html, css } from "lit";
import { base } from "./shared.js";
import { closeIcon } from "../icons.js";
import { StiloController } from "../core/context.js";

/**
 * Right pane: the conflicts of a sync stopped in the middle (S33), from the
 * `changes` service. For each conflicted file: each conflict with this
 * copy's lines and the remote's, to keep mine, theirs or both, or the whole
 * text to edit; a file deleted on one side, or not text, keeps one side.
 * Then Finish sync or Abort sync. Ported from Papiro 0.2.0's Conflicts panel.
 */
export class ConflictsPane extends LitElement {
    static properties = {
        _choices: { state: true },
        _editing: { state: true },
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
            p {
                line-height: 1.45;
            }
            .muted {
                color: var(--text-muted);
            }
            .file {
                border: 1px solid var(--border);
                border-radius: var(--radius);
                margin: 0.75rem 0;
                padding: 0.5rem;
            }
            .hunk {
                margin: 0.5rem 0;
            }
            .sides {
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 0.4rem;
            }
            pre {
                margin: 0;
                padding: 0.4rem;
                white-space: pre-wrap;
                overflow-wrap: anywhere;
                font-size: 0.78rem;
                background: var(--hover);
                border-radius: 4px;
                max-height: 12rem;
                overflow: auto;
            }
            pre.deleted {
                font-style: italic;
                color: var(--text-muted);
            }
            textarea {
                width: 100%;
                min-height: 10rem;
                font: 0.8rem ui-monospace, monospace;
                background: var(--surface);
                color: var(--text);
                border: 1px solid var(--border);
                border-radius: 4px;
            }
            .actions {
                display: flex;
                flex-wrap: wrap;
                gap: 0.5rem;
                margin: 0.75rem 0;
                align-items: center;
            }
            button {
                font: inherit;
                padding: 0.3rem 0.7rem;
                border: 1px solid var(--border);
                border-radius: var(--radius);
                background: var(--surface);
                color: var(--text);
                cursor: pointer;
            }
            button.primary {
                background: var(--accent);
                border-color: var(--accent);
                color: #fff;
            }
            button.chosen {
                outline: 2px solid var(--accent);
            }
            button:disabled {
                opacity: 0.5;
                cursor: default;
            }
        `,
    ];

    constructor() {
        super();
        /** path -> [choice per conflict] */
        this._choices = new Map();
        /** path -> the text being edited */
        this._editing = new Map();
        this._stilo = new StiloController(this, (stilo) => [stilo.changes]);
    }

    get stilo() {
        return this._stilo.stilo;
    }

    _set(map, path, value) {
        const next = new Map(this[map]);
        if (value === undefined) next.delete(path);
        else next.set(path, value);
        this[map] = next;
    }

    async _do(action) {
        try {
            await action();
        } catch (error) {
            this.stilo.ui.notify(error.message, { level: "error" });
        }
    }

    _resolve(body) {
        return this._do(async () => {
            await this.stilo.changes.resolve(body);
            this._set("_choices", body.path);
            this._set("_editing", body.path);
        });
    }

    _hunks(file) {
        const hunks = file.segments.filter((s) => "mine" in s);
        const chosen = this._choices.get(file.path) ?? [];
        if (this._editing.has(file.path)) {
            return html`<textarea aria-label=${`The text of ${file.path}`} .value=${this._editing.get(file.path)}
                    @input=${(e) => this._editing.set(file.path, e.target.value)}></textarea>
                <div class="actions">
                    <button class="primary" @click=${() => this._resolve({ path: file.path, content: this._editing.get(file.path) })}>Use this text</button>
                    <button @click=${() => this._set("_editing", file.path)}>Back</button>
                </div>`;
        }
        const pick = (i, choice) => {
            const next = [...chosen];
            next[i] = choice;
            this._set("_choices", file.path, next);
        };
        const mineOnly = () => file.segments.map((s) => ("text" in s ? s.text : s.mine)).join("");
        return html`${hunks.map(
                (h, i) => html`<div class="hunk">
                    <div class="muted">Conflict ${i + 1} of ${hunks.length}</div>
                    <div class="sides">
                        <div><div class="muted">Mine</div><pre>${h.mine || "(nothing)"}</pre></div>
                        <div><div class="muted">The remote's</div><pre>${h.theirs || "(nothing)"}</pre></div>
                    </div>
                    <div class="actions">
                        ${[["mine", "Keep mine"], ["theirs", "Keep the remote's"], ["both", "Keep both"]].map(
                            ([choice, label]) => html`<button class=${chosen[i] === choice ? "chosen" : ""} @click=${() => pick(i, choice)}>${label}</button>`,
                        )}
                    </div>
                </div>`,
            )}
            <div class="actions">
                <button class="primary" ?disabled=${hunks.some((_, i) => !chosen[i])}
                    @click=${() => this._resolve({ path: file.path, choices: chosen })}>Apply</button>
                <button @click=${() => this._set("_editing", file.path, mineOnly())}>Edit the text</button>
            </div>`;
    }

    _wholeFile(file) {
        const side = (text) => (text === null ? html`<pre class="deleted">deleted</pre>` : html`<pre>${text}</pre>`);
        return html`<div class="sides">
                <div><div class="muted">Mine</div>${side(file.mine)}</div>
                <div><div class="muted">The remote's</div>${side(file.theirs)}</div>
            </div>
            <div class="actions">
                <button @click=${() => this._resolve({ path: file.path, side: "mine" })}>Keep mine</button>
                <button @click=${() => this._resolve({ path: file.path, side: "theirs" })}>Keep the remote's</button>
            </div>`;
    }

    async _abort() {
        const { ui, changes } = this.stilo;
        const ok = await ui.confirm("Abort the sync? The folder goes back to before it; your commits stay.", { ok: "Abort sync", danger: true });
        if (ok) await this._do(() => changes.abort());
    }

    render() {
        const stilo = this.stilo;
        if (!stilo) return "";
        const { changes } = stilo;
        const status = changes.status;
        return html`
            <div class="pane-header">
                <span>Conflicts</span><span class="spacer"></span>
                <button class="icon-button" aria-label="Close" title="Close" @click=${() => stilo.ui.openPane(null)}>${closeIcon}</button>
            </div>
            <div class="body">
                ${!status?.merging
                    ? html`<p class="muted">No sync is in progress.</p>`
                    : html`<p>The same lines changed here and on the remote. Choose what to keep in each file, then
                              finish the sync. Files with conflicts are read-only until resolved.</p>
                          ${(changes.conflicts ?? []).map(
                              (file) => html`<div class="file">
                                  <strong>${file.path}</strong>
                                  ${file.kind === "hunks" ? this._hunks(file) : this._wholeFile(file)}
                              </div>`,
                          )}
                          ${status.conflicts.length ? "" : html`<p>All conflicts are resolved.</p>`}
                          <div class="actions">
                              <button class="primary" ?disabled=${!!changes.busy || status.conflicts.length > 0}
                                  @click=${() => this._do(async () => {
                                      await changes.finish();
                                      stilo.ui.notify("Sync finished: the merge is on the remote");
                                  })}>Finish sync</button>
                              <button ?disabled=${!!changes.busy} @click=${() => this._abort()}>Abort sync</button>
                              ${changes.busy ? html`<span class="muted">${changes.busy}</span>` : ""}
                          </div>`}
            </div>
        `;
    }
}
customElements.define("conflicts-pane", ConflictsPane);
