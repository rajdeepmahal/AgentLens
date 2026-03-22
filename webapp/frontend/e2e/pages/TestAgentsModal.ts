import { type Page, type Locator } from '@playwright/test';
import { PromptCard } from './PromptCard';

/**
 * Page Object Model for the Test Agents modal (PromptComposerModal in 'build_agents' mode).
 */
export class TestAgentsModal {
  readonly page: Page;
  readonly dialog: Locator;

  constructor(page: Page) {
    this.page = page;
    this.dialog = page.getByRole('dialog', { name: 'Test Agents' });
  }

  async isVisible(): Promise<boolean> {
    return this.dialog.isVisible();
  }

  async waitForVisible(): Promise<void> {
    await this.dialog.waitFor({ state: 'visible' });
  }

  async close(): Promise<void> {
    await this.dialog.getByRole('button', { name: 'Close' }).click();
  }

  get addAgentButton(): Locator {
    return this.dialog.getByRole('button', { name: 'Add Prompt' });
  }

  async clickAddAgent(): Promise<void> {
    await this.addAgentButton.click();
  }

  getPromptCard(index: number): PromptCard {
    const cards = this.dialog.locator('.space-y-3 > div').filter({
      has: this.page.getByRole('textbox', { name: new RegExp(`Prompt ${index + 1} text`) }),
    });
    return new PromptCard(this.page, cards.first(), index);
  }
}
