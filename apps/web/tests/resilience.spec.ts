import { test, expect, type Page } from "@playwright/test";
import {
  account,
  button,
  catalogFortunes,
  chooseFortunes,
  link,
  tableCode,
} from "./helpers";

async function table(page: Page) {
  await account(page, ["Мария", "Георгиева", "Петрова"]);
  await link(page, "Сложи трапеза").click();
  await page.getByLabel("Име на трапезата").fill("Край елхата");
  await page.getByLabel("Как да поднесем късметите?").selectOption("text_only");
  await button(page, "Сложи трапеза").click();
  await expect(button(page, "Добави късмети")).toBeVisible();
}

function gate() {
  let release!: () => void;
  const wait = new Promise<void>((resolve) => {
    release = resolve;
  });
  return { wait, release };
}

test("a guest confirms a changed action after a conflict and after a poll", async ({
  page: host,
  browser,
}) => {
  await table(host);
  const code = await tableCode(host);
  const guest = await browser.newPage();
  await account(guest, ["Яна", "Петрова", "Николова"]);
  await link(guest, "Седни на трапезата").click();
  await guest.getByLabel("Код за трапезата").fill(code);
  await button(guest, "Седни на трапезата").click();
  await button(guest, "Предложи късмет").click();
  const draft = guest.getByLabel("Текст на късмета");
  const text = "Смях и слънце!";
  await draft.fill(text);
  const dialog = guest.getByRole("dialog");
  const approval = button(guest, "Изпрати за одобрение");
  const add = button(guest, "Добави късмет");

  // Freeze the actual request from the open guest editor while the owner switches modes.
  const gatePost = gate();
  const submission = guest.waitForResponse("**/api/v1/events/*/fortunes");
  const sent = guest.waitForRequest("**/api/v1/events/*/fortunes");
  await guest.route(
    "**/api/v1/events/*/fortunes",
    async (route) => {
      await gatePost.wait;
      await route.continue();
    },
    { times: 1 },
  );
  await approval.click();
  expect((await sent).postDataJSON().expected_approval).toBe(true);
  await host.bringToFront();
  await button(host, "С моето одобрение").click();
  const policy = host.getByLabel("Как да добавяме късмети?");
  await policy.selectOption("all");
  await button(host, "Запази избора").click();
  await expect(button(host, "Свободно добавяне")).toBeVisible();
  gatePost.release();
  await guest.bringToFront();
  const conflict = await submission;
  expect(conflict.status()).toBe(409);
  expect((await conflict.json()).error.code).toBe("approval_changed");
  await expect(dialog.getByRole("alert")).toContainText("без одобрение", {
    timeout: 10000,
  });
  await expect(draft).toHaveValue(text);
  await expect(add).toBeDisabled();
  await button(guest, "Разбрах").click();
  await expect(add).toBeEnabled();

  // A poll sees the reverse change before submission. The original draft remains.
  await host.bringToFront();
  await button(host, "Свободно добавяне").click();
  await policy.selectOption("review");
  await button(host, "Запази избора").click();
  await expect(button(host, "С моето одобрение")).toBeVisible();
  await guest.bringToFront();
  await expect(dialog.getByRole("alert")).toContainText("след одобрение", {
    timeout: 10000,
  });
  await expect(draft).toHaveValue(text);
  await expect(approval).toBeDisabled();
  await button(guest, "Разбрах").click();
  await approval.click();
  await expect(guest.getByText("Чакат одобрение · 1")).toBeVisible();
  await expect(guest.getByText("Добавени късмети · 0")).toBeVisible();
  await guest.close();
});

test("a failed refresh preserves the draft but revoked access removes it", async ({
  page,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "EventSource", { value: undefined });
  });
  await table(page);
  await button(page, "Добави късмети").click();
  const draft = page.getByLabel("Текст на късмета");
  await draft.fill("Първа идея");
  let status = 503;
  await page.route("**/api/v1/groups/*/overview", (route) =>
    route.fulfill({
      status,
      json: {
        error: { message: status === 503 ? "Временен отказ" : "Няма достъп" },
      },
    }),
  );
  await expect(page.getByText("Временен отказ")).toBeVisible({
    timeout: 10000,
  });
  await expect(draft).toHaveValue("Първа идея");
  status = 403;
  await expect(page.getByText("Няма достъп")).toBeVisible({ timeout: 10000 });
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(draft).toHaveCount(0);
  status = 503;
  await expect(page.getByText("Временен отказ")).toBeVisible({
    timeout: 10000,
  });
  await expect(button(page, "Добави късмети")).toHaveCount(0);
});

test("a delayed save locks the editor until the response arrives", async ({
  page,
}) => {
  await table(page);
  await button(page, "Добави късмети").click();
  const draft = page.getByLabel("Текст на късмета");
  await draft.fill("Първа идея");
  const saved = gate();
  const response = gate();
  await page.route("**/api/v1/events/*/fortunes", async (route) => {
    const result = await route.fetch();
    saved.release();
    await response.wait;
    await route.fulfill({ response: result });
  });
  const submit = button(page, "Добави късмет");
  await submit.click();
  await saved.wait;
  await expect(draft).toBeDisabled();
  await expect(submit).toBeDisabled();
  await expect(button(page, "Затвори")).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(draft).toHaveValue("Първа идея");
  response.release();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(
    page.locator(".entry").filter({ hasText: "Първа идея" }),
  ).toHaveCount(1);
});

for (const size of [1, 2]) {
  const scenario =
    size === 1
      ? "lost draw and retry responses"
      : "late draw response after a second draw";
  test(
    "the personal poll reveals a result once despite " + scenario,
    async ({ page }) => {
      await table(page);
      await button(page, "Добави късмети").click();
      await chooseFortunes(
        page,
        "Мария Петрова",
        ...catalogFortunes.slice(0, size),
      );
      const delayed = gate();
      const ids = new Set<string>();
      const statuses: number[] = [];
      await page.route(
        "**/api/v1/events/*/draw",
        async (route) => {
          const response = await route.fetch();
          ids.add((await response.json()).draw_id);
          statuses.push(response.status());
          if (size === 1) return route.abort("failed");
          await delayed.wait;
          await route.fulfill({ response });
        },
        { times: size === 1 ? 2 : 1 },
      );
      const next = button(page, "Нов късмет");
      await next.click();
      const dialog = page.getByRole("dialog", { name: "Твоят късмет" });
      const strip = dialog.locator("blockquote");
      await expect(dialog).toBeVisible({ timeout: 12000 });
      const first = await strip.innerText();
      expect(catalogFortunes.slice(0, size)).toContain(first);
      expect(statuses).toEqual(size === 1 ? [201, 200] : [201]);
      expect(ids.size).toBe(1);
      await page.keyboard.press("Escape");
      await expect(dialog).toHaveCount(0);
      await expect(page.getByRole("alert")).toHaveCount(0);
      if (size === 2) {
        await next.click();
        await expect(strip).toBeVisible();
        await expect(strip).not.toHaveText(first);
        await page.keyboard.press("Escape");
        await expect(dialog).toHaveCount(0);
      }
      delayed.release();
      const session = await page.request.get(
        "/api/v1/groups/" +
          new URL(page.url()).pathname.split("/")[2] +
          "/overview",
      );
      const { event } = await session.json();
      const results = (
        await (
          await page.request.get("/api/v1/events/" + event.id + "/me")
        ).json()
      ).results;
      expect(results).toHaveLength(size);
      expect(
        results.filter((item: { draw_id: string }) => ids.has(item.draw_id)),
      ).toHaveLength(1);
      await expect(next).toHaveCount(0);
      await expect(dialog).toHaveCount(0);
      await page.reload();
      await expect(page.getByText("Добавени късмети · " + size)).toBeVisible();
      await expect(
        page.getByRole("img", { name: "Баница с 0 от " + size + " късмета" }),
      ).toBeVisible();
      await expect(dialog).toHaveCount(0);
    },
  );
}

test("the protected table preloads alongside the session without a waterfall", async ({
  page,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "EventSource", { value: undefined });
  });
  await table(page);
  const waitMe = gate();
  const calls: string[] = [];
  page.on("request", (r) => {
    const path = new URL(r.url()).pathname;
    if (/\/api\/v1\/(groups|events)\//.test(path)) calls.push(path);
  });
  await page.route("**/api/v1/me", async (route) => {
    await waitMe.wait;
    await route.continue();
  });
  const session = page.waitForRequest("**/api/v1/me");
  const overview = page.waitForResponse("**/api/v1/groups/*/overview");
  await page.reload({ waitUntil: "domcontentloaded" });
  try {
    await session;
    expect((await overview).ok()).toBe(true);
    await expect(
      page.getByRole("heading", { name: "Край елхата" }),
    ).toHaveCount(0);
  } finally {
    waitMe.release();
  }
  await expect(button(page, "Добави късмети")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Кой колко парчета е изял?" }),
  ).toBeVisible();
  expect(calls).toEqual([expect.stringMatching(/\/overview$/)]);
});

test("one live stream replaces polling and catches another client's edit", async ({
  page,
}) => {
  let streams = 0;
  let loads = 0;
  page.on("request", (r) => {
    if (r.url().endsWith("/invitations/stream")) streams++;
    if (r.url().endsWith("/overview")) loads++;
  });
  await table(page);
  await expect.poll(() => streams).toEqual(1);
  // One normal fallback interval must pass with the live page still idle.
  await page.waitForTimeout(600);
  const initial = loads;
  await page.waitForTimeout(4400);
  expect(loads).toEqual(initial);
  const url = new URL(page.url());
  const csrf = (await page.context().cookies()).find((c) => c.name === "csrf");
  const response = await page.request.patch("/api/v1" + url.pathname, {
    data: { name: "До огъня" },
    headers: { "X-CSRF-Token": csrf!.value, Origin: url.origin },
  });
  expect(response.ok()).toBe(true);
  await expect(page.getByRole("heading", { name: "До огъня" })).toBeVisible({
    timeout: 3000,
  });
  expect(loads).toEqual(initial + 1);
  expect(streams).toEqual(1);
});
