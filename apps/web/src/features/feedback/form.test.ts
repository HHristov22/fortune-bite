import { expect, test } from "vitest";
import { feedbackInput } from "./form";

test("an identical feedback retry reuses its ID and an edited message gets a new ID", () => {
  const draft = {
    kind: "opinion",
    message: "Харесва ми",
    rating: 4,
    area: "draw",
  } as const;
  const first = feedbackInput(draft);
  expect(first).not.toHaveProperty("area");
  expect(feedbackInput(draft, first)).toEqual(first);
  expect(feedbackInput({ ...draft, rating: 5 }, first).request_id).not.toBe(
    first.request_id,
  );
  expect(
    feedbackInput({ ...draft, message: "Отлично" }, first).request_id,
  ).not.toBe(first.request_id);
});

test("problem reports include the selected area and cannot carry an old rating", () => {
  const draft = {
    kind: "problem",
    message: "Няма звук",
    rating: 1,
    area: "voice",
  } as const;
  const first = feedbackInput(draft);
  expect(first.area).toBe("voice");
  expect(first).not.toHaveProperty("rating");
  expect(feedbackInput({ ...draft, area: "draw" }, first).request_id).not.toBe(
    first.request_id,
  );
});
