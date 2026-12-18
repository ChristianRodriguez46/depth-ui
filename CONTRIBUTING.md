# Contributing

Thank you for helping. This page says how to suggest a change and the rules every change follows.

## Suggesting a change

1. Fork the repo and make a branch for one change.
2. Make the change in `src/`, `docs/` or `examples/`. Never edit `dist/` by hand: it is made from `src/`.
3. Run the checks below.
4. Open a pull request that says what changed and why. The same checks run there on GitHub, and a maintainer reviews it.

For anything larger than a fix, open an issue first, so we can agree on it before you build it.

## Running the checks

You need [Node.js](https://nodejs.org) (the LTS version) and [Python](https://www.python.org) 3.9 or newer.

```sh
npm ci                     # once: installs the type checker
python tools/build.py      # makes dist/ from src/
npm run check:types        # the JavaScript matches its JSDoc
python tests/clean.py      # nothing private in the files
python -m pip install playwright axe-playwright-python
python -m playwright install chrome
python tests/check.py      # every page in Chrome
```

`python tests/check.py layout keyboard` runs only some parts: loading, pictures, forms, keyboard, fallbacks, themes and layout.

## Names

| What | Pattern | Example |
|---|---|---|
| Class | `dp-`, the component, then `-` and a part, or `--` and a version. One version per class: stack them | `dp-card`, `dp-card-title`, `dp-button--small`, `dp-button dp-button--small dp-button--plain` |
| Attribute | `data-dp-` | `data-dp-theme`, `data-dp-region` |
| Token | `--dp-` | `--dp-action`, `--dp-space-4` |
| CSS file | One for each part | `src/css/components/card.css` |
| Script | One for each job; effects in `src/js/effects/` | `src/js/loading.js`, `src/js/effects/knot.js` |
| Function | A verb or a plain name, no prefix | `load()`, `say()`, `knot()` |

Components use only tokens, never fixed colors, so a theme restyles everything.

Hyphens name the part, two hyphens name its version. Never a version of a version, like `dp-button--small--plain`.

## JavaScript

- Plain JavaScript modules, with no build step. Nothing runs on import, so a server can load the files.
- Every exported function has a JSDoc block above it: one line on what it does, then `@param` for each input and `@returns`. Add `@example` when a call isn't obvious.

```js
/**
 * Reads one setting from <html>.
 * @example get('theme') // 'orchard'
 * @param {string} name - A setting, such as 'theme' or 'look'.
 * @returns {string} Its value, or '' when nothing is set.
 */
export function get(name) { ... }
```

`npm run check:types` reads these blocks and fails when the code and the JSDoc disagree.

## What every part needs

- Light and dark, in every theme.
- Keyboard use and a visible focus ring. Screen readers hear the same as people see.
- WCAG 2.2 AA contrast.
- Reduced motion: nothing moves on its own when a visitor asks for less motion.
- A fallback: without JavaScript, WebGL or a new CSS feature the page still works.
- Its docs page, with a live example, the code and a Restyle it table.

## Commits

One change for each commit, in this form:

```
Added tabs
Revised the card's spacing on phones
Fixed the menu staying open after a choice
```

Start with Added, Revised or Fixed. Lines after the first say what changed and why.

## Fonts, pictures and code from others

Everything in Depth UI can be used in commercial websites and products, so everything added must allow that too.

| Accepted | Not accepted |
|---|---|
| Fonts under the SIL Open Font License | Fonts that are "free for personal use" |
| Code, pictures and textures under MIT, Apache 2.0, BSD or CC0 | GPL, and anything marked non-commercial |

Add a font's copyright line to `src/fonts/OFL.txt`, and credit every outside file with its source in the pull request.

## License

By contributing, you agree that your work is released under the [MIT license](LICENSE), like the rest of the library.
