import { randomUUID } from "node:crypto";
import { test, expect } from "@playwright/test";
import {
  account,
  button,
  link,
  snap,
  menu,
  logout,
  mailboxCode,
} from "./helpers";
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
  await expect(p.getByLabel("Имейл", { exact: true })).toHaveAttribute(
    "required",
    "",
  );
  await expect(p.getByLabel("Пол", { exact: true })).toHaveValue("");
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
  await expect(button(p, "Потвърди имейла")).toHaveCount(0);
  await button(p, "Редактирай профила").click();
  await p.getByLabel("Пол", { exact: true }).selectOption("female");
  await p.getByLabel("Текуща парола").fill("wrong-pass");
  await button(p, "Запази").click();
  await expect(p.getByRole("alert")).toHaveText("Паролата е грешна.");
  await expect(p).toHaveURL(/\/profile$/);
  await p.getByLabel("Текуща парола").fill("abcdefgh");
  await button(p, "Запази").click();
  await expect(p.getByText("Жена", { exact: true })).toBeVisible();
  await snap(p, "profile");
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
    p.getByRole("heading", { name: "Хайде на трапезата!", level: 1 }),
  ).toBeVisible();
  await p.reload();
  await expect(
    p.getByRole("heading", { name: "Хайде на трапезата!", level: 1 }),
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
  const email = await p.locator(".profile-details p").first().innerText();
  await expect(button(p, "Ключ за възстановяване")).toHaveCount(0);
  await expect(p.getByText("Възстановяване на паролата")).toHaveCount(0);
  await logout(p);
  await link(p, "Вход").click();
  await p
    .getByLabel("Потребителско име или имейл", { exact: true })
    .fill(username);
  await button(p, "Забравена парола?").click();
  await p.getByLabel("Имейл", { exact: true }).fill(email);
  await button(p, "Изпрати код").click();
  await expect(p.getByLabel("Код от имейла")).toBeVisible();
  await expect(button(p, "Промени имейла")).toHaveCount(0);
  await expect(p.getByText(/ключ за възстановяване/i)).toHaveCount(0);
  await p
    .getByLabel("Код от имейла")
    .fill(await mailboxCode(p, email, "смяна на паролата"));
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
  const remove = button(p, "Изтрий акаунта");
  await expect(remove).toHaveCSS("background-color", "rgb(181, 31, 52)");
  await snap(p, "security-action");
  await remove.click();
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
  await button(page, "Стар профил без имейл?").click();
  await expect(
    page.getByLabel("Потребителско име", { exact: true }),
  ).toHaveValue("");
});

test("registration needs a valid code and rejects an already verified email", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const email = randomUUID() + "@example.test";
  await page.goto("/register");
  await page.getByLabel("Собствено име").fill("Христо");
  await page.getByLabel("Бащино име").fill("Кирилов");
  await page.getByLabel("Фамилия").fill("Христов");
  await page.getByLabel("Пол", { exact: true }).selectOption("male");
  await page.getByLabel("Имейл", { exact: true }).fill(email);
  await page.getByLabel("Парола", { exact: true }).fill("new-password");
  await page.getByRole("radio", { name: "Дядо Коледа", exact: true }).check();
  await button(page, "Създай акаунт").click();
  const field = page.getByLabel("Код от имейла");
  await expect(field).toBeFocused();
  await expect(
    page.getByRole("button", { name: /Изпрати отново/ }),
  ).toBeDisabled();
  await expect(page.getByText(/само в локалната тестова поща/)).toBeVisible();
  await snap(page, "registration-code");
  const code = await mailboxCode(page, email, "Код за регистрация");
  await field.fill(code === "000000" ? "111111" : "000000");
  await button(page, "Потвърди и влез").click();
  await expect(page.getByRole("alert")).toContainText("Кодът е грешен");
  expect((await page.request.get("/api/v1/me")).status()).toBe(401);
  await field.fill(code);
  await button(page, "Потвърди и влез").click();
  await expect(page.getByText(/Запомни името си за вход/)).toBeVisible();
  expect(
    (await (await page.request.get("/api/v1/me")).json()).email_verified,
  ).toBe(true);
  await logout(page);
  await link(page, "Създай акаунт").click();
  for (const label of ["Собствено име", "Бащино име", "Фамилия"])
    await page.getByLabel(label).fill("Иван");
  await page.getByLabel("Пол", { exact: true }).selectOption("male");
  await page.getByLabel("Имейл", { exact: true }).fill(email);
  await page.getByLabel("Парола", { exact: true }).fill("new-password");
  await page.getByRole("radio", { name: "Дядо Коледа", exact: true }).check();
  await button(page, "Създай акаунт").click();
  await expect(page.getByRole("alert")).toContainText(
    "Този имейл вече се използва",
  );
  await expect(field).toHaveCount(0);
});
