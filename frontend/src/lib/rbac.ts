export type Permission =
  | 'workspace:read'
  | 'workspace:update'
  | 'workspace:delete'
  | 'members:read'
  | 'members:manage'
  | 'workflows:read'
  | 'workflows:write'
  | 'workflows:publish'
  | 'workflows:delete'
  | 'runs:read'
  | 'runs:create'
  | 'runs:cancel'
  | 'schedules:read'
  | 'schedules:manage'
  | 'logs:read'
  | 'audit:read';

const ALL_PERMISSIONS: Permission[] = [
  'workspace:read',
  'workspace:update',
  'workspace:delete',
  'members:read',
  'members:manage',
  'workflows:read',
  'workflows:write',
  'workflows:publish',
  'workflows:delete',
  'runs:read',
  'runs:create',
  'runs:cancel',
  'schedules:read',
  'schedules:manage',
  'logs:read',
  'audit:read',
];

const ROLE_PERMISSIONS: Record<string, ReadonlySet<Permission>> = {
  owner: new Set(ALL_PERMISSIONS),
  admin: new Set(ALL_PERMISSIONS.filter((p) => p !== 'workspace:delete')),
  developer: new Set<Permission>([
    'workspace:read',
    'members:read',
    'workflows:read',
    'workflows:write',
    'workflows:publish',
    'runs:read',
    'runs:create',
    'runs:cancel',
    'schedules:read',
    'schedules:manage',
    'logs:read',
  ]),
  operator: new Set<Permission>([
    'workspace:read',
    'members:read',
    'workflows:read',
    'runs:read',
    'runs:create',
    'runs:cancel',
    'schedules:read',
    'schedules:manage',
    'logs:read',
  ]),
  viewer: new Set<Permission>([
    'workspace:read',
    'members:read',
    'workflows:read',
    'runs:read',
    'schedules:read',
    'logs:read',
  ]),
};

export function hasPermission(
  roleName: string | null | undefined,
  permission: Permission,
): boolean {
  if (!roleName) return false;
  const set = ROLE_PERMISSIONS[roleName.toLowerCase()];
  return set ? set.has(permission) : false;
}

export function isAdminRole(roleName: string | null | undefined): boolean {
  const r = roleName?.toLowerCase();
  return r === 'owner' || r === 'admin';
}
