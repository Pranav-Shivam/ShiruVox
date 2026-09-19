import { useCallback, useEffect, useRef, useState } from "react";

export const IDLE_TIMEOUT_MS = 120 * 60 * 1000;
export const IDLE_WARNING_MS = 60 * 1000;

const ACTIVITY_EVENTS = ["mousemove", "keydown", "click", "scroll"] as const;

export function useIdleLogout(enabled: boolean, onLogout: () => void) {
  const [showWarning, setShowWarning] = useState(false);
  const [secondsRemaining, setSecondsRemaining] = useState(IDLE_WARNING_MS / 1000);

  const warnTimeout = useRef<ReturnType<typeof setTimeout>>(undefined);
  const logoutTimeout = useRef<ReturnType<typeof setTimeout>>(undefined);
  const countdownInterval = useRef<ReturnType<typeof setInterval>>(undefined);

  const clearTimers = useCallback(() => {
    clearTimeout(warnTimeout.current);
    clearTimeout(logoutTimeout.current);
    clearInterval(countdownInterval.current);
  }, []);

  const reset = useCallback(() => {
    clearTimers();
    setShowWarning(false);
    setSecondsRemaining(IDLE_WARNING_MS / 1000);
    if (!enabled) return;

    warnTimeout.current = setTimeout(() => {
      setShowWarning(true);
      countdownInterval.current = setInterval(() => {
        setSecondsRemaining((s) => Math.max(0, s - 1));
      }, 1000);
    }, IDLE_TIMEOUT_MS - IDLE_WARNING_MS);

    logoutTimeout.current = setTimeout(onLogout, IDLE_TIMEOUT_MS);
  }, [enabled, clearTimers, onLogout]);

  useEffect(() => {
    reset();
    if (!enabled) return undefined;

    ACTIVITY_EVENTS.forEach((event) => window.addEventListener(event, reset));
    return () => {
      ACTIVITY_EVENTS.forEach((event) => window.removeEventListener(event, reset));
      clearTimers();
    };
  }, [enabled, reset, clearTimers]);

  return { showWarning, secondsRemaining, stayLoggedIn: reset };
}
