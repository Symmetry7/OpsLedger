import { Dialog } from "./components";

const preference = "opsledger.welcome.v1";
const videoId = "sd15Tee82K4";

export function shouldShowWelcome() {
  try {
    return localStorage.getItem(preference) !== "dismissed";
  } catch {
    return true;
  }
}

export function rememberWelcomeDismissal() {
  try {
    localStorage.setItem(preference, "dismissed");
  } catch {
    // Dismissal still takes effect for this visit if storage is unavailable.
  }
}

export function WelcomeVideo({
  dismiss,
  restoreFocus,
}: {
  dismiss: () => void;
  restoreFocus: () => HTMLElement | null;
}) {
  return (
    <Dialog
      title="Meet OpsLedger."
      description="See how OpsLedger handles support requests, policy decisions and human-approved refunds."
      closeLabel="Close welcome video"
      close={dismiss}
      restoreFocus={restoreFocus}
      className="ops-welcome"
    >
      <div className="ops-dialog-body">
        <div className="ops-welcome-player">
          <iframe
            title="OpsLedger product walkthrough"
            src={"https://www.youtube-nocookie.com/embed/" + videoId}
            referrerPolicy="strict-origin-when-cross-origin"
            allow="encrypted-media; picture-in-picture; fullscreen"
            allowFullScreen
          />
        </div>
      </div>
      <div className="ops-welcome-actions">
        <a
          className="ops-text-button"
          href={"https://www.youtube.com/watch?v=" + videoId}
          target="_blank"
          rel="noopener noreferrer"
          aria-label="Watch on YouTube (opens in a new tab)"
        >
          Watch on YouTube
        </a>
        <button
          type="button"
          className="btn ops-primary"
          data-initial-focus
          onClick={dismiss}
        >
          Start exploring
        </button>
      </div>
    </Dialog>
  );
}
