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

  await link(m, "Нов празник").click();
  await m.getByLabel("Заглавие").fill("Нова година");
  await button(m, "Създай чернова").click();
  await m.getByLabel("Звук").selectOption("text_only");
  await m
    .getByLabel("Край на тегленето")
    .fill(new Date(Date.now() + 86400000).toISOString().slice(0, 16));
  await button(m, "Избери всички").click();
  await snap(m, "draft");
  await button(m, "Отвори събирането").click();
  await expect(button(m, "Допълни от каталога")).toBeVisible();
  for (const [p, text] of [
    [h, "Ще имаш 12 повода за празник!"],
    [y, "Купи си по-голям куфар, ще ти трябва!"],
  ] as const) {
    await p.reload();
    await link(p, "Отвори").click();
    await p.getByLabel("Текст на късмета").fill(text);
    if (p === h)
      await p
        .getByLabel("Текст за прочит")
        .fill("Ще имаш дванадесет повода за празник!");
    await button(p, "Добави късмет").click();
    await expect(p.getByText(text, { exact: true })).toBeVisible();
    await snap(p, "entry");
  }
  await m.reload();
  await expect(m.getByText("2 от 4")).toBeVisible();
  await button(m, "Допълни от каталога").click();
  await expect(m.getByText("4 от 4")).toBeVisible();
  await snap(m, "manage");
  await button(m, "Заключи и подготви").click();
  await button(m, "Публикувай сега").click();
  await expect(m.getByText("Тегленето е отворено")).toBeVisible();
  await Promise.all([m, h, y].map((p) => p.close()));
});
