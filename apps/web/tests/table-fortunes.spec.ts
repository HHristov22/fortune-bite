import { test, expect, type Request } from "@playwright/test";
import { account, button, link, snap } from "./helpers";

test("creation keeps selected fortunes and the unfinished entry in a single request", async ({
  page,
}) => {
  await account(page, ["Мария", "Кирилова", "Николова"]);
  await link(page, "Сложи трапеза").click();
  await page.getByLabel("Име на трапезата").fill("Край камината");
  await page
    .getByLabel("Кога ще вдигнем трапезата?")
    .fill(new Date(Date.now() + 86400000).toISOString().slice(0, 10));
  await page.getByLabel("Как да поднесем късметите?").selectOption("required");
  await expect(page.getByLabel("Кой ще прочете късметите?")).toHaveValue(
    "lora",
  );
  await expect(page.locator("textarea")).toHaveCount(1);

  const writes: Request[] = [];
  const track = (request: Request) => {
    if (
      request.method() === "POST" &&
      /^\/api\/v1\/(groups|events)(\/|$)/.test(new URL(request.url()).pathname)
    )
      writes.push(request);
  };
  page.on("request", track);
  const editor = page.getByLabel("Текст на късмета");
  const discarded = "Това е само чернова.";
  const manual = "Скоро ще срещнеш стар приятел на морето!";
  const pending = "Голямо пътуване те чака през май!";
  await expect(page.getByRole("spinbutton")).toHaveCount(0);
  await expect(page.locator('input[type="number"]')).toHaveCount(0);
  for (const text of [discarded, manual]) {
    await editor.fill(text);
    await button(page, "Добави късмет").click();
    await expect(editor).toHaveValue("");
    await expect(page.getByRole("main")).toContainText(text);
  }
  await button(page, "Редактирай късмет 1").click();
  await expect(editor).toHaveValue(discarded);
  await editor.fill(manual.toUpperCase());
  await button(page, "Добави късмет").click();
  await expect(page.getByText("Вече добави този късмет.")).toBeVisible();
  await editor.fill(discarded);
  await button(page, "Добави късмет").click();
  await button(page, "Добави от каталога").click();
  await expect(button(page, "Премахни късмет 3")).toBeVisible();
  await button(page, "Премахни късмет 2").click();
  await expect(page.getByText(discarded, { exact: true })).toHaveCount(0);
  await expect(button(page, "Премахни късмет 3")).toHaveCount(0);
  await expect(button(page, "Премахни късмет 2")).toBeVisible();
  await editor.fill(pending);
  const preview = await page.getByRole("main").innerText();
  for (const width of [360, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await snap(page, "create-with-fortunes-" + width);
  }
  expect(writes).toHaveLength(0);
  await button(page, "Сложи трапеза").click();
  await expect(page.getByText("Добавени късмети · 3")).toBeVisible();
  page.off("request", track);
  expect(writes).toHaveLength(1);
  expect(new URL(writes[0].url()).pathname).toBe("/api/v1/groups");
  expect(writes[0].postDataJSON().audio_mode).toBe("required");
  expect(writes[0].postDataJSON().fortunes).toEqual([
    { display_text: manual },
    { builtin_id: expect.stringMatching(/^[a-f0-9-]{36}$/) },
    { display_text: pending },
  ]);
  await page.reload();
  for (const text of [manual, pending])
    await expect(page.getByText(text, { exact: true })).toBeVisible();
  await expect(page.getByText(discarded, { exact: true })).toHaveCount(0);
  const builtin = page
    .locator(".entry")
    .filter({ hasText: "От FortuneBite" })
    .locator("p")
    .first();
  await expect(builtin).toBeVisible();
  expect(preview).toContain(await builtin.innerText());

  await button(page, "Добави късмети").click();
  await expect(editor).toBeVisible();
  await expect(page.getByRole("spinbutton")).toHaveCount(0);
  await button(page, "Добави от каталога").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByText("Добавени късмети · 4")).toBeVisible();
  await expect(page.getByText("От FortuneBite", { exact: true })).toHaveCount(
    2,
  );
  const later = "Нова усмивка всяка сутрин!";
  await button(page, "Добави късмети").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.locator("textarea")).toHaveCount(1);
  await editor.fill(later);
  const added = page.waitForRequest(
    (req) => req.method() === "POST" && req.url().endsWith("/fortunes"),
  );
  await button(page, "Добави късмет").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByText("Добавени късмети · 5")).toBeVisible();
  expect((await added).postDataJSON()).toEqual({
    display_text: later,
    expected_audio_mode: "required",
  });
  const own = page.locator(".entry").filter({ hasText: later });
  await own.getByRole("button", { name: "Редактирай", exact: true }).click();
  await expect(dialog.locator("textarea")).toHaveCount(1);
  await expect(editor).toHaveValue(later);
  const revised = "Нова усмивка всяка вечер!";
  await editor.fill(revised);
  const edited = page.waitForRequest(
    (req) => req.method() === "PATCH" && req.url().includes("/fortunes/"),
  );
  await button(page, "Запази промените").click();
  expect((await edited).postDataJSON()).toEqual({
    display_text: revised,
    expected_audio_mode: "required",
    content_version: expect.any(Number),
  });
  await expect(page.getByText(revised, { exact: true })).toBeVisible();
  await expect(page.getByText(later, { exact: true })).toHaveCount(0);
});
