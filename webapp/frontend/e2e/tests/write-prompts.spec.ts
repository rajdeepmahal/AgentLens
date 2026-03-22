import { test, expect } from '../fixtures/base.fixture';

test.describe('Write Prompts Modal', () => {
  test.beforeEach(async ({ landingPage }) => {
    await landingPage.openWritePrompts();
  });

  // ── Open/Close ──

  test('should open when Write Prompts button is clicked', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    await expect(writePromptsModal.dialog).toBeVisible();
  });

  test('should close via X button', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    await writePromptsModal.closeViaButton();
    await writePromptsModal.waitForHidden();
  });

  test('should close via Escape key', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    await writePromptsModal.closeViaEscape();
    await writePromptsModal.waitForHidden();
  });

  // ── Prompt Cards ──

  test('should show one empty prompt card by default', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    expect(await writePromptsModal.getPromptCardCount()).toBe(1);
  });

  test('should add a new prompt card via Add Prompt button', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    await writePromptsModal.clickAddPrompt();
    expect(await writePromptsModal.getPromptCardCount()).toBe(2);
  });

  test('should allow typing in prompt textarea and criterion input', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    const card = writePromptsModal.getPromptCard(0);
    await card.fillPrompt('What is the PE ratio?');
    await card.fillCriterion(0, 'Q must provide the PE ratio');
    expect(await card.getPromptText()).toBe('What is the PE ratio?');
  });

  // ── Run Button State ──

  test('should show Run button as disabled when no prompt+criteria filled', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    expect(await writePromptsModal.isRunDisabled()).toBe(true);
  });

  test('should enable Run button when prompt and criterion are filled', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    const card = writePromptsModal.getPromptCard(0);
    await card.fillPrompt('What is the stock price?');
    await card.fillCriterion(0, 'Q must provide a price');
    expect(await writePromptsModal.isRunDisabled()).toBe(false);
  });

  // ── Parallel Workers ──

  test('should show parallel workers defaulting to 1', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    expect(await writePromptsModal.getParallelWorkers()).toBe('1');
  });

  test('should increase and decrease parallel workers', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    await writePromptsModal.increaseParallelWorkers();
    expect(await writePromptsModal.getParallelWorkers()).toBe('2');
    await writePromptsModal.decreaseParallelWorkers();
    expect(await writePromptsModal.getParallelWorkers()).toBe('1');
  });

  // ── Run Count ──

  test('should show run count defaulting to 1', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    expect(await writePromptsModal.getRunCount()).toBe('1');
  });

  test('should increase and decrease run count', async ({ writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    await writePromptsModal.increaseRunCount();
    expect(await writePromptsModal.getRunCount()).toBe('2');
    await writePromptsModal.decreaseRunCount();
    expect(await writePromptsModal.getRunCount()).toBe('1');
  });

  // ── Session Persistence ──

  test('should persist prompts in sessionStorage across modal close/reopen', async ({ landingPage, writePromptsModal }) => {
    await writePromptsModal.waitForVisible();
    const card = writePromptsModal.getPromptCard(0);
    await card.fillPrompt('Persisted prompt');
    await card.fillCriterion(0, 'Persisted criterion');

    // Close and reopen
    await writePromptsModal.closeViaButton();
    await writePromptsModal.waitForHidden();
    await landingPage.openWritePrompts();
    await writePromptsModal.waitForVisible();

    // Verify data persisted
    const restoredCard = writePromptsModal.getPromptCard(0);
    expect(await restoredCard.getPromptText()).toBe('Persisted prompt');
  });
});
