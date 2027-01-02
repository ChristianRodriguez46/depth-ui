export type RegionState = 'loading' | 'ready' | 'empty' | 'error';
/**
 * @typedef {'loading' | 'ready' | 'empty' | 'error'} RegionState
 */
/**
 * Sets the state of a region by hand. fill() does this for you.
 * Handy when you load things yourself: the region shows its content when
 * it is 'ready', and the part marked data-dp-when="empty" or "error" only in that state.
 * When this changes the state, the region sends dp:state.
 * @example dp.showState(document.querySelector('[data-dp-region]'), 'empty')
 * @param {HTMLElement} region - An element with data-dp-region.
 * @param {RegionState} state - 'loading' (the shapes show while you wait), 'ready' (the content shows), 'empty' (there was nothing to show) or 'error' (it went wrong).
 * @returns {void}
 * @throws {TypeError} When region is not an element or the state is not one of the four.
 */
export declare function showState(region: HTMLElement, state: RegionState): void;
/**
 * Fetches a JSON file and fails clearly when the server answers with an error.
 * The address is read against the address of the page (not against a <base>
 * tag), so a base tag injected into the page can't send the request elsewhere.
 * A file of this site that redirects to another site fails instead of being
 * read. A request to another site is made as you wrote it.
 * @template [T=any] What the file holds, such as a list of menu items.
 * @example const items = await dp.fetchJson('menu.json')
 * @example dp.fill(region, { source: (signal) => dp.fetchJson('menu.json', signal), render: (items) => items.map(row) })
 * @param {string} address - Where the file is, such as 'menu.json'.
 * @param {AbortSignal} [signal] - Stops the request, such as the one fill() passes in.
 * @returns {Promise<T>} The data in the file.
 * @throws {Error} The promise rejects if the server answers 404, 500 and so on, if the answer isn't JSON, or if a file of this site redirects to another site.
 */
export declare function fetchJson<T = any>(address: string, signal?: AbortSignal): Promise<T>;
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
 * - a form action that points to another site
 * - style, form and the form... attributes on buttons, popovertarget, commandfor
 *   and rel="opener", which reach the page around the part. Use classes instead.
 *
 * Text, images, links, forms, video, audio and SVG shapes are kept.
 * @example const list = await dp.fetchHtml('menu.html', '#items')
 * @example dp.fill(region, { source: (signal) => dp.fetchHtml('menu.html', '#items', signal) })
 * @param {string} url - The page, on the same site.
 * @param {string} selector - The part, as a CSS selector, such as '#items'.
 * @param {AbortSignal} [signal] - Stops the request, such as the one fill() passes in.
 * @returns {Promise<Element | null>} A copy of the part, or null when the page has none or the part is one of the removed elements.
 * @throws {Error} The promise rejects if the address is on another site, also after a redirect (this only reads your own site's pages), or the server answers with an error.
 */
export declare function fetchHtml(url: string, selector: string, signal?: AbortSignal): Promise<Element | null>;
/** @type {unique symbol} */
declare const OWN_HTML: unique symbol;
/**
 * Marks HTML you wrote yourself, so fill() puts it in as HTML. Use it only
 * for your own markup: never for text or data from a visitor or a server,
 * because the HTML runs as it is. Everything else render() gives back is
 * shown as text.
 * @example dp.fill(region, { source: async () => 'Hello', render: () => dp.html('<p>My own <b>HTML</b></p>') })
 * @param {string} markup - Your own HTML.
 * @returns {OwnHtml} Something to give back from render() or skeleton().
 * @throws {TypeError} If markup isn't a string.
 */
export declare function html(markup: string): OwnHtml;
export type OwnHtml = {
    readonly [OWN_HTML]: string;
};
export type Made = Node | string | number | (Node | string | number)[] | OwnHtml | null | undefined;
export type FillOptions<T = any> = {
    /**
     * - Gets the data, such as (signal) => dp.fetchJson('menu.json', signal). The signal stops the request when a newer fill() starts.
     */
    source: (signal: AbortSignal) => Promise<T>;
    /**
     * - What is loading, for screen readers: 'the menu'. 'this part' if left out.
     */
    name?: string;
    /**
     * - Shapes to show while waiting, such as () => dp.skeletons.list(8).
     */
    skeleton?: () => Made;
    /**
     * - Turns the data into what is shown. Text is shown as text; HTML only through dp.html('...'). Shows the data as it is if left out.
     */
    render?: (data: T) => Made;
    /**
     * - Whether there is nothing to show. Empty lists and null count as nothing if left out.
     */
    isEmpty?: (data: T) => boolean;
    /**
     * - How many items arrived, for screen readers. The length of a list if left out.
     */
    count?: (data: T) => number;
    /**
     * - Loads new content without clearing the old. See fill().
     */
    keep?: boolean;
};
/**
 * HTML you wrote yourself, marked by dp.html(). Make it only with dp.html().
 * @typedef {{ readonly [OWN_HTML]: string }} OwnHtml
 */
/**
 * What render() and skeleton() give back: an element, text, a list of them,
 * or dp.html('...') for HTML you wrote yourself. null shows nothing.
 * @typedef {Node | string | number | (Node | string | number)[] | OwnHtml | null | undefined} Made
 */
/**
 * @template [T=any] What source gives back, such as a list of menu items.
 * @typedef {object} FillOptions
 * @property {(signal: AbortSignal) => Promise<T>} source - Gets the data, such as (signal) => dp.fetchJson('menu.json', signal). The signal stops the request when a newer fill() starts.
 * @property {string} [name] - What is loading, for screen readers: 'the menu'. 'this part' if left out.
 * @property {() => Made} [skeleton] - Shapes to show while waiting, such as () => dp.skeletons.list(8).
 * @property {(data: T) => Made} [render] - Turns the data into what is shown. Text is shown as text; HTML only through dp.html('...'). Shows the data as it is if left out.
 * @property {(data: T) => boolean} [isEmpty] - Whether there is nothing to show. Empty lists and null count as nothing if left out.
 * @property {(data: T) => number} [count] - How many items arrived, for screen readers. The length of a list if left out.
 * @property {boolean} [keep] - Loads new content without clearing the old. See fill().
 */
/**
 * Loads content into a region: shows a skeleton only if the wait is long,
 * then the content, the empty state or the error state with Try again.
 * Once dp.start() has run, what it shows is set up as dp.refresh(region) does,
 * so remove buttons and sortable tables in it work.
 * A newer call on the same region cancels the older one. The region sends
 * dp:state for loading and then for how it ended; a cancelled call sends no end.
 *
 * With keep, a region that is ready or empty goes on showing what it has while
 * the new content is on its way: it is only marked busy, with no skeleton and no
 * "Loading". When the new content comes, focus goes to the element of the same
 * id, what the visitor was reading stays where it is, and it is read out only
 * when the number of items changed, which a list the server wrote doesn't have
 * on its first such load. When it fails, the old content stays, the
 * region keeps its state, and dp:state says 'error' with what was thrown. The
 * first load, and one after an error, go as without keep. The content is
 * replaced, so don't use keep around fields someone is filling in.
 * @template [T=any] What source gives back.
 * @example dp.fill(region, { name: 'the menu', source: (signal) => dp.fetchJson('menu.json', signal), skeleton: () => dp.skeletons.list(8), render: (items) => items.map((item) => item.name) })
 * @example dp.fill(region, { source: async () => 'Hello', render: () => dp.html('<p>My own <b>HTML</b></p>') })
 * @example let next; async function load() { await dp.fill(region, { source, render, keep: true }); clearTimeout(next); next = setTimeout(load, 30000); } // stays up to date
 * @param {HTMLElement} region - An element with data-dp-region.
 * @param {FillOptions<T>} options - What to load and how to show it. Only source is needed.
 * @returns {Promise<void>} Done when the content, the empty state or the error state is showing. A failed load doesn't reject: the region shows its error state, with Try again, or with keep what it had.
 * @throws {TypeError} The promise rejects if region isn't an element, an option that takes a function got something else, or keep isn't true or false.
 */
export declare function fill<T = any>(region: HTMLElement, options: FillOptions<T>): Promise<void>;
export {};
