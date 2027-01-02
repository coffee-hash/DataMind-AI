import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
async function openHub(page, origin) {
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
  await openHub(page, baseURL);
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
  await openHub(page, baseURL);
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
  await openHub(page, baseURL);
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
test("cleaning, revision history, downloads and training-only preprocessing", async ({
  page,
  baseURL,
}) => {
  test.setTimeout(150000);
  await openHub(page, baseURL);
  await page.getByRole("link", { name: /Upload dataset/ }).click();
  const raw =
    "reading,area,outcome\n" +
    Array.from({ length: 60 }, (_, i) =>
      [i === 2 ? "" : i, i % 3 ? "East" : "West", i % 2].join(","),
    ).join("\n");
  await page.getByLabel("Choose dataset file").setInputFiles({
    name: "readings.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(raw),
  });
  const button = (name) => page.getByRole("button", { name, exact: true });
  await button("Import dataset").click();
  await page.getByRole("link", { name: "Preprocess", exact: true }).click();
  await button("Auto configure").click();
  const median = page.getByRole("checkbox", { name: "Median imputation" });
  await expect(median).toBeChecked();
  await median.uncheck();
  await expect(button("Preview changes")).toBeDisabled();
  await button("Undo").click();
  await expect(median).toBeChecked();
  await button("Redo").click();
  await expect(median).not.toBeChecked();
  await median.check();
  await page
    .getByLabel("Transformation", { exact: true })
    .selectOption("standard");
  await button("Add step").click();
  await page.getByText("All compatible columns", { exact: true }).click();
  await page.getByRole("checkbox", { name: "reading", exact: true }).check();
  await button("Preview changes").click();
  await expect(page.getByText(/60 rows · 3 columns · 0 missing/)).toBeVisible({
    timeout: 30000,
  });
  await page.getByLabel("Pipeline name").fill("Station prep");
  await button("Save pipeline").click();
  await expect(button("Create cleaned version")).toBeEnabled({
    timeout: 30000,
  });
  await button("Create cleaned version").click();
  await expect(button("Download cleaned data")).toBeVisible({ timeout: 30000 });
  const dl = page.waitForEvent("download");
  await button("Download cleaned data").click();
  expect(
    (await readFile(await (await dl).path())).subarray(0, 4).toString(),
  ).toEqual("PAR1");
  await page.reload();
  await button("Load").click();
  await expect(median).toBeChecked();
  await page.setViewportSize({ width: 390, height: 860 });
  await button("Predictive pipeline").click();
  await page.getByLabel("Target column").selectOption("outcome");
  await button("Auto configure").click();
  await expect(
    page.getByRole("checkbox", { name: "One-hot encoding" }),
  ).toBeVisible({ timeout: 30000 });
  await button("Preview changes").click();
  await expect(
    page.getByText(/Training 36 · Validation 12 · Test 12/),
  ).toBeVisible({ timeout: 30000 });
  await expect(button("Create cleaned version")).toHaveCount(0);
  expect(
    await page.evaluate(() => document.body.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByLabel("Source version").selectOption({ index: 0 });
  await button("Predictive pipeline").click();
  await expect(
    page.getByRole("alert").filter({ hasText: "Choose an original version" }),
  ).toBeVisible();
});
test("EDA recommendations, filtered tests, builder and version dashboard", async ({
  page,
  baseURL,
}) => {
  test.setTimeout(160000);
  await openHub(page, baseURL);
  await page.getByRole("link", { name: /Upload dataset/ }).click();
  const raw =
    "revenue,orders,region,day\n" +
    Array.from({ length: 40 }, (_, i) =>
      [
        i * 3,
        i + 1,
        i % 2 ? "East" : "West",
        "2024-01-" + String((i % 20) + 1).padStart(2, "0"),
      ].join(","),
    ).join("\n");
  await page.getByLabel("Choose dataset file").setInputFiles({
    name: "measurements.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(raw),
  });
  const button = (name) => page.getByRole("button", { name, exact: true });
  await button("Import dataset").click();
  await page.getByRole("link", { name: "Explore", exact: true }).click();
  await expect(page.getByText(/has a median of 58.5/)).toBeVisible();
  await expect(
    page.locator(".js-plotly-plot .heatmaplayer").first(),
  ).toBeAttached();
  await button("Save Distribution of revenue").click();
  await expect(button("Delete card 1")).toBeVisible();
  await button("New chart").click();
  await page.getByLabel("Chart type").selectOption("bar");
  await page.getByLabel("Chart title").fill("Regional sales");
  await page.getByLabel("X-axis").selectOption("region");
  await page.getByLabel("Aggregation", { exact: true }).selectOption("sum");
  await page.getByLabel("Y-axis").selectOption("revenue");
  await button("Preview chart").click();
  await expect(page.locator(".js-plotly-plot .barlayer")).toBeVisible();
  const file = page.waitForEvent("download");
  await button("PNG").click();
  expect(
    (await readFile(await (await file).path())).subarray(1, 4).toString(),
  ).toBe("PNG");
  await button("Save chart").click();
  await button("Move card 2 up").click();
  await expect(page.locator("h3").first()).toHaveText("Regional sales");
  await page.reload();
  await button("Saved dashboard").click();
  await expect(page.locator("h3").first()).toHaveText("Regional sales");
  page.once("dialog", (dialog) => dialog.accept());
  await button("Delete card 1").click();
  await expect(button("Delete card 2")).toHaveCount(0);
  await page.getByText(/^Global filters ·/).click();
  await button("Add filter").click();
  await page.getByLabel("Condition", { exact: true }).selectOption("gt");
  await page.getByLabel("Filter value").fill("57");
  await button("Apply filters").click();
  await expect(page.getByText("20 of 40 rows")).toBeVisible();
  await button("Statistics").click();
  await expect(
    page.getByRole("table", { name: "Column summaries" }),
  ).toContainText("88.5");
  await button("Hypothesis tests").click();
  await page.getByLabel("Group column").selectOption("region");
  await button("Run test").click();
  await expect(page.getByText("Welch t · two-sided")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 850 });
  await button("Automatic EDA").click();
  await expect(page.locator(".js-plotly-plot .barlayer").first()).toBeVisible();
  expect(
    await page.evaluate(() => document.body.scrollWidth),
  ).toBeLessThanOrEqual(390);
});
test("AutoML trains, selects, predicts, explains and exports a tuned model", async ({
  page,
  baseURL,
}) => {
  test.setTimeout(240000);
  await openHub(page, baseURL);
  await page.getByRole("link", { name: /Dataset library/ }).click();
  await page.getByRole("button", { name: "Import Iris" }).click();
  await page.getByRole("link", { name: "Train", exact: true }).click();
  await page.getByLabel(/Target column/).selectOption({ index: 5 });
  await expect(page.getByText(/Suggested · Multiclass/)).toBeVisible({
    timeout: 30000,
  });
  let streamed = false;
  page.on("websocket", (socket) => {
    if (socket.url().endsWith("/events"))
      socket.on("framereceived", () => {
        streamed = true;
      });
  });
  await page.getByRole("button", { name: "Start training" }).click();
  await expect(page.getByText(/Final test ·/)).toBeVisible({ timeout: 45000 });
  expect(streamed).toBe(true);
  await page.reload();
  await expect(page.locator("tbody tr")).toHaveCount(3);
  await page.getByRole("link", { name: "Evaluate & optimize" }).click();
  await page.getByLabel("Tune Decision tree").check();
  await page.getByLabel("Search method").selectOption("optuna");
  await page.getByLabel("Trial cap per model").fill("2");
  await page.getByRole("button", { name: "Run evaluation" }).click();
  await expect(
    page.getByRole("heading", { name: "Model leaderboard" }),
  ).toBeVisible({ timeout: 60000 });
  await expect(page.getByText("View 2 trials in run order")).toBeVisible();
  await page.getByLabel("Rank by").selectOption("log loss");
  await expect(page.getByText(/Lower is better/)).toBeVisible();
  await expect(page.getByText("Confusion matrix").first()).toBeVisible();
  await expect(
    page.locator(".js-plotly-plot .scatterlayer").first(),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Select Decision tree · tuned" })
    .click();
  await expect(
    page.getByText("Final model · Decision tree · tuned"),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByText("Final model · Decision tree · tuned"),
  ).toBeVisible();
  await page.getByRole("link", { name: "Open Prediction Playground" }).click();
  await page
    .getByRole("button", { name: "Run prediction" })
    .click({ timeout: 30000 });
  await expect(page.getByText("Original prediction")).toBeVisible({
    timeout: 30000,
  });
  const archive = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download model" }).click();
  expect((await archive).suggestedFilename()).toBe("model.zip");
  await page.getByRole("button", { name: "Model explainability" }).click();
  await page.getByLabel("Class to explain").selectOption({ index: 2 });
  await page.getByLabel("Dependence feature").selectOption({ index: 2 });
  await page.getByRole("button", { name: "Explain prediction" }).click();
  await expect(
    page.getByText("Partial dependence", { exact: true }),
  ).toBeVisible({ timeout: 80000 });
  await expect(page.locator(".js-plotly-plot")).toHaveCount(6);
  await page.getByRole("button", { name: "What-if simulator" }).click();
  await page
    .getByRole("group", { name: "Updated inputs" })
    .getByRole("spinbutton")
    .first()
    .fill("8.7");
  await page.getByRole("button", { name: "Compare scenarios" }).click();
  await expect(page.getByText(/Prediction difference/)).toBeVisible({
    timeout: 80000,
  });
  await expect(page.getByText("SHAP global importance")).toBeVisible();
  await expect(page.locator(".js-plotly-plot").first()).toBeVisible();
  await page.getByRole("button", { name: "Bulk prediction" }).click();
  const headers = await page.locator("code").last().innerText();
  await page.getByLabel("Prediction CSV").setInputFiles({
    name: "rows.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(headers + "\n5,3,1,0.2\n6,3,4,1"),
  });
  await page.getByRole("button", { name: "Predict CSV" }).click();
  await expect(page.getByText("Prediction results · 2")).toBeVisible({
    timeout: 30000,
  });
  await page.reload();
  await page.getByRole("button", { name: "Prediction history" }).click();
  await page.getByRole("button", { name: /bulk · 2 records/ }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download results" }).click();
  expect((await download).suggestedFilename()).toBe("predictions.csv");
  await page.setViewportSize({ width: 390, height: 850 });
  await expect
    .poll(() => page.evaluate(() => document.body.scrollWidth))
    .toBeLessThanOrEqual(390);
});
test("neural builder, cancellation, epoch plots and same-fold leaderboard", async ({
  page,
  baseURL,
}) => {
  test.setTimeout(150000);
  await openHub(page, baseURL);
  await page.getByRole("link", { name: /Dataset library/ }).click();
  await page.getByRole("button", { name: "Import Iris" }).click();
  await page.getByRole("link", { name: "Deep Learning", exact: true }).click();
  await page.getByLabel(/Target column/).selectOption({ index: 5 });
  await expect(page.getByText(/Suggested · Multiclass/)).toBeVisible({
    timeout: 30000,
  });
  const button = (name) => page.getByRole("button", { name, exact: true });
  await button("Add layer").click();
  await page.getByLabel("Neurons").fill("12");
  await page
    .getByRole("combobox", { name: "Activation", exact: true })
    .selectOption("GELU");
  await page.getByLabel("Batch normalization").check();
  await button("Move layer earlier").click();
  await expect(button("Edit layer 2")).toContainText("12 units");
  await button("Edit layer 3").click();
  await button("Remove layer").click();
  await button("Edit layer 2").click();
  await expect(page.getByLabel("Neurons")).toHaveValue("12");
  await page.getByLabel("Epochs", { exact: true }).fill("4");
  await page.getByLabel("Validation folds").fill("2");
  await page.getByLabel("Decision tree", { exact: true }).check();
  await button("Train network").click();
  await button("Cancel training").click();
  await expect(
    page.getByText("Cancelled", { exact: true }).first(),
  ).toBeVisible();
  await button("Train network").click();
  await expect(
    page.getByRole("link", { name: "View leaderboard" }),
  ).toBeVisible({ timeout: 65000 });
  await expect(page.getByText("Epoch history · Development")).toBeVisible();
  await expect(page.getByText("Classification accuracy")).toBeVisible();
  await expect(
    page.locator(".js-plotly-plot .scatterlayer").first(),
  ).toBeVisible();
  await page.getByRole("link", { name: "View leaderboard" }).click();
  await expect(
    page.getByRole("heading", { name: "Model leaderboard" }),
  ).toBeVisible();
  await button("Select MLP").click();
  await page.reload();
  await expect(page.getByText("Final model · MLP")).toBeVisible();
  await expect(page.getByText("Epoch history · Development")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 850 });
  await expect
    .poll(() => page.evaluate(() => document.body.scrollWidth))
    .toBeLessThanOrEqual(390);
});
test("SQL Playground runs scoped English questions, edits, saves and exports", async ({
  page,
  baseURL,
}) => {
  test.setTimeout(120000);
  await openHub(page, baseURL);
  await page.getByRole("link", { name: /Upload dataset/ }).click();
  await page.getByLabel("Choose dataset file").setInputFiles({
    name: "orders.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("item,revenue\nApple,7\nOrange,10\nApple,9"),
  });
  await page.getByRole("button", { name: "Import dataset" }).click();
  await page.getByRole("link", { name: "SQL Playground" }).last().click();
  await expect(
    page.getByRole("heading", { name: "Schema explorer" }),
  ).toBeVisible();
  await page
    .getByLabel("Analytics question")
    .fill("Show the top 10 items by revenue");
  await page.getByRole("button", { name: "Ask and run" }).click();
  await expect(page.locator("tbody tr").first()).toContainText("Apple16");
  await expect(page.locator(".js-plotly-plot")).toBeVisible();
  const editor = page.getByLabel("SQL editor");
  await expect(editor).toHaveValue(/SUM\("revenue"\)/);
  await page.getByRole("button", { name: "Validate" }).click();
  await expect(page.getByText("Valid read-only query")).toBeVisible();
  await page.getByLabel("Query name").fill("Top items");
  await page.getByRole("button", { name: "Save query" }).click();
  await expect(page.getByText("Query saved")).toBeVisible();
  await editor.fill("SELECT * FROM users");
  await page.getByRole("button", { name: "Run SQL" }).click();
  await expect(page.getByText("Select only from dataset.")).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Top items", exact: true }).click();
  await expect(editor).toHaveValue(/SUM/);
  await editor.fill("SELECT COUNT(*) AS n FROM dataset");
  await page.getByRole("button", { name: "Run SQL" }).click();
  await expect(page.locator("tbody td").first()).toHaveText("3");
  await page.getByText(/Query history · 2/).click();
  await page.getByRole("button", { name: /Show the top 10 items/ }).click();
  await expect(page.locator("tbody tr").first()).toContainText("Apple16");
  const file = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export CSV" }).click();
  expect(await readFile(await (await file).path(), "utf8")).toContain(
    "Apple,16",
  );
  await page.setViewportSize({ width: 390, height: 850 });
  await expect
    .poll(() => page.evaluate(() => document.body.scrollWidth))
    .toBeLessThanOrEqual(390);
});
test("Assistant grounds a thread, follows up and manages history", async ({
  page,
  baseURL,
}) => {
  test.setTimeout(180000);
  await openHub(page, baseURL);
  await page.getByRole("link", { name: /Upload dataset/ }).click();
  await page.getByLabel("Choose dataset file").setInputFiles({
    name: "sales.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "OrderDate,Revenue,City\n2025-01-01,7,A\n2025-02-01,10,B\n2025-01-02,9,A\n2025-02-03,,B",
    ),
  });
  await page.getByRole("button", { name: "Import dataset" }).click();
  await page.getByRole("link", { name: "AI assistant" }).last().click();
  const send = async (q) => {
    await page.getByLabel("Message assistant").fill(q);
    await page.getByRole("button", { name: "Send message" }).click();
  };
  await send("Show monthly revenue trends");
  await expect(page.locator("tbody tr").first()).toContainText("16", {
    timeout: 90000,
  });
  await expect(page.locator(".js-plotly-plot").first()).toBeVisible();
  await page.getByText("Validated SQL", { exact: true }).click();
  await expect(page.locator("pre").first()).toContainText("DATE_TRUNC");
  await page
    .getByText(/Sources ·/)
    .first()
    .click();
  await expect(page.getByText(/v1 · Dataset schema/)).toBeVisible();
  await page.getByLabel("Filter table").fill("2025-02");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await send("Statistics for Revenue");
  await expect(page.getByText(/median 9/).first()).toBeVisible({
    timeout: 30000,
  });
  await send("And the mean?");
  await expect(page.getByRole("article")).toHaveCount(3, { timeout: 30000 });
  await page.getByRole("button", { name: "Rename conversation" }).click();
  await page.getByLabel("Conversation title").fill("Revenue review");
  await page.getByRole("button", { name: "Save name" }).click();
  await expect(
    page.getByRole("heading", { name: "Revenue review" }),
  ).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Revenue review" }).click();
  await expect(page.getByRole("article")).toHaveCount(3);
  await page.setViewportSize({ width: 390, height: 850 });
  await expect
    .poll(() => page.evaluate(() => document.body.scrollWidth))
    .toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "Delete conversation" }).click();
  await page.getByRole("button", { name: "Delete permanently" }).click();
  await expect(
    page.getByText("Ask a question to start a conversation."),
  ).toBeVisible();
});

test("project reports preview, save, export and reopen on mobile", async ({
  page,
  baseURL,
}) => {
  test.setTimeout(120000);
  await openHub(page, baseURL);
  await page.getByRole("link", { name: /Upload dataset/ }).click();
  await page.getByLabel("Choose dataset file").setInputFiles({
    name: "totals.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("group,value\na,5\nb,6\nc,\nd,10\n"),
  });
  await page.getByRole("button", { name: "Import dataset" }).click();
  await expect(page.getByText("1–4 of 4 rows")).toBeVisible();
  await page.getByRole("link", { name: "Reports", exact: true }).click();
  await page.getByLabel("Report title").fill("Weekly review");
  await page.getByLabel("Template").selectOption("Executive summary");
  await page
    .getByRole("textbox", { name: "Executive summary" })
    .fill("Prepared for review");
  await page.getByRole("button", { name: "Preview report" }).click();
  await expect(page.getByText("Prepared for review")).toBeVisible({
    timeout: 45000,
  });
  await page.locator("[data-report-chart]").first().scrollIntoViewIfNeeded();
  await expect(page.locator(".js-plotly-plot").first()).toBeVisible();
  await page.getByRole("button", { name: "Save report" }).click();
  const downloaded = page.waitForEvent("download");
  await page.getByRole("button", { name: "PDF" }).click();
  expect((await downloaded).suggestedFilename()).toBe("report.pdf");
  await page.reload();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: /^Weekly review/ }).click();
  await expect(page.getByText("Prepared for review")).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.getByRole("button", { name: "Back to builder" }).click();
  await page.getByRole("button", { name: "Delete Weekly review" }).click();
  await page
    .getByRole("button", { name: "Delete report", exact: true })
    .click();
  await expect(page.getByText(/Saved reports will appear/)).toBeVisible();
});
