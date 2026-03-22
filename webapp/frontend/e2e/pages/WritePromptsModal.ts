import { type Page, type Locator } from '@playwright/test';
import { PromptCard } from './PromptCard';

/**
 * Page Object Model for the Write Prompts modal (PromptComposerModal in 'inline' mode).
 */
export class WritePromptsModal {
  readonly page: Page;
  readonly dialog: Locator;

  constructor(page: Page) {
    this.page = page;
    this.dialog = page.getByRole('dialog', { name: 'Write Prompts' });
  }

  // ── Visibility ──

  async isVisible(): Promise<boolean> {
    return this.dialog.isVisible();
  }

  async waitForVisible(): Promise<void> {
    await this.dialog.waitFor({ state: 'visible' });
  }

  async waitForHidden(): Promise<void> {
    await this.dialog.waitFor({ state: 'hidden' });
  }

  // ── Close Actions ──

  async closeViaButton(): Promise<void> {
    await this.dialog.getByRole('button', { name: 'Close' }).click();
  }

  async closeViaEscape(): Promise<void> {
    await this.page.keyboard.press('Escape');
  }

  async closeViaBackdrop(): Promise<void> {
    // Click the backdrop (first child div of the portal container)
    const backdrop = this.page.locator('[role="dialog"] > div:first-child');
    await backdrop.click({ position: { x: 10, y: 10 } });
  }

  // ── Header Controls ──

  get title(): Locator {
    return this.dialog.locator('span').filter({ hasText: 'Write Prompts' }).first();
  }

  get runButton(): Locator {
    return this.dialog.getByRole('button', { name: /Run prompts|Test agents/ });
  }

  async isRunDisabled(): Promise<boolean> {
    return this.runButton.isDisabled();
  }

  async clickRun(): Promise<void> {
    await this.runButton.click();
  }

  // ── Evaluation Controls ──

  get judgeButton(): Locator {
    return this.dialog.getByRole('button', { name: /Judge/ });
  }

  get deepEvalButton(): Locator {
    return this.dialog.getByRole('button', { name: /Deep Eval/ });
  }

  async isDeepEvalDisabled(): Promise<boolean> {
    return this.deepEvalButton.isDisabled();
  }

  async clickDeepEval(): Promise<void> {
    await this.deepEvalButton.click();
  }

  // ── Parallel Workers ──

  async getParallelWorkers(): Promise<string> {
    const container = this.dialog.getByRole('button', { name: 'Increase parallel workers' }).locator('..').locator('..');
    return container.locator('span.text-xs.font-bold').innerText();
  }

  async increaseParallelWorkers(): Promise<void> {
    await this.dialog.getByRole('button', { name: 'Increase parallel workers' }).click();
  }

  async decreaseParallelWorkers(): Promise<void> {
    await this.dialog.getByRole('button', { name: 'Decrease parallel workers' }).click();
  }

  // ── Run Count ──

  async getRunCount(): Promise<string> {
    const container = this.dialog.getByRole('button', { name: 'Increase run count' }).locator('..').locator('..');
    return container.locator('span.text-xs.font-bold').innerText();
  }

  async increaseRunCount(): Promise<void> {
    await this.dialog.getByRole('button', { name: 'Increase run count' }).click();
  }

  async decreaseRunCount(): Promise<void> {
    await this.dialog.getByRole('button', { name: 'Decrease run count' }).click();
  }

  // ── Prompt Cards ──

  get addPromptButton(): Locator {
    return this.dialog.getByRole('button', { name: 'Add Prompt' });
  }

  async clickAddPrompt(): Promise<void> {
    await this.addPromptButton.click();
  }

  get promptCountLabel(): Locator {
    return this.dialog.getByText(/\d+\/100 prompts/);
  }

  async getPromptCardCount(): Promise<number> {
    return this.dialog.getByRole('textbox', { name: /Prompt \d+ text/ }).count();
  }

  getPromptCard(index: number): PromptCard {
    // Each prompt card is a container div — we scope by the prompt textarea's index
    const cards = this.dialog.locator('.space-y-3 > div').filter({
      has: this.page.getByRole('textbox', { name: new RegExp(`Prompt ${index + 1} text`) }),
    });
    return new PromptCard(this.page, cards.first(), index);
  }
}
