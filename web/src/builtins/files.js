// Stilo's commands on the files and folders of the navigation pane, written
// against the services only (S17). Each takes the services and a tree node:
// the item of the menu or key, or, from the menu bar, `tree.target`.

import { ARCHIVE_SUFFIX, isDocument } from "../api.js";
import { checkName, parentFolder, baseName, isIn } from "../core/tree.js";
import { relativeLink } from "../route.js";
import { archiveIcon, fileIcon, folderIcon, otherFileIcon } from "../icons.js";

const NEW_DOCUMENT = (title) => `<!--{ rich }-->\n# ${title}\n`;

const documentName = (path) => baseName(path).replace(/\.texl$/, "");
const archiveName = (path) => baseName(path).slice(0, -ARCHIVE_SUFFIX.length);
const join = (folder, name) => (folder ? `${folder}/${name}` : name);
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** How many documents and other files are in a tree node, at any depth. */
function countFiles(node) {
    if (node.type === "file") return isDocument(node.path) ? { documents: 1, others: 0 } : { documents: 0, others: 1 };
    return (node.children ?? []).map(countFiles).reduce((a, b) => ({ documents: a.documents + b.documents, others: a.others + b.others }), { documents: 0, others: 0 });
}

/** Put text on the clipboard. The clipboard API needs a secure page, so a server
 * reached over plain HTTP needs the old way. Returns whether it worked. */
async function copyText(text) {
    try {
        await navigator.clipboard.writeText(text);
        return true;
    } catch {
        const area = document.createElement("textarea");
        area.value = text;
        area.style.position = "fixed";
        document.body.append(area);
        area.select();
        const copied = document.execCommand("copy");
        area.remove();
        return copied;
    }
}

const askForItem = ({ ui }) => ui.notify("Choose an item in the navigation pane first");

/** Before an operation on an item that is or holds open documents: offer to
 * save their unsaved changes. Returns whether to go on. */
async function saveFirst({ document, ui }, node) {
    const unsaved = document.within(node.path).filter((doc) => doc.unsaved);
    if (!unsaved.length) return true;
    const names = unsaved.map((doc) => doc.name).join(", ");
    if (!(await ui.confirm(`Unsaved changes in ${names}. Save them first?`, { ok: "Save" }))) return false;
    return document.saveAll(unsaved);
}

/** After a move: follow the item with the open documents and the root, whose
 * old addresses are gone, and show it in the tree. */
async function afterMove({ router, document, tree }, from, to) {
    const follow = (path) => (isIn(path, from) ? to + path.slice(from.length) : path);
    const route = { root: follow(router.root), doc: follow(document.path) };
    const sameRoot = route.root === router.root;
    await document.follow(from, to);
    await router.replace(route);
    await tree.showInTree(sameRoot ? to : null);
}

/** Ask for a name in the tree, create the document with the text
 * `text(name)` gives, and open it. */
async function createDocument(stilo, folder, value, label, text) {
    const { tree, transport, router } = stilo;
    let path;
    const done = await tree.askName({
        folder,
        value,
        label,
        submit: async (typed) => {
            const { name, problem } = checkName(typed, folder, "file");
            if (problem) return problem;
            path = join(folder, `${name}.texl`);
            try {
                await transport.createFile(path, await text(name));
            } catch (error) {
                return error.status === 409 ? `${name} already exists here.` : error.message;
            }
        },
    });
    if (!done) return;
    await tree.refresh();
    await router.go({ root: router.root, doc: path });
}

/** Create a document in a chosen folder (`tree.folderFor`) and open it. */
export function newDocument(stilo, node) {
    return createDocument(stilo, stilo.tree.folderFor(node), "untitled", "Name of the new document", (title) => NEW_DOCUMENT(title));
}

/** Create a text file in a chosen folder, under the whole name typed,
 * extension included, and open it. One ending in `.texl` is a document, the
 * same as `newDocument` makes; any other starts empty. */
export async function newFile(stilo, node) {
    const { tree, transport, router, ui } = stilo;
    const folder = tree.folderFor(node);
    let path;
    const done = await tree.askName({
        folder,
        value: "untitled.txt",
        label: "Name of the new file, with its extension",
        icon: otherFileIcon,
        submit: async (typed) => {
            if (typed.endsWith(ARCHIVE_SUFFIX)) return "A packed package cannot be made here.";
            const isDoc = isDocument(typed);
            const { name, problem } = checkName(typed, folder, isDoc ? "file" : "other");
            if (problem) return problem;
            path = join(folder, typed);
            try {
                await transport.createFile(path, isDoc ? NEW_DOCUMENT(name) : "");
            } catch (error) {
                return error.status === 409 ? `${typed} already exists here.` : error.message;
            }
        },
    });
    if (!done) return;
    await tree.refresh();
    await router.go({ root: router.root, doc: path });
    if (!tree.showOther && !isDocument(path)) ui.notify(`Created ${baseName(path)}; other files are hidden`);
}

/** Create a copy of a document, next to it, and open it. */
export async function duplicate(stilo, node) {
    if (!node) return askForItem(stilo);
    if (node.type === "folder" || !isDocument(node.path)) return stilo.ui.notify("Duplicate works on documents only");
    if (!(await saveFirst(stilo, node))) return;
    const name = documentName(node.path);
    const text = async () => (await stilo.transport.readFile(node.path)).text;
    await createDocument(stilo, parentFolder(node.path), `${name} copy`, `Name of the copy of ${name}`, text);
}

/** Create a folder in a chosen place, and make it the current item. */
export async function newFolder(stilo, node) {
    const { tree, transport } = stilo;
    const folder = tree.folderFor(node);
    let path;
    const done = await tree.askName({
        folder,
        value: "New folder",
        label: "Name of the new folder",
        icon: folderIcon,
        submit: async (typed) => {
            const { name, problem } = checkName(typed, folder, "folder");
            if (problem) return problem;
            path = join(folder, name);
            try {
                await transport.createFolder(path);
            } catch (error) {
                return error.status === 409 ? `${name} already exists here.` : error.message;
            }
        },
    });
    if (done) await tree.showInTree(path);
}

/** Choose files with the browser's dialog and add them to a folder. A file
 * whose name is taken or cannot be used is left out, and the status says so. */
export function upload(stilo, node) {
    const folder = stilo.tree.folderFor(node);
    const input = document.createElement("input");
    input.type = "file";
    input.multiple = true;
    input.addEventListener("change", () => uploadFiles(stilo, folder, [...input.files]));
    input.click();
}

/** Add files to a folder; what cannot be added is reported in the status. */
export async function uploadFiles({ tree, transport, ui }, folder, files) {
    if (!files.length) return;
    const done = [];
    const skipped = [];
    ui.notify("Uploading…");
    for (const file of files) {
        const { problem } = checkName(file.name, folder, isDocument(file.name) ? "file" : "other");
        if (problem) {
            skipped.push(`${file.name} (${problem.replace(/\.$/, "").toLowerCase()})`);
            continue;
        }
        const path = join(folder, file.name);
        try {
            await transport.uploadFile(path, file);
            done.push(path);
        } catch (error) {
            skipped.push(`${file.name} (${error.status === 409 ? "already exists" : error.message})`);
        }
    }
    await tree.showInTree(done.length === 1 ? done[0] : null);
    const hidden = !tree.showOther && done.some((path) => !isDocument(path)) ? "; other files are hidden" : "";
    const uploaded = done.length ? `Uploaded ${plural(done.length, "file")} to /${folder}${hidden}` : "Nothing uploaded";
    ui.notify(skipped.length ? `${uploaded}. Not uploaded: ${skipped.join(", ")}` : uploaded);
}

/** Rename a file or a folder, in its row of the tree. */
export async function rename(stilo, node) {
    if (!node) return askForItem(stilo);
    if (!(await saveFirst(stilo, node))) return;
    const { tree, transport, ui } = stilo;
    const isFile = node.type === "file" || node.archive === true;
    const type = node.archive ? "archive" : isFile && !isDocument(node.path) ? "other" : node.type;
    const folder = parentFolder(node.path);
    const old = type === "file" ? documentName(node.path) : type === "archive" ? archiveName(node.path) : baseName(node.path);
    const suffix = { file: ".texl", archive: ARCHIVE_SUFFIX }[type] ?? "";
    let to;
    const done = await tree.askName({
        folder,
        replaces: node.path,
        value: old,
        label: `New name of ${old}`,
        icon: { file: fileIcon, other: otherFileIcon, folder: folderIcon, archive: archiveIcon }[type],
        submit: async (typed) => {
            const { name, problem } = checkName(typed, folder, type);
            if (problem) return problem;
            if (name === old) return false;
            const what = isFile ? "it" : "the files in it";
            if (!(await ui.confirm(`Links from other documents to ${what} will stop working. Rename ${old} to ${name}?`, { ok: "Rename" }))) return false;
            to = join(folder, name + suffix);
            try {
                await transport.moveItem(node.path, to);
            } catch (error) {
                return error.status === 409 ? `${name} already exists here.` : error.message;
            }
        },
    });
    if (done) await afterMove(stilo, node.path, to);
}

/** Open the Move to… dialog for a file or a folder; the folder chosen there
 * receives it. */
export async function moveTo(stilo, node) {
    if (!node) return askForItem(stilo);
    if (!(await saveFirst(stilo, node))) return;
    const { tree, transport, ui } = stilo;
    let busy = false;
    const choose = async (folder) => {
        if (busy) return;
        busy = true;
        const to = join(folder, baseName(node.path));
        try {
            await transport.moveItem(node.path, to);
        } catch (error) {
            busy = false;
            return tree.failMove(error.status === 409 ? `${documentName(to)} already exists in that folder.` : error.message);
        }
        tree.endMove();
        await afterMove(stilo, node.path, to);
        ui.notify(`Moved to /${folder}`);
    };
    try {
        tree.startMove({ node, tree: await transport.readTree(""), choose });
    } catch (error) {
        ui.notify(error.message);
    }
}

/** Move a file, or a folder with everything in it, to the trash. */
export async function deleteItem(stilo, node) {
    if (!node) return askForItem(stilo);
    const { document, tree, transport, ui } = stilo;
    // A packed package goes as the one file it is
    const isFile = node.type === "file" || node.archive === true;
    const name = isFile && isDocument(node.path) ? documentName(node.path) : baseName(node.path);
    let question = node.archive
        ? `Delete the packed package ${name}? It goes to the .trash folder.`
        : `Delete ${name}? It goes to the .trash folder.`;
    if (!isFile) {
        const { documents, others } = countFiles(node);
        const contents = [documents && plural(documents, "document"), others && plural(others, "other file")].filter(Boolean);
        question = contents.length
            ? `Delete the folder ${name} and everything in it (${contents.join(", ")})? It goes to the .trash folder.`
            : `Delete the empty folder ${name}?`;
    }
    const lost = document.within(node.path).some((doc) => doc.unsaved) ? " Unsaved changes will be lost." : "";
    if (!(await ui.confirm(question + lost, { ok: "Delete", danger: true }))) return;
    try {
        await (isFile ? transport.deleteFile(node.path) : transport.deleteFolder(node.path));
    } catch (error) {
        return ui.notify(`Not deleted: ${error.message}`);
    }
    await document.drop(document.within(node.path));
    await tree.refresh();
    ui.notify(`Deleted ${name}`);
}

/** Copy `path` and say so. */
async function copyPath({ ui }, path) {
    ui.notify((await copyText(path)) ? `Path copied: ${path}` : `Could not copy the path: ${path}`);
}

/** Copy an item's path relative to the open document (from the server root
 * without one): what `texl.import`, or a Markdown link or image, there
 * needs. A folder or packed package imports as its index (S25). */
export async function copyLink(stilo, node) {
    if (!node) return askForItem(stilo);
    await copyPath(stilo, relativeLink(stilo.document.path, node.path));
}

/** Copy an item's path from the package home of the open document, `~/…`
 * (S10; without an open document, from the item's own home), the import
 * path that stays right wherever the document moves in its package. The
 * server says where the home is, by its `~` rule. An item outside that
 * home has no such path. */
export async function copyHomePath(stilo, node) {
    const { document, transport, ui } = stilo;
    if (!node) return askForItem(stilo);
    const home = await transport.homeOf(parentFolder(document.path ?? node.path));
    if (home === null) return ui.notify("Could not find the package home");
    if (home && !isIn(node.path, home))
        return ui.notify(`${node.name ?? baseName(node.path)} is outside the package of the open document: copy its relative path instead`);
    const rest = home ? node.path.slice(home.length + 1) : node.path;
    await copyPath(stilo, `~/${rest.split("/").map(encodeURIComponent).join("/")}`);
}

/** Download a file, or a packed package as the one file it is, by its
 * public URL with `?download` (S25): the server sends the file itself, as
 * an attachment, where a read of a packed package leads to its index. */
export function download({ transport, ui }, node) {
    if (!node) return askForItem({ ui });
    if (node.type === "folder" && !node.archive) return ui.notify("Download works on files and packed packages");
    const link = document.createElement("a");
    link.href = `${transport.documentUrl(node.path)}?download`;
    link.download = node.name;
    link.rel = "noopener";
    document.body.append(link);
    link.click();
    link.remove();
}

/** Open a file in the text editor, whatever its name says it is; one that
 * is not text is refused there. */
export function editAsText(stilo, node) {
    if (!node) return askForItem(stilo);
    return stilo.router.go({ root: stilo.router.root, doc: node.path });
}

/** Open a file by its public URL in a new browser tab, as the browser shows
 * it. */
export function openInTab(stilo, node) {
    if (!node) return askForItem(stilo);
    window.open(stilo.transport.documentUrl(node.path), "_blank", "noopener");
}

/** Make a folder, or the folder of a file, the navigation root. */
export function openAsRoot(stilo, node) {
    if (!node) return askForItem(stilo);
    return stilo.router.go({ root: node.type === "folder" ? node.path : parentFolder(node.path), doc: stilo.document.path });
}
