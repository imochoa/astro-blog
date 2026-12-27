# TODO

Open items from the repository audit of 2026-12-27. Nothing here is broken;
each item is a decision that was put off.

## HSTS is not live yet

The header is merged in the server configuration, but the server still runs the
old file.

- [ ] Pull the server configuration on the host and restart Nginx, then check:
      `curl -sI https://blog.imochoa.com/ | grep -i strict-transport`

## Nerd Fonts are shipped but not used

`public/fonts/nerd-fonts/` (4.2 MB) and the four `@font-face` rules at the top
of `src/styles/global.css` are kept on purpose. No `font-family` names
`"FiraCode Nerd Font Web"` or `"JetBrainsMono Nerd Font Web"`, and `--font-mono`
lists system fonts only, so browsers never download the files.

- [ ] Add one of them to `--font-mono`, or delete the folder and the rules.

## Leftovers to clean up

Each was checked with `git grep` and has no user.

- [ ] `src/assets/old-logo.svg`
- [ ] `public/social/default-og.svg`, and the SVG text branch that writes it in
      `scripts/generate-assets.mjs` (only the PNG is referenced)
- [ ] `src/components/ui/WideContent.astro` and the `.prose-wide` rules in
      `src/styles/global.css`
- [ ] The `showTags` prop of `PostCard.astro` and `PostList.astro` (never passed)
- [ ] `.actions` in `src/pages/404.astro`
- [ ] The commented-out contact cards in `src/pages/contact.astro`
- [ ] The two commented-out `jsx` lines in `tsconfig.json`

## Left as they are

- `Book.astro`, `Person.astro` and `Video.astro` are near-copies. They stay
  separate: each is the MDX name used in posts and each fails the build on an
  unknown id.
- `TableOfContents.astro` renders its list twice (desktop and mobile). One copy
  would need a new component file or would change how the list opens on phones.
- The home-page animation data (`3d-magic-frames.txt`) is 251 KB. It is cached
  for a year after the first visit; making it smaller means dropping frames.
