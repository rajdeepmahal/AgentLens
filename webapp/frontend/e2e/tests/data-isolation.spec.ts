import { test, expect } from '../fixtures/base.fixture';

test.describe('Data Isolation', () => {
  test('should not carry test plan data into Write Prompts modal', async ({ landingPage, testPlansModal, writePromptsModal, page }) => {
    // First, type something in Write Prompts and save it
    await landingPage.openWritePrompts();
    await writePromptsModal.waitForVisible();
    const card = writePromptsModal.getPromptCard(0);
    await card.fillPrompt('My custom prompt');
    await card.fillCriterion(0, 'My custom criterion');
    await writePromptsModal.closeViaButton();
    await writePromptsModal.waitForHidden();

    // Now load a Test Plan
    await landingPage.openTestPlans();
    await testPlansModal.waitForVisible();

    // Wait for plans to finish loading — ensure "All" tab is active and cards appear
    await testPlansModal.getCategoryTab('All').click();
    await testPlansModal.planCards.first().waitFor({ state: 'visible', timeout: 10000 });

    // Click the first plan card
    await testPlansModal.planCards.first().click();

    // Wait for the Write Prompts modal to appear (plan loads async then modal opens)
    await writePromptsModal.waitForVisible();

    // Close the test plan prompts
    await writePromptsModal.closeViaButton();
    await writePromptsModal.waitForHidden();

    // Close the test plans modal (it reopens after closing Write Prompts from test plan)
    await testPlansModal.waitForVisible();
    await testPlansModal.close();
    await testPlansModal.waitForHidden();

    // Open Write Prompts independently
    await landingPage.openWritePrompts();
    await writePromptsModal.waitForVisible();

    // Should show the user's OWN data, not the test plan data
    const restoredCard = writePromptsModal.getPromptCard(0);
    const promptText = await restoredCard.getPromptText();
    expect(promptText).toBe('My custom prompt');
  });
});
