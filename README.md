# Depth UI

Website parts that come in two versions from the same HTML.

- **Basic** is flat and light: strong type, clear layout, plain color. Good for a small site that has to be fast and easy to keep up.
- **Rendered** adds depth: glass, cards that tilt, color that flows behind the page and 3D objects made in Blender.

You switch between them with one word. Nothing in your page has to be rewritten, and a browser that can't show the effects gets Basic by itself.

It is plain CSS and small JavaScript files. There is nothing to install and nothing to build.

## What it does, and what you add

| Depth UI gives you | You add |
|---|---|
| The look of every part, in light and dark | Your text, pictures and prices |
| All the states: hover, focus, loading, empty, error, sent | Where the content comes from |
| Small behavior: the phone menu, messages next to a field, switching states, saved colors | What your service does: sending orders, bookings, payments, accounts |

It is a styling library. A form looks right and checks that fields are filled in, but it is your own code or service that receives it.

## Add it to a website

There are two ways. Both give you the same files.

| Way | Good for |
|---|---|
| **Link to it** from a CDN | Trying it out, and small sites. Nothing to copy |
| **Download** the zip into your site | Sites that must work without other servers, or that you want to keep exactly as they are |

### Link to it

[jsDelivr](https://www.jsdelivr.com) serves the files straight from this repo. Put the version after `@`:

```html
<script src="https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.1/dist/js/head.js"></script>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.1/dist/depth-ui.css">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.1/dist/depth-ui-rendered.css">
<script type="module" src="https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.1/dist/js/auto.js"></script>
```

`@0.1` takes the newest 0.1 release, so you get fixes but nothing that could break your page. `@0.1.0` stays on exactly that release.

### Download it


1. Copy the `dist` folder into your site and call it `depth-ui`. From a release, unzip it there instead.
2. Put this in your page:

```html
<!DOCTYPE html>
<html lang="en" data-dp-theme="fig" data-dp-version="rendered">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>My site</title>
    <script src="depth-ui/js/head.js"></script>
    <link rel="stylesheet" href="depth-ui/depth-ui.css">
    <link rel="stylesheet" href="depth-ui/depth-ui-rendered.css">
    <link rel="stylesheet" href="my-site.css">
</head>
<body>
    <main class="dp-wrap">
        <section class="dp-hero">
            <div class="dp-hero__copy">
                <h1 class="dp-hero__title">Sample title</h1>
                <p class="dp-hero__text">A sentence about the place.</p>
                <div class="dp-actions"><a class="dp-button" href="#">Main action</a></div>
            </div>
        </section>
    </main>
    <script type="module" src="depth-ui/js/auto.js"></script>
</body>
</html>
```

3. Open it through a web server, not by double-clicking the file: browsers don't load script modules from a plain file. Any simple server works, such as `python -m http.server`.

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
    --dp-spark: #e86a4a;
    --dp-radius-l: 0.5rem;
}
```

The library sits in CSS layers, and anything outside a layer beats it. That also goes for a reset such as `* { margin: 0 }`, so put a reset in a layer of its own, before the library: `@layer reset { ... }`.

## The parts

Button, card, tiles, list, table, gallery, navigation, hero, form, skeletons, accessibility panel, 3D object and backdrops. Each has a page in [docs](docs/index.html) with a live preview, code to copy and every state. To see the docs, run this in the repo and open `http://localhost:8000/docs/`:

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
    import { start, load, getPart, skeletons } from './depth-ui/js/depth-ui.js';
    start();
    load(document.getElementById('menu'), {
        name: 'the menu',
        fetch: (signal) => getPart('menu.html', '#items', signal),
        skeleton: () => skeletons.list(8)
    });
</script>
```

The skeleton appears only when loading takes longer than 0.2 seconds. Screen readers hear "Loading the menu" and then that it finished. Without JavaScript the link is there instead.

## 3D objects

`assets/` holds finished pictures in every theme color. Copy the folders you want into your site, next to `depth-ui`; they are not part of `dist`.

| Folder | What is in it |
|---|---|
| `assets/objects/` | `cup`, `latte`, `can`: a still picture, and a sheet of frames that makes the object turn |
| `assets/backdrops/` | `folds`, `hills`: one wide picture to put behind a row of cards |

The [3D object page](docs/object.html) has the HTML. To make your own, see [render-kit](render-kit/README.md).

## Use a release, not a loose copy

Each release has a number, and [CHANGELOG.md](CHANGELOG.md) says what changed. Write the number down in your project, and don't edit the files inside `depth-ui`: put changes in your own stylesheet. Updating is then a matter of replacing the folder.

- `0.1.1` fixes something and is safe to take.
- `0.2.0` adds parts. Before 1.0 it may also rename something; the changelog says so.

## Work on the library

| Task | Command |
|---|---|
| Rebuild `dist` after changing `src` | `python tools/build.py` |
| Run the browser tests | `uv run --with playwright --with axe-playwright-python python tests/check.py` |
| Make the zip for a release | `python tools/build.py --zip` |

[MAP.md](MAP.md) says where everything is. [ROADMAP.md](ROADMAP.md) says what comes next.

To make a release: change the version in `package.json`, add its part to the changelog, rebuild, run the tests, commit and push to `main`. GitHub then makes the tag and the zip, and publishes the release ([release.yml](.github/workflows/release.yml)).

## Browsers

Current Chrome, Edge, Safari and Firefox. Glass that bends what is behind it shows in Chrome, Edge and Opera; the others get frosted glass. Browsers from before 2024 get the light colors of Basic.

## License

[MIT](LICENSE). The fonts have their own open license, in `dist/fonts/OFL.txt`.
