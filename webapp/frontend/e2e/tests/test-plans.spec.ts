import { test, expect } from '../fixtures/base.fixture';

test.describe('Test Plans Modal', () => {
  test('should open when Test Plans button is clicked', async ({ landingPage, testPlansModal }) => {
    await landingPage.openTestPlans();
    await testPlansModal.waitForVisible();
    await expect(testPlansModal.dialog).toBeVisible();
  });

  test('should close via close button', async ({ landingPage, testPlansModal }) => {
    await landingPage.openTestPlans();
    await testPlansModal.waitForVisible();
    await testPlansModal.close();
    await testPlansModal.waitForHidden();
  });

  test('should close via Escape key', async ({ landingPage, testPlansModal }) => {
    await landingPage.openTestPlans();
    await testPlansModal.waitForVisible();
    await testPlansModal.closeViaEscape();
    await testPlansModal.waitForHidden();
  });

  test('should display category tabs after plans load', async ({ landingPage, testPlansModal }) => {
    await landingPage.openTestPlans();
    await testPlansModal.waitForVisible();

    // Wait for plans to finish loading (plan cards become visible)
    await testPlansModal.planCards.first().waitFor({ state: 'visible', timeout: 10000 });

    // "All" tab should always be present
    await expect(testPlansModal.getCategoryTab('All')).toBeVisible();
  });

  test('should display plan cards with prompt counts', async ({ landingPage, testPlansModal }) => {
    await landingPage.openTestPlans();
    await testPlansModal.waitForVisible();

    // Wait for plans to finish loading
    await testPlansModal.planCards.first().waitFor({ state: 'visible', timeout: 10000 });

    const count = await testPlansModal.getPlanCount();
    expect(count).toBeGreaterThan(0);
  });

  test('should filter plans by category tab', async ({ landingPage, testPlansModal }) => {
    await landingPage.openTestPlans();
    await testPlansModal.waitForVisible();

    // Wait for plans to finish loading
    await testPlansModal.planCards.first().waitFor({ state: 'visible', timeout: 10000 });

    const allCount = await testPlansModal.getPlanCount();

    // Click a specific category
    const fundamentalsTab = testPlansModal.getCategoryTab('fundamentals');
    if (await fundamentalsTab.isVisible()) {
      await fundamentalsTab.click();
      const filteredCount = await testPlansModal.getPlanCount();
      expect(filteredCount).toBeLessThanOrEqual(allCount);
    }
  });

  test('should open Write Prompts modal when a plan is selected', async ({ landingPage, testPlansModal, writePromptsModal, page }) => {
    await landingPage.openTestPlans();
    await testPlansModal.waitForVisible();

    // Wait for plans to finish loading (loading indicator disappears and plan cards appear)
    await testPlansModal.planCards.first().waitFor({ state: 'visible', timeout: 10000 });

    // Click the first plan card and wait for the API call to complete
    await Promise.all([
      page.waitForResponse(resp => resp.url().includes('/api/test-plans/') && resp.status() === 200),
      testPlansModal.planCards.first().click(),
    ]);

    // Test Plans modal should close and Write Prompts modal should open
    await writePromptsModal.waitForVisible();
    await expect(writePromptsModal.dialog).toBeVisible();

    // Should have loaded prompts
    const cardCount = await writePromptsModal.getPromptCardCount();
    expect(cardCount).toBeGreaterThanOrEqual(1);
  });
});
