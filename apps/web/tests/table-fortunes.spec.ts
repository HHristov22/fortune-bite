import { test, expect, type Request } from "@playwright/test";
import { randomUUID } from "node:crypto";
import {
  account,
  button,
  link,
  snap,
  chooseFortunes,
  catalogFortunes,
} from "./helpers";

test("the owner can reach only closure on a published occasion without a deadline", async ({
  page,
}) => {
  await account(page, ["Мария", "Иванова", "Колева"]);
  await page.route("**/api/v1/events/*/manage", async (route) => {
    const response = await route.fetch();
    await route.fulfill({
      response,
      json: {
        ...(await response.json()),
        status: "open",
        starts_at: new Date().toISOString(),
        ends_at: null,
        can_write: false,
      },
    });
  });
  await link(page, "Сложи трапеза").click();
  await page.getByLabel("Име на трапезата").fill("Стар празник");
  await button(page, "Сложи трапеза").click();
  await link(page, "Управление").click();
  await expect(button(page, "Прибери баницата")).toBeVisible();
  await expect(button(page, "Запази настройките")).toHaveCount(0);
  await expect(button(page, "Нов късмет")).toHaveCount(0);
  await expect(page.getByLabel("Кога ще вдигнем трапезата?")).toHaveCount(0);
  await expect(page.locator("textarea")).toHaveCount(0);
  await page.unrouteAll({ behavior: "wait" });
});

test("ready recordings added and removed elsewhere follow the table poll", async ({
  page,
}) => {
  // No server writes take place for these mocked recordings. Exercise fallback reads.
  await page.addInitScript(() => {
    Object.defineProperty(window, "EventSource", { value: undefined });
  });
  await account(page, ["Мария", "Иванова", "Колева"]);
  const fortunes = ["Радост!", "Здраве!"].map((display_text) => ({
    id: randomUUID(),
    display_text,
    author_name: null,
    source: "builtin",
    author_id: null,
    content_version: 1,
    drawn: false,
  }));
  const started = new Date().toISOString();
  let visible = fortunes.slice(0, 1);
  let version = 2;
  // The second contribution is already recorded before the next overview poll.
  await page.route("**/api/v1/groups/*/overview", async (route) => {
    const response = await route.fetch();
    const count = visible.length;
    const view = await response.json();
    await route.fulfill({
      response,
      json: {
        ...view,
        event: {
          ...view.event,
          status: "open",
          starts_at: started,
          version,
          target_count: count,
          count,
          remaining: count,
          total: count,
          failed: 0,
          pending: 0,
          fortunes: visible,
        },
      },
    });
  });
  await page.route("**/api/v1/events/*/preparation", async (route) => {
    await route.fulfill({
      json: {
        version,
        status: "open",
        ready: visible.length,
        total: visible.length,
        failed: 0,
        items: visible.map((f) => ({
          fortune_id: f.id,
          status: "ready",
          error_code: null,
          preview_url: `/api/v1/events/test/fortunes/${f.id}/preview`,
        })),
      },
    });
  });
  await link(page, "Сложи трапеза").click();
  await page.getByLabel("Име на трапезата").fill("Два записа");
  await page.getByLabel("Как да поднесем късметите?").selectOption("required");
  await button(page, "Сложи трапеза").click();
  const listen = button(page, "Чуй записа");
  await expect(listen).toHaveCount(1);
  visible = fortunes;
  version++;
  await expect(page.getByText("Готови 2 от 2 записа")).toBeVisible({
    timeout: 12000,
  });
  await expect(listen).toHaveCount(2);
  visible = fortunes.slice(1);
  version++;
  await expect(page.getByText("Записът е готов", { exact: true })).toBeVisible({
    timeout: 12000,
  });
  await expect(listen).toHaveCount(1);
  await expect(page.locator(".fortune-sheet")).toContainText("Здраве!");
  await page.unrouteAll({ behavior: "wait" });
});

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
  const recap = page.getByText(/всички на трапезата ще видят тук и по имейл/);
  await expect(recap).toHaveCount(0);
  const counts = page.getByRole("table", {
    name: "Парчета от „Край камината“",
  });
  await expect(counts.getByRole("cell")).toHaveText(["0"]);
  page.off("request", track);
  expect(writes).toHaveLength(1);
  expect(new URL(writes[0].url()).pathname).toBe("/api/v1/groups");
  expect(writes[0].postDataJSON().audio_mode).toBe("required");
  expect(writes[0].postDataJSON()).not.toHaveProperty("fortunes");
  await expect(button(page, "Подготви баницата")).toHaveCount(0);
  await expect(button(page, "Поднеси сега")).toHaveCount(0);
  await expect(button(page, "Нов късмет")).toHaveCount(0);
  await expect(page.getByText(/За озвучаване изпращаме/)).toHaveCount(0);
  const deadline = page.getByLabel("Кога ще вдигнем трапезата?");
  const reader = page.getByLabel("Кой ще прочете късметите?");
  await link(page, "Управление").click();
  await expect(button(page, "С моето одобрение")).toBeVisible();
  const lastDay = new Date(writes[0].postDataJSON().ends_on).toLocaleDateString(
    "bg-BG",
    { dateStyle: "long", timeZone: "UTC" },
  );
  await expect(deadline).toHaveCount(0);
  const schedule = page.getByText("До " + lastDay + " включително");
  await expect(schedule).toBeVisible();
  await reader.selectOption("yavor");
  const saved = page.waitForResponse(
    (r) =>
      r.request().method() === "PATCH" && /\/events\/[a-f0-9-]+$/.test(r.url()),
  );
  await button(page, "Запази настройките").click();
  const response = await saved;
  expect(response.ok()).toBe(true);
  expect(response.request().postDataJSON()).not.toHaveProperty("ends_on");
  await page.reload();
  await expect(deadline).toHaveCount(0);
  await expect(schedule).toBeVisible();
  await expect(reader).toHaveValue("yavor");
  await expect(reader.getByRole("option")).toHaveText(["Лора", "Явор"]);
  await link(page, "Към трапезата").click();
  await expect(button(page, "Добави късмети")).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await button(page, "Добави късмети").click();
  await expect(editor).toBeVisible();
  await expect(page.getByRole("dialog").locator("textarea")).toHaveCount(1);
  await expect(page.getByRole("spinbutton")).toHaveCount(0);
  await expect(button(page, "Добави от каталога")).toHaveCount(1);
  await chooseFortunes(page, "Мария Николова", catalogFortunes[0]);
  await expect(page.getByText("Добавени късмети · 1")).toBeVisible();
  await expect(
    page.getByText("От Мария Николова", { exact: true }),
  ).toHaveCount(1);
  await expect(page.getByText("Баницата е на трапезата!")).toBeVisible();
  await expect(recap).toBeVisible();
  await link(page, "Управление").click();
  await expect(deadline).toHaveCount(0);
  await expect(schedule).toBeVisible();
  await expect(reader).toHaveCount(0);
  await expect(button(page, "Прибери баницата")).toBeVisible();
  await link(page, "Към трапезата").click();
  const later = "Нова усмивка всяка сутрин!";
  await button(page, "Добави късмети").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.locator("textarea")).toHaveCount(1);
  await button(page, "Добави от каталога").click();
  const search = page.getByRole("searchbox", { name: "Търси късмет" });
  await expect(page.getByRole("checkbox")).toHaveCount(10);
  await search.fill("несъществуващтекст");
  await expect(
    page.getByText("Няма съвпадения. Опитай с друга дума."),
  ).toBeVisible();
  await search.fill(catalogFortunes[0]);
  await expect(page.getByRole("checkbox")).toBeDisabled();
  await expect(page.getByText("Вече е в баницата")).toBeVisible();
  await expect(button(page, "Добави избраните")).toBeDisabled();
  await dialog.getByRole("button", { name: "Затвори", exact: true }).click();
  await expect(editor).toBeVisible();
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
    expected_approval: false,
    expected_audio_mode: "required",
  });
  const own = page.locator(".entry").filter({ hasText: later });
  await expect(own).toContainText("От Мария Николова");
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
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText(revised, { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText(revised, { exact: true })).toBeVisible();
  await expect(page.getByText("Добавени късмети · 2")).toBeVisible();
  await expect(page.getByText(later, { exact: true })).toHaveCount(0);
  for (const [text, remaining] of [
    [revised, 1],
    [catalogFortunes[0], 0],
  ] as const) {
    const row = page.locator(".entry").filter({ hasText: text });
    page.once("dialog", (dialog) => dialog.accept());
    await row.getByRole("button", { name: "Премахни", exact: true }).click();
    await expect(row).toHaveCount(0);
    await expect(
      page.getByText("Добавени късмети · " + remaining),
    ).toBeVisible();
  }
  await expect(
    page.getByRole("img", { name: "Баница с 0 от 0 късмета" }),
  ).toBeVisible();
  await expect(button(page, "Нов късмет")).toHaveCount(0);
  await expect(counts.getByRole("cell")).toHaveText(["0"]);
});

test("an unavailable current voice is retained without resending the deadline", async ({
  page,
}) => {
  await account(page, ["Яна", "Кирилова", "Николова"]);
  await link(page, "Сложи трапеза").click();
  await page.getByLabel("Име на трапезата").fill("Семейна вечеря");
  await expect(page.getByLabel("Кой ще прочете късметите?")).toHaveValue(
    "lora",
  );
  await button(page, "Сложи трапеза").click();
  await expect(link(page, "Управление")).toBeVisible();
  await page.route("**/api/v1/voices", (route) =>
    route.fulfill({
      json: [{ id: "yavor", label: "Явор", sample_url: null }],
    }),
  );
  await link(page, "Управление").click();
  await expect(
    page.getByText(
      "Текущият глас вече не е достъпен. Можеш да го запазиш или да избереш друг глас.",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(page.locator("[name=ends_on]")).toHaveCount(0);
  const updated = page.waitForResponse(
    (r) =>
      r.request().method() === "PATCH" && /\/events\/[a-f0-9-]+$/.test(r.url()),
  );
  await button(page, "Запази настройките").click();
  const response = await updated;
  expect(response.status()).toBe(200);
  expect(response.request().postDataJSON()).not.toHaveProperty("voice_id");
  expect((await response.json()).voice_id).toBe("lora");
  await page.reload();
  expect(response.request().postDataJSON()).not.toHaveProperty("ends_on");
  await expect(page.getByText(/^До .* включително$/)).toBeVisible();
});

test("reopening the picker reads the edited catalog without a table change", async ({
  page,
}) => {
  await account(page, ["Яна", "Иванова", "Тестова"]);
  await link(page, "Сложи трапеза").click();
  await page.getByLabel("Име на трапезата").fill("Промяна в каталога");
  await button(page, "Сложи трапеза").click();
  await button(page, "Добави късмети").click();
  const browse = button(page, "Добави от каталога");
  await browse.click();
  const dialog = page.getByRole("dialog", { name: "Избери от каталога" });
  await expect(dialog.getByRole("checkbox")).toHaveCount(10);
  await dialog.getByRole("button", { name: "Затвори", exact: true }).click();
  const replacement = "Нов късмет от базата!";
  await page.route("**/api/v1/events/*/catalog", async (route) => {
    const response = await route.fetch();
    const [item] = await response.json();
    await route.fulfill({
      response,
      json: [{ ...item, display_text: replacement }],
    });
  });
  await browse.click();
  await expect(dialog.getByRole("checkbox")).toHaveCount(1);
  await expect(
    dialog.getByRole("checkbox", { name: replacement }),
  ).toBeVisible();
});

test("the open table shows the signed results at the deadline without reload", async ({
  page,
}) => {
  await account(page, ["Яна", "Иванова", "Тестова"]);
  let end = 0;
  await page.route("**/api/v1/groups/*/overview", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    end ||= Date.now() + 2200;
    const closed = Date.now() >= end;
    await route.fulfill({
      response,
      json: {
        ...data,
        event: {
          ...data.event,
          status: closed ? "closed" : "open",
          read_only: closed,
          ends_at: new Date(end).toISOString(),
          remaining: 0,
          count: 2,
          total: 2,
        },
      },
    });
  });
  await page.route("**/api/v1/events/*/archive", async (route) => {
    await route.fulfill({
      json: [
        {
          display_text: catalogFortunes[0],
          recipient_name: "Иван Петров",
          source: "builtin",
          author_name: "Яна Тестова",
          audio_url: null,
        },
        {
          display_text: "Щастие!",
          recipient_name: "Яна Тестова",
          source: "manual",
          author_name: "Иван Петров",
          audio_url: null,
        },
      ],
    });
  });
  await link(page, "Сложи трапеза").click();
  await page.getByLabel("Име на трапезата").fill("Новогодишна баница");
  await page.getByLabel("Как да поднесем късметите?").selectOption("text_only");
  await button(page, "Сложи трапеза").click();
  await expect(button(page, "Добави късмети")).toBeVisible();
  const slips = page.locator(".recap-slip");
  await expect(slips).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: "На кого какво се падна?" }),
  ).toBeVisible({ timeout: 8000 });
  await expect(slips.locator(".recap-recipient b")).toHaveText([
    "Иван Петров",
    "Яна Тестова",
  ]);
  await expect(slips.first().locator(".recap-recipient")).toHaveCSS(
    "background-color",
    "rgba(0, 0, 0, 0)",
  );
  await expect(slips.locator("footer")).toHaveText([
    "От Яна Тестова",
    "От Иван Петров",
  ]);
  await expect(slips.first().locator("footer")).toHaveCSS(
    "text-align",
    "right",
  );
  await expect(slips.first().locator("blockquote")).toHaveText(
    catalogFortunes[0],
  );
  await expect(page.locator("audio")).toHaveCount(0);
  await snap(page, "midnight-results");
  await page.setViewportSize({ width: 360, height: 800 });
  await snap(page, "midnight-results-mobile");
});
