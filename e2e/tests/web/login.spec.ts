import { test, expect } from "../../fixtures/web";
import { TEST_USER } from "../../fixtures/api";

test("email OTP login signs the user in", async ({ page, api }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Login" }).click();
  await expect(page).toHaveURL("/login");
  await expect(page.getByText("Sign in to Focus Dive")).toBeVisible();

  await page.getByPlaceholder("your@email.com").fill(TEST_USER.email);
  await page.getByRole("button", { name: "Send Code" }).click();

  await expect(page.getByText("Login code sent to your email")).toBeVisible();
  await expect(page.getByText(`Enter the 6-digit code sent to ${TEST_USER.email}`)).toBeVisible();
  expect(api.bodies.get("POST /v1/users/login")).toEqual({ email: TEST_USER.email });

  // input-otp renders one real (visually hidden) input behind the six slots.
  await page.getByRole("textbox").fill("123456");
  await page.getByRole("button", { name: "Verify & Log In" }).click();

  await expect(page).toHaveURL("/");
  expect(api.bodies.get("POST /v1/users/verify")).toEqual({ email: TEST_USER.email, token: "123456" });

  await page.getByRole("button", { name: "Account menu" }).click();
  await expect(page.getByRole("menuitem", { name: TEST_USER.email })).toBeVisible();
  await expect(page.getByRole("link", { name: "Login" })).toHaveCount(0);
  expect(api.calls).toContain("GET /v1/users/me");

  // Logged in, timer changes are pushed over the WebSocket.
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Start" }).click();
  await expect
    .poll(() => api.wsMessages.find((m) => m.event === "timer_data")?.data)
    .toMatchObject({ mode: "focus", isRunning: true });
});

test("failed login code request shows an error and stays on the email step", async ({ page, api }) => {
  api.on("POST /v1/users/login", () => ({ status: 500, body: { detail: "boom" } }));
  await page.goto("/login");

  await page.getByPlaceholder("your@email.com").fill(TEST_USER.email);
  await page.getByRole("button", { name: "Send Code" }).click();

  await expect(page.getByText("Failed to request login code")).toBeVisible();
  await expect(page.getByRole("button", { name: "Send Code" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Verify & Log In" })).toBeHidden();
});
