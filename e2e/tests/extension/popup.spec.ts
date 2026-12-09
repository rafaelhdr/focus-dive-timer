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
  await expect(popup.getByText("25:00", { exact: true })).toBeVisible();
  expect(api.calls).toContain("GET /v1/users/me");

  await popup.getByRole("button", { name: "Start" }).click();
  await expect(popup.getByRole("button", { name: "Pause" })).toBeVisible();
  await expect
    .poll(() => api.wsMessages.find((m) => m.event === "timer_data")?.data)
    .toMatchObject({ mode: "focus", isRunning: true });
  await expect(popup.getByRole("button", { name: "Sign Out" })).toBeVisible();
});
