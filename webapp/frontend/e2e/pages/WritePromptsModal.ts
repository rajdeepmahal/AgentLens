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
    // Matches PromptComposerModal's aria-label which is the title:
    // "Write Prompts", "Test Plans" (exact, not "Test Plans picker"), or "Test Agents"
    this.dialog = page.getByRole('dialog', { name: /^Write Prompts$|^Test Plans$|^Test Agents$/ });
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
    await this.page.getByTestId('modal-backdrop').click({ position: { x: 10, y: 10 } });
  }

  // ── Header Controls ──

  get title(): Locator {
    return this.dialog.locator('span').filter({ hasText: 'Write Prompts' }).first();
  }

  get runButton(): Locator {
    return this.dialog.getByRole('button', { name: /^Run$|Run prompts|Test agents/ });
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
    return this.dialog.getByTestId('parallel-workers-value').innerText();
  }

  async increaseParallelWorkers(): Promise<void> {
    await this.dialog.getByRole('button', { name: 'Increase parallel workers' }).click();
  }

  async decreaseParallelWorkers(): Promise<void> {
    await this.dialog.getByRole('button', { name: 'Decrease parallel workers' }).click();
  }

  // ── Run Count ──

  async getRunCount(): Promise<string> {
    return this.dialog.getByTestId('run-count-value').innerText();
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
    return new PromptCard(this.page, this.dialog.getByTestId(`prompt-card-${index}`), index);
  }
}
