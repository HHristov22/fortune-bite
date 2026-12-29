import { test, expect, type Page } from "@playwright/test";
import { account, button, menu } from "./helpers";

const receiptSubject = "Благодарим ти, че си част от FortuneBite! 💛";
const host =
  process.env.E2E_DOCKER === "1" ? "host.docker.internal" : "127.0.0.1";
const mailpit = "http://" + host + ":8025/api/v1/";
type Envelope = { ID: string; To: { Address: string }[]; Subject: string };
async function snap(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({
    path: "test-results/" + name + ".png",
    animations: "disabled",
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    ),
  ).toBeLessThanOrEqual(1);
}
async function messages(page: Page) {
  return (await (await page.request.get(mailpit + "messages?limit=100")).json())
    .messages as Envelope[];
}
async function read(page: Page, id: string) {
  return (await page.request.get(mailpit + "message/" + id)).json();
}
test("feedback drafts, focus and narrow screens", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await account(page, ["Мария", "Петрова", "Христова"]);
  await page.goto("/groups/new");
  const title = page.getByPlaceholder("Например Коледа у дома");
  await title.fill("Нашата Коледа");
  const entry = button(page, "Обратна връзка");
  const dialog = page.getByRole("dialog", { name: "Обратна връзка" });
  const field = dialog.locator("textarea");
  await expect(entry).toHaveCount(1);
  await snap(page, "feedback-menu");
  await entry.click();
  await expect(
    dialog.getByRole("heading", { name: "Как беше баницата?" }),
  ).toBeVisible();
  await expect(
    dialog.getByText("Коментар за баницата (по желание)"),
  ).toBeVisible();
  await expect(dialog.locator(".fb-face[aria-pressed=true]")).toHaveCount(0);
  await expect(dialog.locator(".fb-scale")).toBeEmpty();
  await expect(dialog.locator(".fb-face")).toHaveCount(5);
  await expect(
    dialog.getByText(/До собственика|До подателя|Изглед на телефон/),
  ).toHaveCount(0);
  await snap(page, "feedback-initial");
  await field.focus();
  await page.keyboard.press("Tab");
  await expect(page.locator("dialog[open]")).toHaveCount(1);
  await page.keyboard.press("Shift+Tab");
  await expect(dialog.locator(":focus")).toHaveCount(1);
  await button(page, "Изпрати мнение").click();
  await expect(dialog.getByRole("alert")).toContainText("Избери оценка");
  await field.fill("я".repeat(801));
  await expect(field).toHaveValue("я".repeat(800));
  await field.fill("Прекрасна баница!");
  for (const label of [
    "Загоря баницата!",
    "Нещо ми липсваше",
    "Горе-долу",
    "Хареса ми!",
    "Искам още едно парче!",
  ]) {
    await button(page, label).click();
    await expect(dialog.locator(".fb-scale")).toHaveText(label);
    await expect(field).toHaveValue("Прекрасна баница!");
  }
  await snap(page, "feedback-desktop");
  await button(page, "Искам още едно парче!").click();
  await expect(dialog.locator(".fb-face[aria-pressed=true]")).toHaveCount(0);
  await expect(dialog.locator(".fb-scale")).toBeEmpty();
  await button(page, "Идея").click();
  await expect(field).toBeEmpty();
  await expect(field).toHaveAttribute("rows", "5");
  await expect(dialog.getByText("Как ще ти помогне тази промяна?")).toHaveCount(
    0,
  );
  await button(page, "Изпрати идея").click();
  await expect(dialog.getByRole("alert")).toContainText("Опиши идеята");
  await field.fill("Празнична картичка");
  await snap(page, "feedback-idea");
  await button(page, "Проблем").click();
  await expect(field).toBeEmpty();
  await expect(field).toHaveAttribute("placeholder", /^Опиши какво/);
  await dialog.getByRole("combobox").selectOption("voice");
  await field.fill("Прочитът спира");
  await page.keyboard.press("Escape");
  await expect(entry).toBeFocused();
  await expect(title).toHaveValue("Нашата Коледа");
  await entry.click();
  await expect(field).toHaveValue("Прочитът спира");
  await expect(dialog.getByRole("combobox")).toHaveValue("voice");
  await page.mouse.click(4, 4);
  await expect(dialog).toHaveCount(0);
  for (const [width, height] of [
    [390, 844],
    [320, 568],
    [568, 320],
  ]) {
    await page.setViewportSize({ width, height });
    await menu(page);
    await entry.scrollIntoViewIfNeeded();
    await snap(page, "feedback-menu-" + width);
    await entry.click();
    await expect(page.locator("dialog[open]")).toHaveCount(1);
    await button(page, "Мнение").click();
    await expect(field).toHaveValue("Прекрасна баница!");
    await page.mouse.move(0, 0);
    await snap(page, "feedback-phone-" + width);
    const sizes = await dialog
      .locator(".fb-face")
      .evaluateAll((nodes) => nodes.map((el) => el.getBoundingClientRect()));
    expect(new Set(sizes.map((r) => r.y)).size).toBe(1);
    expect(sizes.every((r) => r.width >= 44 && r.height >= 44)).toBe(true);
    await button(page, "Идея").click();
    await expect(field).toHaveValue("Празнична картичка");
    await button(page, "Проблем").click();
    await snap(page, "feedback-problem-" + width);
    await button(page, "Съобщи за проблема").scrollIntoViewIfNeeded();
    await expect(button(page, "Съобщи за проблема")).toBeInViewport();
    await button(page, "Затвори прозореца").click();
    await expect(entry).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(page.locator("dialog[open]")).toHaveCount(0);
  }
  await expect(title).toHaveValue("Нашата Коледа");
});
test("verified feedback reaches both Mailpit recipients only once after lost response", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await account(page, ["Мария", "Петрова", "Христова"]);
  const email = (await (await page.request.get("/api/v1/me")).json()).email;
  const entry = button(page, "Обратна връзка");
  await entry.click();
  await button(page, "Идея").click();
  await page.locator("#fb-message").fill("Скрита идея");
  await button(page, "Проблем").click();
  await page.locator("#fb-area").selectOption("invite");
  await button(page, "Мнение").click();
  await button(page, "Искам още едно парче!").click();
  const note = "Обичам празниците!\n<приятели>";
  await page.locator("#fb-message").fill(note);
  const submit = button(page, "Изпрати мнение");
  await expect(page.getByLabel("Текуща парола")).toHaveCount(0);
  await expect(page.locator("#fb-message")).toHaveValue(note);
  const keys: string[] = [];
  let ref = "";
  await page.route("**/api/v1/feedback", async (route) => {
    const data = route.request().postDataJSON();
    expect(Object.keys(data).sort()).toEqual([
      "kind",
      "message",
      "rating",
      "request_id",
    ]);
    keys.push(data.request_id);
    if (keys.length === 1) {
      const res = await route.fetch();
      expect(res.status()).toBe(202);
      ref = (await res.json()).reference;
      await route.abort();
    } else await route.continue();
  });
  await submit.evaluate((b: HTMLButtonElement) => {
    b.click();
    b.click();
  });
  await expect(page.getByRole("alert")).toContainText("Няма връзка");
  await expect(page.locator("#fb-message")).toHaveValue(note);
  await snap(page, "feedback-error");
  await submit.click();
  await expect(page.getByText("Благодарим за мнението!")).toBeVisible();
  await snap(page, "feedback-thanks");
  expect(keys).toEqual([keys[0], keys[0]]);
  await button(page, "Готово").click();
  await entry.click();
  await expect(page.locator("#fb-message")).toBeEmpty();
  await expect(page.locator(".fb-face[aria-pressed=true]")).toHaveCount(0);
  await button(page, "Идея").click();
  await expect(page.locator("#fb-message")).toBeEmpty();
  await expect
    .poll(
      async () =>
        (await messages(page)).filter(
          (m) =>
            m.Subject.includes(ref) ||
            (m.To[0].Address === email && m.Subject === receiptSubject),
        ).length,
    )
    .toBe(2);
  const all = await messages(page);
  const owner = await read(page, all.find((m) => m.Subject.includes(ref))!.ID);
  const sender = await read(
    page,
    all.find((m) => m.To[0].Address === email && m.Subject === receiptSubject)!
      .ID,
  );
  expect(owner.Subject).toBe("[FortuneBite] Ново мнение · 5/5 · " + ref);
  expect(sender.Subject).toBe(receiptSubject);
  expect(owner.To.map((x: { Address: string }) => x.Address)).toEqual([
    "feedback@example.test",
  ]);
  expect(sender.To.map((x: { Address: string }) => x.Address)).toEqual([email]);
  for (const msg of [owner, sender]) {
    expect(msg.Cc ?? []).toHaveLength(0);
    expect(msg.Bcc ?? []).toHaveLength(0);
    for (const body of [msg.HTML, msg.Text]) {
      expect(body).toContain(ref);
      expect(body).not.toContain("Скрита идея");
      expect(body).not.toContain("Покани и кодове");
      expect(body).not.toContain(email);
      expect(body).not.toContain("Мария");
    }
  }
  expect(owner.HTML).toContain("&lt;приятели&gt;");
  expect(owner.Text.replaceAll("\r", "")).toContain(note);
  expect(JSON.stringify(sender)).not.toContain("feedback@example.test");
  for (const body of [sender.HTML, sender.Text]) {
    expect(body).not.toContain("Обичам");
    expect(body).toContain("Благодарим ти за мнението! 🥧");
    expect(body).toContain("Получихме отзива ти за баницата!");
  }
  console.log("Mailpit", ref, "owner and sender, HTML + text verified");
});

test("ideas and problems send only the active fields", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await account(page, ["Мария", "Петрова", "Христова"]);
  const email = (await (await page.request.get("/api/v1/me")).json()).email;
  await menu(page);
  const entry = button(page, "Обратна връзка");
  await entry.click();
  await button(page, "Загоря баницата!").click();
  await button(page, "Идея").click();
  await page.locator("#fb-message").fill("Още празнични герои");

  for (const [kind, send, done] of [
    ["idea", "Изпрати идея", "Благодарим за идеята!"],
    ["problem", "Съобщи за проблема", "Благодарим, че ни съобщи!"],
  ]) {
    if (kind === "problem") {
      await entry.click();
      await button(page, "Проблем").click();
      await snap(page, "feedback-problem");
      const area = page.getByRole("combobox", {
        name: "Къде се случи?",
        exact: true,
      });
      await expect(area).toHaveAttribute("required", "");
      await expect(area).toHaveValue("");
      await page.locator("#fb-message").fill("Четенето спря.");
      await expect(button(page, send)).toBeDisabled();
      await area.selectOption("voice");
      await expect(button(page, send)).toBeEnabled();
      await page.locator("#fb-message").clear();
      await button(page, send).click();
      await expect(page.getByRole("alert")).toContainText(
        "Опиши какво се случи",
      );
      await page.locator("#fb-message").fill("Четенето спря.");
    }
    const response = page.waitForResponse((r) =>
      r.url().endsWith("/api/v1/feedback"),
    );
    await button(page, send).click();
    const res = await response;
    expect(res.status()).toBe(202);
    const ref = (await res.json()).reference;
    const topic = kind === "idea" ? "Нова идея" : "Сигнал за проблем";
    await expect
      .poll(async () => {
        const all = await messages(page);
        const owner = all.find((m) => m.Subject.includes(ref));
        if (!owner) return false;
        const notice = await read(page, owner.ID);
        expect(notice.Subject).toBe("[FortuneBite] " + topic + " · " + ref);
        if (kind === "problem") {
          expect(notice.Text).toContain("Категория · Четене на глас");
          expect(notice.HTML).toContain(
            "<strong>Категория</strong> · Четене на глас",
          );
        }
        expect(notice.HTML.includes("color:#ac152b;font-weight:bold")).toBe(
          kind === "problem",
        );
        for (const m of all.filter(
          (m) => m.To[0].Address === email && m.Subject === receiptSubject,
        )) {
          const letter = await read(page, m.ID);
          if (letter.Text.includes(ref)) {
            const opening =
              kind === "idea"
                ? "Получихме идеята ти за подобрение!"
                : "Получихме сигнала ти за проблем!";
            expect(letter.Text).toContain(opening);
            expect(letter.HTML).toContain(opening);
            return letter.HTML.includes(ref);
          }
        }
        return false;
      })
      .toBe(true);
    expect(Object.keys(res.request().postDataJSON()).sort()).toEqual([
      ...(kind === "problem" ? ["area"] : []),
      "kind",
      "message",
      "request_id",
    ]);
    await expect(page.getByText(done)).toBeVisible();
    await button(page, "Готово").click();
    await expect(entry).toBeFocused();
  }
});
