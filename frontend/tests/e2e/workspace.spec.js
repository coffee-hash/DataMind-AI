import { test, expect } from "@playwright/test";
test("landing opens dashboard with live service checks", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Open dashboard" }).click();
  await expect(page.getByText("Operational", { exact: true })).toBeVisible();
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  await expect(
    page.getByRole("button", { name: "Expand sidebar" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(page.getByText("Both services are healthy")).toBeVisible();
});
test("refresh settings reject invalid values and update the interval", async ({
  page,
}) => {
  await page.goto("/dashboard");
  await expect(page.getByText("Operational", { exact: true })).toBeVisible();
  await page.getByLabel("Refresh settings").click();
  const input = page.getByLabel("Interval in seconds");
  await input.fill("1");
  await page.getByText("Save", { exact: true }).click();
  await expect(input).toHaveAttribute("aria-invalid", "true");
  await input.fill("15");
  await page.getByText("Save", { exact: true }).click();
  await expect(page.getByText(/Checks every 15 seconds/)).toBeVisible();
});
test("mobile navigation, theme persistence and recovery after a failed request", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/");
  expect(
    await page.evaluate(() => document.body.scrollWidth),
  ).toBeLessThanOrEqual(360);
  await page.getByLabel("Toggle color theme").click();
  await page.route("**/api/v1/health/db", (route) => route.abort());
  await page.goto("/dashboard");
  await expect(page.locator("html")).toHaveClass(/dark/);
  await expect(page.getByText("Check failed")).toBeVisible();
  await page.unroute("**/api/v1/health/db");
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
  await page.getByLabel("Open navigation").click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await page.getByLabel("Open navigation").click();
  await page.getByRole("link", { name: "Dashboard" }).click();
  await expect(page.getByRole("dialog")).toBeHidden();
  expect(
    await page.evaluate(() => document.body.scrollWidth),
  ).toBeLessThanOrEqual(360);
});

test("service loading is announced and keyboard focus returns after dialog dismissal", async ({
  page,
}) => {
  let release = () => {};
  const gate = new Promise((resolve) => {
    release = () => resolve(null);
  });
  await page.route("**/api/v1/health/db", async (route) => {
    await gate;
    await route.continue();
  });
  await page.goto("/dashboard");
  try {
    await expect(
      page.getByRole("status").filter({ hasText: "Checking service" }).first(),
    ).toBeAttached();
  } finally {
    release();
  }
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
  const trigger = page.getByLabel("Refresh settings");
  await trigger.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
});
