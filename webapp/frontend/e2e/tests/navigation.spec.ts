import { test, expect } from '../fixtures/base.fixture';

test.describe('Navigation', () => {
  test('should load the landing page at root URL', async ({ landingPage }) => {
    await expect(landingPage.dragDropZone).toBeVisible();
    await expect(landingPage.writePromptsButton).toBeVisible();
  });

  test('should redirect /chat to /', async ({ page }) => {
    await page.goto('/chat');
    await page.waitForURL('/');
    expect(page.url()).not.toContain('/chat');
  });

  test('should redirect /new-run to /', async ({ page }) => {
    await page.goto('/new-run');
    await page.waitForURL('/');
    expect(page.url()).not.toContain('/new-run');
  });

  test('should navigate to Help page and back', async ({ header, page }) => {
    await header.clickHelp();
    await page.waitForURL('/help');
    expect(page.url()).toContain('/help');

    // Click the back button
    await page.getByTestId('help-back-button').click();
    await page.waitForURL('/');
  });

  test('should navigate to How It Works page', async ({ header, page }) => {
    await header.clickHowItWorks();
    await page.waitForURL('/how-it-works');
    expect(page.url()).toContain('/how-it-works');
  });
});
