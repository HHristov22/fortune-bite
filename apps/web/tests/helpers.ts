import { randomUUID } from "node:crypto";
import { expect, type Page } from "@playwright/test";
export const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
export const link = (p: Page, name: string) =>
  p.getByRole("link", { name, exact: true });
export async function snap(p: Page, name: string) {
  await p.evaluate(() => document.fonts.ready);
  await p.screenshot({
    path: "test-results/" + name + ".png",
    fullPage: true,
    animations: "disabled",
  });
  expect(
    await p.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    ),
  ).toBeLessThanOrEqual(1);
}
export async function tableCode(p: Page, screenshot?: string) {
  await button(p, "Покани гости").click();
  await button(p, "Генерирай код").click();
  const dialog = p.getByRole("dialog", {
    name: "Код за трапезата",
    exact: true,
  });
  await expect(
    dialog.getByRole("img", { name: "QR код за трапезата" }),
  ).toBeVisible();
  await expect(dialog.getByText("Поканата е активна 24 часа.")).toBeVisible();
  const code = await dialog.locator("strong").innerText();
  if (screenshot) await snap(p, screenshot);
  await dialog.getByRole("button", { name: "Готово" }).click();
  await expect(dialog).toHaveCount(0);
  await p.keyboard.press("Escape");
  await expect(p.getByRole("dialog")).toHaveCount(0);
  return code;
}
export async function menu(p: Page) {
  if (await button(p, "Меню").isVisible()) await button(p, "Меню").click();
  return p.getByRole("navigation", { name: "Меню" });
}
export async function logout(p: Page) {
  await menu(p);
  await button(p, "Изход").click();
  await expect(link(p, "Вход")).toBeVisible();
}
async function currentUser(p: Page) {
  const nav = await menu(p);
  const handle = await nav.locator(".account-summary p").innerText();
  if (await p.getByRole("dialog", { name: "Меню" }).isVisible())
    await p.keyboard.press("Escape");
  return handle.trim();
}
export async function account(p: Page, identity: string | string[]) {
  const names = Array.isArray(identity) ? identity : undefined;
  await p.goto("/");
  await link(p, names ? "Създай акаунт" : "Вход").click();
  if (names)
    for (const [i, label] of [
      "Собствено име",
      "Бащино име",
      "Фамилия",
    ].entries())
      await p.getByLabel(label).fill(names[i]);
  const email = randomUUID() + "@example.test";
  if (names) {
    await p.getByLabel("Имейл", { exact: true }).fill(email);
    await p
      .getByLabel("Пол", { exact: true })
      .selectOption(["Яна", "Мария"].includes(names[0]) ? "female" : "male");
  }
  await expect(p.locator('input[autocomplete="one-time-code"]')).toHaveCount(0);
  if (typeof identity === "string")
    await p
      .getByLabel("Потребителско име или имейл", { exact: true })
      .fill(identity);
  await p.getByLabel("Парола", { exact: true }).fill("abcdefgh");
  if (!names) {
    await button(p, "Влез").click();
    await expect(
      p.getByRole("heading", { name: "Хайде на трапезата!", level: 1 }),
    ).toBeVisible();
    return currentUser(p);
  }
  await p
    .getByRole("radio", {
      name:
        names[0] === "Яна"
          ? "Снежна принцеса"
          : names[0] === "Мария"
            ? "Коледен елф"
            : "Пингвин със слушалки",
      exact: true,
    })
    .check();
  await button(p, "Създай акаунт").click();
  await expect(p.getByLabel("Код от имейла")).toBeVisible();
  await p
    .getByLabel("Код от имейла")
    .fill(await mailboxCode(p, email, "Код за регистрация"));
  await button(p, "Потвърди и влез").click();
  await expect(p.getByText(/Запомни името си за вход/)).toBeVisible();
  await expect(
    p.getByRole("heading", { name: "Хайде на трапезата!", level: 1 }),
  ).toBeVisible();
  return currentUser(p);
}

export const catalogFortunes = [
  "Ще имаш такава имунна система, че грипът покрай теб болничен ще взема!",
  "Каръкът напуска твоята квартира, късметът долу с камион паркира!",
  "Ще стане чудо! Всички от чата ще са свободни за голямата сватба!",
] as const;

// Called from the open fortune editor. Select by full text, never by row order.
export async function chooseFortunes(
  page: Page,
  contributor: string,
  ...texts: string[]
) {
  await button(page, "Добави от каталога").click();
  const catalog = page.getByRole("dialog", { name: "Избери от каталога" });
  const search = catalog.getByRole("searchbox", { name: "Търси късмет" });
  await expect(search).toBeVisible();
  const add = button(page, "Добави избраните");
  await expect(add).toBeDisabled();
  for (const [index, text] of texts.entries()) {
    await search.fill(text.slice(0, 12).toLocaleUpperCase("bg"));
    const choice = catalog.getByRole("checkbox", { name: text, exact: true });
    await choice.check();
    await expect(catalog.getByText("Избрани · " + (index + 1))).toBeVisible();
  }
  const submission = page.waitForRequest(
    (req) => req.method() === "POST" && req.url().endsWith("/fill-builtin"),
  );
  await add.click();
  const payload = (await submission).postDataJSON();
  expect(payload.expected_approval).toBe(false);
  expect(payload.builtin_ids).toHaveLength(texts.length);
  expect(new Set(payload.builtin_ids).size).toBe(texts.length);
  expect(Object.keys(payload.builtin_versions)).toEqual(payload.builtin_ids);
  for (const id of payload.builtin_ids)
    expect(payload.builtin_versions[id]).toBeGreaterThan(0);
  expect(payload).not.toHaveProperty("count");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  for (const text of texts)
    await expect(
      page.locator(".entry").filter({ hasText: text }),
    ).toContainText("От " + contributor);
}

export async function mailboxCode(p: Page, address: string, subject: string) {
  const host =
    process.env.E2E_DOCKER === "1" ? "host.docker.internal" : "127.0.0.1";
  let code: string | undefined;
  await expect
    .poll(async () => {
      const response = await p.request.get(
        `http://${host}:8025/api/v1/messages`,
      );
      const { messages } = await response.json();
      const message = messages.find(
        (m: { To: { Address: string }[]; Subject: string }) =>
          m.To[0].Address === address && m.Subject.includes(subject),
      );
      if (!message) return false;
      const letter = await p.request.get(
        `http://${host}:8025/api/v1/message/${message.ID}`,
      );
      code = (await letter.json()).Text.match(/\b[0-9]{6}\b/)?.[0];
      return Boolean(code);
    })
    .toBe(true);
  return code!;
}
