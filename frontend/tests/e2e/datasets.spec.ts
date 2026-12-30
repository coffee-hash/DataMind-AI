import { test, expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";

async function openHub(page: Page, origin: string) {
  const data = {
    email: randomUUID() + "@example.com",
    password: "long test passphrase",
  };
  const headers = { origin };
  const auth = origin + "/api/v1/auth/";
  expect(
    (await page.request.post(auth + "register", { data, headers })).status(),
  ).toBe(201);
  const login = await page.request.post(auth + "login", { data, headers });
  expect(login.ok()).toBeTruthy();
  const project = await page.request.post(origin + "/api/v1/projects", {
    headers: { origin, "X-CSRF-Token": (await login.json()).csrf_token },
    data: { name: "Dataset QA" },
  });
  await page.goto("/projects/" + (await project.json()).id);
  await page.getByRole("link", { name: "Open datasets" }).click();
  await expect(
    page.getByRole("heading", { name: "Dataset Hub" }),
  ).toBeVisible();
}
test("file upload, version selection, filter, sort, pagination, download, rename and delete", async ({
  page,
  baseURL,
}) => {
  test.setTimeout(120000);
  await openHub(page, baseURL!);
  const hub = page.url();
  await page.getByRole("link", { name: /Upload dataset/ }).click();
  const raw =
    "place;amount\n" +
    Array.from({ length: 30 }, (_, i) => "area " + i + ";" + (30 - i)).join(
      "\n",
    );
  await page.getByLabel("Choose dataset file").setInputFiles({
    name: "measurements.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(raw),
  });
  await page.getByRole("button", { name: "Import dataset" }).click();
  await expect(page.getByText("1–25 of 30 rows")).toBeVisible();
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(page.getByText("26–30 of 30 rows")).toBeVisible();
  await page.getByRole("button", { name: /amount/ }).click();
  await expect(
    page.locator("tbody tr").first().locator("td").first(),
  ).toHaveText("area 29");
  await page.getByLabel("Filter column").selectOption({ label: "amount" });
  await page.getByLabel("Filter operation").selectOption("gt");
  await page.getByLabel("Filter value").fill("25");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByText("1–5 of 5 rows")).toBeVisible();
  const file = page.waitForEvent("download");
  await page.getByRole("button", { name: "Original" }).click();
  expect(await readFile(await (await file).path(), "utf8")).toBe(raw);
  await page.goto(hub + "/upload");
  await page.getByLabel("Choose dataset file").setInputFiles({
    name: "v2.json",
    mimeType: "application/json",
    buffer: Buffer.from('[{"temperature":12}]'),
  });
  await page.getByLabel("Destination").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Save new version" }).click();
  await expect(page.getByRole("button", { name: /temperature/ })).toBeVisible();
  await page.getByLabel("Version history").selectOption({ index: 1 });
  await expect(page.getByText("1–25 of 30 rows")).toBeVisible();
  await page.getByRole("link", { name: "Details", exact: true }).click();
  await expect(page.getByText("measurements.csv")).toBeVisible();
  await page.getByLabel("Dataset name").fill("Station readings");
  await page.getByRole("button", { name: "Rename dataset" }).click();
  await expect(
    page.getByRole("heading", { name: "Station readings" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Delete dataset" }).click();
  await page.getByRole("button", { name: "Confirm deletion" }).click();
  await expect(page.getByText("No datasets yet")).toBeVisible();
});
test("sample library and seeded generator preview on mobile", async ({
  page,
  baseURL,
}) => {
  test.setTimeout(90000);
  await page.setViewportSize({ width: 390, height: 850 });
  await openHub(page, baseURL!);
  const hub = page.url();
  await page.getByRole("link", { name: /Dataset library/ }).click();
  await page.getByRole("button", { name: "Import Iris" }).click();
  await expect(page.getByText("1–25 of 150 rows")).toBeVisible();
  expect(
    await page.evaluate(() => document.body.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.goto(hub + "/generate");
  await page.getByLabel("Task").selectOption("regression");
  await page.getByLabel("Rows", { exact: true }).fill("70");
  await page.getByRole("button", { name: "Generate dataset" }).click();
  await expect(page.getByText("1–25 of 70 rows")).toBeVisible();
});

test("version quality, sampled labels, distributions and persistent weights", async ({
  page,
  baseURL,
}) => {
  test.setTimeout(120000);
  await openHub(page, baseURL!);
  await page.getByRole("link", { name: /Upload dataset/ }).click();
  const raw =
    "amount,region,group\n" +
    Array.from({ length: 10010 }, (_, i) =>
      [
        i === 0 ? 99999 : i % 100,
        i % 10 === 0 ? "" : i % 3 ? "East" : "east",
        i % 5 ? "one" : "two",
      ].join(","),
    ).join("\n");
  await page.getByLabel("Choose dataset file").setInputFiles({
    name: "orders.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(raw),
  });
  await page.getByRole("button", { name: "Import dataset" }).click();
  await page.getByRole("link", { name: "Data quality" }).click();
  await expect(page.getByText("Sampled analysis")).toBeVisible();
  await expect(page.getByText("1,001 null cells")).toBeVisible();
  await expect(page.locator(".js-plotly-plot .barlayer")).toBeVisible();
  await page.getByLabel("Classification target").selectOption("2");
  await expect(page.getByText(/Largest 8,008/)).toBeVisible();
  await expect(
    page.getByText("Class imbalance", { exact: true }).first(),
  ).toBeVisible();
  await page.getByLabel("Find a column").fill("reg");
  await page
    .getByRole("table", { name: "Column statistics" })
    .getByRole("button", { name: "region" })
    .click();
  await expect(page.getByLabel("Distribution column")).toHaveValue("1");
  const score = page.getByLabel("Quality score");
  const before = await score.innerText();
  await page.getByLabel("Duplicate records weight").fill("0");
  await page.getByRole("button", { name: "Save weights" }).click();
  await expect(score).not.toHaveText(before);
  await page.setViewportSize({ width: 390, height: 850 });
  await page.reload();
  await expect(page.getByLabel("Duplicate records weight")).toHaveValue("0");
  await expect(page.getByLabel("Classification target")).toHaveValue("2");
  await expect(page.locator(".js-plotly-plot .barlayer")).toBeVisible();
  expect(
    await page.evaluate(() => document.body.scrollWidth),
  ).toBeLessThanOrEqual(390);
});
