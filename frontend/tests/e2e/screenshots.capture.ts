/* Captures README screenshots from the running app (not part of the test suite).
 * Usage: CAPTURE=1 npx playwright test tests/e2e/screenshots.capture.ts --project desktop */
import { test } from "@playwright/test";

test.use({ viewport: { width: 1440, height: 900 } });

test("capture", async ({ page }) => {
  test.skip(!process.env.CAPTURE, "set CAPTURE=1 to regenerate README screenshots");
  test.setTimeout(600_000);
  const out = "../docs/screenshots/";
  await page.goto("/");
  await page.waitForTimeout(1500);
  await page.screenshot({ path: out + "landing.png" });
  await page.goto("/login");
  await page.getByTestId("demo-button").click();
  await page.waitForURL("**/app");
  await page.getByText("Recommended orders").waitFor();
  await page.waitForTimeout(1500);
  await page.screenshot({ path: out + "dashboard.png" });
  await page.goto("/app/forecasting");
  await page.getByTestId("run-forecast").click();
  await page.getByText("Backtest accuracy vs baselines").waitFor({ timeout: 120_000 });
  await page.waitForTimeout(800);
  await page.screenshot({ path: out + "forecasting.png" });
  await page.goto("/app/optimization");
  await page.getByText("Recommended policy for these assumptions").waitFor({ timeout: 120_000 });
  await page.waitForTimeout(1200);
  await page.screenshot({ path: out + "optimization-lab.png", fullPage: true });
  await page.goto("/app/simulation");
  await page.getByTestId("run-simulation").click();
  await page.getByText("Policy comparison").waitFor({ timeout: 120_000 });
  await page.waitForTimeout(800);
  await page.screenshot({ path: out + "simulation.png", fullPage: true });
  await page.goto("/app/research");
  await page.getByText("Key findings").waitFor();
  await page.waitForTimeout(1500);
  await page.screenshot({ path: out + "research.png" });
});
