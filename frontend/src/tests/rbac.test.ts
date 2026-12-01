import { describe, expect, it } from 'vitest';
import { describeCron, isValidCronSyntax } from '../lib/cron';
import { hasPermission, isAdminRole } from '../lib/rbac';

describe('RBAC permission matrix', () => {
  it('enforces role boundaries for owner, admin, developer, operator, and viewer', () => {
    expect(hasPermission('owner', 'workspace:delete')).toBe(true);
    expect(hasPermission('admin', 'workspace:delete')).toBe(false);
    expect(hasPermission('admin', 'audit:read')).toBe(true);
    expect(hasPermission('developer', 'workflows:publish')).toBe(true);
    expect(hasPermission('developer', 'members:manage')).toBe(false);
    expect(hasPermission('operator', 'runs:create')).toBe(true);
    expect(hasPermission('operator', 'workflows:write')).toBe(false);
    expect(hasPermission('viewer', 'runs:read')).toBe(true);
    expect(hasPermission('viewer', 'runs:create')).toBe(false);
    expect(isAdminRole('admin')).toBe(true);
    expect(isAdminRole('developer')).toBe(false);
  });
});

describe('Cron helper', () => {
  it('describes and validates standard 5-field cron expressions', () => {
    expect(isValidCronSyntax('*/15 * * * *')).toBe(true);
    expect(isValidCronSyntax('invalid cron')).toBe(false);
    expect(describeCron('*/15 * * * *')).toBe('Every 15 minutes');
    expect(describeCron('0 9 * * 1-5')).toBe('Weekdays (Mon–Fri) at 09:00');
  });
});
