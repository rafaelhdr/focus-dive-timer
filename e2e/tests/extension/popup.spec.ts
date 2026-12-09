import { test, expect } from "../../fixtures/extension";

test("logged-out popup shows the sign-in form", async ({ openPopup }) => {
  const popup = await openPopup();

  await expect(popup.getByRole("heading", { name: "Focus Dive" })).toBeVisible();
  await expect(popup.getByText("Enter your email to receive a verification token")).toBeVisible();
  await expect(popup.getByLabel("Email")).toBeVisible();
  await expect(popup.getByRole("button", { name: "Send Verification Token" })).toBeVisible();
});

test("logged-in popup shows the timer and can start it", async ({ openPopup, logIn, api }) => {
  await logIn();
  const popup = await openPopup();

  await expect(popup.getByText("Focus Time")).toBeVisible();
  expect(api.calls).toContain("GET /v1/users/me");
  // The popup asks the server for the timer; a new user's has remainingTime null.
  await expect.poll(() => api.wsMessages.some((m) => m.event === "get_timer")).toBe(true);

  await popup.getByRole("button", { name: "Start" }).click();
  await expect(popup.getByRole("button", { name: "Pause" })).toBeVisible();
  // Starting from the server's null remainingTime falls back to the 25 min default.
  await expect(popup.getByText(/^2[45]:\d\d$/)).toBeVisible();
  await expect
    .poll(() => api.wsMessages.find((m) => m.event === "timer_data")?.data)
    .toMatchObject({ mode: "focus", isRunning: true });
  await expect(popup.getByRole("button", { name: "Sign Out" })).toBeVisible();
});
