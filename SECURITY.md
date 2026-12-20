# Security

## Reporting a problem

If you find a way Depth UI could be used to harm a site or its visitors, please tell us privately, not in a public issue.

1. Open the repo's **Security** tab.
2. Choose **Report a vulnerability**.
3. Say what you found, how to make it happen, and which version you used.

Only the maintainers see the report. We reply as soon as we can, work on the fix with you there, and tell you when it is out. If you like, we credit you in the changelog.

## What is in scope

- The library: the CSS and JavaScript in `dist/` and `src/`, as served from the CDN or the release zip.
- The docs and examples on the project's website.
- The GitHub workflows in `.github/`.

Out of scope:

- A site using Depth UI against the docs, such as putting a visitor's text into an HTML string for `render()`.
- Problems in browsers, the CDN or GitHub themselves.
- The Blender scripts in `render-kit/`, which only run on your own computer.

## Fixes

Fixes go out as patch releases, such as 0.2.1, and the changelog says what was fixed. Only the latest release gets fixes, so keep your site on it. A CDN link like `@0.2` gets patch releases on its own.
