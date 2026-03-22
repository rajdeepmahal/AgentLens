import { type Page, type Locator } from '@playwright/test';

/**
 * Page Object Model for the main landing page (ChatPage).
 * Contains the action bar with Upload, Write Prompts, Test Agents, Test Plans, Send buttons.
 */
export class LandingPage {
  readonly page: Page;
  readonly dragDropZone: Locator;
  readonly downloadTemplateLink: Locator;
  readonly uploadButton: Locator;
  readonly writePromptsButton: Locator;
  readonly testAgentsButton: Locator;
  readonly testPlansButton: Locator;
  readonly sendButton: Locator;

  constructor(page: Page) {
    this.page = page;
    this.dragDropZone = page.getByText('Drag and drop your scenario file here');
    this.downloadTemplateLink = page.getByRole('link', { name: 'Download Template' });
    this.uploadButton = page.getByRole('button', { name: 'Upload Prompts' });
    this.writePromptsButton = page.getByRole('button', { name: 'Write Prompts' });
    this.testAgentsButton = page.getByRole('button', { name: 'Test Agents' });
    this.testPlansButton = page.getByRole('button', { name: 'Test Plans' });
    this.sendButton = page.getByRole('button', { name: 'Send' });
  }

  async goto(): Promise<void> {
    await this.page.goto('/');
    await this.page.waitForLoadState('networkidle');
  }

  async isSendDisabled(): Promise<boolean> {
    return this.sendButton.isDisabled();
  }

  async openWritePrompts(): Promise<void> {
    await this.writePromptsButton.click();
  }

  async openTestAgents(): Promise<void> {
    await this.testAgentsButton.click();
  }

  async openTestPlans(): Promise<void> {
    await this.testPlansButton.click();
  }
}
