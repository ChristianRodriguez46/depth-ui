export type RegionState = 'loading' | 'ready' | 'empty' | 'error';
/**
 * @typedef {'loading' | 'ready' | 'empty' | 'error'} RegionState
 */
/**
 * Sets the state of a region by hand. fill() does this for you.
 * @example dp.showState(region, 'empty')
 * @param {HTMLElement} region - An element with data-dp-region.
 * @param {RegionState} state
 * @returns {void}
 * @throws {TypeError} When region is not an element or the state is not one of the four.
 */
export declare function showState(region: HTMLElement, state: RegionState): void;
/**
 * Fetches a JSON file and fails clearly when the server answers with an error.
 * The address is read against the address of the page (not against a <base>
 * tag), so a base tag injected into the page cannot send the request elsewhere.
 * A request to this site that a redirect sends to another site fails instead
 * of being read. A request to another site is made as you wrote it.
 * @example dp.fetchJson('menu.json', signal)
 * @param {string} address - The file, as an address or a path.
 * @param {AbortSignal} [signal] - Stops the request, such as the one fill() passes in.
 * @returns {Promise<any>} The data in the file.
 * @throws {Error} When the server answers with an error, or a redirect of this site's file ends on another site.
 */
export declare function fetchJson(address: string, signal?: AbortSignal): Promise<any>;
/**
 * Takes one part out of another page of the site, such as the list in menu.html.
 * The same page is what visitors without JavaScript open through a link.
 *
 * Only pages of the same site are read, also when the server redirects. The
 * address is read against the address of the page, not against a <base> tag.
 *
 * The part comes without anything that could run or act outside it:
 * - scripts and inline event handlers such as onclick, also inside a <template>
 * - <base>, <meta>, <link>, <style>, <iframe>, <frame>, <object>, <embed>, <applet>,
 *   <portal>, <noscript> and <foreignObject>, which change the page, load other
 *   files or redirect. Style the part with your own stylesheet instead.
 * - the srcdoc attribute
 * - addresses (href, src, srcset, poster, xlink:href and the like) that are not
 *   http(s) or relative: javascript:, data:, vbscript: and blob: links are dropped.
 *   mailto: and tel: stay on links only.
 * - a form action or formaction that points to another site
 *
 * Text, images, links, forms, video, audio and SVG shapes are kept.
 * @example dp.fetchHtml('menu.html', '#items', signal)
 * @param {string} url - The page, on the same site.
 * @param {string} selector - The part, as a CSS selector.
 * @param {AbortSignal} [signal] - Stops the request, such as the one fill() passes in.
 * @returns {Promise<Element | null>} A copy of the part, or null when the page has none or the part is one of the removed elements.
 * @throws {Error} When the page is on another site (also after a redirect) or the server answers with an error.
 */
export declare function fetchHtml(url: string, selector: string, signal?: AbortSignal): Promise<Element | null>;
export type Made = Node | string | number | (Node | string | number)[] | {
    html: string;
} | null | undefined;
export type FillOptions = {
    /**
     * - Gets the data, such as dp.fetchJson('menu.json', signal).
     */
    source: (signal: AbortSignal) => Promise<any>;
    /**
     * - What is loading, for screen readers: 'the menu'. 'content' if left out.
     */
    name?: string;
    /**
     * - Shapes to show while waiting, such as dp.skeletons.list(8).
     */
    skeleton?: () => Made;
    /**
     * - Turns the data into what is shown. Text is shown as text; HTML only as { html: '...' }.
     */
    render?: (data: any) => Made;
    /**
     * - Whether there is nothing to show. Empty lists and null count as nothing.
     */
    isEmpty?: (data: any) => boolean;
    /**
     * - How many items arrived, for screen readers.
     */
    count?: (data: any) => number;
};
/**
 * What render() and skeleton() give back: an element, text, a list of them,
 * or { html } for HTML you wrote yourself. null shows nothing.
 * @typedef {Node | string | number | (Node | string | number)[] | { html: string } | null | undefined} Made
 */
/**
 * @typedef {object} FillOptions
 * @property {(signal: AbortSignal) => Promise<any>} source - Gets the data, such as dp.fetchJson('menu.json', signal).
 * @property {string} [name] - What is loading, for screen readers: 'the menu'. 'content' if left out.
 * @property {() => Made} [skeleton] - Shapes to show while waiting, such as dp.skeletons.list(8).
 * @property {(data: any) => Made} [render] - Turns the data into what is shown. Text is shown as text; HTML only as { html: '...' }.
 * @property {(data: any) => boolean} [isEmpty] - Whether there is nothing to show. Empty lists and null count as nothing.
 * @property {(data: any) => number} [count] - How many items arrived, for screen readers.
 */
/**
 * Loads content into a region: shows a skeleton only if the wait is long,
 * then the content, the empty state or the error state with Try again.
 * A newer call on the same region cancels the older one.
 * @example dp.fill(region, { name: 'the menu', source: (signal) => dp.fetchJson('menu.json', signal), render: (items) => items.map(row) })
 * @example dp.fill(region, { source, render: (data) => ({ html: '<p>My own <b>HTML</b></p>' }) })
 * @param {HTMLElement} region - An element with data-dp-region.
 * @param {FillOptions} options
 * @returns {Promise<void>} Rejects with a TypeError when region is not an element or source is not a function.
 */
export declare function fill(region: HTMLElement, options: FillOptions): Promise<void>;
