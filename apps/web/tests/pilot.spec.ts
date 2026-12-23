import { test, expect } from "@playwright/test";
import { account, button, link, snap } from "./helpers";
test("three independent members", async ({ browser }) => {
  const [m, h, y] = await Promise.all(
    [1440, 390, 360].map((width) =>
      browser.newPage({ viewport: { width, height: 860 } }),
    ),
  );
  const id = Date.now() + "@example.test";
  await account(m, "m" + id, ["Мария", "Петрова", "Христова"]);
  await account(h, "h" + id, ["Христо", "Кирилов", "Христов"]);
  const username = await account(y, "y" + id, ["Яна", "Петрова", "Николова"]);
  await link(m, "Създай група").click();
  await m.getByLabel("Име на групата").fill("Христови");
  await m.getByLabel("Брой късмети").fill("4");
  await button(m, "Създай").click();
  const code = await m.locator("dialog strong").innerText({ timeout: 5000 });
  await button(m, "Готово").click();
  await link(h, "Влез с код").click();
  await h.getByLabel("Код на групата").fill(code);
  await button(h, "Влез в групата").click();
  await button(h, "Покани приятел").click();
  await h.getByLabel("Потребителско име").fill(username);
  await button(h, "Изпрати покана").click();
  await expect(h.getByText("Поканата е изпратена.")).toBeVisible();
  await h.keyboard.press("Escape");
  await y.getByRole("link", { name: /Покани/ }).click();
  await expect(button(y, "Приеми")).toBeVisible();
  await snap(y, "inbox");
  await button(y, "Приеми").click();
  await expect(y.getByRole("heading", { name: "Христови" })).toBeVisible();
  await link(m, "Настройки").click();
  await expect(m.getByText(username, { exact: true })).toBeVisible();
  await snap(m, "settings");
  await link(m, "Христови").click();
  await Promise.all([m, h, y].map((p) => p.close()));
});
