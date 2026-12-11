// Packages in the navigation pane: a folder holding a `package.texl` (S10)
// shows with the package icon, through the `tree` service's decorations,
// as an extension's icon would.

import { packageIcon } from "../icons.js";

/** The file that makes a folder a package. */
export const MANIFEST = "package.texl";

/** Whether a tree node is a package folder: a folder, not a packed
 * package, with a `package.texl` file in it. */
export function isPackageFolder(node) {
    if (node?.type !== "folder" || node.archive) return false;
    const manifest = node.path ? `${node.path}/${MANIFEST}` : MANIFEST;
    return (node.children ?? []).some((c) => c.type === "file" && c.path === manifest);
}

export function activate(stilo) {
    stilo.tree.decorate((node) => (isPackageFolder(node) ? { icon: packageIcon, tooltip: "A package" } : null));
}
