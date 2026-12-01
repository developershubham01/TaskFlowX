import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const REPORT_PATH = path.resolve(
  process.cwd(),
  '..',
  'reports',
  'accessibility',
  'axe_report.json',
);

test('accessibility audit across core TaskFlowX routes (axe-core)', async ({
  page,
}) => {
  const results: Array<{
    route: string;
    violations: number;
    seriousOrCritical: Array<{
      id: string;
      impact: string | null | undefined;
      description: string;
    }>;
  }> = [];

  await page.goto('/login');
  await expect(page.getByText('Sign in to your workspace')).toBeVisible();

  const loginAxe = await new AxeBuilder({ page }).analyze();
  results.push({
    route: '/login',
    violations: loginAxe.violations.length,
    seriousOrCritical: loginAxe.violations
      .filter((v) => v.impact === 'serious' || v.impact === 'critical')
      .map((v) => ({ id: v.id, impact: v.impact, description: v.description })),
  });

  await page.getByLabel('Email').fill('admin@taskflowx.local');
  await page
    .getByLabel('Password', { exact: true })
    .fill('TaskFlowX-Dev-Only-ChangeMe!');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page).toHaveURL(/\/overview/);

  for (const route of ['/overview', '/workflows', '/analytics', '/schedules']) {
    await page.goto(route);
    await page.waitForLoadState('domcontentloaded');
    await page.waitForTimeout(800);
    const axe = await new AxeBuilder({ page }).analyze();
    results.push({
      route,
      violations: axe.violations.length,
      seriousOrCritical: axe.violations
        .filter((v) => v.impact === 'serious' || v.impact === 'critical')
        .map((v) => ({
          id: v.id,
          impact: v.impact,
          description: v.description,
        })),
    });
  }

  fs.mkdirSync(path.dirname(REPORT_PATH), { recursive: true });
  fs.writeFileSync(REPORT_PATH, JSON.stringify(results, null, 2));

  for (const r of results) {
    expect(
      r.seriousOrCritical,
      `Serious/critical a11y issues on ${r.route}`,
    ).toEqual([]);
  }
});
