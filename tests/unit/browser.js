/* A small stand-in for the browser, so the library's scripts run in Node.
   It has only what the tests need: elements and their attributes, events,
   localStorage, matchMedia, location and DOMParser. */

/** An element that keeps attributes, like <html>. */
export class FakeElement extends EventTarget {
    constructor(tag = 'html') {
        super();
        this.tagName = tag.toUpperCase();
        /** @type {Map<string, string>} */
        this.attributeMap = new Map();
        if (this.tagName === 'TEMPLATE') {
            this.content = new FakeFragment();
        }
    }

    getAttribute(name) {
        return this.attributeMap.has(name) ? this.attributeMap.get(name) : null;
    }

    setAttribute(name, value) {
        this.attributeMap.set(name, String(value));
    }

    removeAttribute(name) {
        this.attributeMap.delete(name);
    }

    hasAttribute(name) {
        return this.attributeMap.has(name);
    }

    get attributes() {
        return [...this.attributeMap].map(([name, value]) => ({ name, value }));
    }

    get children() {
        return (this.childList ??= []);
    }

    remove() {
        if (this.parent) {
            this.parent.childList.splice(this.parent.childList.indexOf(this), 1);
            this.parent = null;
        }
    }

    /** Every element inside this one, in page order. */
    descendants() {
        return this.children.flatMap((child) => [child, ...child.descendants()]);
    }

    /* Selectors: *, a tag name or an #id. That is all the tests use. */
    querySelectorAll(selector) {
        const matches = (element) =>
            selector === '*' || (selector.startsWith('#') ? element.getAttribute('id') === selector.slice(1) : element.tagName === selector.toUpperCase());
        return this.descendants().filter(matches);
    }

    querySelector(selector) {
        return this.querySelectorAll(selector)[0] ?? null;
    }
}

/** What a <template> holds: elements, but no tag or attributes of its own. */
class FakeFragment extends FakeElement {
    constructor() {
        super('');
        this.tagName = undefined;
    }

    get attributes() {
        return undefined;
    }
}

const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", Tab: '\t', NewLine: '\n', colon: ':' };
const decode = (text) =>
    text.replace(/&(#x[\da-f]+|#\d+|\w+);/gi, (whole, code) => {
        if (code[0] === '#') {
            return String.fromCodePoint(code[1].toLowerCase() === 'x' ? parseInt(code.slice(2), 16) : Number(code.slice(1)));
        }
        return ENTITIES[code] ?? whole;
    });

/* document.importNode: a copy of the element and everything in it, as it is now. */
function copy(element) {
    const twin = new FakeElement(element.tagName.toLowerCase());
    for (const { name, value } of element.attributes) {
        twin.setAttribute(name, value);
    }
    copyChildren(element, twin);
    if (element.content) {
        copyChildren(element.content, twin.content);
    }
    return twin;
}

function copyChildren(from, to) {
    for (const child of from.children) {
        const twin = copy(child);
        twin.parent = to;
        to.children.push(twin);
    }
}

/**
 * Reads simple HTML into FakeElements: tags, attributes (quoted or not) and
 * entities in them. Text between tags is left out. Enough for test pages, not
 * a real parser: the browser tests check the real one.
 * @param {string} html
 */
function parseHtml(html) {
    const page = new FakeElement('#document');
    const open = [page];
    const VOID = new Set(['img', 'input', 'br', 'hr', 'meta', 'link', 'source', 'base', 'frame', 'embed']);
    for (const [, closing, tag, rest, selfClosing] of html.matchAll(/<(\/?)([a-z][\w:-]*)([^>]*?)(\/?)>/gi)) {
        if (closing) {
            const at = open.findLastIndex((element) => element.tagName === tag.toUpperCase());
            if (at > 0) {
                open.length = at;
            }
            continue;
        }
        const element = new FakeElement(tag);
        for (const [, name, , double, single, bare] of rest.matchAll(/([^\s=/]+)(\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g)) {
            element.setAttribute(name.toLowerCase(), decode(double ?? single ?? bare ?? ''));
        }
        const parent = open.at(-1).content ?? open.at(-1);
        element.parent = parent;
        parent.children.push(element);
        if (!selfClosing && !VOID.has(tag.toLowerCase())) {
            open.push(element);
        }
    }
    return page;
}

/** localStorage, or one that is blocked when `blocked` is true, or only for writing when it is 'writing'. */
export class FakeStorage {
    constructor() {
        this.items = new Map();
        this.blocked = false;
    }

    getItem(key) {
        if (this.blocked && this.blocked !== 'writing') {
            throw new Error('SecurityError: storage is blocked');
        }
        return this.items.has(key) ? this.items.get(key) : null;
    }

    setItem(key, value) {
        if (this.blocked) {
            throw new Error('QuotaExceededError: storage is full');
        }
        this.items.set(key, String(value));
    }
}

/**
 * Puts the fake browser on globalThis and returns its parts.
 * @param {{ origin?: string, path?: string, dark?: boolean }} [options]
 */
export function fakeBrowser({ origin = 'https://shop.example', path = '/menu/index.html', dark = false } = {}) {
    const root = new FakeElement('html');
    const document = Object.assign(new EventTarget(), {
        documentElement: root,
        baseURI: origin + path,
        querySelectorAll: () => [],
        importNode: copy
    });
    const storage = new FakeStorage();
    const media = { dark };
    Object.assign(globalThis, {
        window: globalThis,
        document,
        localStorage: storage,
        location: new URL(origin + path),
        DOMParser: class {
            parseFromString(html) {
                return parseHtml(html);
            }
        },
        matchMedia: (query) => ({
            matches: query.includes('dark') ? media.dark : false,
            addEventListener() {}
        })
    });
    return { root, document, storage, media };
}

/**
 * Replaces fetch with one that answers from a list, and records each address.
 * An answer is a Response, an Error to throw, or a function that gets the
 * address and options and returns either.
 * @param {(address: string, options: any) => any} answer
 */
export function fakeFetch(answer) {
    const asked = [];
    globalThis.fetch = async (address, options = {}) => {
        asked.push(String(address));
        const result = await answer(String(address), options);
        if (result instanceof Error) {
            throw result;
        }
        return result;
    };
    return asked;
}

/** A fetch that never answers until its signal stops it, like a server that hangs. */
export function hangingFetch() {
    globalThis.fetch = (address, { signal } = {}) =>
        new Promise((_, reject) => {
            signal?.addEventListener('abort', () => reject(signal.reason));
        });
}
