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
    return this.dialog.getByRole('button', { name: 'Add Agent' });
  }

  async clickAddAgent(): Promise<void> {
    await this.addAgentButton.click();
  }

  getPromptCard(index: number): PromptCard {
    return new PromptCard(this.page, this.dialog.getByTestId(`prompt-card-${index}`), index);
  }
}
