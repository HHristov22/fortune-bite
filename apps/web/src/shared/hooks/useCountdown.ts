import { useEffect, useState } from "react";

export function useCountdown(initial = 0) {
  const [seconds, restart] = useState(initial);
  useEffect(() => {
    if (seconds <= 0) return;
    const timer = setTimeout(() => restart(seconds - 1), 1000);
    return () => clearTimeout(timer);
  }, [seconds]);
  return [seconds, restart] as const;
}
