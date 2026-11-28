import { expect, test } from "@playwright/test";

/** The 5-minute judge workflow: open → demo → dashboard → forecast →
 * recommendations → simulation → policy comparison → report export. */
test("complete workflow in demo mode", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));

  // 1. Open the application
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Intelligent Inventory/ })).toBeVisible();
  await expect(page.getByTestId("calc-Safety stock")).toHaveText("147");

  // 2. Enter demo mode (3. sample dataset is loaded automatically)
  await page.goto("/login");
  await page.getByTestId("demo-button").click();
  await page.waitForURL("**/app");

  // 4. Dashboard
  await expect(page.getByRole("heading", { name: "Inventory at a glance" })).toBeVisible();
  await expect(page.getByText("UCI Online Retail (top products, daily)")).toBeVisible();
  await expect(page.getByText("Requiring reorder")).toBeVisible();

  // 5. Run a forecast
  await page.getByRole("link", { name: "Demand Forecasting" }).first().click();
  await page.getByTestId("run-forecast").click();
  await expect(page.getByText("Backtest accuracy vs baselines")).toBeVisible();
  await expect(page.getByRole("cell", { name: "Naive baseline", exact: true })).toBeVisible();

  // 6. Inventory recommendations
  await page.getByRole("link", { name: "Inventory Planning" }).first().click();
  await expect(page.getByTestId("plan-row").first()).toBeVisible();
  await page.getByTestId("plan-row").first().click();
  await expect(page.getByText(/Recommendation:/)).toBeVisible();

  // 7–8. Run a simulation and compare policies
  await page.getByRole("link", { name: "Policy Simulator" }).first().click();
  await page.getByTestId("run-simulation").click();
  await expect(page.getByText("Policy comparison")).toBeVisible();
  for (const name of ["Baseline (replenish sales)", "Traditional EOQ + ROP", "Forecast-driven dynamic"]) {
    await expect(page.getByRole("columnheader", { name })).toBeVisible();
  }
  const csv = await page.request.get(await page.getByTestId("export-sim").getAttribute("href") as string);
  expect(csv.status()).toBe(200);
  expect(await csv.text()).toContain("policy,day,demand");

  // 9. Export a report
  await page.getByRole("link", { name: "Research & Evidence" }).first().click();
  await expect(page.getByText("Key findings")).toBeVisible();
  const href = await page.getByTestId("export-pdf").getAttribute("href");
  const pdf = await page.request.get(href as string);
  expect(pdf.status()).toBe(200);
  expect(pdf.headers()["content-type"]).toContain("application/pdf");
  expect((await pdf.body()).subarray(0, 4).toString()).toBe("%PDF");

  expect(errors).toEqual([]);
});

test("protected routes redirect to login", async ({ page }) => {
  await page.context().clearCookies();
  await page.goto("/app/inventory");
  await page.waitForURL(/\/login/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("registration validates input client-side", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Organization").fill("Test Co");
  await page.getByLabel("Work email").fill("not-an-email");
  await page.getByLabel("Password").fill("weak");
  await page.getByRole("button", { name: /Create workspace/ }).click();
  await expect(page.getByText("Enter a valid email")).toBeVisible();
  await expect(page.getByText("At least 10 characters", { exact: true })).toBeVisible();
});

test("responsive: mobile layout shows menu button", async ({ page }) => {
  await page.goto("/login");
  await page.getByTestId("demo-button").click();
  await page.waitForURL("**/app");
  await expect(page.getByRole("button", { name: "Open menu" })).toBeVisible();
  await page.getByRole("button", { name: "Open menu" }).click();
  await expect(page.getByRole("dialog").getByRole("link", { name: "Optimization Lab" })).toBeVisible();
});

test("business data: download template, validate and apply own stock levels", async ({ page }) => {
  await page.goto("/login");
  await page.getByTestId("demo-button").click();
  await page.waitForURL("**/app");
  await page.goto("/app/inventory");
  await expect(page.getByTestId("plan-row").first()).toBeVisible();
  const tpl = await page.request.get("/api/v1/products/parameters/template.csv");
  const lines = (await tpl.text()).split("\n");
  expect(lines[0]).toContain("sku,description,on_hand");
  const sku = lines[1].split(",")[0];
  const bad = `sku,lead_time_days\n${sku},0\n`;
  await page.getByTestId("params-file").setInputFiles({ name: "bad.csv", mimeType: "text/csv", buffer: Buffer.from(bad) });
  await expect(page.getByText(/1 problems found/)).toBeVisible();
  const good = `sku,on_hand,lead_time_days,moq\n${sku},4321,10,12\n`;
  await page.getByTestId("params-file").setInputFiles({ name: "good.csv", mimeType: "text/csv", buffer: Buffer.from(good) });
  await expect(page.getByText(/Validation passed: 1 products/)).toBeVisible();
  await page.getByTestId("params-apply").click();
  await expect(page.getByText("Parameters updated")).toBeVisible();
  await expect(page.getByTestId("plan-row").filter({ hasText: sku }).first()).toContainText("10");
});

test("forgot password page gives a non-revealing response", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot your password?" }).click();
  await page.waitForURL("**/forgot-password");
  await expect(page.getByRole("heading", { name: "Reset your password" })).toBeVisible();
  await page.getByLabel("Email").fill("someone@example.com");
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByText(/If an account exists/)).toBeVisible();
});

test("guided tour tracks progress through the demo", async ({ page }) => {
  await page.goto("/login");
  await page.getByTestId("demo-button").click();
  await page.waitForURL("**/app");
  await page.getByTestId("tour-open").click();
  await expect(page.getByTestId("tour-panel")).toContainText("1 of 7 steps visited");
  await page.getByTestId("tour-next").click();
  await page.waitForURL("**/app/data");
  await expect(page.getByTestId("tour-panel")).toContainText("2 of 7 steps visited");
  await expect(page.getByTestId("tour-panel")).toContainText("every excluded row is counted");
});

test("WhatsApp: reorder list becomes a ready-to-send purchase order", async ({ page }) => {
  await page.goto("/login");
  await page.getByTestId("demo-button").click();
  await page.waitForURL("**/app");
  await page.goto("/app/inventory");
  await expect(page.getByTestId("plan-row").first()).toBeVisible();
  await page.getByTestId("wa-open").click();
  await expect(page.getByTestId("wa-text")).toContainText("Purchase order – Demo workspace");
  await page.getByLabel("Supplier WhatsApp number (optional)").fill("0300 1234567");
  await expect(page.getByTestId("wa-link")).toHaveAttribute("href", /^https:\/\/wa\.me\/923001234567\?text=Purchase%20order/);
});

test("privacy: notice, data export and permanent workspace deletion", async ({ page }) => {
  await page.goto("/privacy");
  await expect(page.getByRole("heading", { name: "How OptiStock AI handles your data" })).toBeVisible();
  await page.goto("/login");
  await page.getByTestId("demo-button").click();
  await page.waitForURL("**/app");
  await page.goto("/app/settings");
  await expect(page.getByRole("heading", { name: "Settings & privacy" })).toBeVisible();
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByTestId("export-data").click()]);
  expect(download.suggestedFilename()).toMatch(/\.json$/);
  const del = page.getByTestId("delete-workspace");
  await expect(del).toBeDisabled();
  await page.getByLabel('Type "DELETE" to confirm').fill("DELETE");
  await del.click();
  await page.waitForURL((u) => u.pathname === "/");
  await page.goto("/app");
  await page.waitForURL("**/login**");
});
