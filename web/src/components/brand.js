import { html, css } from "lit";

/** The style of the brand, `.brand`: Stilo's wordmark as www.onlabs.org
 * shows it. A front end's own brand takes it too. */
export const brandStyles = css`
    .brand {
        flex: none;
        display: inline-flex;
        align-items: center;
        gap: 0.375rem;
        font: 700 17px/1 var(--brand-font);
        letter-spacing: -0.01em;
        white-space: nowrap;
        color: var(--text);
    }
    .brand .mark {
        color: var(--brand);
    }
    .brand a {
        color: inherit;
        text-decoration: none;
    }
    .brand a:hover {
        text-decoration: underline;
    }
`;

/** The brand: what `topBar.setBrand` renders, or else Stilo's wordmark. */
export const renderBrand = (stilo) =>
    html`<span class="brand"
        >${stilo.topBar.brand ? stilo.topBar.brand(stilo) : html`<span><span class="mark" aria-hidden="true">¶</span>stilo</span>`}</span
    >`;
