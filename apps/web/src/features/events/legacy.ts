import type { Celebration } from "../../shared/api/events";

// Older published occasions without a deadline can only be closed.
export function requiresManualClose(event: Celebration) {
  return (
    !event.read_only &&
    !event.ends_at &&
    (event.status === "open" || event.status === "scheduled")
  );
}
