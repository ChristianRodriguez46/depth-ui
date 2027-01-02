# Changelog

Versions follow [semantic versioning](https://semver.org). This covers the library you install. Changes to the docs site go live without a version and aren't listed here.

## Unreleased

### What looks or works differently

For pages that update from 0.7.

- A timed toast stays 30 seconds by default. Before, it was 5 seconds plus 60 ms for each character, up to 30 seconds.
- A `value` on a closing `data-dp-dialog` button is now the dialog's answer, its `returnValue`. Opening with our button clears the old answer, and so does Escape or a click outside.
- A positive number as `timed` now closes the toast after that many milliseconds. Before, the toast stayed.
- Every console message from the library starts with `[depth-ui]`. The ones about dialogs, dismiss buttons and the panel started with `Depth UI:`.
- What `dp.fill()` puts in is now set up as `dp.refresh()` does it, once `dp.start()` has run: `data-dp-dismiss` buttons show, tables sort, tabs and forms work. A `dp.refresh()` of your own after it does no harm.
- Taking `.dp-toasts` off the page no longer clears its messages. To close them all: `for (const toast of document.querySelectorAll('.dp-toasts .dp-toast')) dp.hide(toast);`.

### New

- `dp.setWords()` says everything the library says in your own words, such as another language: toasts, loading, forms, tables, switches, steps and the accessibility panel. Without it nothing changes, and `dp.setWords(null)` goes back to English. The new [Words and languages](https://christianrodriguez46.github.io/depth-ui/docs/words.html) page lists every word.
- `data-dp-remember` on a sidebar keeps the visitor's collapsed or open choice in the browser, `head.js` puts it back before the first paint, and a page the Back button brings back takes it too. The sidebar sends `dp:state` when the visitor changes it.
- `dp:state` from a loading region says what it shows now: `loading`, `ready` with the `count`, `empty`, or `error` with what was thrown. A `count` that throws now shows the error state without showing ready first.
- `keep: true` on `dp.fill()` loads new content without clearing the old: no skeleton, focus and the place on the page stay, and a screen reader hears of it only when the number of items changed. A failed load leaves what was there and sends `dp:state` with the error.
- `dp:close`: an alert, a chip or anything else closed by `data-dp-dismiss` or `dp.hide()` says so once it is gone, with `'close'` or `'code'` as `detail.reason`.
- The JavaScript reference has a table of all events.
- Which button closed a dialog: a button's `value` is its `returnValue` when `close` comes.
- `onClose` on `dp.toast()` runs once when that message is over, with why: `'time'`, `'close'`, `'action'`, `'replaced'` or `'code'`.
- `id` on `dp.toast()`: a later call with the same id changes that message where it is, instead of adding one. Its words are read out at once, then at most once every 5 seconds, ending with the last ones.
- Tooltips (`dp-tooltip`, `dp-tooltip-word`): a few words on hover and keyboard focus, closed with Escape. `dp.start()` runs them.
- Popovers (`dp-popover`, `dp-popover-title`): a small box with real content on the browser's own `popover` attribute, placed like the dropdown menu. It needs no script.
- `dp.setToastTime()` sets how long timed toasts stay: milliseconds, a function that gets the message, or `null` for the default.
- `timed` also takes a number of milliseconds, which times that toast, also without `data-dp-toasts` on the page.
- A search box (`dp-search`) for a bar or above a list, with a button that empties it (`data-dp-search-clear`).
- `sent` and `failed` of `dp.enhanceForm()` can be functions, to show the server's own words. `sent` gets what `send` gave back and the FormData it got, `failed` what `send` threw. The words go in as text, and a function that gives none leaves the usual sentence.
- `data-dp-keep-answers` on a submit button, such as "Save draft", leaves the answers in the form after sending. The next change takes the sent words away.
- The accessibility panel takes `controls`, a list of what it holds: `dp.start({ panel: { controls: ['look', 'text', 'motion'] } })`. A saved choice that differs from your HTML brings its control too, so a visitor can change it back. That includes visitors who used a theme switch of your own: without `theme` in the list, they get the Colors choice in the panel, as long as `themes` offers your page's own theme.
- `fieldErrors` of `dp.enhanceForm()` shows a server's message at each field: it gets what `send` threw and gives back the names of fields with their messages. Each looks like the form's own, the first wrong field gets focus, and a message goes when its answer changes. Where focus doesn't move, the form's line names the field. An option `enhanceForm()` doesn't know is now named in the console.

### Fixes

- A choice in the accessibility panel that takes two lines, such as "Match my device" on a phone, is centered like the others.
- A load that said "Loading" and was replaced by a newer `dp.fill()` now has its end read out. A screen reader heard that something was loading and never how it went.
- A message stays on screen when the page takes away the dialog around it, or replaces the body. It was gone until the next message, and its time and `onClose` went with it.
- Closing a message with focus, or pressing its Undo, gives focus back to where you were before you went to the messages, or as near as can be. It could be left on a hidden word among the messages, or go to another message. After a mouse press the page stays where it is scrolled.
- On a short screen, such as a phone on its side or at 400% zoom, a dropdown menu can be 16rem tall. It was as low as 84px.
- The navigation menu and the accessibility panel stay open when focus goes to something around them, or into a popover or menu opened from them, also one written elsewhere in the page.
- After the browser's Back button, a character counter (`dp-field-count`) shows the count of the text that came back. Chrome showed 0.
- A very long word in a form's message wraps instead of scrolling the page sideways.
- A field outside its form, with `form="id"`, loses its message as soon as its answer is right, and the summary follows.
- The accessibility panel no longer gets wider than a phone screen with large text or wider text spacing, which cut off its Close button, choices and switches. With normal text it looks as before.
- With storage blocked or full, each choice no longer drops the one before. They all last until the page closes, or until `reset()`.
- On a page without `head.js`, `dp.settings.set()` before `dp.start()` no longer makes the saved choice count as the page's own, so `reset()` goes back to what the HTML says.
- Changing to Basic stops every Rendered effect, also when one of them fails, fails to start or is still downloading. The error shows in the console.
- A stopped effect leaves nothing behind, and choosing Stop motion levels a card that is tilting.
- A tilting card moves at the same speed on every screen, not faster at 120 Hz.
- A card taken off the page while it tilts is level when it comes back, and follows the pointer again.
- A form that a framework draws anew while it sends still shows what the send came to, and leaves no button busy.
- Pressing Send with a wrong field inside a closed fold (`details`) opens every fold around it and goes there. When it was the only wrong field, nothing happened.
- A very long word in a field's message wraps instead of widening the form.
- The navigation marks the link of the section in view also when its id has an accent, a space or another letter that addresses write differently, such as `#café`. It never did. Tabs find such a section too when its id has a `%` of its own.
- Firefox no longer warns in the console about a navigation link to `#`.
- A tab that links to just `#` stays a link. It took the first section without an id as its panel.
- What is closed with the mouse or by touch is read out in every browser: an alert's `data-dp-dismiss` button, and the `said` of `dp.hide()`. Safari gives a pressed button no focus, so a screen reader heard nothing there. The same goes for "Finished loading" after a press on "Try again". Tested in Safari's engine, WebKit, not yet on a Mac or an iPhone.

## 0.7.1 (2027-01-01)

Fixes for forms, tables, messages and the navigation bar. Nothing to change in your HTML: load 0.7.1, or keep `@0.7` in the CDN links and it comes by itself.

If you copied the `dp.enhanceForm()` example from the docs, change your copy too: check `response.ok` and throw when it is false, as the new example does. Without that, a form says "Sent" when the server refused.

### Fixes

- A form with `send` now sends when it has no submit button inside, and the button that was pressed shows busy, also one outside with `form="id"`.
- `send` gets the pressed button's name and value with the answers, so two submit buttons can be told apart.
- A submit button with `formnovalidate`, such as "Save draft", sends without the checks. One that only closes a dialog, such as "Cancel", sends nothing.
- `dp.refresh()` sorts a table's new rows by the column the visitor chose. Focus and the chosen rows stay.
- A very long toast opens at its first words, with its close button in view.
- A reset button now also clears a form's error messages, red marks, summary and state.
- After `dp.refresh()` the navigation also marks sections added later, and stops watching removed ones.
- The `dp.enhanceForm()` example now checks `response.ok`: copied as it was, it said "Sent" when the server refused.

## 0.7.0 (2026-12-28)

Everyday parts for a page: messages, tabs, pagination, steps, chips, avatars, a timeline, description lists, a progress ring and a meter. Each has its own docs page, which shows one example at a time.

![The new parts in Basic and Rendered, light](https://raw.githubusercontent.com/ChristianRodriguez46/depth-ui/main/assets/releases/0.7.0-light.webp)

![The new parts in Basic and Rendered, dark](https://raw.githubusercontent.com/ChristianRodriguez46/depth-ui/main/assets/releases/0.7.0-dark.webp)

### What looks or works differently

For pages that update from 0.6.0. The details are below.

- `dp.start()` and `dp.refresh()` also set up tabs.
- A form sent with `data-dp-form` opens the closed tab of a wrong field before it moves focus there.
- `data-dp-dismiss` with no value also closes a chip, and focus moves to the next chip.
- After a dismiss button closes an item in a grid, tiles, a list or a table, focus goes to the next item's dismiss button.
- A long word wraps inside an empty or error message (`dp-state`).

### New

- Description lists (`dp-description-list`), terms beside their values, stacked when narrow, with a row action.
- A timeline (`dp-timeline`) with dots or icon marks, tones, the current item and ones still to come.
- Avatars and stacks (`dp-avatar`, `dp-avatars`) with a picture, initials or an icon. A broken picture leaves the initials.
- Chips (`dp-chip`, `dp-chips`) for tags, links and removable items. `data-dp-dismiss` with no value now also removes the chip around the button, and `dp.hide()` moves focus to the next chip.
- `dp-alert`, a message that is part of the page, with an optional title, actions and close button, in the toast's `--ok` and `--danger` tones. `dp-alert--banner` runs it across the page.
- `dp-progress--ring` draws a `progress` element as a ring, filled by `--dp-progress-percent` and sized by `--dp-progress-size`, with `dp-progress-dial` for words in the middle.
- `dp-meter` styles the `meter` element, with its `dp-meter-label` row and `--dp-meter-height`. Good, middling and poor values differ by pattern as well as color.
- Empty and error messages (`dp-state`) have their own docs page.
- Tabs (`dp-tabs`): links and sections that `dp.start()` turns into accessible tabs. A panel sends `dp:select` when it is shown. A form split across panels opens the one with a wrong field when it is sent with `data-dp-form`.
- Pagination (`dp-pagination`): page links that shorten to previous, this page and next in a narrow box.
- Steps (`dp-steps`): where you are in a task, with done and wrong steps marked.

### Fixes

- After a `data-dp-dismiss` button closes one item of a grid, tiles, a list or a table, focus goes to the next item's dismiss button, also when that item has more links. It could land on one of the links.
- A long word, such as a search term, wraps inside a `dp-state` message instead of spilling out of a narrow box.

## 0.6.0 (2026-12-27)

### What looks or works differently

For pages that update from 0.5.0. The details are below.

- Lines, and some danger and muted text, are slightly darker or lighter in all three themes.
- A choice chip or a switch with a missing or wrong answer has a red edge, not only a message under it.
- A switch that is off is an outline with a knob.
- After `dp.hide()` in a list, a table, a grid or tiles, focus moves to the next item, not to a spot after the whole list.
- In a flush card the foot stays at the bottom, a second action sits under the first, and a plain card inside a deep or spark one is readable.
- In Rendered, the sidebar is glass.
- With only a tab bar, a heading you jump to stops 32px below the top of the window instead of 16px.

### New

The settings panel has a Messages choice: toasts stay until closed, or close by themselves. It is saved, and `dp.settings` takes `toasts: 'stay'` or `'timed'`. `data-dp-toasts="stay"` also keeps a toast that asks for time with `timed: true`. Errors and toasts with a button always stay.

Every kind of field has one structure: label, control, hint and count in any order, then the error line. `dp.start()` ties shown hints, units, counts and written errors to their controls, also where the page didn't. A `dp-field-hint` inside the label marks a question, such as "(optional)", and stays out of the form's summary. `--dp-field-fill`, `--dp-field-line` and `--dp-field-radius` change inputs, textareas, selects and input groups, and the first two a one-time code's boxes; chips and switches keep their look. Read only inputs have a double edge in a well.

Depth levels: `data-dp-depth="0"` to `"5"` on any surface sets how far it sits from the page, from sunken to topmost: the side of a slab a pixel thicker at each level, with tone and shadow, and one light from the upper left. It works with every card option, leaves color blocks their own color and never changes the stacking order. `--dp-depth-lift` sets how far the shadows reach and `--dp-depth-shade` their color.

Tiles can be tall: `dp-tile--rows-2` and `dp-tile--rows-3` sit beside two or three short ones, which keep their own height; one tall tile stops every row of its grid stretching. `dp-tiles--natural` does that without a tall tile, `dp-tile--fill` stretches one tile, `dp-tiles--dense` packs gaps (and can leave the page's order), and `--dp-tiles-row-gap` and `--dp-tiles-column-gap` set the two spaces apart.

Cards can set a picture beside their words (`dp-card--side`), which moves above them when the card itself is narrow, or fill the card with it (`dp-card--cover`). `dp-card-body` keeps the words together, `dp-card--roomy` is a size above the normal one, and `--dp-card-side-width` and `--dp-card-cover-picture-size` set the picture's share.

`dp-button--icon` makes an icon-only button a square.

### Fixes

Inside a deep or spark card, a hero note, a form status, a state box, the accessibility button, a switch that is on and a one-time code took the card's own color, so their words and edges, and the code's boxes, could not be seen. Errors and sent messages there use the text color. Buttons, switches, fields and choices in a `data-dp-theme` box inside such a card take the box's colors, and the phone menu of a bar there takes the card's. In Rendered, the glass of the bar, the hero note and the accessibility button takes the card's tone where the page's glass could not carry the card's words, and turns solid in that tone with stronger contrast or reduced transparency. A themed box inside such a card keeps its theme's fills, and a deep card inside a spark card, or a spark card inside a deep one, has controls in its own colors. Menus, dialogs, sticky table headers and badges follow in both cases; their words could not be seen there.

A switch that is off is an outline with a knob, so the knob shows on every surface. It could not be seen on a spark card.

Theme colors changed so that words and the edges of fields and buttons read on every surface. `--dp-line`: fig, orchard and harbor, light and dark; in orchard and harbor the dark value is clearly lighter. `--dp-danger`: fig, light. `--dp-muted`: harbor, light. `--dp-on-deep-muted`: orchard, light and dark. A sunken spark card darkens less. Colors you set yourself are unchanged.

A working button shows its turning ring in the bar, its wide menu and its sheet, without its label behind the ring. A button that is also marked disabled, as a form's button is while it sends, shows the ring too; that part needs a browser with `:has()`. `.dp-form-status` sets its own text color.

A choice chip or a switch with a wrong answer is marked, not only the line under it. A disabled input has a dashed edge on every surface, as groups and chips had. A disabled input group on a deep or spark card keeps the card's color, where its value was hard to read. In forced colors a wrong input has a thicker edge; it looked like a right one.

On a small screen with large text, a date input no longer pushes its field past the box around it.

Two controls in one field share one error line, which the second no longer clears, and a field inside another keeps its own. Pressing Enter in the only wrong field reads its error.

In a flush card the foot stays at the bottom, and a compact flush card's text is compact too. A second `dp-card-action` sits under the first instead of halfway up the card.

A plain card inside a deep card in the light look, or a spark card in the dark look, is readable in every theme. It was light text on a light well, or dark text on a dark one.

In forced colors, pressed toggles, the password button, the chosen choice, the current page and the hovered menu item are marked in the text color instead of `Highlight`, which can be hard to see, as in Firefox.

In Rendered, the sidebar is glass like the navigation bar. It was the same as in Basic.

Moving by keyboard, the page now scrolls a focused control out from under what stays put: a sticky table header of up to two lines, a tab bar, the panel button and open toasts. On a narrow screen the button and toasts go above a tab bar, and a sticky sidebar ends above both. Firefox leaves a control where it is while a line of it shows, so there `dp.start()` does this after the Tab key. A mouse click never scrolls the page to the spot focus moves to.

A toast or the panel button can still cover a control at the end of a page, where nothing is left to scroll, in a dialog or a box that scrolls by itself, or when toasts take more than half the window. In Chrome, a sort button in a table that scrolls sideways, or a long name in the sidebar's narrow row, can show only in part, as before; short names there now scroll in whole.

The page and a dialog's body always keep 2em free at both ends, because Safari cut the edge and focus ring off a text field reached with Tab. So with only a tab bar, or with `--dp-nav-space: 0`, a heading you jump to stops 32px below the window's top instead of 16px or 0.

`dp.hide()` on a list item, a table row or anything in a `dp-grid` or `dp-tiles` keeps focus there: the same control in the next one, else the previous one, else the heading above or the list itself. It sent focus to a spot after the whole list or table. Its `said` text is now read through the status line in these cases.

A dropdown menu's button says `aria-expanded="false"` from `dp.start()` on, and `dp.refresh()` does the same for menus added later. It said nothing until the menu first opened.

An icon in a button or a `dp-link` keeps its size when the words wrap: a sized svg could be squeezed to a few pixels. An svg with only a `viewBox` was invisible on one line; it is now as tall as the text, at its own shape. If your CSS sets only the width of such an icon, through the button around it, set its height too. A busy button hides its icon under the ring.

## 0.5.0 (2026-12-24)

### New

`dp-card-head` is a card's title row with a close button, a badge or a small button at its end, and `dp-list-action` holds a button at the end of a list row. A card can be a popover itself.

A sidebar (`dp-sidebar`): grouped links beside the content, with a rail, a collapse button, end-side and sticky versions. In a narrow layout the links become a row above the content.

Data tables: number columns (`dp-table-number`), fit or fill, row and column spacing, stripes, hover, a sticky header, sorting from the column headers (`data-dp-sort`) and rows that stack in a narrow box (`dp-table--stack`).

Dropdown menus: `dp-menu` on the `popover` attribute, opened by a button, with arrow keys, Home, End and typing to move, checkbox and radio choices, a danger item and shortcut hints. It stays by its button, or becomes a sheet at the bottom where the browser can't place it there.

## 0.4.0 (2026-12-23)

### New

`dp.hide(element)` hides a part after its leaving motion. While it goes it carries `data-dp-leaving`, for your CSS to move it out, and if focus was inside, the keyboard stays where the part was. Dialogs and popovers are closed, so they can be opened again.

`dp.settled(element)` waits for an element's transitions and animations to end.

The stacking order has names: `--dp-layer-lift`, `--dp-layer-nav`, `--dp-layer-panel` and `--dp-layer-skip`.

Breadcrumbs: a trail that wraps, mirrors in right-to-left and keeps its marks out of screen readers.

The nav bar comes full width, centered, plain or as a bottom tab bar, with a `dp-nav-actions` slot that stays in the bar on phones.

Added `dp-stack`, `dp-cluster`, `dp-split` and `dp-grid` layout classes, in a new `depth.utilities` layer after `depth.rendered`.

Badges: `dp-badge` with tones, subtle and outline styles, a round shape and a dot.

A spinner (`dp-spinner`): a ring or a growing dot in the text color, which holds still when motion is off.

Progress bars (`dp-progress`): the browser's own, with a label row, tones, striped and thin versions, and a busy form that holds still with motion off.

An accordion: `dp-fold` on `details`, one open at a time when folds share a `name`, with no script.

Close button: `dp-close` draws its own x, with a 44px tap area or 24px as `dp-close--small`.

Toasts: `dp.toast()` shows a short message with an optional button, reads it out, and keeps it until it is closed.

Dialog: `dp-dialog` on the native element, with side and sheet versions, `data-dp-dialog` and `data-dp-dismiss`.

Input groups, a one-time code field, a show password button and a character count.

Button groups: join buttons with `dp-buttons`, and make toggles with `aria-pressed`, radios or checkboxes. The busy ring now has a faint track.

### Changes

The color fade of buttons and the moving arrow of links are now off when motion is off, from the device setting or the panel's "Stop motion".

In WebKit, radio buttons and button-group choices show the focus ring whenever they have focus, because WebKit gives the arrow keys no keyboard focus style. Safari doesn't focus them on a click, but WebKit on Linux does, so there a click shows the ring too.

### Fixes

Inputs, choices and error messages stay readable on deep and spark cards.

A busy button no longer shows its label under the ring in forced colors, and filled and disabled buttons stay visible on deep and spark cards.

## 0.3.1 (2026-12-22)

### Fixes

`dp.announce()` and everything that uses it (form messages, loading news) went quiet while a modal dialog was open. A modal makes the rest of the page inert, and screen readers skip inert content, so the one status line at the end of `<body>` couldn't be heard. Now each modal dialog gets its own line as it opens, messages go to the dialog on top, and a message said just as the dialog closes is said again on the page.

`import 'depth-ui/auto'` no longer crashes a server render (Next, Astro and the like) with "window is not defined". `start()` now does nothing where there's no page, so the browser can still start it once the page loads.

Rendered effects now load in bundlers. Each effect file was loaded through an `import()` with a variable path, which Vite, Rollup and webpack can't follow, so glass, tilt, the swaying picture and the knot could quietly fail to start in a bundled site. Each one is now a written-out `import()`, which works the same from the CDN.

TypeScript projects can `import 'depth-ui/css'` and `'depth-ui/rendered.css'` without a "cannot find module" error. The `Choices` and `Setting` types are exported, so you can type your own settings code, and `document.addEventListener('dp:settings', ...)` knows the event.

The parts of a tilt card (title, text, meta, button) no longer rise toward you on hover when motion is off, from the device setting or the panel's "Stop motion". The card itself already stayed still; its parts didn't.

The lens effect on glass, which bends what's behind the bar near its edge, now runs only with a mouse or trackpad. Phones and tablets keep the frosted glass, so the sticky bar doesn't redo the lens on every scroll.

Rendered's browser floor is now written down: Chrome or Edge 123, Firefox 120, Safari 18. Older browsers keep the Basic look, as before. Two `-webkit-backdrop-filter` lines that could never apply are gone.

Stronger contrast now does its whole job. It follows the visitor's device setting ("Increase contrast" and the like) when nothing is chosen in the panel, it reaches parts that carry their own `data-dp-theme`, and a deep card's softer text and lines go full strength. With the device setting, Rendered also turns the glass solid and drops the color wash and backdrop picture, as the panel switch already did.

"Wider text spacing" now reaches buttons, fields, titles and labels. The browser resets letter and word spacing on buttons and fields, and titles set their own, so before this only body text spread out.

`hidden` always hides now, on any part. A card, a button or a nav sets its own `display`, which beat the browser's built-in rule, so `<button class="dp-button" hidden>` still showed. Printing hides the nav and panel again for the same reason.

When a form with `data-dp-form` has problems, focus goes to the first wrong field that can be seen, so a field in a closed fold or a hidden panel no longer leaves focus nowhere.

The decorative loops (the steam, the light across the hero button, the swaying picture and the 3D knot) rest while a modal dialog is open, and go on when it closes. The page behind a dialog is inert and dimmed, so moving it only cost battery. A loop inside the dialog keeps going.

On a page with `viewport-fit=cover`, the side margins, the sticky bar and the phone menu sheet now stay clear of a phone's notch, rounded corners and home bar, as the panel button already did. Pages without it look the same as before.

`head.js` can now be pasted into a page between script tags. Its opening comment held a closing `</script>` tag, which ended the script early and printed the rest of the file on the page.

A card grid, list or gallery that also has `dp-wrap` is centered again. Their list reset cleared every margin, including the side margins `dp-wrap` centers with, so `<ul class="dp-cards dp-wrap">` sat against the left edge. They reset only the top and bottom margins now.

In Safari, focus stays in a loading region after "Try again" works. Safari still reported the hidden button as focused for a moment, so the region didn't take focus and the keyboard was sent back to the top of the page.

Switching light and dark, or the theme, while a picture sways no longer throws an error. A frame that was already on its way drew from a sheet that had just been taken away.

In Safari, moving back to a form field above the window no longer leaves its top edge under the sticky bar. Safari scrolls a field to its text rather than its edge, so the room kept under the bar now counts the gap above the bar and grows with the text size.

## 0.3.0 (2026-12-22)

This round is about making the parts easier to drop anywhere and easier to learn, plus a security tightening you'll want if you use `dp.fetchHtml`.

### Use the parts in any layout

Tiles, the hero and list rows now look at the width of their own box, not the whole window. Put tiles in a 20rem sidebar and they stack; give them a wide column and they spread out again, on the same page. You don't need a wrapper for this. Browsers without container queries keep the stacked layout, which still reads fine.

Cards got more flexible too. `--dp-card-pad` sets the space inside, and a picture bleeds out by the same amount wherever it sits in the card, first, last or alone. There's `dp-card--compact` for tight spots and `dp-card--flush` for a picture or table that should fill the card edge to edge. A card inside a card gets a little less padding and a sunken background instead of doubling up. If you relied on a single card stopping at 28rem, that's now `--dp-card-lone-max`.

A nav bar can sit inside an article, a sidebar or a card now. It fills that box and scrolls with it, and your page's own bar at the top keeps doing its job. `dp-gallery--natural` keeps each picture's own shape instead of cropping it square, and table cells use logical padding, so right-to-left pages line up.

### Help in your editor

If you install from npm, your editor now shows what each function does, its options and their allowed values as you type. The package ships type files made from the JSDoc, and the JSDoc itself got a lot more complete, with an example on everything. JetBrains editors also pick up the `dp-*` classes, `data-dp-*` attributes and `--dp-*` tokens on their own. In VS Code you add two lines to your settings; the install page shows them.

With TypeScript, `dp.settings.set()` lists every setting and the values it takes, so `look: 'darkk'` gets a red underline instead of being quietly ignored.

### Kinder to the people using your site

- The panel speaks plainly: "Match my device" instead of "Device", "Stop motion" instead of "None", "Normal" instead of "100%". Its switches say On or Off, so they don't rely on position and color alone.
- The round panel button keeps room under itself, so it no longer covers your last button or field, and it moves to the left on right-to-left pages.
- "Underline links" now underlines text links everywhere, header and footer included.
- Hints and error lines are at least 1rem, and the error red is checked against the field in every theme, light and dark.
- When a form has more than one problem, it names them ("3 answers need a look: Name, Phone, Group size."), so nobody fixes the first one and thinks they're done. The line clears once everything is fixed.
- A failed load tells people what to do next ("Use the Try again button"), using your button's own words.
- Screen readers now hear every message, including the very first one and the same message twice in a row.
- The round panel button now comes right after the skip link in Tab order, so keyboard users reach it early instead of after the whole page.
- The nav bar looks at its own width, so at 150% text it switches to the Menu button instead of wrapping onto two rows and covering the page.
- Stronger contrast makes the Rendered glass solid, so nothing shows through behind text.
- On right-to-left pages the card link arrow points the way the text reads.
- The link for the section in view gets `aria-current="location"`, which is the right value for a place on the same page.

### Security

**Breaking: `{ html }` is gone, use `dp.html()`.** In 0.2, if `render` (or the default, which shows the data as it is) gave back `{ html: '...' }`, that went in as HTML. The trouble is that JSON from a server can have exactly that shape, so a menu file someone tampered with could run code on your page. Now you mark your own HTML with `dp.html('<p>...</p>')`. The mark is a symbol, which JSON can't carry. A plain `{ html }` shows the error state and the console tells you what to use instead.

Fetched parts also lose `style`, `form` and the `form…` attributes on buttons, `popovertarget`, `commandfor` and `rel="opener"`. With those, a part could lay an invisible button over the whole page, or reach a login form or the settings panel on the page around it by id. Use classes in the part instead.

`dp.fetchHtml` is stricter about what it lets in. A fetched part loses `base`, `meta`, `link`, `style`, frames, `object` and `embed`, because a piece of a page has no business changing your base address, redirecting or loading styles. Style the part with your own stylesheet instead. Addresses in the part have to be http(s) or relative (`mailto:` and `tel:` still work on links), and a form in it can only send to your own site.

`dp.fetchJson` and `dp.fetchHtml` now read addresses against the page itself, so an injected `<base>` tag can't send your requests somewhere else, and a file on your site that redirects to another site fails instead of being read. Skeletons and the glass effect no longer need `unsafe-inline` in a Content Security Policy.

### Fixes

- Themed picture addresses fill every `{theme}` and `{look}`, not only the first.
- `dp.settings.set()` and `reset()` work before `dp.start()`, and quietly do nothing on a server.
- The panel leaves out theme names that can't be saved, like `My_Theme`, and tells you in the console. Theme labels are shown as text.
- `dp.refresh()` stops the 3D effects of parts you took off the page, and starts them again if the parts come back. One effect failing to stop no longer blocks the rest.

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
