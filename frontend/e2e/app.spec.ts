import { test, expect } from "@playwright/test";

const uniqueEmail = () => `fan-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.com`;

test.describe("Krikbuzz Live E2E", () => {
  test("dashboard loads with live score, feed, and WS indicator", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("banner").getByText("Krikbuzz")).toBeVisible();
    await expect(page.getByLabel("Live Scorecard")).toBeVisible();
    await expect(page.getByText("Ball-by-Ball Commentary")).toBeVisible();
    await expect(page.getByRole("status")).toBeVisible();
  });

  test("register, login, submit prediction, view leaderboard, and chat", async ({ page }) => {
    const email = uniqueEmail();
    await page.goto("/");

    // Open auth modal and register
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.getByRole("button", { name: "Create an account" }).click();
    await page.getByPlaceholder("Rohit Fan").fill("E2E Fan");
    await page.getByPlaceholder("fan@example.com").fill(email);
    await page.getByPlaceholder("Minimum 6 characters").fill("securepass123");
    await page.getByRole("button", { name: "Create account" }).click();

    await expect(page.getByRole("banner").getByText("E2E Fan")).toBeVisible();

    // Prediction submission
    await page.getByRole("button", { name: "Predict" }).click();
    await page.getByRole("button", { name: /6–10/ }).click();
    await page.getByRole("button", { name: /Submit "6-10"/ }).click();
    await expect(page.getByText(/Submitted: 6-10/)).toBeVisible();

    // Leaderboard tab
    await page.getByRole("button", { name: "Leaderboard" }).click();
    await expect(page.getByText("Live Leaderboard")).toBeVisible();

    // Chat tab
    const chatText = `What a match ${Date.now()}-${Math.floor(Math.random() * 1000)}!`;
    await page.getByRole("button", { name: "Fan Chat" }).click();
    await page.getByLabel("Chat message").fill(chatText);
    await page.getByLabel("Send message").click();
    await expect(page.getByText(chatText)).toBeVisible();

    // Logout & login back
    await page.getByLabel("Sign out").click();
    await page.getByRole("banner").getByRole("button", { name: "Sign in" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByPlaceholder("fan@example.com").fill(email);
    await dialog.getByPlaceholder("Minimum 6 characters").fill("securepass123");
    await dialog.locator('button[type="submit"]').click();
    await expect(page.getByRole("banner").getByText("E2E Fan")).toBeVisible();
  });

  test("Ask the Match returns grounded answer and WS survives offline/online", async ({ page, context }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Who is the top scorer?" }).click();
    await expect(page.locator("text=source:").nth(1)).toBeVisible();

    // Simulate brief offline drop and reconnect
    await context.setOffline(true);
    await page.waitForTimeout(1000);
    await context.setOffline(false);
    await expect(page.getByRole("status")).toBeVisible();
  });

  test("mobile layout renders cleanly without horizontal overflow", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await expect(page.getByLabel("Live Scorecard")).toBeVisible();
    const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    const clientWidth = await page.evaluate(() => document.documentElement.clientWidth);
    expect(scrollWidth).toBeLessThanOrEqual(clientWidth + 2);
  });
});
