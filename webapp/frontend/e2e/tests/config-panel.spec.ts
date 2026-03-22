import { test, expect } from '../fixtures/base.fixture';

test.describe('Config Panel', () => {
  test('should open via Settings button', async ({ header, configPanel }) => {
    await header.clickSettings();
    await configPanel.page.waitForTimeout(500);
    expect(await configPanel.isOpen()).toBe(true);
  });

  test('should display Configuration title', async ({ header, configPanel }) => {
    await header.clickSettings();
    await configPanel.page.waitForTimeout(500);
    await expect(configPanel.title).toBeVisible();
  });

  test('should close via X button', async ({ header, configPanel }) => {
    await header.clickSettings();
    await configPanel.page.waitForTimeout(500);
    await configPanel.close();
    await configPanel.page.waitForTimeout(500);
    expect(await configPanel.isOpen()).toBe(false);
  });

  test('should show environment selector', async ({ header, configPanel }) => {
    await header.clickSettings();
    await configPanel.page.waitForTimeout(500);
    await expect(configPanel.environmentSelect).toBeVisible();
  });

  test('should show email and API key fields', async ({ header, configPanel }) => {
    await header.clickSettings();
    await configPanel.page.waitForTimeout(500);
    await expect(configPanel.emailInput).toBeVisible();
    await expect(configPanel.llmApiKeyInput).toBeVisible();
  });
});
