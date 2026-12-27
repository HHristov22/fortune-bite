import { test, expect } from "@playwright/test";
import { tableCode, account, button, link } from "./helpers";

test("live invitation, reusable 24-hour code and table roles", async ({
  browser,
}, info) => {
  const host = await browser.newPage();
  const guest = await browser.newPage({
    viewport: { width: 360, height: 800 },
  });
  const denied = await guest.request.get("/api/v1/invitations/stream", {
    timeout: 3000,
  });
  expect(denied.status()).toBe(401);
  // A test browser cannot tell us whether a physical vibration motor ran.
  await guest.addInitScript(() => {
    Object.defineProperty(navigator, "vibrate", {
      value: (pattern: number[]) => {
        document.documentElement.dataset.buzz = JSON.stringify(pattern);
        return true;
      },
    });
  });
  const stream = guest.waitForResponse(
    (r) => r.url().endsWith("/api/v1/invitations/stream") && r.ok(),
  );
  const name = await account(guest, ["Яна", "Петрова", "Николова"]);
  expect((await stream).headers()["content-type"]).toContain(
    "text/event-stream",
  );
  await account(host, ["Христо", "Кирилов", "Христов"]);
  await link(host, "Сложи трапеза").click();
  await host.getByLabel("Име на трапезата").fill("Край елхата");
  await host
    .getByLabel("Кога ще вдигнем трапезата?")
    .fill(new Date(Date.now() + 86400000).toISOString().slice(0, 10));
  await host.getByLabel("Как да поднесем късметите?").selectOption("text_only");
  await button(host, "Сложи трапеза").click();
  await expect(button(host, "Покани гости")).toBeVisible();
  await expect(host.getByRole("dialog")).toHaveCount(0);
  await tableCode(host);
  const invite = button(host, "Покани гости");
  await invite.focus();
  await host.keyboard.press("Enter");
  await expect(host.getByRole("dialog")).toBeVisible();
  await host.keyboard.press("Escape");
  await expect(invite).toBeFocused();
  await invite.click();
  await expect(host.getByText("Срок и брой поканени")).toHaveCount(0);
  await host.getByPlaceholder("@......", { exact: true }).fill(name);
  await button(host, "Изпрати покана").click();
  const notice = guest.getByRole("link", { name: /Нова покана/ });
  await expect(notice.locator("span")).toHaveText(
    "Христо Христов те кани на „Край елхата“.",
  );
  await expect(guest.locator("html")).toHaveAttribute(
    "data-buzz",
    "[100,50,100]",
  );
  await guest.screenshot({
    path: info.outputPath("notice.png"),
    animations: "disabled",
  });
  await notice.click();
  await expect(guest.getByRole("article").locator("p")).toHaveText(
    /^Христо Христов те кани на трапезата\./,
  );
  await button(guest, "Седни на трапезата").click();
  await expect(
    guest.locator(".group-meta").getByText("Гостенка", { exact: true }),
  ).toBeVisible();
  await expect(link(guest, "Настройки")).toHaveCount(0);
  await expect(link(guest, "Управление")).toHaveCount(0);
  await expect(button(guest, "Покани гости")).toBeVisible();
  await expect(button(guest, "Премахни")).toHaveCount(0);
  await expect(button(guest, "Архивирай трапезата")).toHaveCount(0);
  await expect(button(guest, "Изтрий трапезата")).toHaveCount(0);
  await guest.screenshot({
    path: info.outputPath("guest-table.png"),
    fullPage: true,
    animations: "disabled",
  });
  await button(host, "Генерирай код").click();
  await expect(
    host.getByRole("img", { name: "QR код за трапезата" }),
  ).toBeVisible();
  await expect(host.getByText("Поканата е активна 24 часа.")).toBeVisible();
  await Promise.all([guest.close(), host.close()]);
});
