/* A small stand-in for the browser, so the library's scripts run in Node.
   It has only what the tests need: <html> and its attributes, events,
   localStorage, matchMedia and location. */

/** An element that keeps attributes, like <html>. */
export class FakeElement extends EventTarget {
    constructor(tag = 'html') {
        super();
        this.tagName = tag.toUpperCase();
        /** @type {Map<string, string>} */
        this.attributeMap = new Map();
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
}

/** localStorage, or one that is blocked when `blocked` is true. */
export class FakeStorage {
    constructor() {
        this.items = new Map();
        this.blocked = false;
    }

    getItem(key) {
        if (this.blocked) {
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
    });
    const storage = new FakeStorage();
    const media = { dark };
    Object.assign(globalThis, {
        window: globalThis,
        document,
        localStorage: storage,
        location: new URL(origin + path),
        matchMedia: (query) => ({
            matches: query.includes('dark') ? media.dark : false,
            addEventListener() {},
        }),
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
    globalThis.fetch = (address, { signal } = {}) => new Promise((_, reject) => {
        signal?.addEventListener('abort', () => reject(signal.reason));
    });
}
