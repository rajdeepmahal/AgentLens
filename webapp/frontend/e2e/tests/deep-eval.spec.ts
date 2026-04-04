import { test, expect } from '../fixtures/base.fixture';

test.describe('Deep Eval Toggle', () => {
  test('should show Deep Eval button in Write Prompts modal', async ({ landingPage, writePromptsModal }) => {
    await landingPage.openWritePrompts();
    await writePromptsModal.waitForVisible();
    await expect(writePromptsModal.deepEvalButton).toBeVisible();
  });

  test('should toggle Deep Eval on and off', async ({ landingPage, writePromptsModal }) => {
    await landingPage.openWritePrompts();
    await writePromptsModal.waitForVisible();

    // Toggle ON
    await writePromptsModal.clickDeepEval();
    const classesOn = await writePromptsModal.deepEvalButton.getAttribute('class') ?? '';
    expect(classesOn).toContain('border-pink');

    // Toggle OFF
    await writePromptsModal.clickDeepEval();
    const classesOff = await writePromptsModal.deepEvalButton.getAttribute('class') ?? '';
    expect(classesOff).not.toContain('border-pink');
  });

  test('should show Deep Eval in Test Agents modal too', async ({ landingPage, testAgentsModal, page }) => {
    await landingPage.openTestAgents();
    // Template picker opens first — select a template then Load to get to the editor
    const templatePicker = page.getByRole('dialog', { name: 'Agent Template picker' });
    await templatePicker.waitFor({ state: 'visible' });
    await templatePicker.getByTestId(/^template-card-/).first().click();
    await templatePicker.getByRole('button', { name: 'Load', exact: true }).click();
    await testAgentsModal.waitForVisible();

    const deepEvalBtn = testAgentsModal.dialog.getByRole('button', { name: /Deep Eval/ });
    await expect(deepEvalBtn).toBeVisible();
  });
});
