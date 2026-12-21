// Stilo's own commands, keys and menus, registered through the services as
// an extension would (S17).
//
// App commands run a function of the app. Editor commands run a command of
// the editor (`runCommand`, docs/component/api.md), the one its key runs;
// their keys are the editor's own, bound `when: "editor"` to be listed.
// Commands without `run` are listed for reference only (keys of a cell's own
// text editor).
//
import { isMac } from "../core/keys.js";
import { parentFolder } from "../core/tree.js";
import { isDocument } from "../api.js";
import { toggleTheme } from "../theme.js";
import { editorCommands } from "../editor/index.js";
import { TextFileEditor } from "../editor/text-file-editor.js";
import * as files from "./files.js";
import { closeCurrent, showNext } from "./documents.js";

/** The first answer of `checks` that is not `true`, or `true`. */
const all =
    (...checks) =>
    (stilo, context) => {
        for (const check of checks) {
            const answer = check(stilo, context);
            if (answer !== true) return answer;
        }
        return true;
    };

/** `true` if the server can do `capability` (`info`), or why not. */
const can = (capability, reason) => (stilo) => stilo.info.has(capability) || reason;
const canMove = can("move", "the server cannot move items");
const canUpload = can("upload", "the server does not take uploaded files");
const canCreateOther = can("upload", "the server creates Texl documents only");
const canFolders = can("folders", "the server cannot create or delete folders");
const canHome = can("home", "the server has no package home");
/** Deleting a folder needs `folders`, a file only `files`. */
const canDelete = (stilo, { node } = {}) => ((node ?? stilo.tree.target)?.type === "folder" ? canFolders(stilo) : true);

/** `true`, or why the open document cannot be changed. */
const documentWritable = (stilo) => stilo.document.readOnly ?? true;

/** `true`, or why a command on cells or on the source does not apply: the
 * open file is not a Texl document. */
const hasCells = (stilo) => stilo.document.kind !== "text" || "the open file is not a Texl document";

/** `true` if a document other than the one shown is open, or why not. */
const otherOpen = ({ document }) => document.list.some(({ path }) => path !== document.path) || "no other document is open";

/** `true`, or why nothing can be added to the folder a new item would go
 * in: it is read-only, or a packed package. */
const folderWritable = (stilo, { node } = {}) => {
    const reason = stilo.tree.addReason(stilo.tree.folderFor(node));
    return reason === null ? true : `the folder is read-only: ${reason}`;
};

/** `true` for a file or a packed package, which download as one file. */
const downloadable = (stilo, { node } = {}) => {
    const item = node ?? stilo.tree.target;
    return !item || item.type === "file" || item.archive === true || "a folder cannot be downloaded";
};

/** `true` for a file that is not a document. */
const otherFile = (stilo, { node } = {}) => {
    const item = node ?? stilo.tree.target;
    return !item || (item.type === "file" && !isDocument(item.path)) || "it is for files that are not documents";
};

/** `true`, or why a tree item cannot be renamed, moved or deleted. */
const itemUnlocked = (stilo, { node } = {}) => stilo.tree.lockedReason(node ?? stilo.tree.target) ?? true;

/** `true`, or why a copy of a tree item cannot be made next to it. */
const besideWritable = (stilo, { node } = {}) => {
    const item = node ?? stilo.tree.target;
    return item ? folderWritable(stilo, { node: { type: "folder", path: parentFolder(item.path) } }) : true;
};

/** A command of the editor (`editorCommands`), by its name there, which is
 * also its id; a key of a cell's own text editor is listed without `run`.
 * One that changes the document does not apply to a read-only one, and in a
 * text file only those of its editor do. */
function editorCommand({ name, label, keys, group, section, cell, changes }) {
    const checks = [...(Object.hasOwn(TextFileEditor.commands, name) ? [] : [hasCells]), ...(changes ? [documentWritable] : [])];
    return {
        id: name,
        label,
        keys,
        when: "editor",
        group,
        section,
        ...(cell ? {} : { run: (stilo) => stilo.editor.runCommand(name) }),
        enabled: all(...checks),
    };
}

/** Show the document's text, as it would be saved, instead of the editor;
 * read-only. Again: back to the editor. */
function toggleSource({ ui, editor }) {
    if (!editor.element) return;
    if (ui.source === null) return ui.setSource(editor.value);
    ui.setSource(null);
    editor.settled().then((element) => element?.focus());
}

/** A command on an item of the navigation pane (`files.js`). Without a
 * node, from the menu bar, it acts on `tree.target`. */
function treeCommand(id, label, keys, section, run, enabled) {
    return {
        id,
        label,
        keys,
        when: "tree",
        group: "Navigation pane",
        section,
        run: (stilo, { node } = {}) => run(stilo, node ?? stilo.tree.target),
        ...(enabled ? { enabled } : {}),
    };
}

/** A command of the navigation pane as a whole. */
function paneCommand(id, label, run) {
    return { id, label, group: "Navigation pane", section: "pane", run };
}

/**
 * The commands, in the order of the menu bar, with their keys (`keys`,
 * bound where `when` says, `global` by default).
 */
export const definitions = [
    { id: "save", label: "Save", keys: "Mod+S", group: "File", run: (stilo) => stilo.document.save(), enabled: documentWritable },
    {
        id: "new-document",
        label: "New document…",
        keys: "Alt+N",
        group: "File",
        run: (stilo, { node } = {}) => files.newDocument(stilo, node),
        enabled: folderWritable,
    },
    {
        id: "new-file",
        label: "New file…",
        group: "File",
        run: (stilo, { node } = {}) => files.newFile(stilo, node),
        enabled: all(canCreateOther, folderWritable),
    },
    { id: "reload", label: "Reload document", group: "File", run: (stilo) => stilo.document.reload() },
    {
        id: "close-document",
        label: "Close document",
        keys: "Alt+W",
        group: "File",
        run: closeCurrent,
        enabled: ({ document, router }) => !!(document.path || router.view) || "no document is open",
    },

    {
        id: "tree-new-folder",
        label: "New folder…",
        group: "Navigation pane",
        section: "new",
        run: (stilo, { node } = {}) => files.newFolder(stilo, node),
        enabled: all(canFolders, folderWritable),
    },
    {
        id: "tree-upload",
        label: "Upload files…",
        group: "Navigation pane",
        section: "new",
        run: (stilo, { node } = {}) => files.upload(stilo, node),
        enabled: all(canUpload, folderWritable),
    },
    treeCommand("tree-rename", "Rename", "F2", "edit", files.rename, all(canMove, itemUnlocked)),
    treeCommand("tree-duplicate", "Duplicate", "", "edit", files.duplicate, besideWritable),
    treeCommand("tree-move", "Move to…", "", "edit", files.moveTo, all(canMove, itemUnlocked)),
    treeCommand("tree-copy-link", "Copy relative path", "", "path", files.copyLink),
    treeCommand("tree-copy-home-path", "Copy package path", "", "path", files.copyHomePath, canHome),
    treeCommand("tree-download", "Download", "", "item", files.download, downloadable),
    treeCommand("tree-edit-text", "Edit as text", "", "item", files.editAsText, otherFile),
    treeCommand("tree-open-tab", "Open in a new browser tab", "", "item", files.openInTab, otherFile),
    treeCommand("tree-open-root", "Open as root", "", "item", files.openAsRoot),
    treeCommand("tree-delete", "Delete", "Delete", "delete", files.deleteItem, all(canDelete, itemUnlocked)),
    paneCommand("tree-refresh", "Refresh", (stilo) => stilo.tree.refresh()),
    {
        ...paneCommand("tree-show-other", "Show other files", (stilo) => stilo.tree.toggleShowOther()),
        checked: (stilo) => stilo.tree.showOther,
    },

    { id: "toggle-nav", label: "Toggle navigation pane", keys: "Mod+B", group: "View", run: (stilo) => stilo.ui.toggleNav() },
    { id: "open-menu", label: "Open the menu", keys: "F1", group: "View", section: "menu", run: (stilo) => stilo.ui.toggleMenu() },
    { id: "show-comments", label: "Show comments", keys: "Alt+C", group: "View", run: (stilo) => stilo.ui.togglePane("comments") },
    { id: "show-source", label: "Show source", keys: "Alt+U", group: "View", run: toggleSource, enabled: hasCells },
    { id: "next-document", label: "Next document", keys: "Alt+PageDown", group: "View", section: "documents", run: (stilo) => showNext(stilo, 1), enabled: otherOpen },
    { id: "previous-document", label: "Previous document", keys: "Alt+PageUp", group: "View", section: "documents", run: (stilo) => showNext(stilo, -1), enabled: otherOpen },
    { id: "toggle-theme", label: "Switch light / dark theme", keys: "Alt+T", group: "View", run: () => toggleTheme() },

    // The editor's commands follow, from the editor itself (`editorCommands`)
];

/** The commands that copy an item's path, on every item of the tree. */
const COPY_PATHS = ["tree-copy-link", "tree-copy-home-path"];

/**
 * The menus: command ids by group, in order. The navigation pane's menu
 * `tree/document` opens on a document, `tree/other` on any other file,
 * `tree/archive` on a packed package; `editor/cell` opens on a cell of the
 * editor (its commands run with `{line, cell}`).
 */
export const menus = {
    "tree/document": { edit: ["tree-rename", "tree-duplicate", "tree-move"], path: COPY_PATHS, delete: ["tree-delete"] },
    "tree/other": { open: ["tree-edit-text", "tree-open-tab"], edit: ["tree-rename", "tree-move", "tree-download"], path: COPY_PATHS, delete: ["tree-delete"] },
    "tree/folder": {
        new: ["new-document", "new-file", "tree-new-folder", "tree-upload"],
        place: ["tree-open-root", "tree-rename", "tree-move"],
        path: COPY_PATHS,
        delete: ["tree-delete"],
    },
    "tree/archive": {
        place: ["tree-open-root", "tree-rename", "tree-move", "tree-download"],
        path: COPY_PATHS,
        delete: ["tree-delete"],
    },
    "tree/pane": { new: ["new-document", "new-file", "tree-new-folder", "tree-upload"], view: ["tree-refresh", "tree-show-other"] },
    "editor/cell": {
        edit: ["edit", "cell-type"],
        clipboard: ["cut", "copy", "paste"],
        lines: ["insert-above", "insert-below", "delete"],
        view: ["comments"],
    },
};

/** Register Stilo's commands, keys and menus. Returns the function that
 * removes them all. */
export function activate(stilo) {
    const disposers = [];
    for (const { keys, when, ...command } of [...definitions, ...editorCommands().map(editorCommand)]) {
        disposers.push(stilo.commands.register(command));
        if (keys) disposers.push(stilo.keys.bind(keys, command.id, { when }));
    }
    // On macOS, Backspace deletes a tree item too, as in Finder
    if (isMac) disposers.push(stilo.keys.bind("Backspace", "tree-delete", { when: "tree", show: false }));
    for (const [menu, groups] of Object.entries(menus))
        for (const [group, ids] of Object.entries(groups)) for (const id of ids) disposers.push(stilo.menus.add(menu, id, { group }));
    return () => disposers.reverse().forEach((dispose) => dispose());
}
