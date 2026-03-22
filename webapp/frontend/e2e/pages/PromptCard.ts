import { type Page, type Locator } from '@playwright/test';

/**
 * Page Object Model for a single inline prompt card (InlinePromptEditor).
 * Scoped to a container locator so multiple cards can coexist.
 */
export class PromptCard {
  readonly page: Page;
  readonly container: Locator;
  readonly index: number;

  constructor(page: Page, container: Locator, index: number) {
    this.page = page;
    this.container = container;
    this.index = index;
  }

  // ── Prompt Text ──

  get promptTextarea(): Locator {
    return this.container.getByRole('textbox', { name: new RegExp(`Prompt ${this.index + 1} text`) });
  }

  async fillPrompt(text: string): Promise<void> {
    await this.promptTextarea.fill(text);
  }

  async getPromptText(): Promise<string> {
    return this.promptTextarea.inputValue();
  }

  async isPromptLocked(): Promise<boolean> {
    const readonly = await this.promptTextarea.getAttribute('readonly');
    return readonly !== null;
  }

  // ── Expected Tool ──

  get expectedToolInput(): Locator {
    return this.container.getByRole('textbox', { name: new RegExp(`Expected tool for prompt ${this.index + 1}`) });
  }

  async fillExpectedTool(text: string): Promise<void> {
    await this.expectedToolInput.fill(text);
  }

  // ── Judge Criteria ──

  getCriterionInput(criterionIndex: number): Locator {
    return this.container.getByRole('textbox', { name: new RegExp(`Criterion ${criterionIndex + 1} for prompt ${this.index + 1}`) });
  }

  async fillCriterion(criterionIndex: number, text: string): Promise<void> {
    await this.getCriterionInput(criterionIndex).fill(text);
  }

  async getCriterionCount(): Promise<number> {
    return this.container.getByRole('textbox', { name: /^Criterion \d+ for prompt/ }).count();
  }

  async addCriterionViaButton(): Promise<void> {
    await this.container.getByRole('button', { name: 'Add Criterion' }).click();
  }

  // ── Remove Prompt ──

  get removeButton(): Locator {
    return this.container.getByRole('button', { name: new RegExp(`Remove prompt ${this.index + 1}`) });
  }

  async remove(): Promise<void> {
    await this.removeButton.click();
  }

  // ── Unscripted Toggle ──

  get unscriptedButton(): Locator {
    return this.container.getByRole('button', { name: /Unscripted/ });
  }

  async clickUnscripted(): Promise<void> {
    await this.unscriptedButton.click();
  }

  async isUnscriptedActive(): Promise<boolean> {
    const classes = await this.unscriptedButton.getAttribute('class') ?? '';
    return classes.includes('border-primary-300') || classes.includes('bg-primary-50');
  }

  // ── Max Turns ──

  get maxTurnsValue(): Locator {
    return this.container.locator('button[aria-label="Increase max turns"]').locator('..');
  }

  async isMaxTurnsVisible(): Promise<boolean> {
    return this.container.getByRole('button', { name: 'Increase max turns' }).isVisible();
  }

  async getMaxTurns(): Promise<string> {
    // The value is in a span between the Increase/Decrease buttons
    return this.container.getByRole('button', { name: 'Increase max turns' }).locator('..').locator('..').locator('span.text-xs.font-bold').innerText();
  }

  async increaseMaxTurns(): Promise<void> {
    await this.container.getByRole('button', { name: 'Increase max turns' }).click();
  }

  async decreaseMaxTurns(): Promise<void> {
    await this.container.getByRole('button', { name: 'Decrease max turns' }).click();
  }

  // ── AI Suggest ──

  get suggestButton(): Locator {
    return this.container.getByText('AI Suggest');
  }

  async isSuggestVisible(): Promise<boolean> {
    return this.suggestButton.isVisible();
  }

  // ── Agent Template ──

  get agentTemplateButton(): Locator {
    return this.container.getByRole('button', { name: 'Open agent template picker' });
  }
}
