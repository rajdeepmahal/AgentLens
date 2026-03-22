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
    await use(new HeaderComponent(page));
  },

  landingPage: async ({ page }, use) => {
    // Clear storage before each test
    await page.addInitScript(() => {
      sessionStorage.clear();
    });
    const landing = new LandingPage(page);
    await landing.goto();

    // Close config panel if it auto-opens on first load
    // The panel slides in from the right — wait briefly for animation
    await page.waitForTimeout(600);
    const panel = page.locator('.fixed.top-0.right-0.h-full');
    const panelClasses = await panel.getAttribute('class').catch(() => '');
    if (panelClasses && panelClasses.includes('translate-x-0') && !panelClasses.includes('translate-x-full')) {
      // Panel is open — click its X button to close
      await panel.locator('button').first().click();
      await page.waitForTimeout(400);
    }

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
