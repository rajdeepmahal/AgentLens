import { test, expect } from '../fixtures/base.fixture';

test.describe('Test Agents Modal', () => {
  test('should open template picker when Test Agents button is clicked', async ({ landingPage, page }) => {
    await landingPage.openTestAgents();
    const templatePicker = page.getByRole('dialog', { name: 'Agent Template picker' });
    await templatePicker.waitFor({ state: 'visible' });
    await expect(templatePicker).toBeVisible();
  });

  test('should show category tabs in template picker', async ({ landingPage, page }) => {
    await landingPage.openTestAgents();
    const templatePicker = page.getByRole('dialog', { name: 'Agent Template picker' });
    await templatePicker.waitFor({ state: 'visible' });
    await expect(templatePicker.getByRole('button', { name: 'All', exact: true })).toBeVisible();
    await expect(templatePicker.getByRole('button', { name: 'Earnings', exact: true })).toBeVisible();
  });

  test('should close template picker via X button', async ({ landingPage, page }) => {
    await landingPage.openTestAgents();
    const templatePicker = page.getByRole('dialog', { name: 'Agent Template picker' });
    await templatePicker.waitFor({ state: 'visible' });
    await templatePicker.getByRole('button', { name: 'Close template picker' }).click();
    await templatePicker.waitFor({ state: 'hidden' });
  });

  test('should open editor after selecting a template and clicking Load', async ({ landingPage, testAgentsModal, page }) => {
    await landingPage.openTestAgents();
    const templatePicker = page.getByRole('dialog', { name: 'Agent Template picker' });
    await templatePicker.waitFor({ state: 'visible' });

    // Click first template card to check it
    await templatePicker.getByTestId('template-card-top_shareholders').click();

    // Wait for Load button to be enabled then click
    const loadBtn = templatePicker.getByRole('button', { name: 'Load', exact: true });
    await expect(loadBtn).toBeEnabled({ timeout: 5000 });
    await loadBtn.click();

    // Editor should now be open
    await testAgentsModal.waitForVisible();
    await expect(testAgentsModal.dialog).toBeVisible();
  });

  test('should load multiple templates via Select All', async ({ landingPage, testAgentsModal, page }) => {
    await landingPage.openTestAgents();
    const templatePicker = page.getByRole('dialog', { name: 'Agent Template picker' });
    await templatePicker.waitFor({ state: 'visible' });

    // Select All then Load
    await templatePicker.getByRole('button', { name: 'Select All' }).click();
    const loadBtn = templatePicker.getByRole('button', { name: 'Load', exact: true });
    await expect(loadBtn).toBeEnabled({ timeout: 5000 });
    await loadBtn.click();

    // Editor should open with multiple cards
    await testAgentsModal.waitForVisible();
    const cardCount = await testAgentsModal.dialog.getByTestId(/^prompt-card-/).count();
    expect(cardCount).toBeGreaterThan(1);
  });
});
