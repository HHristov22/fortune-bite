import { expect, test } from "vitest";
import { csrfCookie } from "./client";
test("matches only exact CSRF cookie names", () => {
  expect(csrfCookie("othercsrf=bad; csrf=abc; foo=bar")).toBe("abc");
  expect(csrfCookie("__Host-csrf=xyz")).toBe("xyz");
  expect(csrfCookie("xcsrf=xyz")).toBe("");
});
