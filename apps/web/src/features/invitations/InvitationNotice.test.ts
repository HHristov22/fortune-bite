import { expect, test } from "vitest";
import { mergeNotice } from "./InvitationNotice";

test("one summary for simultaneous and adjacent invites, then drops withdrawn ones", () => {
  const pending = new Set(["a", "b", "c"]);
  const items = mergeNotice([], pending, [{ id: "a" }, { id: "b" }]);
  expect(items).toHaveLength(2);
  const batch = mergeNotice(items, pending, [{ id: "c" }]);
  expect(batch).toHaveLength(3);
  expect(mergeNotice(batch, pending, [])).toBe(batch);
  expect(mergeNotice(batch, new Set(["a"]), [])).toEqual([{ id: "a" }]);
  expect(mergeNotice([], pending, [])).toEqual([]);
});
