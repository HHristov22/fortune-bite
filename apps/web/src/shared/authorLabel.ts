import type { components } from "../api/generated/types";

type Result = components["schemas"]["Result"];
export function authorLabel(item: Pick<Result, "author_name">) {
  return "От " + (item.author_name || "гост");
}
