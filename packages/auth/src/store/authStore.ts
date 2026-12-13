import { create } from "zustand";
import { hasTokens, tokenEvents } from "@focusdive/auth-token";

type AuthStore = {
  isAuthenticated: boolean;
  setAuthenticated: (value: boolean) => void;
  hydrate: () => Promise<void>;
};

export const useAuthStore = create<AuthStore>((set) => ({
  isAuthenticated: false,
  setAuthenticated: (value) => set({ isAuthenticated: value }),
  hydrate: async () => {
    const authenticated = await hasTokens();
    set({ isAuthenticated: authenticated });
  },
}));

// A failed refresh clears the tokens; drop the logged-in shell with them.
tokenEvents.on("session_expired", () => {
  useAuthStore.getState().setAuthenticated(false);
});
