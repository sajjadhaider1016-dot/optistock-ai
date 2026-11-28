/* Records the 5-minute demo walkthrough as a backup video (not part of the test suite).
 * Usage: CAPTURE=1 E2E_BASE_URL=https://optistock-ai-pearl.vercel.app \
 *        npx playwright test tests/e2e/demo-video.capture.ts --project desktop
 * The .webm lands in ../.playwright-results; copy it to competition/. */
import { test, type Page } from "@playwright/test";

test.use({ viewport: { width: 1440, height: 900 }, video: { mode: "on", size: { width: 1440, height: 900 } } });

async function glide(page: Page, px: number, steps = 6) {
  for (let i = 0; i < steps; i++) { await page.mouse.wheel(0, px / steps); await page.waitForTimeout(260); }
}

test("demo walkthrough video", async ({ page }) => {
  test.skip(!process.env.CAPTURE, "set CAPTURE=1 to record the backup demo video");
  test.setTimeout(600_000);
  const hold = (ms: number) => page.waitForTimeout(ms);

  // 0. Landing: the promise, the live calculator, the results band
  await page.goto("/");
  await hold(3500);
  await page.mouse.move(1000, 300);
  const lead = page.locator("#c-L");
  await lead.focus();
  for (let i = 0; i < 7; i++) { await page.keyboard.press("ArrowRight"); await hold(220); }
  await hold(1500);
  await glide(page, 700);
  await hold(3000);

  // 1. Demo workspace → dashboard
  await page.goto("/login");
  await hold(1200);
  await page.getByTestId("demo-button").click();
  await page.waitForURL("**/app");
  await page.getByText("Recommended orders").waitFor({ timeout: 60_000 });
  await hold(4000);
  await glide(page, 500);
  await hold(3500);

  // 2. Data quality
  await page.goto("/app/data");
  await page.getByText(/Data quality report/).waitFor({ timeout: 60_000 });
  await hold(1500);
  await glide(page, 900, 8);
  await hold(4000);

  // 3. Forecast vs baselines
  await page.goto("/app/forecasting");
  await page.getByTestId("run-forecast").click();
  await page.getByText("Backtest accuracy vs baselines").waitFor({ timeout: 90_000 });
  await hold(3000);
  await glide(page, 600);
  await hold(3500);

  // 4. Mathematical decision: empirical vs textbook safety stock, one derivation
  await page.goto("/app/inventory");
  await page.getByTestId("plan-row").first().waitFor({ timeout: 90_000 });
  await hold(2500);
  await page.getByRole("tab", { name: "Normal formula" }).click();
  await page.getByTestId("plan-row").first().waitFor({ timeout: 90_000 });
  await hold(2500);
  await page.getByRole("tab", { name: "Empirical (bootstrap)" }).click();
  await page.getByTestId("plan-row").first().waitFor({ timeout: 90_000 });
  await hold(1500);
  await page.getByTestId("plan-row").first().click();
  await hold(4500);
  await page.getByTestId("wa-open").click();
  await hold(4000);
  await page.keyboard.press("Escape");

  // 5. Optimization Lab: live re-solve, then the multi-product MILP
  await page.goto("/app/optimization");
  await page.getByText("Recommended policy for these assumptions").waitFor({ timeout: 120_000 });
  await hold(2500);
  const sl = page.locator("#sl");
  await sl.focus();
  for (let i = 0; i < 6; i++) { await page.keyboard.press("ArrowRight"); await hold(200); }
  await hold(4000);
  await glide(page, 900, 8);
  await hold(3000);
  await page.evaluate(() => window.scrollTo({ top: 0 }));
  await page.getByRole("tab", { name: "Multi-product plan" }).click();
  await page.getByTestId("run-optimization").click();
  await page.getByText("Recommended orders").waitFor({ timeout: 120_000 });
  await hold(4000);

  // 6. Simulation: four policies, same demand
  await page.goto("/app/simulation");
  await page.getByTestId("run-simulation").click();
  await page.getByText("Policy comparison").waitFor({ timeout: 120_000 });
  await hold(3000);
  await glide(page, 1100, 10);
  await hold(3500);

  // 7. Evidence
  await page.goto("/app/research");
  await page.getByText("Key findings").waitFor({ timeout: 60_000 });
  await hold(4500);
  await glide(page, 1400, 12);
  await hold(4000);
});
