import { test, expect } from '../fixtures/base.fixture';

test.describe('Unscripted Toggle', () => {
  test.beforeEach(async ({ landingPage }) => {
    await landingPage.openWritePrompts();
  });

  test('should toggle Unscripted ON and show Max Turns stepper', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    const card = writePromptsModal.getPromptCard(0);

    await card.clickUnscripted();
    expect(await card.isUnscriptedActive()).toBe(true);
    expect(await card.isMaxTurnsVisible()).toBe(true);
  });

  test('should toggle Unscripted OFF and hide Max Turns stepper', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    const card = writePromptsModal.getPromptCard(0);

    await card.clickUnscripted(); // ON
    await card.clickUnscripted(); // OFF
    expect(await card.isUnscriptedActive()).toBe(false);
    expect(await card.isMaxTurnsVisible()).toBe(false);
  });

  test('should default Max Turns to 5 when first enabled', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    const card = writePromptsModal.getPromptCard(0);

    await card.clickUnscripted();
    expect(await card.getMaxTurns()).toBe('5');
  });

  test('should increase and decrease Max Turns', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    const card = writePromptsModal.getPromptCard(0);

    await card.clickUnscripted();
    await card.increaseMaxTurns();
    expect(await card.getMaxTurns()).toBe('6');
    await card.decreaseMaxTurns();
    expect(await card.getMaxTurns()).toBe('5');
  });

  test('should maintain Unscripted state independently per prompt card', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    await writePromptsModal.clickAddPrompt();

    const card0 = writePromptsModal.getPromptCard(0);
    const card1 = writePromptsModal.getPromptCard(1);

    // Toggle Unscripted on first card only
    await card0.clickUnscripted();

    expect(await card0.isUnscriptedActive()).toBe(true);
    expect(await card0.isMaxTurnsVisible()).toBe(true);

    // Second card should be independent
    expect(await card1.isUnscriptedActive()).toBe(false);
    expect(await card1.isMaxTurnsVisible()).toBe(false);
  });
});
