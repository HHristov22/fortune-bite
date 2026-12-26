import { test, expect } from "@playwright/test";
import { account, button, link, snap, menu, logout } from "./helpers";
test("account, sign out, new session", async ({ page: p, browserName }) => {
  await p.goto("/");
  await expect(link(p, "Вход")).toBeVisible();
  await expect(p.getByRole("link")).toHaveCount(2);
  await p.keyboard.press(
    browserName === "webkit" && process.platform === "darwin"
      ? "Alt+Tab"
      : "Tab",
  );
  await expect(link(p, "Вход")).toBeFocused();
  for (const width of [360, 390, 768, 1024, 1440]) {
    await p.setViewportSize({ width, height: 800 });
    await snap(p, "welcome" + width);
  }
  await p.setViewportSize({ width: 720, height: 1300 });
  const zoom = await p.addStyleTag({ content: "body{zoom:2}" });
  await snap(p, "welcome-zoom");
  for (const link of await p.getByRole("link").all()) {
    const rect = await link.boundingBox();
    expect(rect).not.toBeNull();
    expect(rect!.x).toBeGreaterThanOrEqual(0);
    expect(rect!.x + rect!.width).toBeLessThanOrEqual(720);
  }
  await zoom.evaluate((style) => (style as HTMLStyleElement).remove());
  await p.setViewportSize({ width: 360, height: 800 });
  await link(p, "Създай акаунт").click();
  await expect(p.getByLabel("Собствено име")).toBeVisible();
  await expect(p.getByRole("dialog", { name: "Създай акаунт" })).toBeVisible();
  await expect(p.getByRole("radio")).toHaveCount(20);
  await expect(p.locator("input[name=avatar_id]:checked")).toHaveCount(0);
  const portraits = p.locator(".avatar-grid img");
  await expect(portraits).toHaveCount(20);
  const sources = await portraits.evaluateAll(async (images) =>
    Promise.all(
      images.map(async (image) => {
        const portrait = image as HTMLImageElement;
        await portrait.decode();
        return portrait.currentSrc;
      }),
    ),
  );
  expect(new Set(sources).size).toBe(20);
  await snap(p, "register");
  await p.keyboard.press("Escape");
  await expect(link(p, "Създай акаунт")).toBeFocused();
  const username = await account(p, ["Христо", "Кирилов", "Христов"]);
  expect(username).toMatch(/^@hrh\d{4}$/);
  await snap(p, "groups");
  await menu(p);
  await snap(p, "menu");
  await link(p, "Моят профил").click();
  await expect(p.locator("main").getByText(username)).toBeVisible();
  await button(p, "Смени героя").click();
  await expect(
    p.getByRole("radio", { name: "Пингвин със слушалки", exact: true }),
  ).toBeChecked();
  await p.getByRole("radio", { name: "Снежна принцеса", exact: true }).check();
  await snap(p, "avatars");
  await button(p, "Запази героя").click();
  await expect(p.getByRole("dialog")).toHaveCount(0);
  await p.reload();
  await button(p, "Смени героя").click();
  await expect(
    p.getByRole("radio", { name: "Снежна принцеса", exact: true }),
  ).toBeChecked();
  await p.keyboard.press("Escape");
  await logout(p);
  await expect(link(p, "Вход")).toBeVisible();
  await p.goto("/groups");
  await expect(link(p, "Вход")).toBeVisible();
  expect(await account(p, username.slice(1))).toEqual(username);
  await logout(p);
  await link(p, "Вход").click();
  await p
    .getByLabel("Потребителско име или имейл", { exact: true })
    .fill(username);
  await p.getByLabel("Парола", { exact: true }).fill("abcdefgh");
  await button(p, "Влез").click();
  await expect(
    p.getByRole("heading", { name: /^(Хайде на трапезата!|Моите трапези)$/ }),
  ).toBeVisible();
  await p.reload();
  await expect(
    p.getByRole("heading", { name: /^(Хайде на трапезата!|Моите трапези)$/ }),
  ).toBeVisible();
  const cookies = await p.context().cookies();
  const session = cookies.find((cookie) => cookie.name === "session");
  expect(session?.httpOnly).toBe(true);
  expect(Math.abs(session!.expires - Date.now() / 1000 - 604800)).toBeLessThan(
    30,
  );
});

for (const route of ["/login", "/register"]) {
  test("password visibility on " + route, async ({ page }) => {
    await page.goto(route);
    const field = page.getByLabel("Парола", { exact: true });
    await field.fill("abcdefgh");
    await expect(field).toHaveAttribute("type", "password");
    await button(page, "Покажи паролата").click();
    await expect(field).toHaveAttribute("type", "text");
    await button(page, "Скрий паролата").click();
    await expect(field).toHaveAttribute("type", "password");
    await expect(field).toHaveValue("abcdefgh");
  });
}

test("recover password, sign out everywhere and close account", async ({
  page: p,
}) => {
  const username = await account(p, ["Христо", "Кирилов", "Христов"]);
  await menu(p);
  await link(p, "Моят профил").click();
  await button(p, "Ключ за възстановяване").click();
  await p.getByLabel("Текуща парола").fill("abcdefgh");
  await button(p, "Създай ключ").click();
  const key = await p.locator("dialog code").innerText();
  await button(p, "Готово").click();
  await logout(p);
  await link(p, "Вход").click();
  await p
    .getByLabel("Потребителско име или имейл", { exact: true })
    .fill(username);
  await button(p, "Забравена парола?").click();
  await p.getByLabel("Ключ за възстановяване").fill(key);
  const replacement = "abcdefgh9";
  await p.getByLabel("Нова парола", { exact: true }).fill(replacement);
  await button(p, "Запази и влез").click();
  await menu(p);
  await link(p, "Моят профил").click();
  await button(p, "Изход от всички устройства").click();
  await link(p, "Вход").click();
  await p
    .getByLabel("Потребителско име или имейл", { exact: true })
    .fill(username);
  await p.getByLabel("Парола", { exact: true }).fill(replacement);
  await button(p, "Влез").click();
  await menu(p);
  await link(p, "Моят профил").click();
  await button(p, "Изтрий акаунта").click();
  await p.getByLabel("Текуща парола").fill(replacement);
  await button(p, "Изтрий окончателно").click();
  await expect(link(p, "Вход")).toBeVisible();
});

test("email sign-in stays on the same form after a rejected password", async ({
  page,
}) => {
  await page.goto("/login");
  const field = page.getByLabel("Потребителско име или имейл", { exact: true });
  await field.fill("nobody@example.test");
  await page.getByLabel("Парола", { exact: true }).fill("abcdefgh");
  const result = page.waitForResponse((r) => r.url().endsWith("/auth/login"));
  await button(page, "Влез").click();
  expect((await result).status()).toBe(401);
  await expect(field).toHaveValue("nobody@example.test");
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByLabel("Код от имейла")).toHaveCount(0);
  await button(page, "Забравена парола?").click();
  await expect(page.getByLabel("Имейл", { exact: true })).toHaveValue(
    "nobody@example.test",
  );
});
