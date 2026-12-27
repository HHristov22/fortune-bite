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
  await page.getByLabel("Имейл", { exact: true }).fill("ivan@example.test");
  await page.getByLabel("Пол", { exact: true }).selectOption("male");
  await page.getByLabel("Парола", { exact: true }).fill("abcdefgh");
  await button(page, "Създай акаунт").click();
  await expect(page.getByText("Избери аватар.")).toBeVisible();
});
test("tilt starts automatically on touch devices and reverses direction", async ({
  browser,
}) => {
  const page = await browser.newPage({
    hasTouch: true,
    viewport: { width: 390, height: 844 },
  });
  await page.addInitScript(() => {
    Object.defineProperty(window, "DeviceOrientationEvent", {
      configurable: true,
      value: class {},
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
  await expect(snow).toBeVisible();
  await expect(button(page, "Накланяй за вятър")).toHaveCount(0);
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
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(snow).toHaveAttribute("data-source", "calm");
  await page.close();
});

for (const answer of ["granted", "denied"]) {
  test(
    "tilt permission is requested once on the first gesture: " + answer,
    async ({ browser }) => {
      const page = await browser.newPage({
        hasTouch: true,
        viewport: { width: 390, height: 844 },
      });
      await page.addInitScript((answer) => {
        Object.defineProperty(window, "DeviceOrientationEvent", {
          configurable: true,
          value: {
            requestPermission: async () => {
              const el = document.documentElement;
              el.dataset.permissions = String(
                Number(el.dataset.permissions ?? 0) + 1,
              );
              return answer;
            },
          },
        });
      }, answer);
      await page.goto("/");
      const snow = page.locator("canvas.flakes");
      await expect(snow).toHaveAttribute("data-motion", "active");
      await expect(page.locator("html")).not.toHaveAttribute(
        "data-permissions",
        "1",
      );
      await page.touchscreen.tap(22, 120);
      await page.touchscreen.tap(22, 120);
      await expect(page.locator("html")).toHaveAttribute(
        "data-permissions",
        "1",
      );
      await expect(page.locator(".tilt-setting")).toHaveCount(0);
      if (answer === "granted") {
        await page.evaluate(() =>
          window.dispatchEvent(
            Object.assign(new Event("deviceorientation"), {
              gamma: 24,
              beta: 0,
            }),
          ),
        );
        await expect(snow).toHaveAttribute("data-source", "tilt");
      } else await expect(snow).toHaveAttribute("data-source", "calm");
      await page.close();
    },
  );
}
