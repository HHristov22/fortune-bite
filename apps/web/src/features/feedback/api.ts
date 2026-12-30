import { write } from "../../shared/api/endpoints";
import type { Input } from "./form";

export function submitFeedback(body: Input) {
  return write("post", "/feedback", { body });
}
