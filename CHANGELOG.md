# Changelog

Versions follow [semantic versioning](https://semver.org).

## Unreleased

Simpler class names. The parts of a component now use one hyphen instead of two underscores; versions keep two hyphens.

| Before | Now |
|---|---|
| `dp-card__title` | `dp-card-title` |
| `dp-nav__links` | `dp-nav-links` |
| `dp-card__media--contain` | `dp-card-media--contain` |
| `dp-button--small` | `dp-button--small` (the same) |

To update a site: replace `__` with `-` in every Depth UI class, and change `@0.1` to `@0.2` in the CDN links. Sites that keep `@0.1` keep working with the old names.

- `getPart()` reads only pages of the same site, and takes scripts, inline event handlers and `javascript:` links out of the part. An address on another site, or one that isn't text, is refused.
- Saved settings are checked when a page opens: values Depth UI doesn't know, such as a text size of 200 or a theme with a `/` in it, are ignored. `set()` ignores them too. A theme can still be one of your own, with a plain name such as `ocean`.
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
