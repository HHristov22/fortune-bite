import { test, expect } from "@playwright/test";
import { account, button, link } from "./helpers";

test("the remaining guest takes over when the owner leaves", async ({
  browser,
}) => {
  const host = await browser.newPage();
  const guest = await browser.newPage();
  await account(host, ["Мария", "Петрова", "Христова"]);
  await account(guest, ["Яна", "Петрова", "Николова"]);
  await link(host, "Сложи трапеза").click();
  await host.getByLabel("Име на трапезата").fill("Приятели");
  await button(host, "Сложи трапеза").click();
  const code = await host.locator("dialog strong").innerText();
  await button(host, "Готово").click();
  await link(guest, "Седни на трапезата").click();
  await guest.getByLabel("Код за трапезата").fill(code);
  await button(guest, "Седни на трапезата").click();
  await expect(guest.getByText("Гостенка", { exact: true })).toBeVisible();
  await host.bringToFront();
  await button(host, "Стани от трапезата").click();
  const dialog = host.getByRole("dialog");
  await expect(dialog).toContainText("Случайно избран гост");
  await dialog.getByRole("button", { name: "Стани от трапезата" }).click();
  await expect(
    host.getByRole("heading", { name: "Хайде на трапезата!" }),
  ).toBeVisible();
  await guest.bringToFront();
  await guest.reload();
  await expect(guest.getByText("Чорбаджийка", { exact: true })).toBeVisible();
  await button(guest, "Стани от трапезата").click();
  await expect(guest.getByRole("dialog")).toContainText("няма друг човек");
  await Promise.all([host.close(), guest.close()]);
});
