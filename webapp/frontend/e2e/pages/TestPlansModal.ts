import { type Page, type Locator } from '@playwright/test';

/**
 * Page Object Model for the Test Plans picker modal.
 */
export class TestPlansModal {
  readonly page: Page;
  readonly dialog: Locator;

  constructor(page: Page) {
    this.page = page;
    this.dialog = page.getByRole('dialog', { name: 'Test Plans picker' });
  }

  async isVisible(): Promise<boolean> {
    return this.dialog.isVisible();
  }

  async waitForVisible(): Promise<void> {
    await this.dialog.waitFor({ state: 'visible' });
  }

  async waitForHidden(): Promise<void> {
    await this.dialog.waitFor({ state: 'hidden' });
  }

  async close(): Promise<void> {
    await this.dialog.getByRole('button', { name: 'Close test plans picker' }).click();
  }

  async closeViaEscape(): Promise<void> {
    await this.page.keyboard.press('Escape');
  }

  // ── Loading State ──

  get loadingIndicator(): Locator {
    return this.dialog.getByText('Loading test plans...');
  }

  async isLoading(): Promise<boolean> {
    return this.loadingIndicator.isVisible();
  }

  // ── Category Tabs ──

  getCategoryTab(name: string): Locator {
    return this.dialog.getByRole('button', { name, exact: true });
  }

  async clickCategoryTab(name: string): Promise<void> {
    await this.getCategoryTab(name).click();
  }

  // ── Plan Cards ──

  get planCards(): Locator {
    // Use data-testid to uniquely identify plan cards (not category tabs)
    return this.dialog.locator('[data-testid^="plan-card-"]');
  }

  getPlanByName(name: string): Locator {
    return this.dialog.getByRole('button', { name: new RegExp(name) });
  }

  async clickPlan(name: string): Promise<void> {
    await this.getPlanByName(name).click();
  }

  async getPlanCount(): Promise<number> {
    return this.planCards.count();
  }
}
