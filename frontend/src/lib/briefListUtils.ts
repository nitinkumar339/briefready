import { TO_BE_CONFIRMED } from "@/types/analysis";

/**
 * Parse a newline-delimited list input into individual string entries.
 * Never splits on commas, semicolons, or currency formatting.
 * Empty inputs fall back to `[TO_BE_CONFIRMED]`.
 */
export function parseLineList(raw: string): string[] {
  const items = raw
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  return items.length > 0 ? items : [TO_BE_CONFIRMED];
}

/**
 * Format a `ProjectBrief` list field for multiline line-per-item editing.
 * Preserves commas and punctuation inside each individual item.
 */
export function formatListItemsForEditing(
  items: readonly string[] | null | undefined
): string {
  if (!items || items.length === 0) {
    return TO_BE_CONFIRMED;
  }
  const cleaned = items.map((item) => item.trim()).filter(Boolean);
  return cleaned.length > 0 ? cleaned.join("\n") : TO_BE_CONFIRMED;
}
