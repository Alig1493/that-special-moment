import { test, expect } from "@playwright/test";

test("frontend loads That Special Moment page", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "That Special Moment" })).toBeVisible();
});

test("backend health responds via proxy", async ({ request }) => {
  const response = await request.get("http://localhost:8000/health");
  expect(response.ok()).toBeTruthy();
  await expect(response.json()).resolves.toEqual({ status: "ok" });
});
