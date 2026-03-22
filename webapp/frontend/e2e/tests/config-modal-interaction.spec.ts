import { test, expect } from '../fixtures/base.fixture';

test.describe('Config Panel + Modal Interaction', () => {
  test('should keep Write Prompts modal when Escape closes config panel', async ({ landingPage, writePromptsModal, header, configPanel }) => {
    // Open Write Prompts
    await landingPage.openWritePrompts();
    await writePromptsModal.waitForVisible();

    // Open Config on top
    await header.clickSettings();
    await configPanel.page.waitForTimeout(500);
    expect(await configPanel.isOpen()).toBe(true);

    // Escape should close config, NOT the modal
    await configPanel.closeViaEscape();
    await configPanel.page.waitForTimeout(500);
    expect(await configPanel.isOpen()).toBe(false);

    // Write Prompts should still be visible
    await expect(writePromptsModal.dialog).toBeVisible();
  });

  test('should close modal after config is closed via second Escape', async ({ landingPage, writePromptsModal, header, configPanel }) => {
    // Open Write Prompts
    await landingPage.openWritePrompts();
    await writePromptsModal.waitForVisible();

    // Open Config on top
    await header.clickSettings();
    await configPanel.page.waitForTimeout(500);

    // First Escape: closes config
    await configPanel.page.keyboard.press('Escape');
    await configPanel.page.waitForTimeout(500);
    await expect(writePromptsModal.dialog).toBeVisible();

    // Second Escape: closes Write Prompts modal
    await configPanel.page.keyboard.press('Escape');
    await writePromptsModal.waitForHidden();
  });
});
