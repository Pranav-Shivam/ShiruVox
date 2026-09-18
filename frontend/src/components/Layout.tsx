import { useCallback, type ReactNode } from "react";
import { NavLink, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { useIdleLogout } from "../auth/useIdleLogout";
import { LlmProviderPicker } from "../llm/LlmProviderPicker";
import { useLlmSession } from "../llm/LlmSessionContext";
import { IdleLogoutModal } from "./IdleLogoutModal";
import { ThemeToggle } from "./ThemeToggle";
import { useToast } from "./ToastContext";

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `block rounded-md px-3 py-2 text-sm font-medium transition-colors ${
    isActive ? "bg-accent text-accent-ink" : "text-ink-dim hover:bg-surface-2"
  }`;

export function Layout({ children }: { children: ReactNode }) {
  const { logout } = useAuth();
  const { clearSession } = useLlmSession();
  const navigate = useNavigate();
  const { showToast } = useToast();

  const handleLogout = useCallback(() => {
    clearSession();
    logout();
    navigate("/login", { replace: true });
  }, [clearSession, logout, navigate]);

  const handleIdleLogout = useCallback(() => {
    handleLogout();
    showToast("Logged out due to inactivity.", "warn");
  }, [handleLogout, showToast]);

  const { showWarning, secondsRemaining, stayLoggedIn } = useIdleLogout(true, handleIdleLogout);

  return (
    <div className="flex min-h-screen bg-bg">
      {showWarning && (
        <IdleLogoutModal secondsRemaining={secondsRemaining} onStayLoggedIn={stayLoggedIn} />
      )}
      <aside className="flex w-56 flex-shrink-0 flex-col border-r border-line bg-surface p-4">
        <h1 className="px-3 text-lg font-semibold text-ink">ShiruVox</h1>
        <nav className="mt-6 flex-1 space-y-1">
          <NavLink to="/sources" className={navLinkClass}>
            Sources
          </NavLink>
          <NavLink to="/search" className={navLinkClass}>
            Search
          </NavLink>
          <NavLink to="/audio" className={navLinkClass}>
            Audio
          </NavLink>
          <NavLink to="/videocall" className={navLinkClass}>
            Video Call
          </NavLink>
          <NavLink to="/pr-review" className={navLinkClass}>
            PR Review
          </NavLink>
        </nav>
        <div className="mt-4 flex flex-col gap-2 px-1">
          <LlmProviderPicker />
          <ThemeToggle />
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="mt-2 rounded-md px-3 py-2 text-left text-sm font-medium text-ink-dim transition-colors hover:bg-surface-2"
        >
          Log out
        </button>
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto">{children}</main>
    </div>
  );
}
