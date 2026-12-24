import { test, expect } from "@playwright/test";
import { button, link, snap } from "./helpers";

test("snow responds to pointer, dialog navigation and reduced motion", async ({
  page,
}) => {
  await page.goto("/");
  const snow = page.locator("canvas.flakes");
  const wind = async () => Number(await snow.getAttribute("data-wind"));
  await expect(snow).toHaveAttribute("data-motion", "active");
  await page.mouse.move(20, 50);
  await expect.poll(wind).toBeLessThan(-0.2);
  await page.mouse.move(1220, 50);
  await expect.poll(wind).toBeGreaterThan(0.2);
  await link(page, "Вход").click();
  await expect(page.getByRole("dialog", { name: "Вход" })).toBeVisible();
  await expect(snow).toBeVisible();
  await snap(page, "popup");
  await page.goBack();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(snow).toHaveAttribute("data-motion", "reduced");
  await expect.poll(wind).toBe(0);
  await link(page, "Създай акаунт").click();
  await snap(page, "signup-wide");
  for (const label of ["Собствено име", "Бащино име", "Фамилия"])
    await page.getByLabel(label).fill("Иван");
  await page.getByLabel("Имейл").fill("avatar@example.test");
  await page.getByLabel("Парола", { exact: true }).fill("abcdefgh");
  await button(page, "Изпрати код").click();
  await expect(page.getByText("Избери аватар.")).toBeVisible();
});
test("tilt opt-in and reversal on touch devices", async ({ browser }) => {
  const page = await browser.newPage({
    hasTouch: true,
    viewport: { width: 390, height: 844 },
  });
  await page.addInitScript(() => {
    Object.defineProperty(window, "DeviceOrientationEvent", {
      configurable: true,
      value: { requestPermission: async () => "granted" },
    });
  });
  await page.goto("/");
  const snow = page.locator("canvas.flakes");
  const tilt = async (gamma: number) =>
    page.evaluate(
      (gamma) =>
        window.dispatchEvent(
          Object.assign(new Event("deviceorientation"), { gamma, beta: 0 }),
        ),
      gamma,
    );
  const toggle = button(page, "Накланяй за вятър");
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
  await expect
    .poll(async () => {
      await tilt(30);
      return Number(await snow.getAttribute("data-wind"));
    })
    .toBeGreaterThan(0.2);
  await expect(snow).toHaveAttribute("data-source", "tilt");
  await tilt(-30);
  await expect
    .poll(async () => Number(await snow.getAttribute("data-wind")))
    .toBeLessThan(-0.2);
  await toggle.click();
  await expect(snow).toHaveAttribute("data-source", "calm");
  await page.close();
});
