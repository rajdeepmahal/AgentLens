import { test, expect } from '../fixtures/base.fixture';

test.describe('Test Agents Modal', () => {
  test('should open when Test Agents button is clicked', async ({ landingPage, testAgentsModal }) => {
    await landingPage.openTestAgents();
    await testAgentsModal.waitForVisible();
    await expect(testAgentsModal.dialog).toBeVisible();
  });

  test('should display title as "Test Agents"', async ({ landingPage, testAgentsModal }) => {
    await landingPage.openTestAgents();
    await testAgentsModal.waitForVisible();
    await expect(testAgentsModal.dialog.getByText('Test Agents')).toBeVisible();
  });

  test('should close via X button', async ({ landingPage, testAgentsModal }) => {
    await landingPage.openTestAgents();
    await testAgentsModal.waitForVisible();
    await testAgentsModal.close();
    await testAgentsModal.dialog.waitFor({ state: 'hidden' });
  });

  test('should show prompt card with Agent Template button', async ({ landingPage, testAgentsModal }) => {
    await landingPage.openTestAgents();
    await testAgentsModal.waitForVisible();

    const card = testAgentsModal.getPromptCard(0);
    await expect(card.agentTemplateButton).toBeVisible();
  });

  test('should add new agent card via Add Agent button', async ({ landingPage, testAgentsModal }) => {
    await landingPage.openTestAgents();
    await testAgentsModal.waitForVisible();
    await testAgentsModal.clickAddAgent();

    // Should now have 2 prompt cards
    const count = await testAgentsModal.dialog.getByRole('textbox', { name: /Prompt \d+ text/ }).count();
    expect(count).toBe(2);
  });
});
