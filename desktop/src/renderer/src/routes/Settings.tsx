import { useEffect, useState } from "react";

import { atria } from "../api";
import type { CredentialStatus } from "../../../shared/types";

const PROVIDERS = ["anthropic", "openai", "google", "perplexity"] as const;

const PROVIDER_LABELS: Record<(typeof PROVIDERS)[number], string> = {
  anthropic: "Anthropic",
  openai: "OpenAI",
  google: "Google",
  perplexity: "Perplexity",
};

export default function Settings({ onBackToChat }: { onBackToChat(): void }) {
  const [statuses, setStatuses] = useState<Record<string, CredentialStatus>>({});
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [editing, setEditing] = useState<Record<string, boolean>>({});
  const [error, setError] = useState<string | null>(null);

  const refresh = async () => {
    try {
      const entries = await Promise.all(
        PROVIDERS.map(
          async (providerId) => [providerId, await atria.getCredentialStatus(providerId)] as const,
        ),
      );
      setStatuses(Object.fromEntries(entries));
    } catch (err) {
      setError((err as Error).message);
    }
  };

  useEffect(() => {
    void refresh();
  }, []);

  const handleSave = async (providerId: string) => {
    const secret = drafts[providerId];
    if (!secret) return;
    try {
      setError(null);
      await atria.setCredential(providerId, secret);
      setDrafts((prev) => ({ ...prev, [providerId]: "" }));
      setEditing((prev) => ({ ...prev, [providerId]: false }));
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleRemove = async (providerId: string) => {
    try {
      setError(null);
      await atria.removeCredential(providerId);
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <div className="settings-screen">
      <nav className="settings-nav">
        <button type="button" className="settings-logo" onClick={onBackToChat}>
          Atria
        </button>
        <p className="settings-section-label">SETTINGS</p>
        <div className="settings-nav-item active">Providers</div>
      </nav>
      <div className="settings-content">
        <div className="settings-content-inner">
          {error && <div className="error-banner">{error}</div>}
          <p className="settings-storage-notice">
            API keys are stored securely in your operating system's credential manager (macOS
            Keychain or Windows Credential Manager) and never written to the interaction record.
          </p>
          {PROVIDERS.map((providerId) => {
            const status = statuses[providerId];
            const label = PROVIDER_LABELS[providerId];
            const isInvalid = status?.status === "invalid";
            const isStored = status?.configured ?? false;
            return (
              <div className="provider-card card" key={providerId}>
                <div className="provider-card-header">
                  <span className="provider-card-name">{label}</span>
                  {status && (
                    <span
                      className={`status-badge ${
                        isInvalid ? "invalid" : isStored ? "configured" : "not-configured"
                      }`}
                    >
                      {isInvalid ? "Key invalid" : isStored ? "Connected" : "Not configured"}
                    </span>
                  )}
                </div>
                {isStored && !editing[providerId] ? (
                  <>
                    <div className="provider-card-row">
                      <input
                        className={isInvalid ? "invalid" : ""}
                        value={status.masked_preview ?? ""}
                        readOnly
                      />
                      <button
                        type="button"
                        className="btn"
                        onClick={() => setEditing((prev) => ({ ...prev, [providerId]: true }))}
                      >
                        Replace
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger"
                        onClick={() => handleRemove(providerId)}
                      >
                        Remove
                      </button>
                    </div>
                    {isInvalid && (
                      <p className="provider-card-error">
                        The provider rejected this key. Replace it to keep using {label} models.
                      </p>
                    )}
                  </>
                ) : (
                  <div className="provider-card-row">
                    <input
                      type="password"
                      placeholder="Paste API key"
                      value={drafts[providerId] ?? ""}
                      onChange={(event) =>
                        setDrafts((prev) => ({ ...prev, [providerId]: event.target.value }))
                      }
                    />
                    <button type="button" className="btn btn-primary" onClick={() => handleSave(providerId)}>
                      Save key
                    </button>
                    {isStored && (
                      <button
                        type="button"
                        className="btn"
                        onClick={() => setEditing((prev) => ({ ...prev, [providerId]: false }))}
                      >
                        Cancel
                      </button>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
