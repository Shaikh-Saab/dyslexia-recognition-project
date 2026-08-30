interface ErrorBannerProps {
  message: string;
  onRetry?: () => void;
  // Optional, additive -- every existing call site (SignInPage,
  // AnalysisPage, RequireAuth's StuckState) omits this and renders exactly
  // as before. Only ResultsPage's save-failure banner needs to be
  // dismissible: that failure doesn't block anything (the result is
  // already showing), unlike every other use of this component, which
  // reports something the user can't just move past.
  onDismiss?: () => void;
}

export function ErrorBanner({ message, onRetry, onDismiss }: ErrorBannerProps) {
  return (
    <div className="rounded-lg border border-flag bg-flag-dim px-4 py-3 text-flag">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm">{message}</p>
        {onDismiss && (
          <button
            onClick={onDismiss}
            aria-label="Dismiss"
            className="shrink-0 rounded text-flag hover:opacity-70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            ×
          </button>
        )}
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-2 text-sm font-medium underline hover:no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded"
        >
          Try again
        </button>
      )}
    </div>
  );
}
