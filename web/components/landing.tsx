"use client";
import Link from "next/link";
import {useState, useSyncExternalStore} from "react";
import useSWR from "swr";
import {api, ActionError} from "@/lib/api";
import {Icon} from "@/components/shell";

export type SeedAccount = {
  key: string;
  display_name: string;
  email: string;
  workspace_name: string;
  description: string;
};

export type AuthConfig = {oidc_enabled: boolean; provider_name: string | null};

const SIGNIN_MESSAGES: Record<string, string> = {
  failed: "Sign-in didn't complete. Please try again.",
  cancelled: "Sign-in was cancelled.",
  unavailable: "The sign-in provider can't be reached right now. Try again in a moment.",
};

const noSubscribe = () => () => {};
const readSearch = () => window.location.search;
const serverSearch = () => "";

/** Where provider sign-in starts; the backend accepts only a same-site relative return path. */
export function providerLoginUrl(location: {pathname: string; search: string}) {
  const params = new URLSearchParams(location.search);
  params.delete("signin");
  const query = params.toString();
  const here = location.pathname + (query ? `?${query}` : "");
  return `/api/auth/oidc/login?return_to=${encodeURIComponent(here === "/" ? "/generate/video" : here)}`;
}

const FEATURES = [
  {title: "Original scripts", text: "Written for your topic, in Bangla or English."},
  {title: "Footage with credits", text: "Royalty-free B-roll, with every source recorded."},
  {title: "Natural voice and captions", text: "Narration, ducked music and word-timed subtitles."},
  {title: "Private by default", text: "Your workspace and videos stay yours."},
];

function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map(part => part[0]?.toUpperCase() ?? "")
    .join("") || "U";
}

/**
 * Signed-out landing page: product introduction plus sign-in.
 * Quick login lists the backend's synthetic seed accounts and is shown only when the
 * development build flag is on; the backend still enforces its own guards.
 */
export function SignedOutLanding({
  quickLoginEnabled,
  onSignedIn,
}: {
  quickLoginEnabled: boolean;
  onSignedIn: () => Promise<unknown> | void;
}) {
  const {data, error: accountsError} = useSWR<{accounts: SeedAccount[]}>(
    quickLoginEnabled ? "/auth/dev/accounts" : null,
    api,
    {revalidateOnFocus: false},
  );
  const {data: config} = useSWR<AuthConfig>("/auth/config", api, {revalidateOnFocus: false});
  const providerEnabled = config?.oidc_enabled === true;
  const providerName = config?.provider_name || "your account";
  // Read after hydration only, so the server and first client render match.
  const search = useSyncExternalStore(noSubscribe, readSearch, serverSearch);
  const returned = SIGNIN_MESSAGES[new URLSearchParams(search).get("signin") ?? ""] ?? "";
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const accounts = data?.accounts ?? [];

  async function signIn(account?: string) {
    setBusyKey(account ?? "default");
    setMessage("");
    try {
      await api("/auth/dev/quick-login", {
        method: "POST",
        ...(account ? {body: JSON.stringify({account})} : {}),
      });
      await onSignedIn();
    } catch (error) {
      if (error instanceof ActionError && error.status === 404) {
        setMessage(
          error.message === "Unknown seed account"
            ? "That seed account no longer exists. Refresh the page."
            : "Quick login is disabled. Enable it only for local development in .env.",
        );
      } else {
        setMessage(error instanceof Error ? error.message : "Unable to sign in.");
      }
    } finally {
      setBusyKey(null);
    }
  }

  return (
    <div className="landing">
      <section className="landing-hero">
        <Link href="/" className="wordmark" aria-label="AI Video Maker home">
          <span className="brand-symbol"><i /><i /><i /></span>
          ai-video-maker<span className="wordmark-dot">.</span>
        </Link>
        <p className="eyebrow">YOUR PRIVATE STUDIO</p>
        <h1>Welcome back.</h1>
        <p className="landing-lead">
          Turn one idea into a narrated, captioned video: script, footage, voice,
          subtitles and the final cut, all in one place.
        </p>
        <ul className="landing-features">
          {FEATURES.map(feature => (
            <li key={feature.title}>
              <span className="landing-check"><Icon name="check" size={14} /></span>
              <div>
                <strong>{feature.title}</strong>
                <small>{feature.text}</small>
              </div>
            </li>
          ))}
        </ul>
        <div className="landing-steps" aria-hidden="true">
          {["Script", "B-roll", "Voice", "Subtitles", "Render"].map((step, index) => (
            <span key={step}><b>{String(index + 1).padStart(2, "0")}</b>{step}</span>
          ))}
        </div>
      </section>

      <section className="panel landing-signin" aria-labelledby="signin-title">
        <h2 id="signin-title">Sign in</h2>
        <p className="muted">Sign in to access your workspace and video projects.</p>

        {providerEnabled && (
          <a
            className="primary provider-signin"
            href="/api/auth/oidc/login"
            onClick={event => {
              event.preventDefault();
              setBusyKey("provider");
              window.location.assign(providerLoginUrl(window.location));
            }}
            aria-disabled={busyKey !== null}
          >
            {busyKey === "provider" ? "Opening sign-in…" : `Continue with ${providerName}`}
            <Icon name="arrow" size={16} />
          </a>
        )}
        {providerEnabled && quickLoginEnabled && <p className="signin-divider"><span>or, for local development</span></p>}

        {quickLoginEnabled ? (
          <>
            <button
              className="primary"
              type="button"
              disabled={busyKey !== null}
              onClick={() => signIn()}
            >
              {busyKey === "default" ? "Signing in…" : "Continue with local quick login"}
              <Icon name="arrow" size={16} />
            </button>

            <div className="seed-heading">
              <span>Or choose a seeded test account</span>
              <span className="dev-badge">DEV ONLY</span>
            </div>
            {accountsError ? (
              <p className="field-hint">Seed accounts could not be loaded.</p>
            ) : !data ? (
              <p className="field-hint">Loading seed accounts…</p>
            ) : (
              <ul className="seed-accounts" aria-label="Seeded test accounts">
                {accounts.map(account => (
                  <li key={account.key}>
                    <button
                      type="button"
                      className="seed-account"
                      disabled={busyKey !== null}
                      onClick={() => signIn(account.key)}
                      aria-label={`Sign in as ${account.display_name}`}
                    >
                      <span className="seed-avatar">{initials(account.display_name)}</span>
                      <span className="seed-text">
                        <strong>{account.display_name}</strong>
                        <small>{account.email} · {account.workspace_name}</small>
                        <small className="seed-description">{account.description}</small>
                      </span>
                      <span className="seed-go">
                        {busyKey === account.key ? "…" : <Icon name="chevron" size={16} />}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <p className="field-hint">
              These are synthetic local accounts with no password. They exist only in
              development and are never available in production.
            </p>
          </>
        ) : providerEnabled ? null : (
          <p className="landing-note">
            Account sign-in isn&apos;t available on this server yet. For local development, set{" "}
            <code>AUTH_DEV_QUICKLOGIN_ENABLED=true</code> in <code>.env</code> and restart{" "}
            <code>.\run.ps1</code>.
          </p>
        )}
        {(message || returned) && <p className="error-text" role="alert">{message || returned}</p>}
      </section>
    </div>
  );
}
