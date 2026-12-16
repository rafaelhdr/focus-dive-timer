import { test, expect } from "../../fixtures/web";

// Logged by useTimerRealtime for every anonymous visitor (there is no token to
// open the timer socket with). Known and harmless, so it is not a failure here.
const KNOWN_ANONYMOUS_ERRORS = [/Failed to initialize timer realtime: .*Not authenticated/];

test("home page loads without console errors", async ({ page, api, consoleErrors }) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Focus Dive", level: 1 })).toBeVisible();
  await expect(page.getByText("Focus Time")).toBeVisible();
  await expect(page.getByText("25:00", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Login" })).toBeVisible();
  await expect(page).toHaveTitle("Focus Dive");

  const unexpected = consoleErrors.filter((e) => !KNOWN_ANONYMOUS_ERRORS.some((re) => re.test(e)));
  expect(unexpected).toEqual([]);
  // Anonymous visitors never call the API.
  expect(api.calls).toEqual([]);
});

test("unknown route shows the 404 page with a way home", async ({ page }) => {
  await page.goto("/this-page-does-not-exist");

  await expect(page.getByRole("heading", { name: "404" })).toBeVisible();
  await expect(page.getByText("Oops! Page not found")).toBeVisible();

  await page.getByRole("link", { name: "Return to Home" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("heading", { name: "Focus Dive", level: 1 })).toBeVisible();
});
