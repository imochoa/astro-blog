# astro-blog

An [Astro](https://astro.build) site with a fully containerized dev environment.

## Getting started

Open the folder in an editor with Dev Containers support and **Reopen in Container**,
or bring it up from the terminal:

```sh
just up          # devcontainer up (podman)
```

The container is built from [`.devcontainer/Dockerfile`](.devcontainer/Dockerfile) —
no devcontainer _features_, everything is a normal container instruction. It ships
Node 24, Bun, `just`, and `pre-commit`.

From a local VS Code window, run the **Dev Container: Create or start** task to
invoke `just up`. Once attached to the container, the other VS Code tasks wrap
the corresponding `just` recipes. The **Blog: Debug in Chrome** launch profile
starts the Astro development server through `just dev` before opening the site.

## Common tasks

Run these **inside the container** (`just` with no args lists everything):

| Recipe             | What it does                                               |
| ------------------ | ---------------------------------------------------------- |
| `just dev`         | Start Astro in the foreground on http://localhost:4321     |
| `just build`       | Production build                                           |
| `just check`       | `astro check` (diagnostics / types)                        |
| `just check-links` | Build and validate internal links and heading fragments    |
| `just format`      | Prettier write                                             |
| `just lint`        | ESLint                                                     |
| `just fix`         | Prettier + ESLint auto-fix                                 |
| `just hooks`       | Configure the versioned devcontainer-aware Git hook        |
| `just ci`          | Full validation, production build, and internal link check |

## Writing posts

Add posts as MDX files under `src/content/posts/`. The filename becomes the
post ID and URL. Frontmatter follows this shape:

```mdx
---
title: My post
description: A short summary.
publishedAt: 2026-08-18
updatedAt: 2026-08-20 # optional
socialImage: /social/my-post.png # optional; place the file under public/
tags:
  - astro
books:
  - lazyvim # optional written reference from src/content/books.json5
videos:
  - 20260831-tagging # optional reference to src/content/videos.json5
draft: false
---
```

Define tags once in `src/content/tags.json5`. The build fails if a post
references a tag that is not defined there. Post-specific assets can live under
`src/content/posts/assets/` and be imported from MDX with the `@posts/*` alias.
The blog index uses Astro's built-in pagination, with the page size configured
in `src/lib/posts.ts`.

Written works and videos are reference data rather than posts. Add written
references to `src/content/books.json5` and videos to
`src/content/videos.json5`, then list their IDs in a post's `books` or `videos`
frontmatter. A written reference can set `type` to `article`, `blog-post`,
`book`, `documentation`, `paper`, `report`, or `website`; entries without a
`type` default to `book`. The build fails if any of those references, or a
reference's people, point to a missing entry. The post gets a standard list of
the referenced items, and each generated reference page lists the posts that
mention it. Author and creator IDs come from
`src/content/people.json5`.

Write math with `$...$` or `$$...$$`; it is rendered to local KaTeX HTML and
MathML during the build. The Sätteri compatibility bridge is explained in
[`docs/markdown-math.md`](docs/markdown-math.md).

## Pulling posts from Joplin

[`scripts/pull-joplin.py`](scripts/pull-joplin.py) reads selected notes directly
from Joplin Desktop's Web Clipper REST API. Run it on the host, where the desktop
application is available. It requires [uv](https://docs.astral.sh/uv/) and reads
the API token from the environment:

```sh
export JOPLIN_TOKEN='token from Joplin Web Clipper settings'
just joplin-list --search "part of a note title"
```

Add the resulting note ID and its destination to
[`joplin-notes.toml`](joplin-notes.toml):

```toml
[[notes]]
id = "0123456789abcdef0123456789abcdef"
path = "src/content/posts/example.md"
```

Pulling is a dry run by default. Pass `--no-dry-run` to write the Markdown and
any attached resources:

```sh
just joplin-pull
just joplin-pull --no-dry-run
```

The note body is written as-is, so a note destined for the posts collection must
contain the frontmatter described above. Attached Joplin resources are placed in
a sibling `<post>.assets/` directory and their `:/resource-id` links are
rewritten. Joplin links to other notes are left unchanged and reported as
warnings. The script does not perform two-way synchronization or delete local
files.

## Discovery and metadata

Production builds generate `/sitemap-index.xml`, `/robots.txt`, and `/rss.xml`.
The shared layout provides canonical URLs, Open Graph and Twitter metadata, RSS
and sitemap discovery links, and `BlogPosting` structured data for posts.

## Search

Pagefind builds the search index into `dist/pagefind/` after every production
build. In development, `astro-pagefind` serves the most recently built index
from `dist/` through the Astro dev server. Run `bun run build` after changing
published content when you need to refresh development search results.

## CI

There is no external CI service. `just ci` **is** the gate, and it runs in the same
devcontainer used for development, so local and CI results are identical. From the host:

```sh
just ci-container   # boots the devcontainer, then runs `just ci` inside it
```

`just hooks` configures Git to use the versioned `.githooks/pre-commit`
wrapper. A host-side `git commit` starts or reuses the devcontainer and runs
checks there; inside the devcontainer, it runs `pre-commit` directly. The full
CI gate builds the static site and then uses Linkinator to check internal URLs,
assets, and server-rendered heading fragments.

## Nginx deployment

Build the site, copy `dist/` to the web root, and follow
[`docs/nginx-traefik.md`](docs/nginx-traefik.md). The guide keeps TLS and public
routing in Traefik while Nginx serves the static files over its internal container
network. It covers clean Astro routes, the custom 404 page, caching, compression,
security headers, the Hoppscotch iframe CSP allowlist, and the WebAssembly MIME
type.

## Dependency updates

[`renovate.json`](renovate.json) configures Renovate to keep npm dependencies and the
Node base image up to date. Point your Renovate app/self-hosted runner at the repo.

## Package manager

Bun, pinned by the `oven/bun` image tag in `.devcontainer/Dockerfile`. Node remains the runtime for Astro and the scripts.
