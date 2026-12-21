# Roadmap

First the general CSS and JavaScript, then the examples with Blender renders. Each step ends in a small release (0.2, 0.3 and so on), so the site and the CDN links keep working. Each step is designed and agreed before it is built.

## Phase 1: general use

| Step | What | Why here |
|---|---|---|
| 1. Groundwork | JSDoc on every function, a type check in the tests, one naming pattern for new files | Everything after follows it |
| 2. Themes: colors and fonts | A function that builds a theme from one color, more ready themes, new font pairs for different styles, a Fonts page that credits each font by its source | Components and effects take their colors and fonts from the theme |
| 3. More components | Tabs, accordion, dialog, toast, tooltip, badge, alert, breadcrumbs, pagination, progress, and more versions of the parts there are | The breadth of Bootstrap, with a better look |
| 4. Effects | Visuals drawn in the browser, in the theme's colors: folds and hills in WebGL, grain, glow, particles, reveal, tilt | Results like the renders, with no Python or Blender |
| 5. Builder | A page to mix and match colors and fonts, see them on real parts and copy the code | Needs steps 2 to 4 |
| 6. npm | Imports split by part, and a `.d.ts` type file made from the JSDoc for TypeScript users | Packages what is built |

## Which stacks, in which order

1. Static sites: HTML with the CDN links or the downloaded folder. This is what the library is now.
2. Node, through npm (step 6). The package is published as `depth-ui` since 0.2.0.
3. Python, such as Django and Flask templates.
4. PHP later. It stays untested, and unlisted as supported, until a GitHub Actions job covers it.

## Phase 2: examples

Whole pages for one idea each, such as a soda brand or a game style, built only from Phase 1 parts, with new Blender renders. A user copies the code to get the same result.

## A separate project: our own fonts

Fonts made for professional websites: some for looks, but the text fonts must stay easy to read. They will live in their own repo so any CSS project can use them, under the SIL Open Font License, and Depth UI will use them like any other font. Drawn in a font editor such as FontForge, or built in code with fontmake; Blender only for 3D pictures of the letters. Not started.

## Rules for everything added

- Fonts: only licenses that allow commercial use, such as the SIL Open Font License. Never "free for personal use". Each font is credited with its source.
- Code, pictures and textures from others: MIT, Apache 2.0, BSD or CC0 only. No GPL or non-commercial licenses.
- Every effect follows the theme's colors, stays still for less motion, and shows a picture when it can't draw.

The lists below are ideas for the steps above.

## Next parts (step 3)

- Bottom tab bar for phones, as a choice for the navigation
- Steps for booking and ordering, with the step in the address
- Opening times that know whether the place is open now
- Product card with choices (size, color) and a small cart
- Event schedule by day and ticket tiers
- Before and after picture with a slider

## More 3D objects (phase 2)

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

## Your own colors in the 3D pictures (step 2 and phase 2)

1. Give the render script colors directly, such as `--spark "#e86a4a" --deep "#1d3b2a"`, without editing `themes.json`.
2. One color is enough: the script works out the rest, light and dark, and checks that text on it stays readable.
3. The same values also write the theme file for the website, so pictures and page always match.

## Backdrops (step 4)

Wide pictures that sit behind a row of cards in Rendered. Folds and hills come first. Later: water, a night sky with a moon, a garden path, and a layered scene whose ridges move apart while you scroll.

## Page templates (phase 2)

Restaurant, store, brand, event, local service and portfolio.

## Files and sizes (step 6)

Separate files, the way Bootstrap does it, so a page downloads only what it uses:

| File | For |
|---|---|
| `depth-ui.css` | Every page. Basic is complete with this alone |
| `depth-ui-rendered.css` | Pages that use Rendered |
| `depth-ui.js` | The panel, loading states and form messages, joined into one file |

1. A `.min` version of each next to the readable one, and the size of both in the changelog.
2. A hash next to each CDN link, so the browser can check the file. (CDN links already work: see the README.)
3. A size limit in the tests, so a release can't grow without anyone noticing.

## For Node projects (step 6)

The scripts are already standard modules that do nothing until called, so a server can load them.

1. Publish to npm. Done in 0.2.0: `"private"` is out of `package.json` and `depth-ui` is on npm.
2. A guide and a small test project each for Astro, React, Next.js and Svelte.
3. Thin wrappers only where a framework needs them.

## Later

- Color vision choices in the accessibility panel
- Timeline, and a scroll story that moves a picture
- Reviews and figures only with real content; nothing that counts up for show
