import { create } from 'zustand';
import { setAccessToken } from '../api/client';
import type { UserRead } from '../types/api';

const ACTIVE_WS_KEY = 'taskflowx_active_workspace_id';

interface AuthState {
  user: UserRead | null;
  isAuthenticated: boolean;
  isInitializing: boolean;
  sessionExpired: boolean;
  activeWorkspaceId: string | null;
  activeRole: string | null;
  setSession: (user: UserRead, accessToken: string) => void;
  setInitializing: (value: boolean) => void;
  markSessionExpired: () => void;
  clearSession: () => void;
  setActiveWorkspace: (
    workspaceId: string | null,
    role?: string | null,
  ) => void;
  setActiveRole: (role: string | null) => void;
}

function readStoredWorkspaceId(): string | null {
  try {
    return typeof localStorage !== 'undefined'
      ? localStorage.getItem(ACTIVE_WS_KEY)
      : null;
  } catch {
    return null;
  }
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  isAuthenticated: false,
  isInitializing: true,
  sessionExpired: false,
  activeWorkspaceId: readStoredWorkspaceId(),
  activeRole: null,

  setSession: (user, accessToken) => {
    setAccessToken(accessToken);
    set({
      user,
      isAuthenticated: true,
      isInitializing: false,
      sessionExpired: false,
    });
  },

  setInitializing: (value) => set({ isInitializing: value }),

  markSessionExpired: () => {
    setAccessToken(null);
    set({
      user: null,
      isAuthenticated: false,
      isInitializing: false,
      sessionExpired: true,
      activeRole: null,
    });
  },

  clearSession: () => {
    setAccessToken(null);
    set({
      user: null,
      isAuthenticated: false,
      isInitializing: false,
      sessionExpired: false,
      activeRole: null,
    });
  },

  setActiveWorkspace: (workspaceId, role = null) => {
    try {
      if (typeof localStorage !== 'undefined') {
        if (workspaceId) localStorage.setItem(ACTIVE_WS_KEY, workspaceId);
        else localStorage.removeItem(ACTIVE_WS_KEY);
      }
    } catch {
      // ignore storage failure
    }
    set({ activeWorkspaceId: workspaceId, activeRole: role });
  },

  setActiveRole: (role) => set({ activeRole: role }),
}));
