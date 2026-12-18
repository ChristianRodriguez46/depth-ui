# Roadmap

In rough order. Each group would be one release.

## Next parts

- Bottom tab bar for phones, as a choice for the navigation
- Steps for booking and ordering, with the step in the address
- Opening times that know whether the place is open now
- Product card with choices (size, color) and a small cart
- Event schedule by day and ticket tiers
- Before and after picture with a slider

## More 3D objects

| Object | For |
|---|---|
| Cup of black coffee, latte with a leaf, cold drinks can | Done |
| More latte art: a heart, a tulip | Next, for coffee shops |
| Paper cup to go | Next, for coffee shops |
| Paper bag and gift box | Stores |
| Plate with a cover | Restaurants |
| Loaf or bun | Bakeries |
| Bottle with a plain label | Brands |
| Plant in a pot | Florists |
| Ticket | Events |
| Spray bottle and cloth | Cleaning and car care |

## Your own colors in the 3D pictures

1. Give the render script colors directly, such as `--spark "#e86a4a" --deep "#1d3b2a"`, without editing `themes.json`.
2. One color is enough: the script works out the rest, light and dark, and checks that text on it stays readable.
3. The same values also write the theme file for the website, so pictures and page always match.

## Backdrops

Wide pictures that sit behind a row of cards in Rendered. Folds and hills come first. Later: water, a night sky with a moon, a garden path, and a layered scene whose ridges move apart while you scroll.

## Page templates

Restaurant, store, brand, event, local service and portfolio.

## Files and sizes

Separate files, the way Bootstrap does it, so a page downloads only what it uses:

| File | For |
|---|---|
| `depth-ui.css` | Every page. Basic is complete with this alone |
| `depth-ui-rendered.css` | Pages that use Rendered |
| `depth-ui.js` | The panel, loading states and form messages, joined into one file |

1. A `.min` version of each next to the readable one, and the size of both in the changelog.
2. A hash next to each CDN link, so the browser can check the file. (CDN links already work: see the README.)
3. A size limit in the tests, so a release can't grow without anyone noticing.

## For Node projects

The scripts are already standard modules that do nothing until called, so a server can load them.

1. Publish to npm: take `"private"` out of `package.json`.
2. A guide and a small test project each for Astro, React, Next.js and Svelte.
3. Thin wrappers only where a framework needs them.

## Later

- Color vision choices in the accessibility panel
- Timeline, and a scroll story that moves a picture
- A page where you pick colors and get a checked theme file
- Reviews and figures only with real content; nothing that counts up for show
