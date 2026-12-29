import { afterEach, expect, test, vi } from "vitest";
import { account, login } from "./api";
import { groups } from "../groups/api";
afterEach(() => vi.unstubAllGlobals());

test("a lost session signals the app but a signed-out profile lookup and login failure do not", async () => {
  const dispatchEvent = vi.fn();
  vi.stubGlobal("window", { dispatchEvent });
  vi.stubGlobal("document", { cookie: "" });
  vi.stubGlobal("fetch", async () => new Response(null, { status: 401 }));
  await expect(account.load()).rejects.toMatchObject({ status: 401 });
  await expect(
    login(
      { identifier: "test", password: "test-password" },
      new AbortController().signal,
    ),
  ).rejects.toMatchObject({ status: 401 });
  expect(dispatchEvent).not.toHaveBeenCalled();
  await expect(groups.load()).rejects.toMatchObject({ status: 401 });
  expect(dispatchEvent).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({ type: "session-ended" }),
  );
});
