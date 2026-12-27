import { test, expect, type Page } from "@playwright/test";
import { account, button, logout } from "./helpers";

// Headless browsers keep both tabs visible. Trigger the page lifecycle only,
// leaving the real inbox reads, stream and delivery to the application.
async function setHidden(page: Page, hidden: boolean) {
  await page.evaluate((hidden) => {
    Object.defineProperty(document, "hidden", {
      configurable: true,
      value: hidden,
    });
    Object.defineProperty(document, "visibilityState", {
      configurable: true,
      value: hidden ? "hidden" : "visible",
    });
    document.dispatchEvent(new Event("visibilitychange"));
  }, hidden);
}

test("a returning tab summarizes new invitations and synchronizes with an active tab", async ({
  browser,
}) => {
  const guestSession = await browser.newContext();
  const returning = await guestSession.newPage();
  const username = await account(returning, ["Мария", "Иванова", "Николова"]);
  const count = (tab: Page) => tab.locator(".menu-count:visible");
  await expect(count(returning)).toHaveText("0");
  await setHidden(returning, true);
  const active = await guestSession.newPage();
  await active.goto("/groups");
  await expect(count(active)).toHaveText("0");

  const host = await browser.newPage();
  await account(host, ["Христо", "Кирилов", "Христов"]);
  for (const name of ["Зимна трапеза", "Край елхата"]) {
    await host.goto("/groups/new");
    await host.getByLabel("Име на трапезата").fill(name);
    await host
      .getByLabel("Кога ще вдигнем трапезата?")
      .fill(new Date(Date.now() + 86400000).toISOString().slice(0, 10));
    await host
      .getByLabel("Как да поднесем късметите?")
      .selectOption("text_only");
    await button(host, "Сложи трапеза").click();
    await expect(button(host, "Покани гости")).toBeVisible();
    await expect(host.getByRole("dialog")).toHaveCount(0);

    await button(host, "Покани гости").click();
    await host.getByPlaceholder("@......", { exact: true }).fill(username);
    await button(host, "Изпрати покана").click();
    await expect(host.getByText("Поканата е изпратена.")).toBeVisible();
  }
  await expect(count(active)).toHaveText("2");
  await expect(count(returning)).toHaveText("0");
  await setHidden(returning, false);
  const summary = returning.getByRole("link", { name: /2 нови покани/ });
  await expect(summary).toContainText("Последната е от Христо Христов.");
  await summary.click();
  await expect(returning.getByRole("article")).toHaveCount(2);
  await expect(summary).toHaveCount(0);
  await logout(returning);
  await active.reload();
  await expect(
    active.getByRole("link", { name: "Вход", exact: true }),
  ).toBeVisible();
  await guestSession.close();
  await host.close();
});
