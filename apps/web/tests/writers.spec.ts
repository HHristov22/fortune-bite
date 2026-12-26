import { test, expect } from "@playwright/test";
import { account, button, link } from "./helpers";

test("a host can invite just one writer, revoke writing, and reopen to all", async ({
  browser,
}) => {
  const host = await browser.newPage({ viewport: { width: 390, height: 840 } });
  const writer = await browser.newPage({
    viewport: { width: 360, height: 800 },
  });
  const id = Date.now() + "@example.test";
  await account(host, "baker" + id, ["Христо", "Кирилов", "Христов"]);
  await account(writer, "writer" + id, ["Яна", "Петрова", "Николова"]);
  await link(host, "Създай група").click();
  await host.getByLabel("Име на групата").fill("Съседите");
  await button(host, "Създай").click();
  const code = await host.locator("dialog strong").innerText();
  await button(host, "Готово").click();
  await link(writer, "Влез с код").click();
  await writer.getByLabel("Код на групата").fill(code);
  await button(writer, "Влез в групата").click();
  await expect(writer.getByRole("heading", { name: "Съседите" })).toBeVisible();
  await link(host, "Нов повод").click();
  await host.getByLabel("Заглавие").fill("Нова година");
  await button(host, "Създай чернова").click();
  await host.getByLabel("Звук").selectOption("text_only");
  const policy = host.getByLabel("Кой добавя късмети?");
  await expect(policy).toHaveValue("self");
  await policy.selectOption("selected");
  await expect(button(host, "Отвори събирането")).toBeDisabled();
  await host
    .locator("fieldset")
    .filter({ has: policy })
    .getByRole("checkbox", { name: /Яна Николова/ })
    .check();
  await button(host, "Отвори събирането").click();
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
  await button(host, "Запази правата").click();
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
  await button(host, "Запази правата").click();
  await expect(manage).toContainText("Всички в групата");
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
  const id = Date.now() + "@example.test";
  await account(host, "late-host" + id, ["Христо", "Кирилов", "Христов"]);
  await link(host, "Създай група").click();
  await host.getByLabel("Име на групата").fill("Край огъня");
  await button(host, "Създай").click();
  const code = await host.locator("dialog strong").innerText();
  await button(host, "Готово").click();
  await link(host, "Нов повод").click();
  await host.getByLabel("Заглавие").fill("Отворена баница");
  await button(host, "Създай чернова").click();
  await host.getByLabel("Звук").selectOption("text_only");
  await expect(host.getByLabel("Кой добавя късмети?")).toHaveValue("self");
  await expect(host.getByText(/Кой тегли/)).toHaveCount(0);
  await expect(host.getByRole("checkbox")).toHaveCount(0);
  const edit = host.waitForRequest(
    (req) => req.method() === "PATCH" && req.url().includes("/api/v1/events/"),
  );
  await button(host, "Отвори събирането").click();
  expect((await edit).postDataJSON()).not.toHaveProperty("participant_ids");
  await button(host, "Добави 1 от каталога").click();
  await expect(host.getByText("Добавени късмети · 1")).toBeVisible();
  await button(host, "Заключи и подготви").click();
  await button(host, "Публикувай сега").click();
  await expect(host.getByText("Опитаха 0 от 1 в групата")).toBeVisible();
  await guest.bringToFront();
  await account(guest, "late-guest" + id, ["Яна", "Петрова", "Николова"]);
  await link(guest, "Влез с код").click();
  await guest.getByLabel("Код на групата").fill(code);
  await button(guest, "Влез в групата").click();
  await link(guest, "Отвори").click();
  await expect(button(guest, "Грабни парче")).toBeVisible();
  await expect(button(guest, "Добави късмети")).toHaveCount(0);
  await button(guest, "Грабни парче").click();
  await expect(guest.locator("blockquote")).toBeVisible();
  await host.bringToFront();
  await host.reload();
  await expect(host.getByText("Опитаха 1 от 2 в групата")).toBeVisible();
  await Promise.all([host.close(), guest.close()]);
});
