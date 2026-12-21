// The window of `stilo edit` (S36, S42): its commands in the File menu, only
// while the page runs in it. The window (pywebview) gives the page
// `window.pywebview.api`, the functions of `Api` in `stilo.desktop`, and
// says when with the event `pywebviewready`; it asks about unsaved changes
// itself.

const commands = [
    { id: "desktop-open-folder", label: "Open folder…", section: "open", call: "open_folder" },
    { id: "desktop-open-file", label: "Open file (.texlz)…", section: "open", call: "open_file" },
    { id: "desktop-open-in-browser", label: "Open in browser", section: "browser", call: "open_in_browser" },
    { id: "desktop-quit", label: "Quit", section: "quit", call: "quit" },
];

/** Register the window's commands once it is there. Returns the function
 * that removes them. */
export function activate(stilo) {
    const disposers = [];
    const show = () => {
        if (disposers.length || !window.pywebview?.api?.open_folder) return;
        for (const { call, ...command } of commands)
            disposers.push(stilo.commands.register({ ...command, group: "File", run: () => window.pywebview.api[call]() }));
    };
    window.addEventListener("pywebviewready", show);
    show();
    return () => {
        window.removeEventListener("pywebviewready", show);
        disposers.reverse().forEach((dispose) => dispose());
    };
}
