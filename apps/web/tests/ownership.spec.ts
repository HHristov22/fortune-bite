import { test, expect } from "@playwright/test";
import { tableCode, account, button, link } from "./helpers";

test("the remaining guest takes over when the owner leaves", async ({
  browser,
}) => {
  const host = await browser.newPage();
  const guest = await browser.newPage();
  await account(host, ["Мария", "Петрова", "Христова"]);
  await account(guest, ["Яна", "Петрова", "Николова"]);
  await link(host, "Сложи трапеза").click();
  await host.getByLabel("Име на трапезата").fill("Приятели");
  await host
    .getByLabel("Кога ще вдигнем трапезата?")
    .fill(new Date(Date.now() + 86400000).toISOString().slice(0, 10));
  await host.getByLabel("Как да поднесем късметите?").selectOption("text_only");
  await button(host, "Сложи трапеза").click();
  await expect(button(host, "Покани гости")).toBeVisible();
  await expect(host.getByRole("dialog")).toHaveCount(0);
  const actions = host.locator(".page-title .page-actions > :is(button, a)");
  const ownerActions = ["Покани гости", "Настройки"];
  await expect(actions).toHaveText(ownerActions);
  const code = await tableCode(host);
  await expect(actions).toHaveText(ownerActions);
  await host.reload();
  await expect(actions).toHaveText(ownerActions);
  const codeLists: string[] = [];
  host.on("request", (req) => {
    if (
      req.method() === "GET" &&
      new URL(req.url()).pathname.endsWith("/codes")
    )
      codeLists.push(req.url());
  });
  await link(host, "Настройки").click();
  await expect(button(host, "Запази името")).toBeVisible();
  await expect(host.getByText(/Активни кодове/)).toHaveCount(0);
  expect(codeLists).toHaveLength(0);
  await link(host, "Приятели").click();
  await expect(actions).toHaveText(ownerActions);
  await link(guest, "Седни на трапезата").click();
  await guest.getByLabel("Код за трапезата").fill(code);
  await button(guest, "Седни на трапезата").click();
  await expect(
    guest.locator(".group-meta").getByText("Гостенка", { exact: true }),
  ).toBeVisible();
  await expect(
    guest.locator(".page-title .page-actions > :is(button, a)"),
  ).toHaveText(["Покани гости"]);
  const counts = guest.getByRole("table", { name: "Парчета от „Приятели“" });
  await expect(counts.getByRole("cell")).toHaveText(["0", "0"]);
  await expect(
    counts.getByRole("rowheader").filter({ hasText: "Мария Христова" }),
  ).toContainText("Чорбаджийка");
  await expect(
    counts.getByRole("rowheader").filter({ hasText: "Яна Николова" }),
  ).toContainText("Гостенка");
  await expect(button(guest, "Нов късмет")).toHaveCount(0);
  await host.bringToFront();
  await button(host, "Стани от трапезата").click();
  const dialog = host.getByRole("dialog");
  await expect(dialog).toContainText("Случайно избран гост");
  await dialog.getByRole("button", { name: "Стани от трапезата" }).click();
  await expect(
    host.getByRole("heading", { name: "Хайде на трапезата!" }),
  ).toBeVisible();
  await guest.bringToFront();
  await guest.reload();
  await expect(
    guest.locator(".group-meta").getByText("Чорбаджийка", { exact: true }),
  ).toBeVisible();
  await button(guest, "Стани от трапезата").click();
  await expect(guest.getByRole("dialog")).toContainText("няма друг човек");
  await link(guest, "Към настройките").click();
  await expect(guest.getByLabel("Кого ще поканиш?")).toHaveCount(0);
  const title = guest.getByLabel("Име на трапезата");
  await title.fill("Нова година");
  const rename = guest.waitForRequest(
    (req) =>
      req.method() === "PATCH" && /\/groups\/[a-f0-9-]+$/.test(req.url()),
  );
  await button(guest, "Запази името").click();
  expect((await rename).postDataJSON()).toEqual({ name: "Нова година" });
  await expect(guest.getByText("Името е запазено.")).toBeVisible();
  await guest.reload();
  await expect(title).toHaveValue("Нова година");
  await expect(button(guest, "Изтрий трапезата")).toBeVisible();
  await expect(button(guest, "Архивирай трапезата")).toHaveCount(0);
  await Promise.all([host.close(), guest.close()]);
});
