# Roadmap

What's built, what's next, and in what order. Updated 27 December 2026: 0.6.0 is built, and tested as a whole before its release.

The order is simple: finish and refine the parts there are, then add more parts, then give them more looks. A variant of a part that isn't solid yet only copies its problems. Each step ends in a small release, so the site and the CDN links keep working. Version numbers below are the plan, not a promise.

## The plan at a glance

```mermaid
flowchart TD
    v050["<b>0.5.0</b> · Released<br/>Sidebar, dropdown menu, data tables"]
    v060["<b>0.6.0</b> · Built, being tested<br/>Tiles, cards, depth levels, buttons, fields,<br/>contrast, focus, toasts, docs"]
    v070["<b>0.7.0</b> · Everyday parts and forms<br/>Tabs, tooltip, alert, chips, more cards,<br/>forms to copy, docs you can play with"]
    v080["<b>0.8.0</b> · Shape, light and motion<br/>Cutouts, corners, glass, materials"]
    v090["<b>0.9.0</b> · Themes and whole pages<br/>Four looks, builder, starter pages, framework guides"]
    v100["<b>1.0.0</b> · Stable<br/>Names frozen, nothing new"]
    v050 --> v060 --> v070 --> v080 --> v090 --> v100

    classDef done fill:#1f6f4a,stroke:#1f6f4a,color:#ffffff
    classDef testing fill:#8a4b00,stroke:#8a4b00,color:#ffffff
    classDef later fill:#3d4b63,stroke:#3d4b63,color:#ffffff
    class v050 done
    class v060 testing
    class v070,v080,v090,v100 later
```

Green is released, brown is built and being tested, blue-gray is still to come.

## How the library fits together

```mermaid
flowchart TD
    html["<b>Your HTML</b><br/>dp- classes, in any order"]
    basic["<b>Basic</b><br/>Flat and light. Works on its own"]
    rendered["<b>Rendered</b>, optional<br/>Adds glass, depth and 3D objects"]
    theme["<b>Theme</b>, optional<br/>Your colors, fonts and spacing"]
    script["<b>Scripts</b>, optional<br/>Menus, forms, loading, settings panel"]
    page["<b>Your page</b>"]
    html --> basic
    basic --> page
    basic --> rendered
    rendered --> page
    rendered -. "browser can't draw it" .-> basic
    theme --> basic
    script --> page

    classDef need fill:#1f5f8b,stroke:#1f5f8b,color:#ffffff
    classDef extra fill:#5b4a8a,stroke:#5b4a8a,color:#ffffff
    class html,basic,page need
    class rendered,theme,script extra
```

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

## 0.6.0: refine the parts there are

These come before any new part. They were split from the everyday parts, which are now 0.7.0, so the fixes don't wait for everything else.

| Part | State |
|---|---|
| Tiles | Done, in `development` |
| Plain card inside a deep card | Done, in `development` |
| High contrast marks, glass sidebar in Rendered | Done, in `development` |
| Cards | Done, in `development` |
| Depth levels | Done, in `development` |
| Buttons and fields | Done, in `development` |
| Contrast, focus and toasts | Done, in `development` |
| Docs | Done, in `development` |

- **Tiles (done).** A tall tile sits next to two or three short ones, and no card is stretched to fill a gap. The order on the page stays the reading order; tighter packing is something you ask for. An honest gap beats a stretched card.
- **Cards (done).** Clear places for a head, body, foot and picture, with the picture above, beside or behind the words. Size, shape, surface and depth are set separately.
- **Buttons (done).** As wide as the text or as wide as the space, and icons that line up.
- **Fields (done).** One structure for the label, input, hint and error, so every later field look works with every field.
- **Contrast (done).** Text and numbers stay readable on every surface: raised, sunken, deep, spark and glass, light and dark, measured on what the browser really draws.
- **Focus (done).** The page scrolls a focused control out from under the panel button and the nav, wherever there is room left to scroll. `dp.hide()` puts focus in the right place for list items and table rows.
- **Toasts (done).** A choice in the panel for messages that close by themselves.

### Depth levels

Done. One scale for how far a surface sits from the page: sunken, flat, raised, lifted, floating, topmost. Height shows as a slab: its shaded side says most in light, its tone in dark. It covers surface tone, edge and shadow, with one light from the upper left. It is separate from the stacking order, which has its own names since 0.4.0. It's written as one attribute with a value, `data-dp-depth="0"` to `"5"`.

### Docs

Done.

- Every part page has the same sections in the same order: quick reference, examples, keyboard, JavaScript and restyling, with versions, sizes and states where a part has them.
- A preview you can resize with the mouse or the keyboard, showing its real size.
- Pages grouped by what you want to do, and one JavaScript reference.
- Search that also finds classes, attributes and `--dp-*` names.

## 0.7.0: everyday parts, forms and docs

Three stages, each tested as a whole before the next one starts. Forms have a stage of their own because they are the largest.

### Stage 1: the rest of the everyday parts

- **Navigation:** tabs, pagination, steps, a menu inside a menu that stays open while the pointer moves to it
- **Overlays:** tooltip, popover, drawer, action sheet, all sharing one way to place and close themselves
- **Feedback:** alert, banner, empty and error states, progress ring and meter
- **Content:** chips, avatars and avatar stacks, list group, timeline, description list
- **Cards:** selectable, metric, product, profile, ticket, pricing
- **Utilities:** an optional file with spacing, sizing, flex, grid, type, color and border classes. Pages that don't load it pay nothing.
- **Tiles, an idea:** `dp-tiles--cols-2` for two columns, set once on the grid instead of `dp-tile--half` on every tile.

### Stage 2: forms

- **New fields:** search, slider, rating, date and time, file upload that shows the progress you give it, and more field looks (filled, underline, recessed, raised, pill).
- **Form types,** layouts that any form can use:
  - one page, step by step, and grouped sections
  - beside a picture or a message, in one column on a phone
  - on one line, for a newsletter, a search or filters
  - one question at a time, which is the step form with one field in each step
- **Forms to copy.** The library gives the layout and the styling, and you decide what the form does. Password recovery, code verification, feedback, filters and upload come after these:

  | Form | Required | Optional |
  |---|---|---|
  | Payment | Name on the card, number, expiry date, security code, postal code | |
  | Login | Email, password | Stay signed in |
  | Registration | Name, email, password, agreeing to the terms | |
  | Contact | Email, message | Name, phone |
  | Newsletter | Email | |
  | Booking | Date, time, number of people, name, email | Phone, notes |
  | Settings | Name, email | Everything else |

- **Required and optional.** An optional field says so in its label, and removing its `required` attribute is all it takes. Every mistake has its own plain message: empty or only spaces, the wrong format, too short or too long, nothing chosen, a date in the past, or an answer from the server. No message shows before someone has left the field or pressed the button, and it goes away once the field is right. With several mistakes, focus goes to the first.
- **Step form.** One real form with a group of fields for each step.
  - "Step 2 of 4" and "2 left" are written in words. On a phone, that line is all there is.
  - Next checks only the step you're on. Back never loses anything. Finished steps open again, and later ones can't be skipped to.
  - Focus moves to the heading of the new step, and Enter means next, never an early submit.
  - The last step can list the answers with a link to change each one, but never the full card number or the security code.
  - Without the script it's one long form that works.
- **Sending, shown in the docs.** A small script for the docs only, not part of the library: it checks the fields, waits a second and shows how it ends, so you can see a wrong password, an email that's already used, a time that's gone, or no connection. Nothing is sent or stored. The code you copy has one marked place for your own request.
- **Payment form.** It shows a note of its own: "This is an example layout, not connected to a payment provider." Its docs page has a tab for a payment that works and one for errors, with fake cards from a short list of published test numbers.
- **A payment card number checker,** optional, for people who build their own form or a demo. A payment provider's own fields usually do this already. It runs only in the browser, in our own code, and is loaded on its own.
  - It knows Visa, Mastercard, American Express and Discover by the first digits, from one small table that follows the official ranges, and names the type in plain text beside the field, read out once. No logos. A type it doesn't know shows nothing and stops nobody.
  - It groups the digits while someone types or pastes, 4-6-5 for American Express, without moving the cursor. The form still gets plain digits.
  - When someone leaves the field, it checks the length and the check digit, and says "Check the card number" in the usual field error. That's about typing: a number that passes may still not exist.
  - The security code has four digits for American Express and three for the others.
  - It never sends, saves or logs the number, and never puts it in an event: events say only the type, and whether the number is complete and passes. It is tested only with published test numbers, and gets a security read.

### Stage 3: docs you can play with

- **Every part page opens with the part itself,** live, with a few clear choices and a size you can drag. The code beside it changes along.
- **Then a few real uses,** each with a short title and its code folded away.
- **What you look up comes last:** classes and settings, states, keyboard, JavaScript and restyling. It's folded or on a second view, and search and direct links still find it.
- **One page first,** tried in Basic and Rendered, on a phone and on a desktop. The rest follow once it works for a first visit and for looking something up.
- **Forms get their own group in the menu:** fields, form layouts, step by step, forms to copy, the payment form, and checking and errors. Old links keep working.
- **Still fast, and readable without the script.**

## 0.8.0: shape, light and motion

This is what should make a page recognizable as Depth UI.

- **Cutouts.** A card whose edge wraps around a round control sitting in its corner, such as the check on a card you can select. Move the control inward and the cut turns from a corner into an edge and then into a full opening. It's a shape any card can use, not one special card. It stays a real checkbox, the text moves out of its way, and browsers without the shape get a normal corner.
- **Corners.** Notch, bevel, scoop and ticket shapes. The inner radius follows the outer one, so nested corners look right.
- **Glass.** Thinner and clearer, with a bright edge like a drop of water and a highlight that answers the pointer. Built on the lens that's already in Rendered. Text on it always stays readable.
- **Materials.** A few finishes done well, such as brushed metal, clay and paper, before any long list.
- **Motion.** A small set to choose from: fade, slide, spring, fold, flip, and growing out of the button that was pressed. Each can be interrupted, and each has a still version.
- **Effects.** Folds and hills, grain, glow and reveal, drawn in the browser in the theme's colors.

## 0.9.0: themes, a builder and whole pages

- **Themes from one color,** light and dark, that check their own contrast. More font pairs, each font credited to its source.
- **Looks.** Presets that change type, shape, surface and motion, not only the color. Start with four that are far apart: Swiss, neo-brutalist, soft clay and hardware. Each loads separately, and nothing is forced on a page.
- **Builder.** A docs page to mix colors, fonts, shape and depth on real parts, and to move, resize and swap the parts themselves, by mouse or keyboard. Then copy the code.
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
