// Names the type check can't know on its own. Only the check reads this file.

interface Window {
    /** What the page's own HTML set, kept by head.js before saved choices change it */
    depthDefaults?: Record<string, string>;
}

interface Navigator {
    /** Chrome and Edge only; the scripts check for it first */
    userAgentData?: { mobile: boolean; brands: { brand: string; version: string }[] };
    /** Not in Safari or Firefox; the scripts check for it first */
    connection?: { saveData?: boolean; effectiveType?: string };
}
