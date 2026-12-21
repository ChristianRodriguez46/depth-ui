# Changelog

Versions follow [semantic versioning](https://semver.org).

## Unreleased

Security:

- `dp.fetchHtml` removes `base`, `meta`, `link`, `style`, frames, `object` and `embed` from the part it brings in. Style the part with your own stylesheet.
- Addresses in a fetched part must be http(s) or relative. `mailto:` and `tel:` stay on links. Form actions must point to your own site.
- `dp.fetchJson` and `dp.fetchHtml` read addresses against the page, not a `<base>` tag. A file of your site that redirects to another site fails.
- Skeletons and glass no longer need `unsafe-inline` in a Content Security Policy.
- The docs sample page ignores `?version`, `?theme` and `?look` values the library doesn't accept.

Fixes:

- Themed picture addresses fill every `{theme}` and `{look}`, not only the first.
- `dp.settings.set()` and `reset()` work before `dp.start()`, and do nothing on a server.
- The panel leaves out theme names that can't be saved, such as `My_Theme`, and says so in the console. Theme labels show as text.
- `dp.refresh()` stops the 3D effects of parts taken off the page, and starts them again if they come back.
- One effect failing to stop no longer blocks the others.

## 0.2.0 (2026-12-21)

Simpler class names. The parts of a component now use one hyphen instead of two underscores; versions keep two hyphens.

| Before | Now |
|---|---|
| `dp-card__title` | `dp-card-title` |
| `dp-nav__links` | `dp-nav-links` |
| `dp-card__media--contain` | `dp-card-media--contain` |
| `dp-button--small` | `dp-button--small` (the same) |

To update a site: replace `__` with `-` in every Depth UI class, and change `@0.1` to `@0.2` in the CDN links. Sites that keep `@0.1` keep working with the old names.

New names in the JavaScript, so they read clearly and don't clash with names in your own code. Import everything as `dp`; named imports still work.

```js
import * as dp from 'https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.2/dist/js/depth-ui.js';
dp.start();
```

| Before | Now |
|---|---|
| `load(region, { fetch })` | `dp.fill(region, { source })` |
| `setState(region, 'loaded')` | `dp.showState(region, 'ready')` |
| `data-dp-region="loaded"` | `data-dp-region="ready"` |
| `getJson()` | `dp.fetchJson()` |
| `getPart()` | `dp.fetchHtml()` |
| `form()` | `dp.enhanceForm()` |
| `panel()` | `dp.addSettingsPanel()` |
| `say()` | `dp.announce()` |
| `get()`, `set()`, `reset()` | `dp.settings.get()`, `dp.settings.set()`, `dp.settings.reset()` |
| `isStill()` | `dp.prefersReducedMotion()` |
| `start()`, `isDark()`, `skeletons` | the same, as `dp.start()`, `dp.isDark()`, `dp.skeletons` |

- **Text from `render` is now text.** A string that `render` gives back is shown as text, never as HTML, so words from a visitor can't run as code. For HTML you wrote yourself, give back `{ html: '<p>...</p>' }`, or elements. A plain object shows the error state, with the reason in the console.
- `fill()` and `showState()` now fail clearly on a missing element or an unknown state.
- New: `dp.refresh(part)` sets up content added after `start()`: navigation, forms with `data-dp-form`, 3D objects and Rendered effects. It is safe to call again.
- New: `<form data-dp-form>` gets the checks of `enhanceForm()` without a script of your own.
- New: `dp.version`, such as `'0.2.0'`.
- `isDark()`, `prefersReducedMotion()` and `settings.get()` give false or '' on a server instead of failing.

To update a site's scripts: rename the calls with the table above, rename `fetch:` to `source:` inside `fill()`, and look for `render` functions that give back HTML as a string: wrap it as `{ html: ... }`. CSS or tests that look for `data-dp-region="loaded"` now look for `ready`.

Safer by default:

- `dp.fetchHtml()` (was `getPart()`) reads only pages of the same site, and takes scripts, inline event handlers and `javascript:` links out of the part, also inside a `<template>`. An address on another site, or one that isn't text, is refused, and so is a page that a redirect took to another site.
- Saved settings are checked when a page opens: values Depth UI doesn't know, such as a text size of 200 or a theme with a `/` in it, are ignored. `dp.settings.set()` ignores them too. A theme can still be one of your own, with a plain name such as `ocean`.
- Each release page lists a SHA-384 hash for every file, so a CDN link to an exact version can use `integrity`. The Installation page says how.

## 0.1.1 (2026-12-18)

- A front page for the project, with the examples listed from one file.
- Code samples link the library from a CDN, so a copied sample works at once.
- Every function has JSDoc: what it does, what it takes and what it returns. Editors show it, and a type check makes sure it stays right.
- Tests run on GitHub for every pull request. CONTRIBUTING.md says how to suggest a change and the rules each one follows.
- Docs: Installation and Browser support pages, a "Restyle it" table on each component page, and previous and next links, the version, the changelog and an edit link on every page.

## 0.1.0 (2026-12-17)

First version.

- Three themes, each in light and dark: Fig, Orchard and Harbor.
- Button, card, tiles, list, table, gallery, navigation, hero, form and accessibility panel, in Basic and Rendered.
- Skeletons for every part and for whole sections, with a helper for loading, loaded, empty and error.
- Rendered: glass, card depth, a swaying 3D object with optional steam, a WebGL knot and wide backdrops.
- A render kit for Blender, with a cup of coffee, a latte with a leaf, a drinks can, and two backdrops: folds and hills.
- Docs with live examples, and a sample coffee shop.

Tested in Chrome. Safari and Firefox have not been checked yet.
