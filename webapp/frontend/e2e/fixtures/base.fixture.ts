import { test as base } from '@playwright/test';
import { HeaderComponent } from '../pages/HeaderComponent';
import { LandingPage } from '../pages/LandingPage';
import { WritePromptsModal } from '../pages/WritePromptsModal';
import { TestAgentsModal } from '../pages/TestAgentsModal';
import { TestPlansModal } from '../pages/TestPlansModal';
import { ConfigPanel } from '../pages/ConfigPanel';
import { HelpPage } from '../pages/HelpPage';

/**
 * Custom test fixture that provides all Page Object Models.
 * Clears sessionStorage before each test to prevent cross-test bleed.
 */
type AppFixtures = {
  header: HeaderComponent;
  landingPage: LandingPage;
  writePromptsModal: WritePromptsModal;
  testAgentsModal: TestAgentsModal;
  testPlansModal: TestPlansModal;
  configPanel: ConfigPanel;
  helpPage: HelpPage;
};

export const test = base.extend<AppFixtures>({
  header: async ({ page }, use) => {
    // Navigate to landing if not already there
    if (page.url() === 'about:blank') {
      await page.goto('/');
      await page.waitForLoadState('networkidle');
      await page.waitForTimeout(500);
    }
    await use(new HeaderComponent(page));
  },

  landingPage: async ({ page }, use) => {
    // Clear storage before each test
    await page.addInitScript(() => {
      sessionStorage.clear();
    });
    const landing = new LandingPage(page);
    await landing.goto();

    // Wait for app to settle
    await page.waitForTimeout(500);

    await use(landing);
  },

  writePromptsModal: async ({ page }, use) => {
    await use(new WritePromptsModal(page));
  },

  testAgentsModal: async ({ page }, use) => {
    await use(new TestAgentsModal(page));
  },

  testPlansModal: async ({ page }, use) => {
    await use(new TestPlansModal(page));
  },

  configPanel: async ({ page }, use) => {
    await use(new ConfigPanel(page));
  },

  helpPage: async ({ page }, use) => {
    await use(new HelpPage(page));
  },
});

export { expect } from '@playwright/test';
