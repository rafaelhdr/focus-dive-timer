import { test, expect } from "../../fixtures/web";

// The page clock is faked and paused, so time only moves when a test says so.
// Pausing at .500 s matters: start() rounds the end time up to the next full
// second, so the display then reads exactly 24:00 one minute later.
test.beforeEach(async ({ page }) => {
  await page.clock.install({ time: new Date("2026-01-01T09:00:00.000Z") });
  await page.goto("/");
  await page.clock.pauseAt(new Date("2026-01-01T09:00:30.500Z"));
  await expect(page.getByText("25:00", { exact: true })).toBeVisible();
});

test("anonymous timer can start, pause and reset", async ({ page }) => {
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByRole("button", { name: "Pause" })).toBeVisible();

  await page.clock.runFor("01:00");
  await expect(page.getByText("24:00", { exact: true })).toBeVisible();
  await expect(page).toHaveTitle("24:00 - Focus Time");

  await page.getByRole("button", { name: "Pause" }).click();
  await expect(page.getByRole("button", { name: "Start" })).toBeVisible();
  await page.clock.runFor("00:30");
  await expect(page.getByText("24:00", { exact: true })).toBeVisible();
  await expect(page).toHaveTitle("Focus Dive");

  await page.getByRole("button", { name: "Reset" }).click();
  await expect(page.getByText("25:00", { exact: true })).toBeVisible();
});

test("finished focus session switches to an auto-started break", async ({ page }) => {
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByRole("button", { name: "Pause" })).toBeVisible();

  await page.clock.fastForward("25:01");
  await page.clock.runFor(1000);

  await expect(page.getByText("Break Time")).toBeVisible();
  await expect(page.getByRole("button", { name: "Switch to Focus" })).toBeVisible();
  // Break autostarts by default, so it is already counting down from 5 minutes.
  await expect(page.getByRole("button", { name: "Pause" })).toBeVisible();
  await expect(page).toHaveTitle(/^0[45]:\d\d - Break Time$/);
});

test("mode toggle switches between focus and break", async ({ page }) => {
  await page.getByRole("button", { name: "Switch to Break" }).click();
  await expect(page.getByText("Break Time")).toBeVisible();
  await expect(page.getByText("05:00", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Switch to Focus" }).click();
  await expect(page.getByText("Focus Time")).toBeVisible();
  await expect(page.getByText("25:00", { exact: true })).toBeVisible();
});
