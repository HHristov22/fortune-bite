import { test, expect } from "@playwright/test";
import { account, button, link, snap } from "./helpers";
test("account, sign out, new session", async ({ page: p }) => {
  const email = "auth" + Date.now() + "@example.test";
  await p.goto("/");
  await expect(link(p, "Вход")).toBeVisible();
  await expect(p.getByRole("link")).toHaveCount(2);
  await p.keyboard.press("Tab");
  await expect(link(p, "Вход")).toBeFocused();
  for (const width of [360, 390, 768, 1024, 1440]) {
    await p.setViewportSize({ width, height: 800 });
    await snap(p, "welcome" + width);
  }
  await p.setViewportSize({ width: 360, height: 800 });
  await link(p, "Създай акаунт").click();
  await expect(p.getByLabel("Собствено име")).toBeVisible();
  await snap(p, "register");
  const username = await account(p, email, ["Христо", "Кирилов", "Христов"]);
  expect(username).toMatch(/^@hkh\d{4}$/);
  await snap(p, "groups");
  await button(p, "Изход").click();
  await expect(link(p, "Вход")).toBeVisible();
  await p.goto("/groups");
  await expect(link(p, "Вход")).toBeVisible();
  expect(await account(p, email)).toEqual(username);
});
