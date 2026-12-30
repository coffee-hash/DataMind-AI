import { test, expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { readdir, readFile } from "node:fs/promises";
import { join } from "node:path";

const password = "a local test passphrase";
async function register(page: Page) {
  const email = randomUUID() + "@example.com";
  await page.goto("/register");
  await page.getByLabel("Display name").fill("Ada");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(
    page.getByRole("heading", { name: "My projects" }),
  ).toBeVisible();
  return email;
}
async function create(page: Page, name: string) {
  await page.getByRole("link", { name: "New project" }).click();
  await page.getByLabel("Project name").fill(name);
  await page.getByLabel("Description (optional)").fill("For my eyes only");
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  return page.url();
}

test("two independent browser sessions isolate project lists and details", async ({
  page,
  browser,
  baseURL,
}) => {
  test.setTimeout(120000);
  const second = await browser.newContext({ baseURL });
  try {
    await page.goto("/projects");
    await expect(
      page.getByRole("heading", { name: "Welcome back" }),
    ).toBeVisible();
    const email = await register(page);
    const firstUrl = await create(page, "Alpha");
    await page.getByLabel("Project name").fill("Alpha edited");
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(
      page.getByRole("heading", { name: "Alpha edited" }),
    ).toBeVisible();
    const other = await second.newPage();
    await register(other);
    await expect(other.getByText("Create your first project")).toBeVisible();
    const otherUrl = await create(other, "Beta");
    await other.goto(firstUrl);
    await expect(other.getByText(/Project not found/)).toBeVisible();
    await expect(other.getByText("Alpha edited")).toHaveCount(0);
    await page.goto(otherUrl);
    await expect(page.getByText(/Project not found/)).toBeVisible();
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(
      page.getByRole("heading", { name: "Welcome back" }),
    ).toBeVisible();
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.getByRole("link", { name: /Alpha edited/ }).click();
    await page.getByRole("button", { name: "Delete project" }).click();
    await page.getByRole("button", { name: "Confirm deletion" }).click();
    await expect(page.getByText("Create your first project")).toBeVisible();
  } finally {
    await second.close();
  }
});

test("profile, session renewal and password change", async ({
  page,
  context,
}) => {
  await register(page);
  const before = (await context.cookies()).find((c) => c.name === "dm_refresh");
  expect(before?.httpOnly).toBe(true);
  await context.clearCookies({ name: "dm_access" });
  await page.goto("/profile");
  await page.getByLabel("Display name").fill("Grace");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Profile updated")).toBeVisible();
  expect(
    (await context.cookies()).find((c) => c.name === "dm_refresh")?.value !==
      before?.value,
  ).toBeTruthy();
  await page.reload();
  await expect(page.getByLabel("Display name")).toHaveValue("Grace");
  await page.getByRole("link", { name: "Password and sessions" }).click();
  await expect(page.getByText("This device")).toBeVisible();
  await page.getByLabel("Current password").fill(password);
  await page.getByLabel("New password").fill("updated local password");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(
    page.getByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
});

test("local reset link works once", async ({ page }) => {
  const email = await register(page);
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await expect(
    page.getByRole("heading", { name: "Forgot password?" }),
  ).toBeVisible();
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByText(/If the account exists/)).toBeVisible();
  const outbox = process.env.TEST_OUTBOX || "../backend/storage/outbox";
  let fragment = "";
  for (const file of await readdir(outbox)) {
    if (!file.endsWith(".txt")) continue;
    const text = await readFile(join(outbox, file), "utf8");
    if (text.startsWith("To: " + email + "\n"))
      fragment = text.split("#token=")[1].trim();
  }
  expect(fragment.length).toBe(43);
  for (const message of [/Password updated/, /invalid or expired/]) {
    await page.goto("/reset-password#token=" + fragment);
    await page.getByLabel("New password").fill("new test passphrase");
    await page.getByRole("button", { name: "Reset password" }).click();
    await expect(page.getByText(message)).toBeVisible();
    await page.goto("/sign-in");
  }
});
