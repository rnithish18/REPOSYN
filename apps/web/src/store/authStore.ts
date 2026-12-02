import { create } from "zustand";
import { createJSONStorage, persist, type StateStorage } from "zustand/middleware";
import type { User } from "../types/api";

const memoryMap = new Map<string, string>();
const memoryStorage: StateStorage = {
  getItem: (name) => memoryMap.get(name) ?? null,
  setItem: (name, value) => {
    memoryMap.set(name, value);
  },
  removeItem: (name) => {
    memoryMap.delete(name);
  },
};

function resolveSafeStorage(): StateStorage {
  try {
    if (
      typeof window !== "undefined" &&
      window.localStorage &&
      typeof window.localStorage.getItem === "function" &&
      typeof window.localStorage.setItem === "function"
    ) {
      return window.localStorage;
    }
  } catch {
    // Fall back to in-memory storage when Web Storage is restricted
  }
  return memoryStorage;
}

interface AuthState {
  token: string | null;
  user: User | null;
  selectedRepoId: string | null;
  activeJobId: string | null;
  setSession: (token: string, user: User) => void;
  setUser: (user: User) => void;
  setSelectedRepoId: (repoId: string | null) => void;
  setActiveJobId: (jobId: string | null) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token: null,
      user: null,
      selectedRepoId: null,
      activeJobId: null,
      setSession: (token, user) => set({ token, user }),
      setUser: (user) => set({ user }),
      setSelectedRepoId: (selectedRepoId) => set({ selectedRepoId }),
      setActiveJobId: (activeJobId) => set({ activeJobId }),
      logout: () =>
        set({
          token: null,
          user: null,
          selectedRepoId: null,
          activeJobId: null,
        }),
    }),
    {
      name: "reposyn_auth",
      storage: createJSONStorage(resolveSafeStorage),
      partialize: (state) => ({
        token: state.token,
        user: state.user,
        selectedRepoId: state.selectedRepoId,
        activeJobId: state.activeJobId,
      }),
    }
  )
);
