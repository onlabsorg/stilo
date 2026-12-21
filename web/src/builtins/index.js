// Stilo's own contributions, activated on every app's services as
// extensions are (S17).

import { activate as commands } from "./commands.js";
import { activate as panels } from "./panels.js";
import { activate as goTo } from "./go-to.js";
import { activate as server } from "./server.js";
import { activate as packages } from "./packages.js";
import { activate as changes } from "./changes.js";
import { activate as desktop } from "./desktop.js";

const activated = new WeakSet();

/** Activate the built-in contributions on a `stilo` object, once. */
export function activateBuiltins(stilo) {
    if (activated.has(stilo)) return;
    activated.add(stilo);
    commands(stilo);
    panels(stilo);
    goTo(stilo);
    server(stilo);
    packages(stilo);
    changes(stilo);
    desktop(stilo);
}
