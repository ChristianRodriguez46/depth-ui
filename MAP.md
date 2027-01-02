# Map

Where everything is.

| Looking for | Go to |
|---|---|
| The files a website uses | `dist/` (made by `tools/build.py`, never edited by hand) |
| Sizes, spacing, font pairs | `src/css/tokens.css` |
| Theme colors | `src/css/themes/` (one file for each theme) |
| The list of theme names for the scripts | `src/js/themes.js` (made by `tools/build.py` from `src/css/themes/`) |
| Text, links, page layout | `src/css/base.css` |
| A component's styles | `src/css/components/<name>.css` |
| Tiles of different sizes | `src/css/components/tiles.css`, `docs/tiles.html` |
| Chips, avatars, timeline, description list | `src/css/components/` (`chip.css`, `avatar.css`, `timeline.css`, `description-list.css`), and a page each in `docs/` (the sample avatar picture is `docs/img/sample-avatar.svg`, our own drawing) |
| Search box | `src/css/components/search.css`, `src/js/field.js`, `docs/search.html` |
| Layout classes, such as `dp-stack` and `dp-grid` | `src/css/utilities/layout.css` |
| Depth levels, `data-dp-depth` | `src/css/utilities/depth.css`, `docs/depth.html` |
| Everything Rendered adds | `src/css/rendered.css`, `src/js/rendered.js`, `src/js/effects/` |
| The names a page imports (`import * as dp`) | `src/js/depth-ui.js` |
| Skeletons and loading states | `src/css/components/skeleton.css`, `src/js/loading.js`, `src/js/skeletons.js` |
| Hiding with motion, and where focus goes after | `src/js/motion.js`, `src/js/hide-focus.js`, `src/js/last-press.js` |
| Form checks and states | `src/js/form.js` |
| A server's messages at the fields | `src/js/server-messages.js` (what `fieldErrors` gives, and the record of it) |
| Every word the library says, and `setWords()` | `src/js/words.js`, `docs/words.html` (its two lists are made by `tools/words_page.py`) |
| What the console says about a value or an option | `src/js/dev-messages.js` |
| Waiting for a press to end before the page moves | `src/js/after-press.js` |
| What belongs to a field, and tying hints and errors to its controls | `src/js/field-parts.js` (`src/js/field.js` has show password and the character count) |
| Keeping a control reached with Tab in view | `src/css/base.css` (scroll padding), `src/js/tab-focus.js` (for Firefox) |
| The sidebar's collapse button | `src/js/sidebar.js` (the rest of the sidebar is CSS) |
| Tabs | `src/css/components/tabs.css`, `src/js/tabs.js`, `docs/tabs.html`, `tests/unit/tabs.test.js` |
| Pagination and steps | `src/css/components/pagination.css` and `steps.css`, `docs/pagination.html`, `docs/steps.html` |
| Table sorting and stacking | `src/js/table.js`, `src/css/components/list.css` |
| Popovers | `src/css/components/popover.css`, `src/js/popover.js`, `docs/popover.html` |
| Tooltips | `src/css/components/tooltip.css`, `src/js/tooltip.js`, `docs/tooltip.html` |
| Dropdown menus | `src/css/components/menu.css`, `src/js/menu.js`, `docs/menu.html` |
| The surface, placing and motion of the menu and the popover | `src/css/components/popover.css` |
| Holding focus and the visitor's place while `keep` swaps a region's content | `src/js/keep-place.js` |
| The `dp:state` event | `src/js/state-event.js` |
| Setting up what `dp.fill()` puts in, without `loading.js` knowing the rest | `src/js/content-setup.js` |
| How errors and warnings name a wrong value | `src/js/describe-value.js` |
| Toasts and how long they stay | `src/js/toast.js`, `src/css/components/toast.css`, `docs/toast.html` |
| Alerts and banners; the tones they share with toasts | `src/css/components/alert.css`, `src/css/components/tone.css` (`src/js/dialog.js` closes one), `docs/alert.html` |
| Empty and error messages | `src/css/components/state.css`, `docs/states.html` |
| Progress bar and ring, meter | `src/css/components/progress.css`, `src/css/components/meter.css`, `docs/progress-ring.html`, `docs/meter.html` |
| Accessibility panel, saved choices | `src/js/panel.js`, `src/js/settings.js` (`dp.settings` is `src/js/settings-api.js`), `src/js/head.js` |
| The version number in the scripts | `src/js/version.js` (written by `tools/build.py`) |
| Fonts and their license | `src/fonts/` |
| How changes move between branches, and how a release is made | `CONTRIBUTING.md` (Branches, Releases), and `AGENTS.md` for the short version |
| Making 3D pictures in Blender | `render-kit/` (start with its README) |
| Finished 3D pictures | `assets/objects/<name>/`, `assets/backdrops/<name>/` |
| The picture in the README | `assets/readme/` |
| The front page of the website | `index.html`, and `site/` for the colors of the portfolio around it |
| The list of examples on the front page | `examples/examples.json` |
| Help pages with live examples | `docs/` |
| The docs pages by kind, for every sidebar and the docs home | `docs/pages.json` (`tools/build.py` writes the sidebars from it) |
| The JavaScript reference (`docs/javascript.html`), made from the comments in `src/js` | `tools/javascript.html` (its introduction), `tools/jsdoc.py` (reading the source), `tools/reference.py` (the page) |
| Which page the search opens for a class, attribute or setting | `tools/names.py`, with `tools/page_reader.py` to read the pages |
| The playground controls on an example | a `data-doc-play` block next to its preview, read by `docs/docs.js` |
| A whole sample site | `examples/coffee-shop/` |
| Depth UI from npm in a Vite and TypeScript project | `examples/vite-ts/` |
| Browser tests | `tests/check.py`, with its tools pinned in `tests/requirements.txt` |
| The npm package, packed and installed into `examples/vite-ts` | `tests/package.py` |
| Unit tests, in Node | `tests/unit/` (`npm run test:unit`) |
| Publishing a release | `.github/workflows/release.yml`, `tools/notes.py`, `tools/hashes.py` |
| What changed, what is next | `CHANGELOG.md`, `ROADMAP.md` |
| Ideas the parts follow from other projects | `CREDITS.md` |
| How to suggest a change, names, rules | `CONTRIBUTING.md`, `.editorconfig` |
| How to report a security problem | `SECURITY.md` |
| Updates of packages and actions | `.github/dependabot.yml` |
| Checks on every pull request | `.github/workflows/test.yml` |
| The type check of the JSDoc | `tsconfig.json`, `types/` |

How it fits together:

```
src/  --tools/build.py-->  dist/  -->  your website, docs/, examples/
render-kit/  --Blender-->  assets/  -->  your website, docs/, examples/
```
