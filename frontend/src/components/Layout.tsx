import { useCallback, type ReactNode } from "react";
import { BarChart3, FileText, FolderOpen, GitPullRequest, Headphones, LogOut, Mic, Search, Video } from "lucide-react";
import { NavLink, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { useIdleLogout } from "../auth/useIdleLogout";
import { LlmProviderPicker } from "../llm/LlmProviderPicker";
import { useLlmSession } from "../llm/LlmSessionContext";
import { IdleLogoutModal } from "./IdleLogoutModal";
import { useToast } from "./ToastContext";
import { ThemeSwitch } from "./ui/ThemeSwitch";

const NAV_ITEMS = [
  { to: "/sources", label: "Library", icon: FolderOpen },
  { to: "/search", label: "Search", icon: Search },
  { to: "/audio", label: "Audio Player", icon: Headphones },
  { to: "/videocall", label: "Meet Now", icon: Video },
  { to: "/pr-review", label: "Code Review", icon: GitPullRequest },
  { to: "/eval", label: "RAG Eval", icon: BarChart3 },
  { to: "/voice", label: "Voice Assistant", icon: Mic },
  { to: "/markdown-to-pdf", label: "MD 2 PDF", icon: FileText },
];

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition ${
    isActive ? "bg-accent text-accent-fg" : "text-fg-muted hover:bg-surface-raised hover:text-fg"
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
      <aside className="flex w-56 flex-shrink-0 flex-col border-r border-border bg-surface p-4">
        <h1 className="px-3 text-lg font-semibold text-fg">ShiruVox</h1>
        <nav className="mt-6 flex-1 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} className={navLinkClass}>
              <Icon size={16} aria-hidden="true" />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-4 flex flex-col gap-2 px-1">
          <LlmProviderPicker />
          <ThemeSwitch />
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="mt-3 flex items-center gap-2.5 rounded-md px-3 py-2 text-left text-sm font-medium text-fg-muted hover:bg-surface-raised hover:text-fg"
        >
          <LogOut size={16} aria-hidden="true" />
          Log out
        </button>
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto">{children}</main>
    </div>
  );
}
