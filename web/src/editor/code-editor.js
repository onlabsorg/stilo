// The source editor: CodeMirror 6 as Stilo sets it up, in the cells edited
// as source (`TextCell`) and for text files (`<text-file-editor>`).

import { EditorView, keymap, drawSelection } from "@codemirror/view";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { codeTheme } from "./code-theme.js";

/**
 * The CodeMirror extensions of a source editor: undo history, selection
 * drawing, the theme's colours, line wrapping, the language and the keys.
 * @param {object} options
 * @param {import("@codemirror/state").Extension} [options.language] - The
 *   language, with its highlighting and keys.
 * @param {Set<string>} [options.without] - Keys of the default keymap to
 *   leave to the page.
 * @param {(update: import("@codemirror/view").ViewUpdate) => void} options.onUpdate
 */
export function codeEditor({ language = [], without = new Set(), onUpdate }) {
    return [
        history(),
        drawSelection(),
        codeTheme,
        EditorView.lineWrapping,
        language,
        keymap.of([...defaultKeymap.filter((binding) => !without.has(binding.key)), ...historyKeymap]),
        EditorView.updateListener.of(onUpdate),
    ];
}
