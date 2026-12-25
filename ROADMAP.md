# Roadmap

What's built, what's next, and in what order. Updated 24 December 2026, after 0.5.0.

The order is simple: finish and refine the parts there are, then add more parts, then give them more looks. A variant of a part that isn't solid yet only copies its problems. Each step ends in a small release, so the site and the CDN links keep working. Version numbers below are the plan, not a promise.

## Where it stands (0.5.0)

| Area | What's there |
|---|---|
| Layout | `dp-stack`, `dp-cluster`, `dp-split`, `dp-grid`, cards with a head row, and tiles |
| Actions | Buttons, button groups and toggles, close button |
| Forms | Fields, choices, switch, input groups, one-time code, show password, character count, form messages |
| Navigation | Four nav bars, breadcrumb, sidebar with a rail, dropdown menu |
| Overlays | Dialog, side dialog, sheet, toast, the settings panel |
| Feedback | Badge, spinner, progress, loading placeholders |
| Content | Accordion, list, data table with sorting, gallery, hero, 3D object |
| Looks | Basic and Rendered; Fig, Orchard and Harbor in light and dark |
| Tools | npm with types, editor help, CDN with hashes, a tested Vite example |

## 0.5.0: finish what's started (released)

- **Card head row and list row action**, so the examples need no inline styles.
- **Sidebar**, with a rail, a collapsed version, an end side and a sticky version.
- **Dropdown menu**, by keyboard, with checkbox and radio choices.
- **Data tables.** Numbers line up under their headers, a table can fit its content or fill its space, row and column spacing are set apart, with stripes, hover, a sticky header, sorting and a stacked layout for narrow boxes.

## 0.6.0: refine the parts there are, then the rest of the everyday parts

First the refinements that didn't fit in 0.5.0, then the new parts.

### Refine the parts there are

- **Tiles.** A tall tile next to two or three short ones, with no card stretched to fill a gap. The order on the page stays the reading order; tighter packing is something you ask for. An honest gap beats a stretched card.
- **Cards.** Clear places for a head, body, foot and picture. Size, shape, surface and depth are set separately. A plain card inside a deep card gets readable text again.
- **Buttons.** As wide as the text or as wide as the space, and icons that line up.
- **Fields.** One structure for the label, input, hint and error, so every later field look works with every field.
- **Contrast.** Text and numbers stay readable on every surface: raised, sunken, deep, spark and glass, light and dark, measured on what the browser really draws.
- **Focus.** A focused control never sits under the panel button or the nav. `dp.hide()` puts focus in the right place for list items and table rows.
- **Toasts.** A choice in the panel for messages that close by themselves.

### Depth levels

One scale for how far a surface sits from the page: sunken, flat, raised, floating. It covers surface tone, edge and shadow, with one light from the upper left. It is separate from the stacking order, which has its own names since 0.4.0. How it's written in HTML is still to decide (see below).

### Docs

- Every part page has the same sections: quick reference, examples, versions, sizes, states, keyboard, JavaScript, restyling.
- A preview you can resize with the mouse or the keyboard, showing its real size.
- Pages grouped by what you want to do, and one JavaScript reference.
- Search that also finds classes, attributes and `--dp-*` names.

### The rest of the everyday parts

- **Navigation:** tabs, pagination, steps, a menu inside a menu that stays open while the pointer moves to it
- **Overlays:** tooltip, popover, drawer, action sheet, all sharing one way to place and close themselves
- **Feedback:** alert, banner, empty and error states, progress ring and meter
- **Content:** chips, avatars and avatar stacks, list group, timeline, description list
- **Forms:** search, slider, rating, date and time, file upload that shows the progress you give it, and more field looks (filled, underline, recessed, raised, pill)
- **Cards:** selectable, metric, product, profile, ticket, pricing
- **Utilities:** an optional file with spacing, sizing, flex, grid, type, color and border classes. Pages that don't load it pay nothing.

## 0.7.0: shape, light and motion

This is what should make a page recognizable as Depth UI.

- **Cutouts.** A card whose edge wraps around a round control sitting in its corner, such as the check on a card you can select. Move the control inward and the cut turns from a corner into an edge and then into a full opening. It's a shape any card can use, not one special card. It stays a real checkbox, the text moves out of its way, and browsers without the shape get a normal corner.
- **Corners.** Notch, bevel, scoop and ticket shapes. The inner radius follows the outer one, so nested corners look right.
- **Glass.** Thinner and clearer, with a bright edge like a drop of water and a highlight that answers the pointer. Built on the lens that's already in Rendered. Text on it always stays readable.
- **Materials.** A few finishes done well, such as brushed metal, clay and paper, before any long list.
- **Motion.** A small set to choose from: fade, slide, spring, fold, flip, and growing out of the button that was pressed. Each can be interrupted, and each has a still version.
- **Effects.** Folds and hills, grain, glow and reveal, drawn in the browser in the theme's colors.

## 0.8.0: themes, a builder and whole pages

- **Themes from one color,** light and dark, that check their own contrast. More font pairs, each font credited to its source.
- **Looks.** Presets that change type, shape, surface and motion, not only the color. Start with four that are far apart: Swiss, neo-brutalist, soft clay and hardware. Each loads separately, and nothing is forced on a page.
- **Builder.** A docs page to mix colors, fonts, shape and depth on real parts and copy the code.
- **Starter pages** made only from public parts: sign in, checkout, settings, dashboard, store, restaurant, event, local service, portfolio. Any part can be moved, swapped or taken out.
- **Node projects.** A guide for React first, then Astro, Next.js and Svelte. Each is published only once the tests build it.
- **Names.** Old names are removed. This is the last release that can break anything.

## 1.0.0: stable

No new features. Every public name is frozen and documented, and an upgrade guide covers the changes since 0.x.

## Later

- Small charts with a data table behind each; for big charts and big data grids, a way to connect an existing library
- Searchable select, command palette, before and after slider, carousel, resizable panes
- Boards, calendars and drag to reorder, always with a way to do it by keyboard
- Color vision choices in the accessibility panel
- Python templates such as Django and Flask, then PHP once a test covers it
- An online place to save and share themes. It would be its own project; the library never needs a server.

## Still to decide

| Question | Suggestion |
|---|---|
| Depth levels: `data-dp-depth="0"` to `"5"`, or `dp-elevation-0` to `-3` classes? | The attribute, which was the plan: one name with a value, like the other settings |
| How many looks belong in the library? | Four, loaded separately. The others stay ideas until those are good |
| Are cutouts CSS only, or a small script? | CSS where the browser has it, with a normal corner everywhere else. A script only if that isn't enough |

## Rules for everything added

- **Works in any order and any layout.** Every part can be moved, resized, restyled or removed on its own.
- **Look at it, don't only test it.** Tests missed a square checkbox painted over a round cutout. Before a part is done, someone looks at it in Basic and Rendered, light and dark, at 320px and wide, with short and very long text.
- **Native first.** Real inputs, tables, dialogs and buttons, with the look on top.
- **Readable.** 4.5:1 for text, 3:1 for large text and edges that matter. Color is never the only sign.
- **Still when asked.** Every effect follows the theme's colors, stops for less motion, and shows a plain version when it can't draw.
- **Fonts:** only licenses that allow commercial use, such as the SIL Open Font License. Never "free for personal use". Each font is credited with its source.
- **Code, pictures and textures from others:** MIT, Apache 2.0, BSD or CC0 only. No GPL or non-commercial licenses.
- **Honest content.** Reviews and figures only when they're real; nothing counts up for show.

## Examples with Blender renders

After the parts are solid: whole pages for one idea each, such as a soda brand or a game style, built only from the library, with new renders.

| Object | For |
|---|---|
| Cup of black coffee, latte with a leaf, cold drinks can | Done |
| More latte art, paper cup to go | Coffee shops |
| Paper bag and gift box | Stores |
| Plate with a cover | Restaurants |
| Loaf or bun | Bakeries |
| Bottle with a plain label | Brands |
| Plant in a pot | Florists |
| Ticket | Events |
| Spray bottle and cloth | Cleaning and car care |

The render script should take one color, such as `--spark "#e86a4a"`, work out the rest in light and dark, and write the matching website theme, so the pictures and the page always agree. Backdrops to add: folds and hills, water, a night sky, a garden path.

Industry parts come with these pages: opening times that know if the place is open now, an event schedule with ticket tiers, a product card with sizes and colors, and booking steps.

## A separate project: our own fonts

Fonts made for professional websites, easy to read first. They will live in their own repo under the SIL Open Font License, so any project can use them. Not started.
