import { test, expect } from "@playwright/test";
import {
  tableCode,
  account,
  button,
  link,
  snap,
  chooseFortunes,
  catalogFortunes,
} from "./helpers";

test("moderated guest suggestions require approval, and open mode adds directly", async ({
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
  await host
    .getByLabel("Кога ще вдигнем трапезата?")
    .fill(new Date(Date.now() + 86400000).toISOString().slice(0, 10));
  await host.getByLabel("Как да поднесем късметите?").selectOption("text_only");
  const policy = host.getByLabel("Как да добавяме късмети?");
  await expect(policy).toHaveValue("review");
  await button(host, "Сложи трапеза").click();
  await expect(button(host, "Покани гости")).toBeVisible();
  await expect(host.getByRole("dialog")).toHaveCount(0);
  const code = await tableCode(host);
  await button(host, "Стани от трапезата").click();
  await expect(link(host, "Към настройките")).toBeVisible();
  await button(host, "Оставам").click();
  await link(writer, "Седни на трапезата").click();
  await writer.getByLabel("Код за трапезата").fill(code);
  await button(writer, "Седни на трапезата").click();
  await expect(writer.getByRole("heading", { name: "Съседите" })).toBeVisible();
  await expect(link(host, "Нова баница")).toHaveCount(0);
  await expect(button(host, "С моето одобрение")).toBeVisible();
  await writer.bringToFront();
  await writer.reload();
  await expect(button(writer, "Предложи късмет")).toBeVisible();
  await expect(link(writer, "Отвори")).toHaveCount(0);
  await expect(link(writer, "Управление")).toHaveCount(0);
  await expect(button(writer, "Добави късмети")).toHaveCount(0);
  await button(writer, "Предложи късмет").click();
  await expect(button(writer, "Предложи от каталога")).toBeVisible();
  await expect(writer.getByRole("dialog").locator("textarea")).toHaveCount(1);
  await writer.getByLabel("Текст на късмета").fill("Смях и слънце!");
  const proposal = writer.waitForRequest(
    (req) => req.method() === "POST" && req.url().endsWith("/fortunes"),
  );
  await button(writer, "Изпрати за одобрение").click();
  expect((await proposal).postDataJSON()).toEqual({
    display_text: "Смях и слънце!",
    expected_approval: true,
    expected_audio_mode: "text_only",
  });
  await expect(writer.getByText("Чакат одобрение · 1")).toBeVisible();
  await expect(writer.getByText("Добавени късмети · 0")).toBeVisible();
  await expect(button(writer, "Одобри")).toHaveCount(0);
  const counts = writer.getByRole("table", { name: "Парчета от „Съседите“" });
  await expect(counts.getByRole("cell")).toHaveText(["0", "0"]);
  await expect(counts.getByRole("columnheader", { name: "Парчета" })).toHaveCSS(
    "white-space",
    "nowrap",
  );
  await snap(writer, "proposal");
  await host.bringToFront();
  await expect(host.getByText("За одобрение · 1")).toBeVisible({
    timeout: 10000,
  });
  await expect(
    host.getByText("От Яна Николова", { exact: true }),
  ).toBeVisible();
  await snap(host, "approval");
  await button(host, "Одобри").click();
  await expect(host.getByText("Добавени късмети · 1")).toBeVisible();
  await expect(host.getByText("За одобрение · 1")).toHaveCount(0);
  await expect(
    host.getByText("От Яна Николова", { exact: true }),
  ).toBeVisible();
  await expect(button(host, "Нов късмет")).toBeVisible();
  await writer.bringToFront();
  await writer.reload();
  await expect(
    writer.getByText("Смях и слънце!", { exact: true }),
  ).toBeVisible();
  await expect(button(writer, "Редактирай")).toHaveCount(0);
  await expect(button(writer, "Премахни")).toHaveCount(0);
  await button(writer, "Предложи късмет").click();
  await writer.getByLabel("Текст на късмета").fill("Изненада!");
  await button(writer, "Изпрати за одобрение").click();
  await expect(writer.getByText("Чакат одобрение · 1")).toBeVisible();
  await host.bringToFront();
  await host.reload();
  await expect(button(host, "Откажи")).toBeVisible({ timeout: 10000 });
  await button(host, "Откажи").click();
  await expect(host.getByText("Изненада!", { exact: true })).toHaveCount(0);
  await button(host, "С моето одобрение").click();
  await policy.selectOption("all");
  await button(host, "Запази избора").click();
  await expect(button(host, "Свободно добавяне")).toBeVisible();
  await writer.bringToFront();
  await writer.reload();
  await button(writer, "Добави късмети").click();
  await writer.getByLabel("Текст на късмета").fill("Късмет за всички!");
  await button(writer, "Добави късмет").click();
  await expect(writer.getByText("Добавени късмети · 2")).toBeVisible();
  await expect(button(writer, "Премахни")).toHaveCount(0);
  await expect(link(writer, "Управление")).toHaveCount(0);
  await expect(button(writer, "Свободно добавяне")).toHaveCount(0);
  await expect(button(writer, "Подготви баницата")).toHaveCount(0);
  await expect(button(writer, "Поднеси сега")).toHaveCount(0);
  await expect(button(writer, "Нов късмет")).toBeVisible();
  await expect(link(writer, "Настройки")).toHaveCount(0);
  const management = await link(host, "Управление").getAttribute("href");
  const table = writer.url();
  await writer.goto(management!);
  await expect(writer).toHaveURL(table);
  await expect(button(writer, "Прибери баницата")).toHaveCount(0);
  await host.bringToFront();

  await button(host, "Стани от трапезата").click();
  const leave = host.getByRole("dialog");
  await expect(leave).toContainText("Случайно избран гост");
  await leave.getByRole("button", { name: "Стани от трапезата" }).click();
  await expect(
    host.getByRole("heading", { name: "Хайде на трапезата!" }),
  ).toBeVisible();
  await writer.bringToFront();
  await writer.reload();
  await expect(link(writer, "Управление")).toBeVisible();
  await expect(link(writer, "Настройки")).toBeVisible();
  await expect(
    writer.locator(".group-meta").getByText("Чорбаджийка", { exact: true }),
  ).toBeVisible();
  await expect(button(writer, "Премахни")).toHaveCount(2);
  await writer.close();
  await host.close();
});

test("a late guest can draw in review mode without approval", async ({
  browser,
}) => {
  const host = await browser.newPage({ viewport: { width: 390, height: 840 } });
  const guest = await browser.newPage({
    viewport: { width: 360, height: 800 },
  });
  await account(host, ["Христо", "Кирилов", "Христов"]);
  await link(host, "Сложи трапеза").click();
  await host.getByLabel("Име на трапезата").fill("Край огъня");
  await host
    .getByLabel("Кога ще вдигнем трапезата?")
    .fill(new Date(Date.now() + 86400000).toISOString().slice(0, 10));
  await host.getByLabel("Как да поднесем късметите?").selectOption("text_only");
  await expect(host.getByLabel("Как да добавяме късмети?")).toHaveValue(
    "review",
  );
  await expect(host.getByText(/Кой тегли/)).toHaveCount(0);
  await expect(host.getByRole("checkbox")).toHaveCount(0);
  const create = host.waitForRequest(
    (req) => req.method() === "POST" && req.url().endsWith("/api/v1/groups"),
  );
  await button(host, "Сложи трапеза").click();
  await expect(button(host, "Покани гости")).toBeVisible();
  await expect(host.getByRole("dialog")).toHaveCount(0);
  const code = await tableCode(host);
  expect((await create).postDataJSON()).not.toHaveProperty("participant_ids");
  const table = host.url();
  await host.goto(table + "/events/new");
  await expect(host).toHaveURL(table);
  await expect(button(host, "Добави късмети")).toBeVisible();
  await expect(button(host, "Добави 1 от каталога")).toHaveCount(0);
  await expect(link(host, "Нова баница")).toHaveCount(0);
  await expect(button(host, "Код за трапезата")).toHaveCount(0);
  await button(host, "Добави късмети").click();
  await expect(host.getByLabel("Текст на късмета")).toBeVisible();
  await chooseFortunes(host, catalogFortunes[0]);
  await expect(host.getByText("Добавени късмети · 1")).toBeVisible();
  await expect(button(host, "Нов късмет")).toBeVisible();
  await link(host, "Управление").click();
  await expect(host.getByText("Опитаха баницата · 0 от 1")).toBeVisible();
  await guest.bringToFront();
  await account(guest, ["Яна", "Петрова", "Николова"]);
  await link(guest, "Седни на трапезата").click();
  await guest.getByLabel("Код за трапезата").fill(code);
  await button(guest, "Седни на трапезата").click();
  await expect(link(guest, "Отвори")).toHaveCount(0);
  await expect(button(guest, "Нов късмет")).toBeVisible();
  await expect(button(guest, "Предложи късмет")).toBeVisible();
  await button(guest, "Нов късмет").click();
  const popup = guest.getByRole("dialog", { name: "Твоят късмет" });
  const fortune = await popup.locator("blockquote").innerText();
  expect(fortune).toBe(catalogFortunes[0]);
  await expect(popup.locator(".strip b")).toHaveText("От FortuneBite");
  await guest.keyboard.press("Escape");
  await expect(popup).toHaveCount(0);
  await expect(button(guest, "Нов късмет")).toHaveCount(0);
  await expect(guest.locator("blockquote")).toHaveCount(0);
  await host.bringToFront();
  await host.reload();
  await expect(host.getByText("Опитаха баницата · 1 от 2")).toBeVisible();
  host.once("dialog", (dialog) => dialog.accept());
  await button(host, "Прибери баницата").click();
  await expect(host.locator("blockquote")).toHaveText(fortune);
  await expect(button(host, "Прибери баницата")).toHaveCount(0);
  await expect(button(host, "Добави късмети")).toHaveCount(0);
  await link(host, "Към трапезата").click();
  await expect(
    host.getByRole("heading", { name: "Късметите от баницата" }),
  ).toBeVisible();
  await expect(host.locator("blockquote")).toHaveText(fortune);
  await expect(
    host.getByRole("heading", { name: "Минали празници" }),
  ).toHaveCount(0);
  await expect(link(host, "Нова баница")).toHaveCount(0);
  await expect(button(host, "Стани от трапезата")).toBeVisible();
  await guest.bringToFront();
  await guest.reload();
  await expect(guest.locator("blockquote")).toHaveText(fortune);
  await expect(button(guest, "Нов късмет")).toHaveCount(0);
  await snap(guest, "archive");
  const choice = guest.getByRole("combobox", { name: "Баница", exact: true });
  await expect(
    guest.getByRole("heading", { name: "Късметите от баницата" }),
  ).toBeVisible();
  await expect(choice).toHaveCount(0);
  const portions = guest
    .getByRole("row")
    .filter({ hasText: "Яна Николова" })
    .getByRole("cell");
  await expect(portions).toHaveText("1");
  await expect(
    guest
      .getByRole("row")
      .filter({ hasText: "Христо Христов" })
      .getByRole("cell"),
  ).toHaveText("0");
  await button(guest, "Стани от трапезата").click();
  const dialog = guest.getByRole("dialog");
  const close = dialog.getByRole("button", { name: "Затвори" });
  for (const width of [360, 390, 768, 1024, 1440]) {
    await guest.setViewportSize({ width, height: 840 });
    await expect(close).toBeVisible();
    await guest.evaluate(() => document.fonts.ready);
    const frame = (await dialog.boundingBox())!;
    const icon = (await close.boundingBox())!;
    expect(frame.x + frame.width - icon.x - icon.width).toBeLessThan(32);
    expect(icon.y - frame.y).toBeLessThan(32);
    expect(icon.width).toBeGreaterThanOrEqual(44);
    await snap(guest, "leave-" + width);
  }
  await close.click();
  await expect(dialog).toHaveCount(0);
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

test("a guest can propose an exact catalog text and draw it only after approval", async ({
  browser,
}) => {
  const host = await browser.newPage();
  const guest = await browser.newPage({
    viewport: { width: 360, height: 800 },
  });
  await account(host, ["Мария", "Иванова", "Николова"]);
  await link(host, "Сложи трапеза").click();
  await host.getByLabel("Име на трапезата").fill("Край елхата");
  await host.getByLabel("Как да поднесем късметите?").selectOption("text_only");
  await expect(host.getByLabel("Как да добавяме късмети?")).toHaveValue(
    "review",
  );
  await button(host, "Сложи трапеза").click();
  const code = await tableCode(host);
  await guest.bringToFront();
  await account(guest, ["Христо", "Кирилов", "Христов"]);
  await link(guest, "Седни на трапезата").click();
  await guest.getByLabel("Код за трапезата").fill(code);
  await button(guest, "Седни на трапезата").click();
  await button(guest, "Предложи късмет").click();
  await button(guest, "Предложи от каталога").click();
  const catalog = guest.getByRole("dialog", { name: "Избери от каталога" });
  const submit = catalog.getByRole("button", {
    name: "Изпрати за одобрение",
    exact: true,
  });
  await expect(submit).toBeDisabled();
  const text = catalogFortunes[2];
  await catalog.getByRole("checkbox", { name: text, exact: true }).check();
  await snap(guest, "propose-catalog");
  const proposal = guest.waitForRequest("**/api/v1/events/*/fill-builtin");
  await submit.click();
  expect((await proposal).postDataJSON().expected_approval).toBe(true);
  await expect(catalog).toHaveCount(0);
  await expect(guest.getByText("Чакат одобрение · 1")).toBeVisible();
  await expect(guest.getByText(text, { exact: true })).toBeVisible();
  await expect(guest.getByText("Добавени късмети · 0")).toBeVisible();
  await expect(button(guest, "Нов късмет")).toHaveCount(0);
  await expect(button(guest, "Одобри")).toHaveCount(0);
  await host.bringToFront();
  await host.reload();
  await expect(host.getByText("За одобрение · 1")).toBeVisible();
  await expect(host.getByText(text, { exact: true })).toBeVisible();
  await expect(host.getByText("От FortuneBite", { exact: true })).toBeVisible();
  await expect(
    host.getByText("Предложено от Христо Христов", { exact: true }),
  ).toBeVisible();
  await expect(button(host, "Нов късмет")).toHaveCount(0);
  await button(host, "Одобри").click();
  await expect(host.getByText("Добавени късмети · 1")).toBeVisible();
  await expect(
    host.locator(".fortune-sheets .entry").filter({ hasText: text }),
  ).toContainText("От FortuneBite");
  await guest.bringToFront();
  await guest.reload();
  await button(guest, "Нов късмет").click();
  const popup = guest.getByRole("dialog", { name: "Твоят късмет" });
  await expect(popup.locator("blockquote")).toHaveText(text);
  await expect(popup.locator(".strip b")).toHaveText("От FortuneBite");
  await popup.getByRole("button", { name: "Затвори", exact: true }).click();
  await expect(button(guest, "Нов късмет")).toHaveCount(0);
  await Promise.all([host.close(), guest.close()]);
});

test("a stale editor must acknowledge the newer writer mode and a filled tray has no date editor", async ({
  page,
}) => {
  await account(page, ["Мария", "Петрова", "Николова"]);
  await link(page, "Сложи трапеза").click();
  await page.getByLabel("Име на трапезата").fill("Лятна вечер");
  await page.getByLabel("Как да поднесем късметите?").selectOption("text_only");
  await button(page, "Сложи трапеза").click();
  await button(page, "Добави късмети").click();
  await page.getByLabel("Текст на късмета").fill("Море и слънце!");
  await button(page, "Добави късмет").click();
  await expect(page.getByText("Добавени късмети · 1")).toBeVisible();
  await link(page, "Управление").click();
  await expect(page.getByText(/^До .* включително$/)).toBeVisible();
  await expect(page.locator("[name=ends_on], [name=audio_mode]")).toHaveCount(
    0,
  );
  await expect(button(page, "Запази настройките")).toHaveCount(0);
  await button(page, "С моето одобрение").click();
  const mode = page.getByLabel("Как да добавяме късмети?");
  await expect(mode).toHaveValue("review");

  const other = await page.context().newPage();
  await other.goto(page.url());
  await button(other, "С моето одобрение").click();
  await other.getByLabel("Как да добавяме късмети?").selectOption("all");
  const updated = other.waitForResponse(
    (r) => r.request().method() === "PUT" && r.url().endsWith("/writers"),
  );
  await button(other, "Запази избора").click();
  const latest = await (await updated).json();
  expect(latest.writer_mode).toBe("all");
  await other.close();
  await page.bringToFront();
  await expect(
    page.getByRole("alert").filter({ hasText: "Настройките се промениха" }),
  ).toBeVisible({ timeout: 15000 });
  await expect(mode).toHaveValue("all");
  await expect(mode).toBeDisabled();
  await expect(button(page, "Запази избора")).toBeDisabled();
  await button(page, "Разбрах").click();
  await expect(mode).toHaveValue("all");
  await mode.selectOption("review");
  const saved = page.waitForResponse(
    (r) => r.request().method() === "PUT" && r.url().endsWith("/writers"),
  );
  await button(page, "Запази избора").click();
  const result = await saved;
  expect(result.ok()).toBe(true);
  expect(result.request().postDataJSON()).toEqual({
    expected_version: latest.version,
    writer_mode: "review",
  });
  const event = await result.json();
  expect(event.audio_mode).toBe("text_only");
  expect(event.ends_at).toBe(latest.ends_at);
});
