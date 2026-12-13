export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatTokens(value: number | null | undefined): string {
  if (value === null || value === undefined) return "Not reported";
  return value.toLocaleString();
}

export function formatCost(value: number | null | undefined, currency = "USD"): string {
  if (value === null || value === undefined) return "—";
  const symbol = currency === "USD" ? "$" : "";
  return `${symbol}${value.toFixed(value < 0.01 ? 6 : 4)}`;
}

export function titleCase(value: string): string {
  return value
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

export function truncate(value: string, max = 120): string {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

// Matches a leading YAML frontmatter block and the newline that follows it.
const FRONTMATTER_RE = /^---[ \t]*\r?\n[\s\S]*?\r?\n---[ \t]*(?:\r?\n|$)/;

export function stripFrontmatter(content: string): string {
  const match = content.match(FRONTMATTER_RE);
  return match ? content.slice(match[0].length) : content;
}

export const PROJECT_STATUS_LABELS: Record<string, string> = {
  draft: "Draft",
  prompt_generated: "Prompt generated",
  prompt_approved: "Prompt approved",
  generating: "Generating",
  article_generated: "Article generated",
  editing: "Editing",
  review_pending: "Review pending",
  review_completed: "Review completed",
  safety_check_failed: "Safety check failed",
  finalized: "Finalized",
};

export const TASK_LABELS: Record<string, string> = {
  prompt_generation: "Prompt generation",
  prompt_refinement: "Prompt refinement",
  outline_generation: "Outline generation",
  article_writing: "Article writing",
  section_regeneration: "Section regeneration",
  article_review: "Independent review",
  safety_classification: "Safety classification",
  research_synthesis: "Research synthesis",
  metadata_generation: "Metadata generation",
};
