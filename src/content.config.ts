import { defineCollection, reference } from "astro:content";
import { file, glob } from "astro/loaders";
import { z } from "astro/zod";
import JSON5 from "json5";
import { REFERENCE_TYPES } from "./lib/reference-types";

const json5File = (fileName: string) => file(fileName, { parser: JSON5.parse });

const tags = defineCollection({
  loader: json5File("src/content/tags.json5"),
  schema: z.object({
    name: z.string(),
    description: z.string().optional(),
  }),
});

const people = defineCollection({
  loader: json5File("src/content/people.json5"),
  schema: z.object({
    name: z.string(),
    description: z.string().optional(),
    url: z.array(z.url()).default([]),
  }),
});

const books = defineCollection({
  loader: json5File("src/content/books.json5"),
  schema: z.object({
    title: z.string(),
    description: z.string().optional(),
    authors: z.array(reference("people")).min(1),
    type: z.enum(REFERENCE_TYPES).default("book"),
    url: z.url().optional(),
    isbn: z.string().optional(),
    publishedAt: z.coerce.date().optional(),
    readAt: z.coerce.date().optional(),
  }),
});

const videos = defineCollection({
  loader: json5File("src/content/videos.json5"),
  schema: z.object({
    title: z.string(),
    description: z.string(),
    creators: z.array(reference("people")).min(1),
    url: z.url().optional(),
    duration: z.string().optional(),
    publishedAt: z.coerce.date().optional(),
    watchedAt: z.coerce.date().optional(),
  }),
});

const posts = defineCollection({
  loader: glob({
    base: "./src/content/posts",
    pattern: ["**/*.{md,mdx}", "!**/AGENTS.md"],
  }),
  schema: z.object({
    title: z.string(),
    description: z.string(),
    publishedAt: z.coerce.date(),
    updatedAt: z.coerce.date().optional(),
    draft: z.boolean().default(false),
    tags: z.array(reference("tags")).default([]),
    people: z.array(reference("people")).default([]),
    books: z.array(reference("books")).default([]),
    videos: z.array(reference("videos")).default([]),
    socialImage: z.string().startsWith("/").optional(),
  }),
});

export const collections = { books, people, posts, tags, videos };
