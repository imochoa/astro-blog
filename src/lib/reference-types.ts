export const REFERENCE_TYPES = [
  "article",
  "blog-post",
  "book",
  "documentation",
  "paper",
  "report",
  "website",
] as const;

export type ReferenceType = (typeof REFERENCE_TYPES)[number];

const REFERENCE_TYPE_LABELS: Record<ReferenceType, string> = {
  article: "Article",
  "blog-post": "Blog post",
  book: "Book",
  documentation: "Documentation",
  paper: "Paper",
  report: "Report",
  website: "Website",
};

const REFERENCE_LINK_LABELS: Record<ReferenceType, string> = {
  article: "Read article",
  "blog-post": "Read blog post",
  book: "View book details",
  documentation: "View documentation",
  paper: "Read paper",
  report: "Read report",
  website: "Visit website",
};

export function getReferenceTypeLabel(type: ReferenceType): string {
  return REFERENCE_TYPE_LABELS[type];
}

export function getReferenceLinkLabel(type: ReferenceType): string {
  return REFERENCE_LINK_LABELS[type];
}
