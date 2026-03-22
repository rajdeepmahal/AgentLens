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
    this.howItWorksButton = page.locator('button[title="How It Works"]');
    this.helpButton = page.locator('button[title="Help"]');
    this.themeToggle = page.locator('button[title="Light mode"], button[title="Dark mode"]');
    this.settingsButton = page.locator('button[title="Settings"]');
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
