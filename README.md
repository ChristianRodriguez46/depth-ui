# Depth UI

Website parts that come in two versions from the same HTML.

- **Basic** is flat and light: strong type, clear layout, plain color. Good for a small site that has to be fast and easy to keep up.
- **Rendered** adds depth: glass, cards that tilt, color that flows behind the page and 3D objects made in Blender.

![The same sample coffee order in both versions. In Basic the cards are flat, on one plain color. In Rendered they stand off a flowing background with soft shadows, a glass edge and rounder buttons.](https://raw.githubusercontent.com/ChristianRodriguez46/depth-ui/main/assets/readme/basic-and-rendered.webp)

You switch between them with one word. Nothing in your page has to be rewritten, and a browser that can't show the effects gets Basic by itself.

It is plain CSS and small JavaScript files. You can link it from a CDN, unzip it into your site, or install it from npm. There is nothing to build.

## What it does, and what you add

| Depth UI gives you | You add |
|---|---|
| The look of every part, in light and dark | Your text, pictures and prices |
| All the states: hover, focus, loading, empty, error, sent | Where the content comes from |
| Small behavior: the phone menu, messages next to a field, switching states, saved colors | What your service does: sending orders, bookings, payments, accounts |

It is a styling library. A form looks right and checks that fields are filled in, but it is your own code or service that receives it.

## Add it to a website

Pick one of three ways: the CDN (below), the zip, or npm. They all give you the same files. This is the CDN way. It links the library from [jsDelivr](https://www.jsdelivr.com), a free CDN that serves the files straight from this repo, so there is nothing to copy:

```html
<!DOCTYPE html>
<html lang="en" data-dp-theme="fig" data-dp-version="rendered">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>My site</title>
    <script src="https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.7/dist/js/head.js"></script>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.7/dist/depth-ui.css">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.7/dist/depth-ui-rendered.css">
    <link rel="stylesheet" href="my-site.css">
</head>
<body>
    <main class="dp-wrap">
        <section class="dp-hero">
            <div class="dp-hero-copy">
                <h1 class="dp-hero-title">Sample title</h1>
                <p class="dp-hero-text">A sentence about the place.</p>
                <div class="dp-actions"><a class="dp-button" href="#">Main action</a></div>
            </div>
        </section>
    </main>
    <script type="module" src="https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.7/dist/js/auto.js"></script>
</body>
</html>
```

`auto.js` already calls `dp.start()` for you and adds the accessibility panel, so don't call `start()` again. Use `depth-ui.js` instead, and call `dp.start()` yourself, when you want options such as `{ panel: false }`, the Basic / Rendered choice in the panel or [fewer controls in it](https://christianrodriguez46.github.io/depth-ui/docs/panel.html#choose), or when you want to call the other functions. Without the panel, visitors lose the built-in way to stop the moving effects, so a site that turns it off should offer its own motion switch (`dp.settings.set({ motion: 'off' })`) or keep motion off.

The version is after `@`. `depth-ui@0.7` takes the newest release with that number, so you get fixes but nothing that could break your page. `depth-ui@0.7.1` stays on exactly that release.

**Rather keep the files on your own site?** Download the zip from the [latest release](https://github.com/ChristianRodriguez46/depth-ui/releases/latest). Make a folder named `depth-ui` in your site and unzip into it. Then replace `https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.7/dist/` with `depth-ui/` in the lines above. Your site then works without any other server. Open it through a web server, not by double-clicking the file, because browsers don't load script modules from a plain file. Any simple server works, such as `python -m http.server`.

**Using npm?** Install the package:

```sh
npm install depth-ui
```

Then import it in your code. Your bundler (Vite, webpack, Parcel and so on) picks the files up:

```js
import 'depth-ui/css';                // Basic styles
import 'depth-ui/rendered.css';       // add this line for Rendered
import * as dp from 'depth-ui';       // the functions, if you want to call them yourself
import 'depth-ui/auto';               // or: switch everything on by itself
```

With TypeScript no extra file is needed: `depth-ui/css` and `depth-ui/rendered.css` come with their own types. The exception is the old `"moduleResolution": "node"` setting (also called `node10`). There, add `declare module 'depth-ui/css';` and `declare module 'depth-ui/rendered.css';` to a `.d.ts` file.

The colors-without-flashing script, `head.js`, is a plain file that goes at the top of `head`. A link to `node_modules/depth-ui/dist/js/head.js` only works while a dev server such as `vite dev` is running, and is gone from the built site. For a build, copy the file into your public folder and link the copy, or have the build write it into the page. [Start a project](https://christianrodriguez46.github.io/depth-ui/docs/start.html) shows both with Vite. The package marks its CSS and its `auto` and `head` scripts as having side effects, so a bundler keeps them even when nothing is imported by name.

The package holds only `dist`, the same as the zip. The finished pictures in `assets/` are not in it. Take them from the CDN, for example `https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.7/assets/objects/` and `.../assets/backdrops/`, or copy the folders from this repo.

We build and test the npm package with Vite, in TypeScript ([examples/vite-ts](examples/vite-ts)) and in JavaScript (the steps on the docs' Start a project page, exactly as written there). Other bundlers and frameworks, such as React, Svelte, Next or Astro, are best effort: the same imports should work, but we do not test them there. If the npm import breaks (a type error, an error when a server imports it, or effects missing from the built site), that is a bug, so please [report it](https://github.com/ChristianRodriguez46/depth-ui/issues).

## Help in your editor

With npm, your editor shows what each function does when you hover over it, and it checks your calls. This works by itself in VS Code, WebStorm and other editors that read TypeScript types, even in plain JavaScript. In TypeScript, `dp.settings.set` and the other typed functions list the values they accept, so a typo gets a red underline.

For the styling, WebStorm and the other JetBrains editors give hover and autocomplete for the `dp-` classes, `data-dp-` attributes and `--dp-` tokens by themselves. In VS Code, add two lines to `.vscode/settings.json`. You then get autocomplete, with a short description of each name, for the classes, the attributes and the tokens:

```json
{
  "html.customData": ["./node_modules/depth-ui/dist/vscode.html-data.json"],
  "css.customData": ["./node_modules/depth-ui/dist/vscode.css-data.json"]
}
```

With the CDN or the zip there is no package, so there are no function hovers. The two data files are in the zip.

## Choose the version

| You want | Do this |
|---|---|
| Rendered | `data-dp-version="rendered"` on `<html>`, and both style files |
| Basic, with the option to switch | `data-dp-version="basic"`, and both style files |
| Basic only, as light as possible | Leave out `depth-ui-rendered.css` |

## Choose the look

Put these on `<html>`:

| Attribute | Values |
|---|---|
| `data-dp-theme` | `fig` (blush and aubergine), `orchard` (sage and deep green), `harbor` (pale and navy blue) |
| `data-dp-fonts` | `flow`, `grove`, `clear`. Leave it out to use the theme's own pair |
| `data-dp-look` | `light` or `dark`. Leave it out to follow the visitor's device |

To use your own colors, set them in your own stylesheet. Yours always win:

```css
:root {
    --dp-action: #1b4d3e;
    --dp-action-hover: #2a6b57;
    --dp-radius-l: 0.5rem;
}
```

These are the ones people reach for first:

| Token | What it changes |
|---|---|
| `--dp-action` | The color of buttons and other main actions. This is the "accent" most people mean |
| `--dp-action-hover` | The same color while the pointer is over it |
| `--dp-on-action` | The text on top of `--dp-action`. Keep it readable against it |
| `--dp-spark` | The small highlight: the current page in the menu, a focus accent, some decorations. It doesn't color buttons, apart from the nav bar's button while hovered |
| `--dp-link` | The color of text links |
| `--dp-radius-l` | How round big things like cards and the hero are |

You can also set:

- `data-dp-depth`, from `0` to `5` on any surface, sets how far it stands off the page. See [Depth levels](https://christianrodriguez46.github.io/depth-ui/docs/depth.html).
- `--dp-field-fill`, `--dp-field-line` and `--dp-field-radius` set the fill, edge and corners of form fields. See [Form](https://christianrodriguez46.github.io/depth-ui/docs/form.html#restyle).

The full list of theme tokens is in [`src/css/tokens.css`](src/css/tokens.css) and the three files in `src/css/themes/`. The [Themes page](https://christianrodriguez46.github.io/depth-ui/docs/themes.html) shows each one.

The library sits in CSS layers, and anything outside a layer beats it. That also goes for a reset such as `* { margin: 0 }`, so put a reset in a layer of its own, before the library: `@layer reset { ... }`.

## The parts

- **Lay out a page:** [Stack, cluster, split, grid](https://christianrodriguez46.github.io/depth-ui/docs/layout.html), [Tiles](https://christianrodriguez46.github.io/depth-ui/docs/tiles.html), [Hero](https://christianrodriguez46.github.io/depth-ui/docs/hero.html)
- **Show content:** [Card](https://christianrodriguez46.github.io/depth-ui/docs/card.html), [List, table, gallery](https://christianrodriguez46.github.io/depth-ui/docs/list.html), [Table](https://christianrodriguez46.github.io/depth-ui/docs/table.html), [Accordion](https://christianrodriguez46.github.io/depth-ui/docs/accordion.html), [Badge](https://christianrodriguez46.github.io/depth-ui/docs/badge.html), [Description list](https://christianrodriguez46.github.io/depth-ui/docs/description-list.html), [Timeline](https://christianrodriguez46.github.io/depth-ui/docs/timeline.html), [Avatar](https://christianrodriguez46.github.io/depth-ui/docs/avatar.html), [Chip](https://christianrodriguez46.github.io/depth-ui/docs/chip.html)
- **Let people act:** [Button](https://christianrodriguez46.github.io/depth-ui/docs/button.html), [Button group](https://christianrodriguez46.github.io/depth-ui/docs/button-group.html), [Close button](https://christianrodriguez46.github.io/depth-ui/docs/close.html), [Dropdown menu](https://christianrodriguez46.github.io/depth-ui/docs/menu.html)
- **Fill in a form:** [Form](https://christianrodriguez46.github.io/depth-ui/docs/form.html), [Field extras](https://christianrodriguez46.github.io/depth-ui/docs/fields.html), [Search](https://christianrodriguez46.github.io/depth-ui/docs/search.html)
- **Move around the site:** [Navigation](https://christianrodriguez46.github.io/depth-ui/docs/navigation.html), [Sidebar](https://christianrodriguez46.github.io/depth-ui/docs/sidebar.html), [Breadcrumb](https://christianrodriguez46.github.io/depth-ui/docs/breadcrumb.html), [Pagination](https://christianrodriguez46.github.io/depth-ui/docs/pagination.html), [Steps](https://christianrodriguez46.github.io/depth-ui/docs/steps.html), [Tabs](https://christianrodriguez46.github.io/depth-ui/docs/tabs.html)
- **Say what's happening:** [Toast](https://christianrodriguez46.github.io/depth-ui/docs/toast.html), [Progress](https://christianrodriguez46.github.io/depth-ui/docs/progress.html), [Spinner](https://christianrodriguez46.github.io/depth-ui/docs/spinner.html), [Loading](https://christianrodriguez46.github.io/depth-ui/docs/loading.html), [Alert](https://christianrodriguez46.github.io/depth-ui/docs/alert.html), [Empty and error states](https://christianrodriguez46.github.io/depth-ui/docs/states.html), [Progress ring](https://christianrodriguez46.github.io/depth-ui/docs/progress-ring.html), [Meter](https://christianrodriguez46.github.io/depth-ui/docs/meter.html)
- **Show something on top:** [Dialog](https://christianrodriguez46.github.io/depth-ui/docs/dialog.html), [Tooltip](https://christianrodriguez46.github.io/depth-ui/docs/tooltip.html), [Popover](https://christianrodriguez46.github.io/depth-ui/docs/popover.html)
- **Change the look:** [Themes](https://christianrodriguez46.github.io/depth-ui/docs/themes.html), [Words and languages](https://christianrodriguez46.github.io/depth-ui/docs/words.html), [Depth levels](https://christianrodriguez46.github.io/depth-ui/docs/depth.html), [Motion](https://christianrodriguez46.github.io/depth-ui/docs/motion.html), [3D object](https://christianrodriguez46.github.io/depth-ui/docs/object.html), [Accessibility panel](https://christianrodriguez46.github.io/depth-ui/docs/panel.html)

Each part's page in the [docs](https://christianrodriguez46.github.io/depth-ui/docs/) has a live preview, code to copy and every state. To read them from your own copy, run this in the repo and open `http://localhost:8000/docs/`:

```
python -m http.server
```

[examples/coffee-shop](examples/coffee-shop/index.html) is a whole page made from them, and the first of the examples listed in `examples/examples.json`. Open its panel (bottom right) and switch between Basic and Rendered.

## Show a skeleton while content loads

```html
<div data-dp-region id="menu">
    <div data-dp-content><a href="menu.html">Open the menu</a></div>
    <div class="dp-state" data-dp-when="error" hidden>
        <p>The menu did not load.</p>
        <button class="dp-button" type="button" data-dp-retry>Try again</button>
    </div>
</div>

<script type="module">
    import * as dp from 'https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.7/dist/js/depth-ui.js';
    dp.start();
    dp.fill(document.getElementById('menu'), {
        name: 'the menu',
        source: (signal) => dp.fetchHtml('menu.html', '#items', signal),
        skeleton: () => dp.skeletons.list(8)
    });
</script>
```

The skeleton appears only when loading takes longer than 0.2 seconds. Screen readers hear "Loading the menu" and then that it finished. Without JavaScript the link is there instead.

## The JavaScript

Import everything as `dp`. Nothing runs until you call it, so the import is also safe on a server. Named imports work too: `import { start, fill } from '...'`.

```js
import * as dp from 'https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.7/dist/js/depth-ui.js';
dp.start();
```

| Name | What it does |
|---|---|
| `dp.start(options)` | Starts everything on the page once: saved settings, the status line for screen readers, navigation, tabs, tooltips, popovers, forms with `data-dp-form`, 3D objects, the accessibility panel and Rendered. `{ panel: { versions: true } }` adds the Basic / Rendered choice to the panel. `{ panel: false }` leaves the panel out; then give visitors your own motion switch (`dp.settings.set({ motion: 'off' })`) or keep motion off. |
| `dp.refresh(part)` | Sets up content added after `start()`: navigation, tabs, menu buttons, forms with `data-dp-form`, fields, tables, `data-dp-dismiss` buttons, 3D objects and the Rendered effects. Call it once the content is on the page, as often as you like. Without `part` it does the whole page. It also stops the effects of parts you took off the page. |
| `dp.fill(element, { name, source, skeleton, render, isEmpty, count })` | Loads content into a region, with a skeleton, the empty state and the error state. |
| `dp.showState(element, state)` | Sets a region to `'loading'`, `'ready'`, `'empty'` or `'error'` by hand. |
| `dp.fetchJson(url, signal)` | Gets a JSON file, and fails clearly on a server error. |
| `dp.fetchHtml(url, selector, signal)` | Takes one part out of another page of your site. |
| `dp.skeletons.cards()`, `.list()`, `.table()`, `.form()`, `.nav()`, `.gallery()`, `.hero()` | Ready-made skeletons. |
| `dp.enhanceForm(form, { send, sent, failed })` | Checks a form's answers in the page and shows sending, sent and failed. `sent` and `failed` are text, or a function of the server's answer. A submit button with `data-dp-keep-answers`, such as Save draft, leaves the form filled in. |
| `dp.addSettingsPanel(options)` | Adds the accessibility panel, if `start()` left it out. |
| `dp.toast(message, { tone, action, timed, onClose })` | Shows a short message in a corner and reads it out. It stays until it is closed, unless you pass `timed` (`true` or milliseconds) or the `toasts` setting is `'timed'`. An error, or a toast with an `action` such as Undo, always stays. `onClose(reason)` runs once when the message is over. |
| `dp.setToastTime(time)` | Sets how long timed toasts stay: milliseconds, a function of the message, or `null` for the default of 30 seconds. |
| `dp.announce(message)` | Reads a short message out to screen readers, from inside an open modal dialog too. |
| `dp.setWords(words)` | Says everything the library says in your own words, such as another language. Call it before `start()`. [Words and languages](https://christianrodriguez46.github.io/depth-ui/docs/words.html) lists every word. |
| `dp.settings.get(name)`, `.set(choices)`, `.reset()` | Reads and changes the visitor's settings, such as theme, look, text size and motion. `toasts` is `'stay'` to keep every toast until it is closed, or `'timed'` to let them close by themselves. |
| `dp.isDark()`, `dp.prefersReducedMotion()` | Whether the page is dark now, and whether things should stay still. |
| `await dp.settled(element, { subtree })` | Waits for an element's transitions and animations to end. At once when motion is off or the tab is hidden; loops are not waited for. |
| `await dp.hide(element, { said })` | Hides an element after its leaving motion (`data-dp-leaving` while it goes). If focus was inside, it moves on: to the next one when you hide a list item, a table row or something in a grid or tiles, else to the spot where the element was. `said` is what a screen reader hears then, also when the visitor closed it with the mouse or by touch. |
| `dp.version` | The Depth UI version, such as `'0.7.1'`. |

The parts also send events you can listen for: `dp:select` on a tab's panel when it shows, `dp:dismiss` on what a dismiss button is about to hide (`preventDefault()` keeps it), `dp:close` once it or anything hidden with `dp.hide()` is gone, `dp:state` on a loading region or a sidebar when it changes, and `dp:settings` on `document` when a setting changes. A toast tells its own call through `onClose`, a dialog has the browser's `close` event, and a button's `value` is its `returnValue`. A sidebar with `data-dp-remember="main"` stays as the visitor left it.

`render` gives back elements, text, or a list of them. Text is shown as text, even when it looks like HTML, so words from a visitor stay words. For HTML you wrote yourself, give back `dp.html('<p>...</p>')`. Never wrap text or data from a server or a visitor in it. The [JavaScript reference](https://christianrodriguez46.github.io/depth-ui/docs/javascript.html) has every function with its arguments and examples.

## 3D objects

`assets/` holds finished pictures in every theme color. Copy the folders you want into your site, next to `depth-ui`; they are not part of `dist`.

| Folder | What is in it |
|---|---|
| `assets/objects/` | `cup`, `latte`, `can`: a still picture, and a sheet of frames that makes the object turn |
| `assets/backdrops/` | `folds`, `hills`: one wide picture to put behind a row of cards |

The [3D object page](https://christianrodriguez46.github.io/depth-ui/docs/object.html) has the HTML. To make your own, see [render-kit](render-kit/README.md).

## Use a release, not a loose copy

Each release has a number, and [CHANGELOG.md](CHANGELOG.md) says what changed. Write the number down in your project, and don't edit the files inside `depth-ui`: put changes in your own stylesheet. Updating is then a matter of replacing the folder.

- `0.1.1` fixes something and is safe to take.
- `0.2.0` adds parts. Before 1.0 it may also rename something; the changelog says so.

## Work on the library

| Task | Command |
|---|---|
| Rebuild `dist` after changing `src` | `npm run build` (the CSS and scripts, then the type files) |
| Run the unit tests, in Node | `npm run test:unit` |
| Run the browser tests | `uv run --with-requirements tests/requirements.txt python tests/check.py` |
| Check the npm package in a Vite project | `uv run --with-requirements tests/requirements.txt python tests/package.py` |
| Make the zip for a release | `python tools/build.py --zip` |

[MAP.md](MAP.md) says where everything is. [ROADMAP.md](ROADMAP.md) says what comes next.

How a release is made is in [CONTRIBUTING.md](CONTRIBUTING.md#releases).

## Browsers

Current Chrome, Edge, Safari and Firefox. Glass that bends what is behind it shows in Chrome, Edge and Opera; the others get frosted glass. Browsers from before May 2024 get the light colors of Basic.

## License

[MIT](LICENSE). The fonts have their own open license, in `dist/fonts/OFL.txt`.
