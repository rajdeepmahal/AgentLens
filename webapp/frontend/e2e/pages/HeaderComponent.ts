import { type Page, type Locator } from '@playwright/test';

/**
 * Page Object Model for the app header bar.
 * Present on every page — logo, How It Works, Help, theme toggle, Settings.
 */
export class HeaderComponent {
  readonly page: Page;
  readonly logo: Locator;
  readonly howItWorksButton: Locator;
  readonly helpButton: Locator;
  readonly themeToggle: Locator;
  readonly settingsButton: Locator;

  constructor(page: Page) {
    this.page = page;
    this.logo = page.locator('header').getByText('AgentLens');
    this.howItWorksButton = page.getByRole('button', { name: 'How It Works' });
    this.helpButton = page.getByRole('button', { name: 'Help' });
    this.themeToggle = page.getByRole('button', { name: /Light Mode|Dark Mode/ });
    this.settingsButton = page.getByRole('button', { name: 'Settings' });
  }

  async clickHowItWorks(): Promise<void> {
    await this.howItWorksButton.click();
  }

  async clickHelp(): Promise<void> {
    await this.helpButton.click();
  }

  async clickThemeToggle(): Promise<void> {
    await this.themeToggle.click();
  }

  async isDarkMode(): Promise<boolean> {
    return this.page.locator('html').evaluate(el => el.classList.contains('dark'));
  }

  async clickSettings(): Promise<void> {
    await this.settingsButton.click();
  }
}
