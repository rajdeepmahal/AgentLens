import { test, expect } from '../fixtures/base.fixture';

test.describe('Data Isolation', () => {
  test('should not carry test plan data into Write Prompts modal', async ({ landingPage, testPlansModal, writePromptsModal }) => {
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
    await testPlansModal.page.waitForTimeout(1000);

    // Select a plan (opens Write Prompts modal with plan prompts)
    const firstPlan = testPlansModal.planCards.first();
    if (await firstPlan.isVisible()) {
      await firstPlan.click();
      await writePromptsModal.waitForVisible();

      // Close the test plan prompts
      await writePromptsModal.closeViaButton();
      await writePromptsModal.waitForHidden();

      // Close the test plans modal (it reopens after closing Write Prompts from test plan)
      if (await testPlansModal.isVisible()) {
        await testPlansModal.close();
        await testPlansModal.waitForHidden();
      }
    }

    // Open Write Prompts independently
    await landingPage.openWritePrompts();
    await writePromptsModal.waitForVisible();

    // Should show the user's OWN data, not the test plan data
    const restoredCard = writePromptsModal.getPromptCard(0);
    const promptText = await restoredCard.getPromptText();
    expect(promptText).toBe('My custom prompt');
  });
});
