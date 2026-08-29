import { createContext, useContext, useState, type ReactNode } from "react";

const STORAGE_KEY = "eras.motionEnabled";

function readStored(): boolean {
  if (typeof window === "undefined") return true;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    return raw === null ? true : raw === "true";
  } catch {
    return true;
  }
}

interface MotionPreferenceContextValue {
  motionEnabled: boolean;
  setMotionEnabled: (enabled: boolean) => void;
}

const MotionPreferenceContext = createContext<MotionPreferenceContextValue | null>(null);

// Independent of the OS-level prefers-reduced-motion media query
// (usePrefersReducedMotion) -- this is the Settings page's own on/off
// toggle for the ambient backdrop (Phase 7/Phase 6). A visitor whose OS has
// NOT requested reduced motion can still turn this off; HeroBackdrop
// combines both signals itself rather than one overriding the other.
export function MotionPreferenceProvider({ children }: { children: ReactNode }) {
  const [motionEnabled, setMotionEnabledState] = useState<boolean>(readStored);

  const setMotionEnabled = (enabled: boolean) => {
    setMotionEnabledState(enabled);
    try {
      window.localStorage.setItem(STORAGE_KEY, String(enabled));
    } catch {
      // Storage can throw under a blocked/private-browsing context -- the
      // preference just won't survive a reload there.
    }
  };

  return (
    <MotionPreferenceContext.Provider value={{ motionEnabled, setMotionEnabled }}>
      {children}
    </MotionPreferenceContext.Provider>
  );
}

export function useMotionPreference(): MotionPreferenceContextValue {
  const ctx = useContext(MotionPreferenceContext);
  if (!ctx) throw new Error("useMotionPreference must be used within a MotionPreferenceProvider");
  return ctx;
}
