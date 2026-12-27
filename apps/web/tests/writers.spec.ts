import { test, expect } from "@playwright/test";
import { account, button, link, snap } from "./helpers";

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
  await button(host, "Сложи трапеза").click();
  const code = await host.locator("dialog strong").innerText();
  await button(host, "Готово").click();
  await button(host, "Стани от трапезата").click();
  await expect(link(host, "Към настройките")).toBeVisible();
  await button(host, "Оставам").click();
  await link(writer, "Седни на трапезата").click();
  await writer.getByLabel("Код за трапезата").fill(code);
  await button(writer, "Седни на трапезата").click();
  await expect(writer.getByRole("heading", { name: "Съседите" })).toBeVisible();
  await link(host, "Нова баница").click();
  await host.getByLabel("За какъв повод?").fill("Нова година");
  await host.getByLabel("Как да поднесем късметите?").selectOption("text_only");
  const policy = host.getByLabel("Как да добавяме късмети?");
  await expect(policy).toHaveValue("review");
  await button(host, "Започни да събираш късмети").click();
  await expect(button(host, "С моето одобрение")).toBeVisible();
  await writer.bringToFront();
  await writer.reload();
  await link(writer, "Отвори").click();
  await expect(link(writer, "Управление")).toBeVisible();
  await expect(button(writer, "Добави късмети")).toHaveCount(0);
  await button(writer, "Предложи късмет").click();
  await writer.getByLabel("Текст на късмета").fill("Смях и слънце!");
  await button(writer, "Изпрати за одобрение").click();
  await expect(writer.getByText("Чакат одобрение · 1")).toBeVisible();
  await expect(writer.getByText("Добавени късмети · 0")).toBeVisible();
  await expect(button(writer, "Одобри")).toHaveCount(0);
  await snap(writer, "proposal");
  await host.bringToFront();
  await expect(host.getByText("За одобрение · 1")).toBeVisible({
    timeout: 10000,
  });
  await snap(host, "approval");
  await button(host, "Одобри").click();
  await expect(host.getByText("Добавени късмети · 1")).toBeVisible();
  await expect(host.getByText("За одобрение · 1")).toHaveCount(0);
  await writer.bringToFront();
  await writer.reload();
  await expect(
    writer.getByText("Смях и слънце!", { exact: true }),
  ).toBeVisible();
  await expect(button(writer, "Редактирай")).toHaveCount(0);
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
  await button(writer, "Напиши късмет").click();
  await writer.getByLabel("Текст на късмета").fill("Късмет за всички!");
  await button(writer, "Добави късмет").click();
  await expect(writer.getByText("Добавени късмети · 2")).toBeVisible();
  await link(writer, "Управление").click();
  await expect(button(writer, "Свободно добавяне")).toHaveCount(0);
  await button(writer, "Подготви баницата").click();
  await button(writer, "Поднеси сега").click();
  await expect(link(writer, "Към баницата")).toBeVisible();
  await host.bringToFront();
  await link(host, "Към трапезата").click();
  await button(host, "Стани от трапезата").click();
  const leave = host.getByRole("dialog");
  await expect(leave).toContainText("Случайно избран гост");
  await leave.getByRole("button", { name: "Стани от трапезата" }).click();
  await expect(
    host.getByRole("heading", { name: "Хайде на трапезата!" }),
  ).toBeVisible();
  await writer.bringToFront();
  await link(writer, "Към трапезата").click();
  await expect(writer.getByText("Чорбаджийка", { exact: true })).toBeVisible();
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
  await button(host, "Сложи трапеза").click();
  const code = await host.locator("dialog strong").innerText();
  await button(host, "Готово").click();
  async function serve(title: string, members: number) {
    await link(host, "Нова баница").click();
    await host.getByLabel("За какъв повод?").fill(title);
    await host
      .getByLabel("Как да поднесем късметите?")
      .selectOption("text_only");
    await expect(host.getByLabel("Как да добавяме късмети?")).toHaveValue(
      "review",
    );
    await expect(host.getByText(/Кой тегли/)).toHaveCount(0);
    await expect(host.getByRole("checkbox")).toHaveCount(0);
    const edit = host.waitForRequest(
      (req) => req.method() === "POST" && req.url().endsWith("/events"),
    );
    await button(host, "Започни да събираш късмети").click();
    expect((await edit).postDataJSON()).not.toHaveProperty("participant_ids");
    await button(host, `Добави ${members} от каталога`).click();
    await expect(host.getByText(`Добавени късмети · ${members}`)).toBeVisible();
    await button(host, "Подготви баницата").click();
    await button(host, "Поднеси сега").click();
  }
  await serve("Отворена баница", 1);
  await expect(host.getByText("Опитаха баницата · 0 от 1")).toBeVisible();
  await guest.bringToFront();
  await account(guest, ["Яна", "Петрова", "Николова"]);
  await link(guest, "Седни на трапезата").click();
  await guest.getByLabel("Код за трапезата").fill(code);
  await button(guest, "Седни на трапезата").click();
  await link(guest, "Отвори").click();
  await expect(button(guest, "Вземи си парче")).toBeVisible();
  await expect(button(guest, "Предложи късмет")).toBeVisible();
  await button(guest, "Вземи си парче").click();
  await expect(guest.locator("blockquote")).toBeVisible();
  const fortune = await guest.locator("blockquote").innerText();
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
    host.getByRole("heading", { name: "Минали празници" }),
  ).toBeVisible();
  await expect(button(host, "Стани от трапезата")).toBeVisible();
  await serve("Втора баница", 2);
  await expect(host.getByText("Опитаха баницата · 0 от 2")).toBeVisible();
  await guest.bringToFront();
  await guest.reload();
  await expect(guest.locator("blockquote")).toHaveText(fortune);
  await expect(button(guest, "Вземи си парче")).toHaveCount(0);
  await snap(guest, "archive");
  await link(guest, "Към трапезата").click();
  const choice = guest.getByRole("combobox", { name: "Баница", exact: true });
  await expect(choice.locator("option")).toHaveCount(2);
  const portions = guest
    .getByRole("row")
    .filter({ hasText: "Яна Николова" })
    .getByRole("cell");
  await expect(portions).toHaveText("0");
  await choice.selectOption({ index: 1 });
  await expect(portions).toHaveText("1");
  await choice.selectOption({ index: 0 });
  await expect(portions).toHaveText("0");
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
