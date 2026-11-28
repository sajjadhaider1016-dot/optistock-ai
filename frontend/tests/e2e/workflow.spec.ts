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
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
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
