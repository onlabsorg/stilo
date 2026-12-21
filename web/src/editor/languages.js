// The languages of text files that are not Texl documents, by file name:
// CodeMirror's own list. Each language is loaded when a file first needs it.

import { LanguageDescription } from "@codemirror/language";
import { languages } from "@codemirror/language-data";

/** Text files without a language of their own. */
const PLAIN = /\.(txt|log|csv|tsv|conf|env|rst|adoc|bib|lock)$|^(readme|license|licence|copying|authors|changelog|makefile)$/i;

/** Text that a browser shows as a picture: opened as one. */
const PICTURES = /\.svg$/i;

/**
 * The language of a file by its name (its path will do), or `null`.
 * @param {string} path
 * @returns {LanguageDescription | null}
 */
export function languageOf(path) {
    const name = path.slice(path.lastIndexOf("/") + 1);
    return LanguageDescription.matchFilename(languages, name) ?? LanguageDescription.matchFilename(languages, name.toLowerCase());
}

/** Whether a file that is not a Texl document is known by its name as a text
 * file, to be edited as text. Any other may still turn out to be one. */
export function isTextFile(path) {
    const name = path.slice(path.lastIndexOf("/") + 1);
    return !PICTURES.test(name) && (PLAIN.test(name) || languageOf(name) !== null);
}
