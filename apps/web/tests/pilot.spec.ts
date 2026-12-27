import { test, expect, type Request } from "@playwright/test";
import {
  account,
  button,
  link,
  snap,
  menu,
  logout,
  chooseFortunes,
  catalogFortunes,
} from "./helpers";
test("three independent members", async ({ browser }) => {
  const [m, h, y] = await Promise.all(
    [1440, 390, 360].map((width) =>
      browser.newPage({ viewport: { width, height: 860 } }),
    ),
  );
  const audio = process.env.E2E_VOICE === "1";
  if (audio) test.setTimeout(150000);
  await account(m, ["Мария", "Петрова", "Христова"]);
  const friend = await account(h, ["Христо", "Кирилов", "Христов"]);
  const username = await account(y, ["Яна", "Петрова", "Николова"]);
  const sizes = [360, 390, 768, 1024, 1440];
  await expect(
    m.getByRole("heading", { name: "Хайде на трапезата!" }),
  ).toBeVisible();
  for (const width of sizes) {
    await m.setViewportSize({ width, height: 860 });
    await snap(m, "empty-tables" + width);
  }
  await link(m, "Сложи трапеза").click();
  await m.getByLabel("Име на трапезата").fill("Христови");
  await expect(m.getByLabel("Брой късмети")).toHaveCount(0);
  await m.getByLabel("Как да поднесем късметите?").selectOption("required");
  await expect(m.locator("textarea")).toHaveCount(0);
  const voice = m.getByLabel("Кой ще прочете късметите?");
  await expect(voice).toHaveValue("lora");

  for (const name of ["Иво", "Лора", "Ники", "Сияна", "Вера", "Явор"]) {
    await expect(voice.getByRole("option", { name, exact: true })).toHaveCount(
      1,
    );
  }
  await expect(m.getByText(/GlasLab/)).toHaveCount(0);
  for (const width of sizes) {
    await m.setViewportSize({ width, height: 860 });
    await snap(m, "new-table" + width);
  }
  await voice.selectOption("yavor");
  if (audio) {
    await button(m, "Чуй Явор").click();
    await expect(button(m, "Пауза")).toBeVisible();
    await button(m, "Пауза").click();
  }
  await expect(voice).toHaveValue("yavor");
  const notice = m.getByText(/За озвучаване изпращаме/);
  await expect(notice).toHaveCount(0);
  if (!audio) {
    await m.getByLabel("Как да поднесем късметите?").selectOption("text_only");
    await expect(notice).toHaveCount(0);
    await expect(voice).toHaveCount(0);
  }
  const ends = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
  await m.getByLabel("Кога ще вдигнем трапезата?").fill(ends);
  await expect(
    m.locator(
      'input[type="datetime-local"],input[type="time"],input[name="starts_at"]',
    ),
  ).toHaveCount(0);
  await expect(m.getByLabel("За какъв повод?")).toHaveCount(0);
  await m.getByLabel("Как да добавяме късмети?").selectOption("all");
  const writes: { path: string; data: unknown }[] = [];
  const trackCreation = (req: Request) => {
    const path = new URL(req.url()).pathname;
    if (
      req.method() === "POST" &&
      /^\/api\/v1\/(groups|events)(\/|$)/.test(path)
    )
      writes.push({ path, data: req.postDataJSON() });
  };
  m.on("request", trackCreation);
  await button(m, "Сложи трапеза").click();
  await expect(
    m.getByRole("heading", { name: "Христови", level: 1, exact: true }),
  ).toHaveCount(1);
  await expect(button(m, "Добави късмети")).toBeVisible();
  await expect(m.getByRole("dialog")).toHaveCount(0);
  await expect(link(m, "Нова баница")).toHaveCount(0);
  await expect(button(m, "Започни да събираш късмети")).toHaveCount(0);
  await expect(
    m.getByRole("heading", { name: "Христови", exact: true }),
  ).toHaveCount(1);
  m.off("request", trackCreation);
  expect(writes).toHaveLength(1);
  expect(writes[0].data).not.toHaveProperty("fortunes");
  expect(writes[0]).toMatchObject({
    path: "/api/v1/groups",
    data: {
      name: "Христови",
      kind: "family",
      ends_on: ends,
      audio_mode: audio ? "required" : "text_only",
      writer_mode: "all",
      default_voice_id: audio ? "yavor" : expect.any(String),
    },
  });
  await button(m, "Код за трапезата").click();
  await expect(
    m.getByRole("img", { name: "QR код за трапезата" }),
  ).toBeVisible();
  const code = await m.locator("dialog strong").innerText({ timeout: 5000 });
  await button(m, "Готово").click();
  await link(h, "Седни на трапезата").click();
  await h.getByLabel("Код за трапезата").fill(code);
  await button(h, "Седни на трапезата").click();
  await button(h, "Покани гости").click();
  await h.getByLabel("Потребителско име").fill(username);
  await button(h, "Изпрати покана").click();
  await expect(h.getByText("Поканата е изпратена.")).toBeVisible();
  await h.keyboard.press("Escape");
  await menu(y);
  await y.getByRole("link", { name: /Покани/ }).click();
  await expect(button(y, "Седни на трапезата")).toBeVisible();
  await snap(y, "inbox");
  await button(y, "Седни на трапезата").click();
  await expect(y.getByRole("heading", { name: "Христови" })).toBeVisible();
  await link(m, "Настройки").click();
  await expect(m.getByLabel("Име на трапезата")).toHaveValue("Христови");
  await expect(m.getByLabel("Кого ще поканиш?")).toHaveCount(0);
  await expect(button(m, "Запази името")).toBeVisible();
  await expect(m.getByLabel("Кой ще прочете късметите?")).toHaveCount(0);
  await expect(m.getByLabel("Как да добавяме късмети?")).toHaveCount(0);
  await expect(m.getByLabel("Кога ще вдигнем трапезата?")).toHaveCount(0);
  await expect(m.getByText(username, { exact: true })).toBeVisible();
  const member = m.locator(".entry").filter({ hasText: friend }).last();
  await expect(member.getByRole("button", { name: /съдомакин/ })).toHaveCount(
    0,
  );
  await expect(member.getByRole("button", { name: "Премахни" })).toBeVisible();
  await expect(m.getByText("Чорбаджийка", { exact: true })).toBeVisible();
  await snap(m, "settings");
  await link(m, "Христови").click();

  await expect(button(m, "Добави късмети")).toBeVisible();
  await y.reload();
  await expect(link(y, "Отвори")).toHaveCount(0);
  await expect(button(y, "Добави късмети")).toBeVisible();
  await expect(y.getByRole("textbox")).toHaveCount(0);
  await expect(link(y, "Управление")).toHaveCount(0);
  await h.reload();
  await expect(button(h, "Добави късмети")).toBeVisible();
  for (const [p, text] of [
    [h, "Ще имаш 12 повода за празник!"],
    [m, "Купи си по-голям куфар, ще ти трябва!"],
  ] as const) {
    await button(p, "Добави късмети").click();
    await expect(button(p, "Напиши късмет")).toHaveCount(0);
    await p.getByLabel("Текст на късмета").fill(text);
    await expect(p.getByRole("dialog").locator("textarea")).toHaveCount(1);
    await button(p, "Добави късмет").click();
    await expect(p.getByText(text, { exact: true })).toBeVisible();
    await snap(p, "entry");
  }
  await m.reload();
  await expect(m.getByText("Добавени късмети · 2")).toBeVisible();
  await button(m, "Добави късмети").click();
  await expect(m.getByLabel("Текст на късмета")).toBeVisible();
  await expect(m.getByRole("spinbutton")).toHaveCount(0);
  await chooseFortunes(m, catalogFortunes[0], catalogFortunes[1]);
  await expect(m.getByText("Добавени късмети · 4")).toBeVisible();
  await expect(button(m, "Подготви баницата")).toHaveCount(0);
  await expect(button(m, "Поднеси сега")).toHaveCount(0);
  await snap(m, "manage");
  if (audio) {
    await expect(m.getByText(/Готови 4 от 4 записа/)).toBeVisible({
      timeout: 90000,
    });
    await snap(m, "audio");
  }
  await expect(button(m, "Нов късмет")).toBeVisible();
  await expect(m.getByText("Баницата е на трапезата!")).toBeVisible();

  await h.goto("/groups");
  await expect(h.getByText("Баницата е на трапезата!")).toBeVisible();
  await snap(h, "active-groups");
  await h.getByRole("link", { name: /Христови/ }).click();
  await expect(
    h.locator(".group-meta").getByText("Гост", { exact: true }),
  ).toBeVisible();
  await expect(link(h, "Отвори")).toHaveCount(0);
  await expect(button(h, "Нов късмет")).toBeVisible();
  await snap(h, "active-group");
  await h.emulateMedia({ reducedMotion: "reduce" });
  await link(m, "Управление").click();
  await expect(link(m, "Към трапезата")).toBeVisible();
  const manage = m.url();
  await link(m, "Към трапезата").click();
  await y.reload();
  await expect(button(y, "Нов късмет")).toBeVisible();
  const authors = new Map([
    ["Ще имаш 12 повода за празник!", "От Христо Христов"],
    ["Купи си по-голям куфар, ще ти трябва!", "От Мария Христова"],
    [catalogFortunes[0], "От FortuneBite"],
    [catalogFortunes[1], "От FortuneBite"],
  ]);
  const results = new Set<string>();
  for (const p of [h, m, y]) {
    const tray = p.getByRole("region", { name: "Баница с късмети" });
    await expect(tray).toHaveText("Нов късмет");
    await button(p, "Нов късмет").click();
    const popup = p.getByRole("dialog", { name: "Твоят късмет", exact: true });
    await expect(popup).toBeVisible();
    await expect(popup).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
    const result = await popup
      .locator("blockquote")
      .innerText({ timeout: 5000 });
    results.add(result);
    expect(authors.has(result)).toBe(true);
    await expect(popup.locator(".strip b")).toHaveText(authors.get(result)!);
    if (p === h)
      expect(
        await popup
          .locator(".fortune-scroll")
          .evaluate((el) => el.getAnimations({ subtree: true }).length),
      ).toBe(0);
    if (p === y) {
      await expect(popup.locator(".silk")).toHaveCSS(
        "animation-name",
        "untied",
      );
      await expect(popup.locator(".strip")).toHaveCSS(
        "animation-name",
        "paper-open",
      );
      await p.locator(".fortune-scroll").evaluate((el) => {
        for (const animation of el.getAnimations({ subtree: true })) {
          animation.pause();
          animation.currentTime = 400;
        }
      });
      await p.screenshot({ path: "test-results/ribbon.png", fullPage: true });
      await p
        .locator(".fortune-scroll")
        .evaluate((el) =>
          el.getAnimations({ subtree: true }).forEach((a) => a.play()),
        );
      await expect(p.locator(".silk")).toHaveCSS("visibility", "hidden");
      if (audio) await expect(p.locator(".strip audio")).toHaveCount(1);
    }
    await expect
      .poll(() =>
        popup.evaluate((el) => {
          const { x, y, width, height } = el.getBoundingClientRect();
          const { clientWidth, clientHeight } = document.documentElement;
          return Math.max(
            Math.abs(x + (width - clientWidth) / 2),
            Math.abs(y + (height - clientHeight) / 2),
          );
        }),
      )
      .toBeLessThan(4);
    await snap(p, "result" + p.viewportSize()!.width);
    if (audio && p === y) {
      await button(p, "Чуй късмета").click();
      await expect(button(p, "Чуй отново")).toBeVisible({ timeout: 20000 });
      await button(p, "Чуй отново").click();
      await expect(button(p, "Пауза")).toBeVisible();
    }
    if (p === m) await p.keyboard.press("Escape");
    else
      await popup.getByRole("button", { name: "Затвори", exact: true }).click();
    await expect(popup).toHaveCount(0);
    await expect(p.locator("blockquote")).toHaveCount(0);
    await expect(p.getByText(/Моите късмети от тази трапеза/)).toHaveCount(0);
    await p.reload();
    await expect(button(p, "Нов късмет")).toBeVisible();
    await expect(popup).toHaveCount(0);
    await expect(p.locator("blockquote")).toHaveCount(0);
    await menu(p);
    await link(p, "Моите късмети").click();
    await expect(p.locator("blockquote")).toHaveText(result);
    await expect(p.locator(".strip b")).toHaveText(authors.get(result)!);
    await expect(
      p.getByText("Премахни от историята", { exact: true }),
    ).toHaveCount(0);
  }
  const original = await h.locator("blockquote").innerText();
  await link(h, "Христови").click();
  await expect(
    h.getByRole("img", { name: "Баница с 1 от 4 късмета" }),
  ).toBeVisible();
  await button(h, "Нов късмет").click();
  const finalPopup = h.getByRole("dialog", { name: "Твоят късмет" });
  const extra = await finalPopup.locator("blockquote").innerText();
  expect(extra).not.toBe(original);
  expect(results.has(extra)).toBe(false);
  expect(authors.has(extra)).toBe(true);
  await expect(finalPopup.locator(".strip b")).toHaveText(authors.get(extra)!);
  await finalPopup
    .getByRole("button", { name: "Затвори", exact: true })
    .click();
  await expect(finalPopup).toHaveCount(0);
  await expect(h.locator("blockquote")).toHaveCount(0);
  await expect(button(h, "Нов късмет")).toHaveCount(0);
  await expect(h.getByText("Останаха само трохи!")).toHaveCount(0);
  await expect(h.getByRole("region", { name: "Баница с късмети" })).toHaveText(
    "",
  );
  await expect(h.getByText(/Моите късмети от тази трапеза/)).toHaveCount(0);
  await expect(h).toHaveURL(/\/groups\/[a-f0-9-]+$/);
  await expect(
    h.getByRole("row").filter({ hasText: friend }).getByRole("cell"),
  ).toHaveText("2");
  await expect(
    h.getByRole("img", { name: "Баница с 0 от 4 късмета" }),
  ).toBeVisible();
  // A guest may still see their own submitted text, but not other authors' submissions.
  await expect(h.locator(".fortune-sheets .entry")).toHaveCount(1);
  await expect(h.locator(".fortune-sheets .entry")).toContainText(
    "От Христо Христов",
  );
  await expect(h.getByRole("row").filter({ hasText: friend })).toContainText(
    "Христо Христов",
  );
  await expect(
    h.getByRole("row").filter({ hasText: friend }),
  ).not.toContainText("Кирилов");
  await expect(
    h.getByRole("table", { name: "Парчета от „Христови“" }),
  ).toBeVisible();
  await expect(h.getByText("Всички поводи")).toHaveCount(0);
  for (const [name, role] of [
    ["Христо Христов", "Гост"],
    ["Мария Христова", "Чорбаджийка"],
    ["Яна Николова", "Гостенка"],
  ]) {
    const person = h.getByRole("rowheader").filter({ hasText: name });
    await expect(person.locator(".person-heading .role-label")).toHaveText(
      role,
    );
    await expect(person.locator(".person-heading")).toHaveCSS(
      "flex-direction",
      "row",
    );
  }
  await snap(h, "group-counts");
  await m.goto(manage);
  await button(m, "Добави късмети").click();
  await m.getByLabel("Текст на късмета").fill("Смехът ще бъде твоят спътник!");
  await button(m, "Добави късмет").click();
  await expect(
    m.getByRole("img", { name: "Баница с 1 от 5 късмета" }),
  ).toBeVisible({
    timeout: audio ? 60000 : 5000,
  });
  await button(m, "Добави късмети").click();
  await expect(m.getByRole("spinbutton")).toHaveCount(0);
  await chooseFortunes(m, catalogFortunes[2]);
  await expect(
    m.getByRole("img", { name: "Баница с 2 от 6 късмета" }),
  ).toBeVisible({
    timeout: audio ? 60000 : 5000,
  });
  await h.reload();
  await expect(
    h.getByRole("img", { name: "Баница с 2 от 6 късмета" }),
  ).toBeVisible();
  await y.goto("/groups/new");
  await y.getByLabel("Име на трапезата").fill("Приятели");
  await y.getByLabel("Кого ще поканиш?").selectOption("friends");
  await y.getByLabel("Кога ще вдигнем трапезата?").fill(ends);
  await y.getByLabel("Как да поднесем късметите?").selectOption("required");
  await expect(y.getByLabel("Кой ще прочете късметите?")).toHaveValue("lora");
  await snap(y, "new-group");
  await button(y, "Сложи трапеза").click();
  await button(y, "Код за трапезата").click();
  const otherCode = await y
    .locator("dialog strong")
    .innerText({ timeout: 5000 });
  await button(y, "Готово").click();
  await h.goto("/groups/join#" + otherCode);
  await expect(h.getByLabel("Код за трапезата")).toHaveValue(otherCode);
  await expect(h).toHaveURL(/groups\/join$/);
  await button(h, "Седни на трапезата").click();
  await expect(
    h.locator(".group-meta").getByText("Гост", { exact: true }),
  ).toBeVisible();
  await expect(link(h, "Настройки")).toHaveCount(0);
  await expect(link(h, "Управление")).toHaveCount(0);
  await h.goto("/groups");
  await expect(h.getByRole("link", { name: /Приятели.*Гост/ })).toBeVisible();
  await expect(h.getByRole("link", { name: /Гост.*Христови/ })).toBeVisible();
  for (const action of ["Сложи трапеза", "Седни на трапезата"]) {
    await expect(link(h, action).locator(".table-art")).toBeVisible();
  }
  await expect(h.getByRole("heading", { name: "Моите трапези" })).toBeVisible();
  await snap(h, "two-groups");
  await logout(h);
  await expect(link(h, "Вход")).toBeVisible();
  const second = await browser.newPage({
    viewport: { width: 768, height: 900 },
  });
  await account(second, friend);
  await second.setViewportSize({ width: 1440, height: 950 });
  await expect(second.getByText("Гост", { exact: true })).toHaveCount(2);
  await snap(second, "two-groups-wide");
  await second.setViewportSize({ width: 768, height: 900 });
  await menu(second);
  await link(second, "Моите късмети").click();
  await expect(second.locator("blockquote")).toHaveText([extra, original]);
  await expect(
    second.getByText("Премахни от историята", { exact: true }),
  ).toHaveCount(0);
  await second.close();
  expect(results.size).toBe(3);
  await m.goto(manage);
  await expect(m.getByText("Опитаха баницата · 3 от 3")).toBeVisible();
  m.once("dialog", (dialog) => dialog.accept());
  await button(m, "Прибери баницата").click();
  await expect(m.locator("blockquote")).toHaveCount(6);
  await y.goto(manage.replace(/\/manage$/, ""));
  await expect(y).toHaveURL(/\/groups\/[a-f0-9-]+$/);
  await expect(y.locator("blockquote")).toHaveCount(6);
  await expect(y.getByText("От Христо Христов", { exact: true })).toBeVisible();
  await expect(y.getByText("От Мария Христова", { exact: true })).toHaveCount(
    2,
  );
  await expect(y.getByText("От FortuneBite", { exact: true })).toHaveCount(3);
  await expect(link(y, "Управление")).toHaveCount(0);
  await expect(button(y, "Нов късмет")).toHaveCount(0);
  await expect(y.locator("audio")).toHaveCount(0);
  await y.goto("/history");
  await expect(y.locator("blockquote")).toHaveCount(1);
  await expect(y.locator("audio")).toHaveCount(0);
  await expect(y.getByText(/90 дни/)).toHaveCount(0);
  await Promise.all([m, h, y].map((p) => p.close()));
});

test("a guest can invite after signing in, only the owner can delete the table", async ({
  browser,
}) => {
  const owner = await browser.newPage({
    viewport: { width: 360, height: 900 },
  });
  const guest = await browser.newPage();
  await account(owner, ["Мария", "Петрова", "Христова"]);
  const handle = await account(guest, ["Яна", "Петрова", "Николова"]);
  await logout(guest);
  await link(owner, "Сложи трапеза").click();
  await owner.getByLabel("Име на трапезата").fill("Край елхата");
  await owner
    .getByLabel("Кога ще вдигнем трапезата?")
    .fill(new Date(Date.now() + 86400000).toISOString().slice(0, 10));
  await owner
    .getByLabel("Как да поднесем късметите?")
    .selectOption("text_only");
  await button(owner, "Сложи трапеза").click();
  await button(owner, "Код за трапезата").click();
  const code = await owner
    .locator("dialog strong")
    .innerText({ timeout: 5000 });
  await expect(
    owner.getByRole("img", { name: "QR код за трапезата" }),
  ).toBeVisible();
  await snap(owner, "qr-invitation");
  await button(owner, "Готово").click();
  await expect(link(owner, "Настройки")).toBeVisible();
  await guest.bringToFront();
  await guest.goto("/groups/join#" + code);
  await expect(guest).toHaveURL(/\/login$/);
  await guest
    .getByLabel("Потребителско име или имейл", { exact: true })
    .fill(handle);
  await guest.getByLabel("Парола", { exact: true }).fill("abcdefgh");
  await button(guest, "Влез").click();
  await expect(guest.getByLabel("Код за трапезата")).toHaveValue(code);
  await button(guest, "Седни на трапезата").click();
  await expect(
    guest.getByRole("heading", { name: "Край елхата" }),
  ).toBeVisible();
  const groupUrl = new URL(guest.url());
  await button(guest, "Покани гости").click();
  await button(guest, "Генерирай код").click();
  await expect(
    guest.getByRole("img", { name: "QR код за трапезата" }),
  ).toBeVisible();
  await button(guest, "Готово").click();
  await expect(
    guest.getByRole("img", { name: "QR код за трапезата" }),
  ).toHaveCount(0);
  await guest.keyboard.press("Escape");
  await expect(link(guest, "Настройки")).toHaveCount(0);
  await expect(link(guest, "Управление")).toHaveCount(0);
  await guest.goto(groupUrl.pathname + "/manage");
  await expect(guest).toHaveURL(groupUrl.href);
  await expect(
    guest.getByRole("heading", { name: "Настройки на трапезата" }),
  ).toHaveCount(0);
  await expect(button(guest, "Изтрий трапезата")).toHaveCount(0);
  await expect(button(guest, "Архивирай трапезата")).toHaveCount(0);

  await owner.bringToFront();
  await link(owner, "Настройки").click();
  const remove = button(owner, "Изтрий трапезата");
  await expect(remove).toBeVisible();
  await expect(button(owner, "Предай домакинството")).toHaveCount(0);
  await expect(button(owner, "Архивирай трапезата")).toHaveCount(0);
  await remove.click();
  const dialog = owner.getByRole("dialog");
  await expect(dialog).toContainText("Край елхата");
  for (const width of [360, 1440]) {
    await owner.setViewportSize({ width, height: 900 });
    await expect(button(owner, "Изтрий завинаги")).toBeVisible();
    await snap(owner, "delete-table-" + width);
  }
  await button(owner, "Отказ").click();
  await expect(dialog).toHaveCount(0);
  await owner.reload();
  await remove.click();
  await button(owner, "Изтрий завинаги").click();
  await expect(owner).toHaveURL(/\/groups$/);
  for (const person of [owner, guest]) {
    await person.goto("/groups");
    await expect(
      person.getByRole("heading", { name: "Хайде на трапезата!" }),
    ).toBeVisible();
    await expect(person.getByRole("link", { name: /Край елхата/ })).toHaveCount(
      0,
    );
    await expect(person.getByText(/Архивирани трапези/)).toHaveCount(0);
    await expect(button(person, "Възстанови")).toHaveCount(0);
    const removed = await person.request.get("/api/v1" + groupUrl.pathname);
    expect(removed.status()).toBe(404);
  }
  await Promise.all([owner.close(), guest.close()]);
});
