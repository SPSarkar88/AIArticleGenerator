import { Badge, type BadgeProps } from "@mantine/core";
import { ApiError } from "../api/client";
import { notifications } from "@mantine/notifications";
import { PROJECT_STATUS_LABELS, titleCase } from "../lib/format";

const STATUS_COLORS: Record<string, string> = {
  draft: "gray",
  prompt_generated: "blue",
  prompt_approved: "cyan",
  generating: "indigo",
  article_generated: "teal",
  editing: "violet",
  review_pending: "orange",
  review_completed: "green",
  safety_check_failed: "red",
  finalized: "green",
  allow: "green",
  review: "orange",
  block: "red",
  passed: "green",
  failed: "red",
  running: "blue",
  success: "green",
  pending: "gray",
  accepted: "green",
  rejected: "red",
  edited: "blue",
  critical: "red",
  high: "orange",
  medium: "yellow",
  low: "blue",
  info: "gray",
};

export function StatusBadge({ status, ...props }: { status: string } & Omit<BadgeProps, "color">) {
  return (
    <Badge color={STATUS_COLORS[status] ?? "gray"} variant="light" radius="sm" {...props}>
      {PROJECT_STATUS_LABELS[status] ?? titleCase(status)}
    </Badge>
  );
}

export function notifyError(error: unknown): void {
  if (error instanceof ApiError) {
    const descriptionParts: string[] = [];
    if (error.decision) descriptionParts.push(`Decision: ${error.decision}.`);
    if (error.payload.reason) descriptionParts.push(String(error.payload.reason));
    if (error.categories.length) descriptionParts.push(`Categories: ${error.categories.join(", ")}.`);
    if (error.reasons.length) descriptionParts.push(error.reasons.join(" "));
    if (Array.isArray(error.payload.details)) {
      descriptionParts.push(
        error.payload.details
          .map((item) => {
            const detail = item as { loc?: unknown[]; msg?: string };
            return `${(detail.loc ?? []).join(".")}: ${detail.msg ?? ""}`;
          })
          .join("; "),
      );
    }
    notifications.show({
      title: error.decision === "block" ? "Blocked by safety policy" : "Request failed",
      message: descriptionParts.filter(Boolean).join(" ") || error.message,
      color: error.decision === "block" ? "red" : "orange",
      autoClose: 9000,
    });
    return;
  }
  notifications.show({
    title: "Unexpected error",
    message: error instanceof Error ? error.message : "Something went wrong.",
    color: "red",
  });
}
