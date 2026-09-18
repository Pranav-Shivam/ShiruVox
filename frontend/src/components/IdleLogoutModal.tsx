type IdleLogoutModalProps = {
  secondsRemaining: number;
  onStayLoggedIn: () => void;
};

export function IdleLogoutModal({ secondsRemaining, onStayLoggedIn }: IdleLogoutModalProps) {
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="idle-logout-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50"
    >
      <div className="w-80 rounded-lg bg-surface p-6 text-center shadow-lg">
        <h2 id="idle-logout-title" className="text-lg font-semibold text-ink">
          Still there?
        </h2>
        <p className="mt-2 text-sm text-ink-dim">
          You'll be logged out in {secondsRemaining}s due to inactivity.
        </p>
        <button
          type="button"
          onClick={onStayLoggedIn}
          className="mt-4 rounded-md bg-accent px-4 py-2 text-sm font-medium text-accent-ink"
        >
          Stay logged in
        </button>
      </div>
    </div>
  );
}
