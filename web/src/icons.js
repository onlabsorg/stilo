// Stroke icons, 24×24, drawn with currentColor.
import { svg, html } from "lit";

const icon = (paths) => html`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${paths}</svg>`;

export const menuIcon = icon(svg`<path d="M4 7h16M4 12h16M4 17h16" />`);
export const commentsIcon = icon(svg`<path d="M5 5h14a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-8l-4 3v-3H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z" />`);
export const errorsIcon = icon(svg`<path d="M12 4 3 20h18z" /><path d="M12 10v4M12 17h.01" />`);
export const variablesIcon = icon(
    svg`<path d="M8 4C6 4 6 5.5 6 7v2c0 1.5-1 3-2 3 1 0 2 1.5 2 3v2c0 1.5 0 3 2 3M16 4c2 0 2 1.5 2 3v2c0 1.5 1 3 2 3-1 0-2 1.5-2 3v2c0 1.5 0 3-2 3" /><path d="M10 10l4 4M14 10l-4 4" />`,
);
export const folderIcon = icon(svg`<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />`);
export const fileIcon = icon(svg`<path d="M7 3h7l5 5v11a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z" /><path d="M14 3v5h5" />`);
export const otherFileIcon = icon(svg`<path d="M7 3h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z" />`);
export const uploadIcon = icon(svg`<path d="M12 16V4M7 9l5-5 5 5M5 20h14" />`);
export const chevronIcon = icon(svg`<path d="M9 6l6 6-6 6" />`);
export const backIcon = icon(svg`<path d="M15 6l-6 6 6 6" />`);
export const upIcon = icon(svg`<path d="M12 19V5M6 11l6-6 6 6" />`);
export const ellipsisIcon = icon(
    svg`<circle cx="12" cy="5" r="1.5" fill="currentColor" /><circle cx="12" cy="12" r="1.5" fill="currentColor" /><circle cx="12" cy="19" r="1.5" fill="currentColor" />`,
);
export const moreIcon = icon(
    svg`<circle cx="5" cy="12" r="1.5" fill="currentColor" /><circle cx="12" cy="12" r="1.5" fill="currentColor" /><circle cx="19" cy="12" r="1.5" fill="currentColor" />`,
);
export const newFileIcon = icon(svg`<path d="M7 3h7l5 5v11a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z" /><path d="M14 3v5h5M12 11v6M9 14h6" />`);
export const newFolderIcon = icon(
    svg`<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /><path d="M12 10.5v5M9.5 13h5" />`,
);
export const archiveIcon = icon(
    svg`<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /><path d="M13 10h2M13 13h2M13 16h2" />`,
);
export const packageIcon = icon(
    svg`<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /><path d="M12 10l3 1.5v3L12 16l-3-1.5v-3zM9 11.5l3 1.5 3-1.5M12 13v3" />`,
);
export const downloadIcon = icon(svg`<path d="M12 4v12M7 11l5 5 5-5M5 20h14" />`);
export const lockIcon = icon(svg`<rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" />`);
export const closeIcon = icon(svg`<path d="M6 6l12 12M18 6L6 18" />`);
// Versions (S33): the History and Conflicts panels, their buttons
export const historyIcon = icon(svg`<path d="M3 12a9 9 0 1 0 2.6-6.4M3 4v4.5h4.5M12 7.5V12l3 2" />`);
export const conflictsIcon = icon(svg`<path d="M6 3v12M18 9v12" /><circle cx="6" cy="18" r="3" /><circle cx="18" cy="6" r="3" /><path d="M9 18h3a6 6 0 0 0 6-6" />`);
export const saveIcon = icon(svg`<path d="M5 3h11l3 3v13a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V3z" /><path d="M8 3v5h7V3M8 21v-6h8v6" />`);
export const commitIcon = icon(svg`<circle cx="12" cy="12" r="3.5" /><path d="M3 12h5.5M15.5 12H21" />`);
export const syncIcon = icon(svg`<path d="M20 8a8 8 0 0 0-14.5-2.5M4 4v4h4M4 16a8 8 0 0 0 14.5 2.5M20 20v-4h-4" />`);
