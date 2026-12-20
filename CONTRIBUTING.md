# Contributing

Thank you for helping. This page says how to suggest a change and the rules every change follows.

## Suggesting a change

1. Fork the repo. In your fork, make a branch from `development` for one change.
2. Make the change in `src/`, `docs/` or `examples/`. Never edit `dist/` by hand: it is made from `src/`.
3. Run the checks below, and add a line about your change to `CHANGELOG.md` under "Unreleased".
4. Open a pull request into **`development`**, not `main`, that says what changed and why. The same checks run there on GitHub, and a maintainer reviews it.

For anything larger than a fix, open an issue first, so we can agree on it before you build it.

## Running the checks

You need [Node.js](https://nodejs.org) (the LTS version) and [Python](https://www.python.org) 3.9 or newer.

```sh
npm ci                     # once: installs the type checker
python tools/build.py      # makes dist/ from src/
npm run check:types        # the JavaScript matches its JSDoc
python tests/clean.py      # nothing private in the files
python -m pip install playwright axe-playwright-python
python -m playwright install chrome
python tests/check.py      # every page in Chrome
```

`python tests/check.py layout keyboard` runs only some parts: loading, pictures, forms, keyboard, fallbacks, themes and layout.

## Code style

Match the code around you. `.editorconfig` sets the basics, and most editors read it on their own.

- **Formatting:** 4 spaces, never tabs (2 in YAML and in the files npm writes). LF line endings, UTF-8, and a newline at the end of every file. In JavaScript: single quotes, a semicolon after every statement, and `const` unless the value changes.
- **Naming:** classes are `dp-component-part--version`: one hyphen before a part, two before a version, such as `dp-card-title` and `dp-button--small`. The table below has the rest.
- **JSDoc:** every export has a block with one line on what it does, `@param` for each input, `@returns`, and at least one `@example`.
- **Comments:** short and plain. Say why the code does something, not what it does: the code already says that.

## Names

| What | Pattern | Example |
|---|---|---|
| Class | `dp-`, the component, then `-` and a part, or `--` and a version. One version per class: stack them | `dp-card`, `dp-card-title`, `dp-button--small`, `dp-button dp-button--small dp-button--plain` |
| Attribute | `data-dp-` | `data-dp-theme`, `data-dp-region` |
| Token | `--dp-` | `--dp-action`, `--dp-space-4` |
| CSS file | One for each part | `src/css/components/card.css` |
| Script | One for each job; effects in `src/js/effects/` | `src/js/loading.js`, `src/js/effects/knot.js` |
| Function | A verb or a plain name, no prefix | `load()`, `say()`, `knot()` |

Components use only tokens, never fixed colors, so a theme restyles everything.

Hyphens name the part, two hyphens name its version. Never a version of a version, like `dp-button--small--plain`.

## JavaScript

- Plain JavaScript modules, with no build step. Nothing runs on import, so a server can load the files.
- Every exported function has a JSDoc block above it: one line on what it does, an `@example`, then `@param` for each input and `@returns`.

```js
/**
 * Reads one setting from <html>.
 * @example get('theme') // 'orchard'
 * @param {string} name - A setting, such as 'theme' or 'look'.
 * @returns {string} Its value, or '' when nothing is set.
 */
export function get(name) { ... }
```

`npm run check:types` reads these blocks and fails when the code and the JSDoc disagree.

## What every part needs

- Light and dark, in every theme.
- Keyboard use and a visible focus ring. Screen readers hear the same as people see.
- WCAG 2.2 AA contrast.
- Reduced motion: nothing moves on its own when a visitor asks for less motion.
- A fallback: without JavaScript, WebGL or a new CSS feature the page still works.
- Its docs page, with a live example, the code and a Restyle it table.

## Commits

One change for each commit, in this form:

```
Added tabs
Revised the card's spacing on phones
Fixed the menu staying open after a choice
```

Start with Added, Revised or Fixed. Lines after the first say what changed and why.

## Every commit works

Anyone can check out any commit, and it builds, runs and passes the checks. A commit may hold a bug nobody has found yet, but never half-finished work: no "work in progress" commits. Split a big change into steps that each work on their own. If a commit turns out to be broken, a new commit fixes or reverts it; history is never rewritten.

## Branches

| Branch | Holds | Changes come from |
|---|---|---|
| `main` | What is released and live | `testing`, and `fix/<name>` branches for urgent fixes |
| `testing` | The next release, being checked | `development`, and `fix/<name>` branches |
| `development` | Finished work for the next release | `feature/<name>` branches and pull requests from forks |

- **Features, refactors, docs and experiments** start from `development` on a `feature/<name>` branch. Fixing what you find while building is part of the feature.
- **`testing` is the last line of defense.** Nothing broken is expected there. If something slips through, it is fixed on a `fix/<name>` branch from `testing`.
- **An urgent fix to the live release** starts from `main` on a `fix/<name>` branch, with a patch version and a changelog line, and goes back into `main`. It is the only change that skips `testing`.
- Everything else moves up through pull requests: development → testing → main. Nobody pushes to these three branches directly.
- What lands higher up flows back down: when `main` changes, the flow-down workflow opens pull requests from `main` into `testing` and into `development`; when `testing` changes, one into `development`. Merge them soon, so every branch stays up to date. When two are open with the same changes, merge the one from `main` first; the other then has nothing new and can be closed.
- Merge your own branches with a **merge commit**, so every commit is kept. Pull requests from forks are **squashed** into one commit. Rebase is turned off. Merged branches are deleted automatically.

## Releases

1. When `development` has enough for a release, a pull request brings it into `testing`.
2. `testing` is checked: the tests, and the pages in Chrome, Firefox and Safari. Anything found is fixed on a `fix/<name>` branch from `testing` until everything passes.
3. When everything passes, one commit on `testing` sets the version: the number in `package.json`, and "Unreleased" in `CHANGELOG.md` becomes the number and the date. Then run `python tools/build.py`, so the docs show it.
4. A pull request brings `testing` into `main`. GitHub then publishes the release, its zip and the website on its own.
5. The next change on `development` starts a new "Unreleased" heading at the top of the changelog.

If an urgent fix reaches `main` while `testing` already has a version commit waiting, the pull request from `main` into `testing` shows a conflict in `package.json` and `CHANGELOG.md`. Keep both changes: the fix's changelog line, and the higher version.

Merged branches are deleted automatically, but `main`, `testing` and `development` are protected and stay. If one is ever deleted by mistake, the pull request page has a Restore branch button.

Choosing the number, from the "Unreleased" list:

| The list has | 0.1.1 becomes | After 1.0, 1.1.1 becomes |
|---|---|---|
| A change that can break a site using Depth UI, such as a renamed class or function | 0.2.0 | 2.0.0 |
| Something new that breaks nothing | 0.2.0 | 1.2.0 |
| Only fixes | 0.1.2 | 1.1.2 |

Mark a breaking change in the changelog and say how to update, so people know before they move to the new version.

## Fonts, pictures and code from others

Everything in Depth UI can be used in commercial websites and products, so everything added must allow that too.

| Accepted | Not accepted |
|---|---|
| Fonts under the SIL Open Font License | Fonts that are "free for personal use" |
| Code, pictures and textures under MIT, Apache 2.0, BSD or CC0 | GPL, and anything marked non-commercial |

Add a font's copyright line to `src/fonts/OFL.txt`, and credit every outside file with its source in the pull request.

## License

By contributing, you agree that your work is released under the [MIT license](LICENSE), like the rest of the library.
