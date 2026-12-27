import console from "node:console";
import { readdir, readFile, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import process from "node:process";
import { isDeepStrictEqual } from "node:util";
import JSON5 from "json5";
import prettier from "prettier";

async function collectJson5Files(inputs) {
  const files = [];

  async function visit(input) {
    const inputStat = await stat(input);
    if (inputStat.isFile()) {
      if (input.endsWith(".json5")) files.push(input);
      return;
    }
    if (!inputStat.isDirectory()) return;

    const entries = await readdir(input, { withFileTypes: true });
    entries.sort((left, right) => left.name.localeCompare(right.name));

    for (const entry of entries) {
      if (entry.isDirectory() || entry.isFile()) {
        await visit(path.join(input, entry.name));
      }
    }
  }

  for (const input of inputs) await visit(input);
  return files;
}

function findRootObject(source) {
  const value = JSON5.parse(source);
  if (value === null || Array.isArray(value) || typeof value !== "object") {
    throw new Error("expected a top-level object");
  }

  let quote;
  let lineComment = false;
  let blockComment = false;
  let rootStart = -1;
  let rootEnd = -1;
  let depth = 0;
  const commas = [];

  for (let index = 0; index < source.length; index += 1) {
    const character = source[index];
    const next = source[index + 1];

    if (quote) {
      if (character === "\\") index += 1;
      else if (character === quote) quote = undefined;
      continue;
    }
    if (lineComment) {
      if (character === "\n" || character === "\r") lineComment = false;
      continue;
    }
    if (blockComment) {
      if (character === "*" && next === "/") {
        blockComment = false;
        index += 1;
      }
      continue;
    }
    if (character === "/" && next === "/") {
      lineComment = true;
      index += 1;
      continue;
    }
    if (character === "/" && next === "*") {
      blockComment = true;
      index += 1;
      continue;
    }
    if (character === '"' || character === "'") {
      quote = character;
      continue;
    }

    if (rootStart === -1) {
      if (character === "{") {
        rootStart = index;
        depth = 1;
      }
      continue;
    }

    if (character === "{" || character === "[") {
      depth += 1;
    } else if (character === "}" || character === "]") {
      depth -= 1;
      if (depth === 0) {
        rootEnd = index;
        break;
      }
    } else if (character === "," && depth === 1) {
      commas.push(index);
    }
  }

  if (rootStart === -1 || rootEnd === -1) {
    throw new Error("could not locate the top-level object");
  }

  return { rootStart, rootEnd, commas };
}

// Keep comments on the same line as an opening brace or comma attached to the
// preceding token. A newline and comments after it belong to the next entry.
function findInlineCommentEnd(source, start, limit) {
  let cursor = start;
  let foundComment = false;

  while (cursor < limit) {
    while (source[cursor] === " " || source[cursor] === "\t") cursor += 1;

    if (source[cursor] === "/" && source[cursor + 1] === "/") {
      foundComment = true;
      cursor += 2;
      while (
        cursor < limit &&
        source[cursor] !== "\n" &&
        source[cursor] !== "\r"
      ) {
        cursor += 1;
      }
      break;
    }

    if (source[cursor] === "/" && source[cursor + 1] === "*") {
      foundComment = true;
      const end = source.indexOf("*/", cursor + 2);
      if (end === -1 || end >= limit) throw new Error("unterminated comment");
      cursor = end + 2;
      continue;
    }

    break;
  }

  return foundComment ? cursor : start;
}

function parseEntry(source) {
  const entry = JSON5.parse(`{${source}\n}`);
  const keys = Object.keys(entry);
  if (keys.length !== 1) throw new Error("could not isolate a top-level entry");
  return { key: keys[0], source, suffix: "" };
}

function sortTopLevelKeys(source) {
  const { rootStart, rootEnd, commas } = findRootObject(source);
  const rootPrefixEnd = findInlineCommentEnd(source, rootStart + 1, rootEnd);
  const rootPrefix = source.slice(rootStart + 1, rootPrefixEnd);
  const entries = [];
  let entryStart = rootPrefixEnd;

  for (const comma of commas) {
    const suffixEnd = findInlineCommentEnd(source, comma + 1, rootEnd);
    const entry = parseEntry(source.slice(entryStart, comma));
    entry.suffix = source.slice(comma + 1, suffixEnd);
    entries.push(entry);
    entryStart = suffixEnd;
  }

  const finalSource = source.slice(entryStart, rootEnd);
  const finalValue = JSON5.parse(`{${finalSource}\n}`);
  const finalKeys = Object.keys(finalValue);
  let footer = "";
  let hadTrailingComma = false;

  if (finalKeys.length === 1) {
    entries.push({ key: finalKeys[0], source: finalSource, suffix: "" });
  } else if (finalKeys.length === 0) {
    footer = finalSource;
    hadTrailingComma = entries.length > 0;
  } else {
    throw new Error("could not isolate the final top-level entry");
  }

  entries.sort((left, right) =>
    left.key < right.key ? -1 : left.key > right.key ? 1 : 0,
  );

  const body = entries
    .map((entry, index) => {
      const comma = hadTrailingComma || index < entries.length - 1 ? "," : "";
      return `${entry.source}${comma}${entry.suffix}`;
    })
    .join("");

  return `${source.slice(0, rootStart + 1)}${rootPrefix}${body}${footer}${source.slice(rootEnd)}`;
}

async function sortFile(file) {
  const source = await readFile(file, "utf8");
  const sorted = sortTopLevelKeys(source);
  const prettierConfig = (await prettier.resolveConfig(file)) ?? {};
  const formatted = await prettier.format(sorted, {
    ...prettierConfig,
    filepath: file,
  });

  if (formatted === source) return;
  // Sorting may only reorder entries. Refuse to write if any value changed.
  if (!isDeepStrictEqual(JSON5.parse(formatted), JSON5.parse(source))) {
    throw new Error(`${file}: sorting would change the data, not written`);
  }
  await writeFile(file, formatted);
  console.log(`Sorted ${file}`);
}

try {
  const inputs = process.argv.slice(2);
  const files = await collectJson5Files(inputs.length > 0 ? inputs : ["src"]);
  for (const file of files) await sortFile(file);
} catch (error) {
  console.error(error instanceof Error ? error.message : error);
  process.exitCode = 1;
}
