import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { IDLE_TIMEOUT_MS, IDLE_WARNING_MS, useIdleLogout } from "../auth/useIdleLogout";

describe("useIdleLogout", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("does nothing while disabled", () => {
    const onLogout = vi.fn();
    renderHook(() => useIdleLogout(false, onLogout));

    act(() => {
      vi.advanceTimersByTime(IDLE_TIMEOUT_MS + IDLE_WARNING_MS);
    });

    expect(onLogout).not.toHaveBeenCalled();
  });

  it("shows a warning before the timeout fires, then logs out if ignored", () => {
    const onLogout = vi.fn();
    const { result } = renderHook(() => useIdleLogout(true, onLogout));

    act(() => {
      vi.advanceTimersByTime(IDLE_TIMEOUT_MS - IDLE_WARNING_MS);
    });
    expect(result.current.showWarning).toBe(true);
    expect(onLogout).not.toHaveBeenCalled();

    act(() => {
      vi.advanceTimersByTime(IDLE_WARNING_MS);
    });
    expect(onLogout).toHaveBeenCalledTimes(1);
  });

  it("counts down the remaining seconds while warning is shown", () => {
    const onLogout = vi.fn();
    const { result } = renderHook(() => useIdleLogout(true, onLogout));

    act(() => {
      vi.advanceTimersByTime(IDLE_TIMEOUT_MS - IDLE_WARNING_MS);
    });
    expect(result.current.secondsRemaining).toBe(IDLE_WARNING_MS / 1000);

    act(() => {
      vi.advanceTimersByTime(5000);
    });
    expect(result.current.secondsRemaining).toBe(IDLE_WARNING_MS / 1000 - 5);
  });

  it("activity resets the timer and cancels an in-progress warning", () => {
    const onLogout = vi.fn();
    const { result } = renderHook(() => useIdleLogout(true, onLogout));

    act(() => {
      vi.advanceTimersByTime(IDLE_TIMEOUT_MS - IDLE_WARNING_MS);
    });
    expect(result.current.showWarning).toBe(true);

    act(() => {
      window.dispatchEvent(new Event("mousemove"));
    });
    expect(result.current.showWarning).toBe(false);

    act(() => {
      vi.advanceTimersByTime(IDLE_WARNING_MS);
    });
    expect(onLogout).not.toHaveBeenCalled();
  });

  it("stayLoggedIn dismisses the warning and restarts the timer", () => {
    const onLogout = vi.fn();
    const { result } = renderHook(() => useIdleLogout(true, onLogout));

    act(() => {
      vi.advanceTimersByTime(IDLE_TIMEOUT_MS - IDLE_WARNING_MS);
    });
    expect(result.current.showWarning).toBe(true);

    act(() => {
      result.current.stayLoggedIn();
    });
    expect(result.current.showWarning).toBe(false);

    act(() => {
      vi.advanceTimersByTime(IDLE_TIMEOUT_MS - IDLE_WARNING_MS - 1);
    });
    expect(result.current.showWarning).toBe(false);
  });
});
