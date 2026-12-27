# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Single-page static website for a ballet school (Japanese content). Plain HTML, SCSS, Tailwind and vanilla JS; there is no bundler, framework or test suite.

## Commands

Node is pinned to 18.16.0 via Volta.

```sh
npm run watch            # Sass + Tailwind watchers together
npm run format           # eslint --fix, prettier and stylelint --fix over dist/ and src/ (modifies files)

npm run build            # One-off build of both stylesheets, formatted like the committed files
npm run lint             # eslint and stylelint without modifying files

# Check a single file without modifying it
npx eslint dist/scripts/drawer.js
npx stylelint src/styles/object/project/_hero.scss
```

There is no dev server script. The VS Code Live Server port is set to 5502. Serve `dist/` over HTTP rather than opening the file directly, because `script.js` is an ES module.

`lint-staged` is configured in `package.json`, but `.husky/` has no `pre-commit` hook, so nothing runs on commit. Run `npm run format` manually.

## What is source and what is generated

`dist/` is committed and is mostly **hand-edited source**, not build output:

- Edit directly: `dist/index.html`, `dist/scripts/*.js`, `dist/images/`
- Generated, do not edit: `dist/styles/style.css` (from `src/styles/`) and `dist/styles/tailwind.css` (from `src/tailwindcss-input.css`)

Commit the regenerated CSS along with SCSS changes. `npm run watch` writes raw Sass output, which differs in formatting from the committed `style.css`; run `npm run build` before committing to keep diffs small.

`tailwind.css` only contains classes found in `dist/**/*.{html,js}`, so rebuild it after using a new utility class.

`index.html` links both stylesheets with a manual cache-busting query (`?t-202404292317`).

## Styles

- FLOCSS layout: `foundation/`, `layout/` (`l-`), `object/component/` (`c-`), `object/project/` (`p-`), `object/utility/` (`u-`). State classes are `is-*`; JS hooks are `js-*`.
- New partials must be added to `src/styles/style.scss` by hand.
- Styles are mobile-first. Use `@include mq-cdt(tablet)` etc. for media queries. Breakpoints are defined twice, in `$breakpoints-cdt` (`foundation/_variables.scss`) and in `tailwind.config.js` `screens`; keep them in sync. Tailwind's default `sm`/`md`/`lg` do not exist here; use `tablet:`, `laptop:` and so on.
- `tailwind.css` loads after `style.css`, so its preflight and utilities win over SCSS rules of equal specificity.
- Styles shared by the kids and adult class sections live in `object/project/_project.scss` under `.p-classes`, not in the per-section partials.

## Scripts

Third-party libraries (GSAP with ScrollTrigger, SplitType) come from CDN `<script>` tags in `index.html` and are used as globals. There are two kinds of local script:

- `script.js` is the ES module entry point. It imports and calls default-exported init functions (`drawer.js`, `scroll-arrow.js`, `scroll-to-top.js`).
- `loading.js` and `gsap.js` are classic scripts. `loading.js` runs in `<head>` and blocks scrolling until the window `load` event. `gsap.js` holds all scroll-driven animation and must come after the CDN tags.

Animations are bound by class name, so renaming one of these in the HTML silently breaks its effect: `.p-hero` (pin and clip), `.p-header-sticky`, `.p-nav__list`, `.l-negative--parallax img`, `.c-heading-h2` (split into characters), `.cls-1` (hero logo SVG paths).

The `ScrollTrigger.refresh()` call on resize in `gsap.js` was commented out deliberately because it hurt performance on mobile.

## Conventions

Commit messages are in Japanese with a leading gitmoji, e.g. `💄 水曜日のクラス時間を修正`.
