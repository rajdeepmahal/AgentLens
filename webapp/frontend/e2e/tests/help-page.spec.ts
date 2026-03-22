import { test, expect } from '../fixtures/base.fixture';

test.describe('Help Page', () => {
  test('should navigate to help page via header help button', async ({ header, page }) => {
    await header.clickHelp();
    await page.waitForURL('/help');
    expect(page.url()).toContain('/help');
  });

  test('should display Help heading', async ({ helpPage }) => {
    await helpPage.goto();
    await expect(helpPage.heading).toBeVisible();
  });

  test('should show Getting Started section', async ({ helpPage }) => {
    await helpPage.goto();
    await expect(helpPage.gettingStartedSection).toBeVisible();
  });

  test('should show LLM-as-a-Judge educational sections', async ({ helpPage }) => {
    await helpPage.goto();
    await expect(helpPage.llmAsJudgeSection).toBeVisible();
    await expect(helpPage.bestPracticesSection).toBeVisible();
    await expect(helpPage.knownLimitationsSection).toBeVisible();
  });

  test('should show CSV format table', async ({ helpPage }) => {
    await helpPage.goto();
    await expect(helpPage.csvFormatSection).toBeVisible();
  });

  test('should show help screenshots', async ({ helpPage }) => {
    await helpPage.goto();
    const imageCount = await helpPage.getImageCount();
    expect(imageCount).toBeGreaterThanOrEqual(10);
  });

  test('should navigate back to landing via back button', async ({ helpPage, page }) => {
    await helpPage.goto();
    await helpPage.clickBack();
    await page.waitForURL('/');
    expect(page.url()).not.toContain('/help');
  });
});
