// The commands on the open documents (the tabs of the top bar).

/** Close what is shown: a view, back to the document shown before it, or
 * the document. */
export function closeCurrent({ document, router }) {
    if (router.view) return router.go({ root: router.root, doc: document.recent });
    return document.close();
}

/** Show the open document `step` places after the one shown, around the
 * end; without one shown, the first or the last. */
export function showNext({ document, router }, step) {
    const { list } = document;
    if (!list.length) return;
    const shown = list.findIndex((doc) => doc.path === document.path);
    const next = shown < 0 ? (step > 0 ? 0 : list.length - 1) : (shown + step + list.length) % list.length;
    return router.go({ root: router.root, doc: list[next].path });
}
