// The core of the web app (S17): `createStilo()` builds the `stilo` object,
// the services that hold the app's state and behaviour. The views (the panes)
// show them, and Stilo's own commands and panes use them as extensions will.

import { Transport } from "../api.js";
import { Commands } from "./commands.js";
import { Keys } from "./keys.js";
import { Menus } from "./menus.js";
import { UI } from "./ui.js";
import { Panels } from "./panels.js";
import { TopBar, Status, Views } from "./registry.js";
import { Errors } from "./errors.js";
import { Comments } from "./comments.js";
import { Variables } from "./variables.js";
import { Editor } from "./editor.js";
import { Document } from "./document.js";
import { Router } from "./router.js";
import { Tree } from "./tree.js";
import { Extensions, API_VERSION } from "./extensions.js";
import { Settings } from "./settings.js";
import { Cells } from "./cells.js";
import { Info } from "./info.js";
import { Changes } from "./changes.js";

export { Service } from "./service.js";
export { stiloContext, StiloController, StiloProvider } from "./context.js";
export { Commands } from "./commands.js";
export { Keys, isMac, formatKeys, parseKeys, matchesKeys } from "./keys.js";
export { Menus } from "./menus.js";
export { UI } from "./ui.js";
export { Panels } from "./panels.js";
export { Registry, TopBar, Status, Views } from "./registry.js";
export { Errors } from "./errors.js";
export { Comments } from "./comments.js";
export { Variables, valueKind, isContainer, children, describeValue } from "./variables.js";
export { Editor } from "./editor.js";
export { Document, OpenDocument } from "./document.js";
export { Router } from "./router.js";
export { Extensions, API_VERSION, compatible } from "./extensions.js";
export { Settings } from "./settings.js";
export { Cells } from "./cells.js";
export { Info } from "./info.js";
export { Changes, CHANGES } from "./changes.js";
export { Tree, findNode, checkName, parentFolder, baseName, isIn } from "./tree.js";

/**
 * Create the services of one app.
 * @param {object} [options]
 * @param {Transport} [options.transport] - The protocol client; by default,
 *   one for the page's own server.
 */
export function createStilo({ transport = new Transport() } = {}) {
    const stilo = { apiVersion: API_VERSION, transport };
    stilo.info = new Info(stilo);
    stilo.commands = new Commands(stilo);
    stilo.keys = new Keys();
    stilo.menus = new Menus();
    stilo.ui = new UI();
    stilo.settings = new Settings();
    stilo.panels = new Panels();
    stilo.topBar = new TopBar();
    stilo.status = new Status();
    stilo.views = new Views(stilo);
    // Each of these listens to the ones before it
    stilo.editor = new Editor(stilo);
    stilo.errors = new Errors(stilo);
    stilo.variables = new Variables(stilo);
    stilo.document = new Document(stilo);
    stilo.comments = new Comments(stilo);
    stilo.router = new Router(stilo);
    stilo.tree = new Tree(stilo);
    stilo.cells = new Cells(stilo);
    stilo.extensions = new Extensions(stilo);
    stilo.changes = new Changes(stilo);
    // The editor's marks follow the document opened (created after the editor)
    stilo.document.on("open", () => stilo.editor.applyMarks());
    return stilo;
}
