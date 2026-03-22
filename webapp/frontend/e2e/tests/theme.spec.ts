import { test, expect } from '../fixtures/base.fixture';

test.describe('Theme Toggle', () => {
  test('should toggle between dark and light mode', async ({ header }) => {
    const wasDark = await header.isDarkMode();
    await header.clickThemeToggle();
    const isNowDark = await header.isDarkMode();
    expect(wasDark).not.toBe(isNowDark);
  });

  test('should toggle back to original mode on second click', async ({ header }) => {
    const original = await header.isDarkMode();
    await header.clickThemeToggle();
    await header.clickThemeToggle();
    const restored = await header.isDarkMode();
    expect(restored).toBe(original);
  });

  test('should persist theme across page reload', async ({ header, page }) => {
    // Toggle once
    await header.clickThemeToggle();
    const afterToggle = await header.isDarkMode();

    // Reload
    await page.reload();
    await page.waitForLoadState('networkidle');

    const afterReload = await header.isDarkMode();
    expect(afterReload).toBe(afterToggle);
  });
});
