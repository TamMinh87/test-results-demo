import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: 'playwright/tests',
  // No retries on purpose: a retry turns a flaky failure into a pass and the results DB never sees it.
  retries: 0,
  reporter: [
    ['list'],
    ['junit', { outputFile: 'results/playwright.xml' }],
    ['html', { outputFolder: 'reports/playwright', open: 'never' }],
  ],
  use: {
    baseURL: process.env.BASE_URL ?? 'http://localhost:8000',
    extraHTTPHeaders: { Accept: 'application/json' },
  },
});
