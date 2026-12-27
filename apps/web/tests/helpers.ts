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
  if (names) {
    await p
      .getByLabel("Имейл", { exact: true })
      .fill(randomUUID() + "@example.test");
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
      p.getByRole("heading", { name: /^(Хайде на трапезата!|Моите трапези)$/ }),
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
  await expect(p.getByText(/Запомни името си за вход/)).toBeVisible();
  await expect(
    p.getByRole("heading", { name: /^(Хайде на трапезата!|Моите трапези)$/ }),
  ).toBeVisible();
  return currentUser(p);
}
