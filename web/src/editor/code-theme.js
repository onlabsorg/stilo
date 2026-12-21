// The colours of the CodeMirror source editors: cursor, selection, Swan
// highlighting and Markdown highlighting. Each colour is a CSS custom
// property, `--texl-code-*`, so that a page sets them for its theme (Stilo's
// dark theme uses the One Dark palette, theme.css); the fallbacks here are
// for a light background.

import { EditorView } from "@codemirror/view";
import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { tags } from "@lezer/highlight";

const color = (name, fallback) => `var(--texl-code-${name}, ${fallback})`;

const CURSOR = color("cursor", "currentColor");
const SELECTION = color("selection", "#d7d4f0");

// CodeMirror's own base theme sets the cursor and the selection for a light
// and a dark editor (`&light`, `&dark`): both are overridden, at the same
// specificity.
const editorColors = {};
for (const scheme of ["&light", "&dark"]) {
    Object.assign(editorColors, {
        [`${scheme} .cm-content`]: { caretColor: CURSOR },
        [`${scheme} .cm-cursor, ${scheme} .cm-dropCursor`]: { borderLeftColor: CURSOR },
        [`${scheme} .cm-selectionBackground`]: { background: SELECTION },
        [`${scheme}.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground`]: {
            background: SELECTION,
        },
    });
}

/** The cursor, the selection and the Swan classes (see `swan.js`). */
export const codeTheme = EditorView.baseTheme({
    ...editorColors,
    ".cm-texl-tag": { backgroundColor: color("tag-bg", "rgb(124 58 237 / 0.07)") },
    ".cm-texl-delimiter": { color: color("delimiter", "#7c3aed"), fontWeight: "bold" },
    ".cm-swan-comment": { color: color("comment", "#6b7280"), fontStyle: "italic" },
    ".cm-swan-string": { color: color("string", "#a31515") },
    ".cm-swan-number": { color: color("number", "#116644") },
    ".cm-swan-atom": { color: color("atom", "#221199") },
    ".cm-swan-definition": { color: color("definition", "#0000ff") },
    ".cm-swan-property": { color: color("property", "#00509e") },
    ".cm-swan-operator": { color: color("operator", "#7c3aed") },
    ".cm-swan-bracket": { color: color("bracket", "#555") },
});

const MARKDOWN = [
    { tag: tags.heading, fontWeight: "bold", color: color("heading", "#00509e") },
    { tag: tags.emphasis, fontStyle: "italic" },
    { tag: tags.strong, fontWeight: "bold" },
    { tag: tags.strikethrough, textDecoration: "line-through" },
    { tag: tags.link, color: color("link", "#0000ff") },
    { tag: tags.url, color: color("url", "#00509e"), textDecoration: "underline" },
    { tag: tags.monospace, color: color("string", "#a31515") },
    { tag: tags.quote, color: color("comment", "#6b7280") },
    { tag: tags.comment, color: color("comment", "#6b7280"), fontStyle: "italic" },
    { tag: [tags.processingInstruction, tags.contentSeparator], color: color("mark", "#7c3aed") },
    { tag: [tags.escape, tags.character], color: color("number", "#116644") },
    { tag: tags.labelName, color: color("property", "#00509e") },
    { tag: tags.string, color: color("string", "#a31515") },
];

/** Markdown highlighting, with the same properties. */
export const markdownHighlighting = syntaxHighlighting(HighlightStyle.define(MARKDOWN));

/** The highlighting of text files, in any language, Markdown included. */
export const codeHighlighting = syntaxHighlighting(
    HighlightStyle.define([
        ...MARKDOWN,
        { tag: [tags.keyword, tags.modifier], color: color("mark", "#7c3aed") },
        { tag: [tags.number, tags.regexp], color: color("number", "#116644") },
        { tag: [tags.bool, tags.null, tags.atom, tags.self], color: color("atom", "#221199") },
        { tag: [tags.definition(tags.variableName), tags.function(tags.variableName), tags.typeName, tags.className, tags.namespace], color: color("definition", "#0000ff") },
        { tag: [tags.propertyName, tags.attributeName, tags.tagName, tags.macroName], color: color("property", "#00509e") },
        { tag: [tags.operator, tags.meta], color: color("operator", "#7c3aed") },
        { tag: tags.punctuation, color: color("bracket", "#555") },
        { tag: tags.inserted, color: color("string", "#116644") },
        { tag: tags.deleted, color: color("property", "#a31515") },
    ]),
);
