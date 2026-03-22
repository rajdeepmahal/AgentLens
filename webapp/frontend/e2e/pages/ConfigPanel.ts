import { type Page, type Locator } from '@playwright/test';

/**
 * Page Object Model for the Configuration slide-over panel (ConfigSlideOver).
 */
export class ConfigPanel {
  readonly page: Page;
  readonly panel: Locator;
  readonly title: Locator;

  constructor(page: Page) {
    this.page = page;
    this.panel = page.locator('.fixed.top-0.right-0.h-full');
    this.title = page.getByRole('heading', { name: 'Configuration' });
  }

  async isOpen(): Promise<boolean> {
    const classes = await this.panel.getAttribute('class') ?? '';
    return classes.includes('translate-x-0') && !classes.includes('translate-x-full');
  }

  async close(): Promise<void> {
    // Click the X button in the panel header
    await this.panel.locator('button').first().click();
  }

  async closeViaBackdrop(): Promise<void> {
    // Click the backdrop overlay (sibling of the panel)
    await this.page.locator('.fixed.inset-0.bg-black\\/25').click({ force: true });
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

  /**
   * Check if a required field has an error state (red border).
   */
  async hasFieldError(fieldId: string): Promise<boolean> {
    const field = this.panel.locator(`#${fieldId}`);
    const classes = await field.getAttribute('class') ?? '';
    return classes.includes('input-error') || classes.includes('border-danger');
  }
}
