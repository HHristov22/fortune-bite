import { test, expect } from "@playwright/test";
import { account, button, link, snap } from "./helpers";
test("three independent members", async ({ browser }) => {
  const [m, h, y] = await Promise.all(
    [1440, 390, 360].map((width) =>
      browser.newPage({ viewport: { width, height: 860 } }),
    ),
  );
  const audio = process.env.E2E_VOICE === "1";
  if (audio) test.setTimeout(150000);
  const id = Date.now() + "@example.test";
  await account(m, "m" + id, ["Мария", "Петрова", "Христова"]);
  await account(h, "h" + id, ["Христо", "Кирилов", "Христов"]);
  const username = await account(y, "y" + id, ["Яна", "Петрова", "Николова"]);
  await link(m, "Създай група").click();
  await m.getByLabel("Име на групата").fill("Христови");
  await m.getByLabel("Брой късмети").fill("4");
  if (audio) {
    await button(m, "Чуй пример").click();
    await expect(button(m, "Пауза")).toBeVisible();
    await button(m, "Пауза").click();
  }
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
  if (!audio) await m.getByLabel("Звук").selectOption("text_only");
  await m
    .getByLabel("Край на тегленето")
    .fill(new Date(Date.now() + 86400000).toISOString().slice(0, 16));
  await button(m, "Избери всички").click();
  for (const width of [360, 390, 768, 1024, 1440]) {
    await m.setViewportSize({ width, height: 860 });
    await snap(m, "draft" + width);
  }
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
  if (audio) {
    await expect(m.getByText(/Готови 4 от 4 записа/)).toBeVisible({
      timeout: 90000,
    });
    await snap(m, "audio");
  }
  await button(m, "Публикувай сега").click();
  await expect(m.getByText("Тегленето е отворено")).toBeVisible();

  await h.goto("/groups");
  await expect(h.getByText("Тегленето е отворено")).toBeVisible();
  await h.getByRole("link", { name: /Христови/ }).click();
  await link(h, "Отвори").click();
  await h.emulateMedia({ reducedMotion: "reduce" });
  const manage = m.url();
  await link(m, "Моят късмет").click();
  await y.reload();
  const results = new Set<string>();
  for (const p of [h, m, y]) {
    await button(p, "Изтегли късмет").click();
    const result = await p.locator("blockquote").innerText({ timeout: 5000 });
    results.add(result);
    await expect(p.locator(".strip b")).toHaveText(
      /^От (@[a-z]{3}\d{4}|FortuneBite)$/,
    );
    await p
      .locator(".reveal")
      .evaluate(async (el) =>
        Promise.all(el.getAnimations({ subtree: true }).map((a) => a.finished)),
      );
    if (p === h)
      expect(
        await p
          .locator(".reveal")
          .evaluate((el) => el.getAnimations({ subtree: true }).length),
      ).toBe(0);
    await snap(p, "result" + p.viewportSize()!.width);
    if (audio && p === y) {
      await button(p, "Чуй късмета").click();
      await expect(button(p, "Чуй отново")).toBeVisible({ timeout: 20000 });
      await button(p, "Чуй отново").click();
      await expect(button(p, "Пауза")).toBeVisible();
    }
    await p.reload();
    await expect(p.locator("blockquote")).toHaveText(result);
    await p.goto("/history");
    await expect(p.locator("blockquote")).toHaveText(result);
  }
  const original = await h.locator("blockquote").innerText();
  await button(h, "Изход").click();
  await expect(link(h, "Вход")).toBeVisible();
  const second = await browser.newPage({
    viewport: { width: 768, height: 900 },
  });
  await account(second, "h" + id);
  await link(second, "Моите късмети").click();
  await expect(second.locator("blockquote")).toHaveText(original);
  await second.close();
  expect(results.size).toBe(3);
  await m.goto(manage);
  await expect(m.getByText("Изтеглили 3 от 3")).toBeVisible();
  await Promise.all([m, h, y].map((p) => p.close()));
});
