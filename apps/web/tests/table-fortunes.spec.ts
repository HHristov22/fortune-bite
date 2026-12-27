import { test, expect, type Request } from "@playwright/test";
import { account, button, link, snap } from "./helpers";

test("a new table starts empty and supports catalog, manual and edited fortunes", async ({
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
  await expect(page.locator("textarea")).toHaveCount(0);
  await expect(button(page, "Добави късмет")).toHaveCount(0);
  await expect(button(page, "Добави от каталога")).toHaveCount(0);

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
  await expect(page.getByRole("spinbutton")).toHaveCount(0);
  await expect(editor).toHaveCount(0);
  for (const width of [360, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await snap(page, "create-table-" + width);
  }
  expect(writes).toHaveLength(0);
  await button(page, "Сложи трапеза").click();
  await expect(page.getByText("Добавени късмети · 0")).toBeVisible();
  page.off("request", track);
  expect(writes).toHaveLength(1);
  expect(new URL(writes[0].url()).pathname).toBe("/api/v1/groups");
  expect(writes[0].postDataJSON().audio_mode).toBe("required");
  expect(writes[0].postDataJSON()).not.toHaveProperty("fortunes");
  await expect(button(page, "Подготви баницата")).toBeDisabled();
  await expect(button(page, "Добави късмети")).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await button(page, "Добави късмети").click();
  await expect(editor).toBeVisible();
  await expect(page.getByRole("dialog").locator("textarea")).toHaveCount(1);
  await expect(page.getByRole("spinbutton")).toHaveCount(0);
  await expect(button(page, "Добави от каталога")).toHaveCount(1);
  await button(page, "Добави от каталога").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByText("Добавени късмети · 1")).toBeVisible();
  await expect(page.getByText("От FortuneBite", { exact: true })).toHaveCount(
    1,
  );
  await expect(button(page, "Подготви баницата")).toBeEnabled();
  const later = "Нова усмивка всяка сутрин!";
  await button(page, "Добави късмети").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.locator("textarea")).toHaveCount(1);
  await editor.fill(later);
  await expect(button(page, "Добави от каталога")).toBeDisabled();
  const added = page.waitForRequest(
    (req) => req.method() === "POST" && req.url().endsWith("/fortunes"),
  );
  await button(page, "Добави късмет").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByText("Добавени късмети · 2")).toBeVisible();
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
  await page.reload();
  await expect(page.getByText(revised, { exact: true })).toBeVisible();
  await expect(page.getByText("Добавени късмети · 2")).toBeVisible();
  await expect(page.getByText(later, { exact: true })).toHaveCount(0);
});
