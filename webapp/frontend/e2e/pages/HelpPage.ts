import { type Page, type Locator } from '@playwright/test';

/**
 * Page Object Model for the Help page (/help).
 */
export class HelpPage {
  readonly page: Page;
  readonly heading: Locator;
  readonly backButton: Locator;

  constructor(page: Page) {
    this.page = page;
    this.heading = page.getByRole('heading', { name: 'Help' });
    // The back button is the first button inside the Help page header
    this.backButton = page.locator('main button').first();
  }

  async goto(): Promise<void> {
    await this.page.goto('/help');
    await this.page.waitForLoadState('networkidle');
  }

  async isVisible(): Promise<boolean> {
    return this.heading.isVisible();
  }

  async clickBack(): Promise<void> {
    await this.backButton.click();
  }

  // ── Sections ──

  getSection(title: string): Locator {
    return this.page.getByRole('heading', { name: title });
  }

  get gettingStartedSection(): Locator {
    return this.getSection('Getting Started');
  }

  get llmAsJudgeSection(): Locator {
    return this.getSection('What is LLM-as-a-Judge?');
  }

  get bestPracticesSection(): Locator {
    return this.getSection('Best Practices for Judge Criteria');
  }

  get knownLimitationsSection(): Locator {
    return this.getSection('Known Limitations');
  }

  get csvFormatSection(): Locator {
    return this.getSection('CSV File Format');
  }

  // ── Images ──

  get images(): Locator {
    return this.page.locator('img[src^="/help/"]');
  }

  async getImageCount(): Promise<number> {
    return this.images.count();
  }
}
