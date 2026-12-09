import { test, expect } from "../../fixtures/web";

test("timer preferences persist across a reload", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("25 minutes")).toBeVisible();

  // The first slider in "Timer Preferences" is Focus Duration (5..60, step 5).
  const focusSlider = page.getByRole("slider").first();
  await focusSlider.focus();
  await page.keyboard.press("ArrowRight");

  await expect(page.getByText("30 minutes")).toBeVisible();
  await expect(page.getByText("Preferences saved")).toBeVisible();
  await expect(page.getByText("30:00", { exact: true })).toBeVisible();

  await page.reload();
  await expect(page.getByText("30 minutes")).toBeVisible();
  await expect(page.getByText("30:00", { exact: true })).toBeVisible();
});

test("theme choice persists across a reload", async ({ page }) => {
  // Start from a dark OS theme ("system" default); choosing light must stick.
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  const html = page.locator("html");
  await expect(html).toHaveClass(/\bdark\b/);

  await page.getByRole("button", { name: "Toggle theme" }).click();
  await expect(html).toHaveClass(/\blight\b/);

  await page.reload();
  await expect(html).toHaveClass(/\blight\b/);
});
