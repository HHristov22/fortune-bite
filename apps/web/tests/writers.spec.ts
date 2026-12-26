import { test, expect } from "@playwright/test";
import { account, button, link, snap } from "./helpers";

test("a host can invite just one writer, revoke writing, and reopen to all", async ({
  browser,
}) => {
  const host = await browser.newPage({ viewport: { width: 390, height: 840 } });
  const writer = await browser.newPage({
    viewport: { width: 360, height: 800 },
  });
  await account(host, ["Христо", "Кирилов", "Христов"]);
  await account(writer, ["Яна", "Петрова", "Николова"]);
  await link(host, "Сложи трапеза").click();
  await host.getByLabel("Име на трапезата").fill("Съседите");
  await button(host, "Сложи трапеза").click();
  const code = await host.locator("dialog strong").innerText();
  await button(host, "Готово").click();
  await link(writer, "Седни на трапезата").click();
  await writer.getByLabel("Код за трапезата").fill(code);
  await button(writer, "Седни на трапезата").click();
  await expect(writer.getByRole("heading", { name: "Съседите" })).toBeVisible();
  await link(host, "Нова баница").click();
  await host.getByLabel("За какъв повод?").fill("Нова година");
  await host.getByLabel("Как да поднесем късметите?").selectOption("text_only");
  const policy = host.getByLabel("Кой добавя късмети?");
  await expect(policy).toHaveValue("self");
  await policy.selectOption("selected");
  await expect(button(host, "Започни да събираш късмети")).toBeDisabled();
  await host
    .locator("fieldset")
    .filter({ has: policy })
    .getByRole("checkbox", { name: /Яна Николова/ })
    .check();
  await button(host, "Започни да събираш късмети").click();
  const manage = host.getByRole("button", { name: /Кой добавя/ });
  await expect(manage).toContainText("Избрани хора");
  await expect(button(host, "Добави късмети")).toHaveCount(0);
  await writer.bringToFront();
  await writer.reload();
  await link(writer, "Отвори").click();
  await button(writer, "Добави късмети").click();
  await button(writer, "Напиши късмет").click();
  await writer.getByLabel("Текст на късмета").fill("Смях и слънце!");
  await button(writer, "Добави късмет").click();
  await expect(
    writer.getByText("Смях и слънце!", { exact: true }),
  ).toBeVisible();
  await expect(button(writer, "Редактирай")).toBeVisible();
  await expect(host.getByText("Смях и слънце!", { exact: true })).toBeVisible({
    timeout: 8000,
  });
  await host.bringToFront();
  await manage.click();
  await policy.selectOption("self");
  await button(host, "Запази избора").click();
  await expect(button(host, "Добави късмети")).toBeVisible();
  await writer.bringToFront();
  await writer.reload();
  await expect(
    writer.getByText("Смях и слънце!", { exact: true }),
  ).toBeVisible();
  await expect(button(writer, "Добави късмети")).toHaveCount(0);
  await expect(button(writer, "Редактирай")).toHaveCount(0);
  await host.bringToFront();
  await manage.click();
  await policy.selectOption("all");
  await button(host, "Запази избора").click();
  await expect(manage).toContainText("Всички на трапезата");
  await writer.bringToFront();
  await writer.reload();
  await expect(button(writer, "Добави късмети")).toBeVisible();
  await writer.close();
  await host.close();
});

test("a late member can draw without permission to write", async ({
  browser,
}) => {
  const host = await browser.newPage({ viewport: { width: 390, height: 840 } });
  const guest = await browser.newPage({
    viewport: { width: 360, height: 800 },
  });
  await account(host, ["Христо", "Кирилов", "Христов"]);
  await link(host, "Сложи трапеза").click();
  await host.getByLabel("Име на трапезата").fill("Край огъня");
  await button(host, "Сложи трапеза").click();
  const code = await host.locator("dialog strong").innerText();
  await button(host, "Готово").click();
  await link(host, "Нова баница").click();
  await host.getByLabel("За какъв повод?").fill("Отворена баница");
  await host.getByLabel("Как да поднесем късметите?").selectOption("text_only");
  await expect(host.getByLabel("Кой добавя късмети?")).toHaveValue("self");
  await expect(host.getByText(/Кой тегли/)).toHaveCount(0);
  await expect(host.getByRole("checkbox")).toHaveCount(0);
  const edit = host.waitForRequest(
    (req) => req.method() === "POST" && req.url().endsWith("/events"),
  );
  await button(host, "Започни да събираш късмети").click();
  expect((await edit).postDataJSON()).not.toHaveProperty("participant_ids");
  await button(host, "Добави 1 от каталога").click();
  await expect(host.getByText("Добавени късмети · 1")).toBeVisible();
  await button(host, "Подготви баницата").click();
  await button(host, "Поднеси сега").click();
  await expect(host.getByText("Взеха си парче · 0 от 1")).toBeVisible();
  await guest.bringToFront();
  await account(guest, ["Яна", "Петрова", "Николова"]);
  await link(guest, "Седни на трапезата").click();
  await guest.getByLabel("Код за трапезата").fill(code);
  await button(guest, "Седни на трапезата").click();
  await link(guest, "Отвори").click();
  await expect(button(guest, "Вземи си парче")).toBeVisible();
  await expect(button(guest, "Добави късмети")).toHaveCount(0);
  await button(guest, "Вземи си парче").click();
  await expect(guest.locator("blockquote")).toBeVisible();
  const fortune = await guest.locator("blockquote").innerText();
  await host.bringToFront();
  await host.reload();
  await expect(host.getByText("Взеха си парче · 1 от 2")).toBeVisible();
  host.once("dialog", (dialog) => dialog.accept());
  await button(host, "Прибери баницата").click();
  await expect(host.locator("blockquote")).toHaveText(fortune);
  await expect(button(host, "Прибери баницата")).toHaveCount(0);
  await expect(button(host, "Добави късмети")).toHaveCount(0);
  await link(host, "Към трапезата").click();
  await expect(
    host.getByRole("heading", { name: "Минали празници" }),
  ).toBeVisible();
  await expect(button(host, "Стани от трапезата")).toHaveCount(0);
  await guest.bringToFront();
  await guest.reload();
  await expect(guest.locator("blockquote")).toHaveText(fortune);
  await expect(button(guest, "Вземи си парче")).toHaveCount(0);
  await snap(guest, "archive");
  await link(guest, "Към трапезата").click();
  await button(guest, "Стани от трапезата").click();
  await button(guest, "Оставам").click();
  await button(guest, "Стани от трапезата").click();
  await guest
    .getByRole("dialog")
    .getByRole("button", { name: "Стани от трапезата" })
    .click();
  await expect(
    guest.getByRole("heading", { name: "Хайде на трапезата!" }),
  ).toBeVisible();
  await guest.goto("/history");
  await expect(guest.locator("blockquote")).toHaveText(fortune);
  await Promise.all([host.close(), guest.close()]);
});
