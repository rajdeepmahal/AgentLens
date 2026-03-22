import { test, expect } from '../fixtures/base.fixture';

test.describe('Config Panel + Modal Interaction', () => {
  test('should close config panel via Escape without affecting the landing page', async ({ landingPage, header, configPanel }) => {
    // Open Config panel
    await header.clickSettings();
    await configPanel.waitForOpen();
    expect(await configPanel.isOpen()).toBe(true);

    // Escape should close config
    await configPanel.closeViaEscape();
    await configPanel.waitForClosed();
    expect(await configPanel.isOpen()).toBe(false);

    // Landing page buttons should still be functional
    await expect(landingPage.writePromptsButton).toBeVisible();
    await expect(landingPage.writePromptsButton).toBeEnabled();
  });

  test('should close Write Prompts modal via Escape when config panel is not open', async ({ landingPage, writePromptsModal }) => {
    // Open Write Prompts
    await landingPage.openWritePrompts();
    await writePromptsModal.waitForVisible();

    // Escape should close the modal (no config panel above it)
    await writePromptsModal.closeViaEscape();
    await writePromptsModal.waitForHidden();

    // Landing page should be back
    await expect(landingPage.writePromptsButton).toBeVisible();
  });
});
