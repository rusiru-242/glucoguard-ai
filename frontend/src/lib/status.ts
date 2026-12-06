import type { Status } from "@/api/types";

export const STATUS_LABEL: Record<Status, string> = {
  ok: "Estimate available",
  not_applicable: "Not applicable",
  insufficient_data: "Insufficient data",
  invalid: "Invalid input",
};
