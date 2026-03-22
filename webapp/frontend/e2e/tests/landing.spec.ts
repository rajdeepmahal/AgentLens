import { test, expect } from '../fixtures/base.fixture';

test.describe('Landing Page', () => {
  test('should display the AgentLens logo in the header', async ({ landingPage, header }) => {
    await expect(header.logo).toBeVisible();
  });

  test('should show all four action buttons', async ({ landingPage }) => {
    await expect(landingPage.uploadButton).toBeVisible();
    await expect(landingPage.writePromptsButton).toBeVisible();
    await expect(landingPage.testAgentsButton).toBeVisible();
    await expect(landingPage.testPlansButton).toBeVisible();
  });

  test('should show drag-and-drop zone with CSV hint', async ({ landingPage }) => {
    await expect(landingPage.dragDropZone).toBeVisible();
    await expect(landingPage.page.getByText('Supports CSV format')).toBeVisible();
  });

  test('should show Download Template link', async ({ landingPage }) => {
    await expect(landingPage.downloadTemplateLink).toBeVisible();
    await expect(landingPage.downloadTemplateLink).toHaveAttribute('href', /template\.csv/);
  });

  test('should have Send button disabled when no file is staged', async ({ landingPage }) => {
    expect(await landingPage.isSendDisabled()).toBe(true);
  });

  test('should show header navigation buttons', async ({ landingPage, header }) => {
    await expect(header.helpButton).toBeVisible();
    await expect(header.settingsButton).toBeVisible();
  });
});
