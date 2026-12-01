import { expect, test } from '@playwright/test';
import path from 'node:path';

const SHOTS_DIR = path.resolve(process.cwd(), '..', 'docs', 'screenshots');

test('complete browser-based diamond ETL workflow & monitoring tour', async ({
  page,
}) => {
  const suffix = Date.now().toString(36);
  const email = `e2e-${suffix}@taskflowx.local`;
  const username = `e2e_${suffix}`;
  const password = 'E2eStrongPassword123!';

  // 1. Login page screenshot
  await page.goto('/login');
  await expect(page.getByText('Sign in to your workspace')).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'login_page.png'),
    fullPage: true,
  });

  // 2. Register new user (becomes owner of new workspace)
  await page.getByRole('link', { name: 'Create an account' }).click();
  await expect(
    page.getByRole('button', { name: 'Create account' }),
  ).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'register_page.png'),
    fullPage: true,
  });
  await page.getByLabel('Full name').fill('Phase 09 E2E User');
  await page.getByLabel('Username').fill(username);
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Create account' }).click();

  await expect(page).toHaveURL(/\/overview/);

  // 3. Create Workspace via topbar '+' button
  await page.getByRole('button', { name: 'Create workspace' }).click();
  await page
    .getByPlaceholder('Production Analytics')
    .fill(`E2E Workspace ${suffix}`);
  await page.getByRole('button', { name: 'Create', exact: true }).click();
  await expect(
    page.getByText(`E2E Workspace ${suffix} Overview`),
  ).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'main_dashboard.png'),
    fullPage: true,
  });

  // 4. Open Visual Workflow Builder and add 5 ETL nodes
  await page.getByRole('link', { name: 'Workflow Builder' }).click();
  await expect(page.getByLabel('Workflow DAG Canvas')).toBeVisible();

  await page.getByLabel('Workflow name').fill(`E2E Diamond ETL ${suffix}`);
  for (const taskType of [
    'demo.generate_records',
    'demo.validate_records',
    'demo.transform_records',
    'demo.aggregate_store',
    'demo.generate_report',
  ]) {
    await page.getByRole('button', { name: `Add ${taskType}` }).click();
  }

  await page.locator('.react-flow__controls-fitview').click();

  // Connect diamond DAG edges by dragging source handle -> target handle
  const connectNodes = async (srcId: string, dstId: string) => {
    const srcHandle = page.locator(
      `.react-flow__node[data-id="${srcId}"] .react-flow__handle-right`,
    );
    const dstHandle = page.locator(
      `.react-flow__node[data-id="${dstId}"] .react-flow__handle-left`,
    );
    const srcBox = await srcHandle.boundingBox();
    const dstBox = await dstHandle.boundingBox();
    if (!srcBox || !dstBox)
      throw new Error(`Missing handle box for ${srcId} -> ${dstId}`);
    await page.mouse.move(
      srcBox.x + srcBox.width / 2,
      srcBox.y + srcBox.height / 2,
    );
    await page.mouse.down();
    await page.mouse.move(
      dstBox.x + dstBox.width / 2,
      dstBox.y + dstBox.height / 2,
      { steps: 10 },
    );
    await page.mouse.up();
  };

  await connectNodes('generate_records', 'validate_records');
  await connectNodes('generate_records', 'transform_records');
  await connectNodes('validate_records', 'aggregate_store');
  await connectNodes('transform_records', 'aggregate_store');
  await connectNodes('aggregate_store', 'generate_report');

  await page.getByRole('button', { name: 'Auto Layout' }).click();
  await expect(page.getByText('Unsaved changes')).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'workflow_builder.png'),
    fullPage: true,
  });
  await page.locator('.react-flow__node[data-id="generate_records"]').click();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'task_config_panel.png'),
    fullPage: true,
  });

  // 5. Save draft, Publish, and Run
  await page.getByRole('button', { name: 'Save Draft' }).click();
  await expect(page).toHaveURL(/\/builder\/[0-9a-f-]+/);
  await expect(page.getByText('DAG valid')).toBeVisible();
  await Promise.all([
    page.waitForResponse((r) => r.url().includes('/publish') && r.ok()),
    page.getByRole('button', { name: 'Publish' }).click(),
  ]);
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'published_workflow.png'),
    fullPage: true,
  });

  await page.getByRole('button', { name: 'Run', exact: true }).click();
  await expect(page).toHaveURL(/\/runs\/[0-9a-f-]+/);

  // 6. Wait for live completion & capture execution views
  await expect(page.getByLabel('Status: Succeeded').first()).toBeVisible({
    timeout: 60_000,
  });
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'live_execution_dag.png'),
    fullPage: true,
  });
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'completed_workflow.png'),
    fullPage: true,
  });
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'task_attempt_details.png'),
    fullPage: true,
  });

  await page.getByRole('button', { name: /Timeline/ }).click();
  await expect(
    page.getByText('Execution Timeline (Actual Timestamps)'),
  ).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'execution_timeline.png'),
    fullPage: true,
  });

  await page.getByRole('button', { name: /Live Logs/ }).click();
  await expect(page.getByRole('log')).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'live_log_viewer.png'),
    fullPage: true,
  });

  // 7. Workflows page
  await page.getByRole('link', { name: 'Workflows' }).click();
  await expect(page.getByText(`E2E Diamond ETL ${suffix}`)).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'workflow_list.png'),
    fullPage: true,
  });

  // 8. Schedules page + create cron schedule
  await page.getByRole('link', { name: 'Schedules' }).click();
  await page.getByRole('button', { name: 'New Schedule' }).click();
  await page.getByRole('button', { name: 'Create Schedule' }).click();
  await expect(page.getByRole('dialog')).toBeHidden();
  await expect(page.getByText('Every 15 minutes')).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'schedule_management.png'),
    fullPage: true,
  });

  // 9. Workers, Queues, Analytics, Team, Dark/Light mode
  await page.getByRole('link', { name: 'Workers' }).click();
  await expect(page.getByText('Distributed Worker Fleet')).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'worker_monitoring.png'),
    fullPage: true,
  });

  await page.getByRole('link', { name: 'Message Queues' }).click();
  await expect(page.getByText('Queued Tasks by Priority')).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'queue_monitoring.png'),
    fullPage: true,
  });

  await page.getByRole('link', { name: 'Analytics' }).click();
  await expect(page.getByText('Workflow Analytics')).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'analytics.png'),
    fullPage: true,
  });

  await page.getByRole('link', { name: 'Team Management' }).click();
  await expect(page.getByText(`@${username}`)).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'team_management.png'),
    fullPage: true,
  });

  await page.getByRole('link', { name: 'Audit Logs' }).click();
  await expect(page.getByRole('heading', { name: 'Audit Logs' })).toBeVisible();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'audit_logs.png'),
    fullPage: true,
  });

  await page.getByRole('button', { name: 'Notifications' }).click();
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'notifications.png'),
    fullPage: true,
  });
  await page.getByRole('button', { name: 'Notifications' }).click();

  await page.screenshot({
    path: path.join(SHOTS_DIR, 'dark_mode.png'),
    fullPage: true,
  });

  await page.getByRole('button', { name: 'Switch to light mode' }).click();
  await expect(page.locator('html')).toHaveClass(/light/);
  await page.screenshot({
    path: path.join(SHOTS_DIR, 'light_mode.png'),
    fullPage: true,
  });
});
