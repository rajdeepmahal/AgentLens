import { type Page, type Locator } from '@playwright/test';

/**
 * Page Object Model for the Configuration slide-over panel (ConfigSlideOver).
 */
export class ConfigPanel {
  readonly page: Page;
  readonly panel: Locator;
  readonly backdrop: Locator;
  readonly closeButton: Locator;
  readonly title: Locator;

  constructor(page: Page) {
    this.page = page;
    this.panel = page.getByTestId('config-panel');
    this.backdrop = page.getByTestId('config-backdrop');
    this.closeButton = page.getByTestId('config-close');
    this.title = page.getByRole('heading', { name: 'Configuration' });
  }

  async isOpen(): Promise<boolean> {
    const openAttr = await this.panel.getAttribute('data-open');
    return openAttr === 'true';
  }

  async waitForOpen(): Promise<void> {
    await this.panel.waitFor({ state: 'visible' });
    // Wait for the slide-in animation to reach open state
    await this.page.waitForFunction(
      () => document.querySelector('[data-testid="config-panel"]')?.getAttribute('data-open') === 'true',
    );
  }

  async waitForClosed(): Promise<void> {
    await this.page.waitForFunction(
      () => document.querySelector('[data-testid="config-panel"]')?.getAttribute('data-open') === 'false',
    );
  }

  async close(): Promise<void> {
    await this.closeButton.click();
  }

  async closeViaBackdrop(): Promise<void> {
    await this.backdrop.click({ force: true });
  }

  async closeViaEscape(): Promise<void> {
    await this.page.keyboard.press('Escape');
  }

  // ── Form Fields ──

  get environmentSelect(): Locator {
    return this.panel.getByRole('combobox').first();
  }

  get emailInput(): Locator {
    return this.panel.getByPlaceholder('user@company.com');
  }

  get passwordInput(): Locator {
    return this.panel.locator('input[type="password"]').first();
  }

  get organizationIdInput(): Locator {
    return this.panel.locator('#config-organization_id');
  }

  get userIdInput(): Locator {
    return this.panel.locator('#config-user_id_q4');
  }

  get llmApiKeyInput(): Locator {
    return this.panel.getByPlaceholder('sk-...');
  }
}
