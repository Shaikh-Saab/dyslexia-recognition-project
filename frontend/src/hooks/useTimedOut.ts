import { useEffect, useState } from "react";

// True once `active` has stayed true continuously for `ms` -- resets the
// instant `active` goes false. Used to turn an indefinite loading spinner
// into an escapable error state after a genuine hang, rather than a normal
// wait the user has no way out of.
export function useTimedOut(active: boolean, ms: number): boolean {
  const [timedOut, setTimedOut] = useState(false);

  useEffect(() => {
    if (!active) {
      setTimedOut(false);
      return;
    }
    const timer = setTimeout(() => setTimedOut(true), ms);
    return () => clearTimeout(timer);
  }, [active, ms]);

  return timedOut;
}
