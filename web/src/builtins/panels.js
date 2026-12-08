// Stilo's own panels of the right pane, registered through the `panels`
// service as an extension's would be (S17). Their buttons in the panel rail
// follow `order`, from the top: the commands first.

import { html } from "lit";
import { commandsIcon, commentsIcon, errorsIcon, variablesIcon } from "../icons.js";
import "../components/commands-pane.js";
import "../components/comments-pane.js";
import "../components/errors-pane.js";
import "../components/variables-pane.js";

export const panels = [
    { id: "commands", label: "Commands", icon: commandsIcon, order: 10, render: () => html`<commands-pane></commands-pane>` },
    { id: "errors", label: "Errors", icon: errorsIcon, order: 20, render: () => html`<errors-pane></errors-pane>` },
    { id: "comments", label: "Comments", icon: commentsIcon, order: 30, render: () => html`<comments-pane></comments-pane>` },
    { id: "variables", label: "Variables", icon: variablesIcon, order: 40, render: () => html`<variables-pane></variables-pane>` },
];

/** The errors panel's badge: how many errors, in the danger colour. */
function errorsBadge(count) {
    return count ? { text: String(count), label: count === 1 ? "1 error" : `${count} errors`, tone: "danger" } : null;
}

/** Register Stilo's panels. Returns the function that removes them. */
export function activate(stilo) {
    const disposers = panels.map((panel) => stilo.panels.register(panel));
    let count = 0;
    disposers.push(
        stilo.errors.on("change", () => {
            if (stilo.errors.count === count) return;
            count = stilo.errors.count;
            stilo.panels.setBadge("errors", errorsBadge(count));
        }),
    );
    return () => disposers.reverse().forEach((dispose) => dispose());
}
