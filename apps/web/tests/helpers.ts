import { expect, type Page } from "@playwright/test";
export const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
export const link = (p: Page, name: string) =>
  p.getByRole("link", { name, exact: true });
export async function snap(p: Page, name: string) {
  await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: "test-results/" + name + ".png", fullPage: true });
  expect(
    await p.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    ),
  ).toBeLessThanOrEqual(1);
}
export async function account(p: Page, email: string, names?: string[]) {
  await p.goto("/");
  await link(p, names ? "Създай акаунт" : "Вход").click();
  if (names)
    for (const [i, label] of [
      "Собствено име",
      "Бащино име",
      "Фамилия",
    ].entries())
      await p.getByLabel(label).fill(names[i]);
  await p.getByLabel("Имейл").fill(email);
  await p
    .getByLabel("Парола", { exact: true })
    .fill("test-only-" + email.slice(-12) + "-secret");
  if (!names) {
    await button(p, "Влез").click();
    await expect(p.getByRole("heading", { name: "Моите групи" })).toBeVisible();
    return (await p.locator("header button").first().innerText()).trim();
  }
  await button(p, "Изпрати код").click();
  const otp = p.getByLabel("Код от имейла");
  await expect(otp).toBeVisible();
  let code = "";
  await expect
    .poll(async () => {
      const msgs = await (
        await p.request.get("http://127.0.0.1:8025/api/v1/search", {
          params: { query: "to:" + email },
        })
      ).json();
      const msg = msgs.messages[0];
      if (msg) code = msg.Snippet.match(/\b\d{6}\b/)?.[0] ?? "";
      return code;
    })
    .toMatch(/^\d{6}$/);
  await otp.fill(code);
  await button(p, "Потвърди").click();
  await expect(p.getByRole("heading", { name: "Моите групи" })).toBeVisible();
  return (await p.locator("header button").first().innerText()).trim();
}
