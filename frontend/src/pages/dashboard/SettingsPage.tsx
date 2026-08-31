import { useState } from "react";
import { Chip } from "../../components/shared/Chip";
import { LoadFailure } from "../../components/shared/LoadFailure";
import { useMotionPreference } from "../../context/MotionPreferenceContext";
import { useDashboardResource } from "../../hooks/useDashboardResource";
import { getCurrentModel } from "../../lib/dashboardData";

type Retention = "discard" | "keep-30-days";

const RETENTION_STORAGE_KEY = "eras.sampleRetention";

function readStoredRetention(): Retention {
  if (typeof window === "undefined") return "discard";
  try {
    const raw = window.localStorage.getItem(RETENTION_STORAGE_KEY);
    return raw === "keep-30-days" ? "keep-30-days" : "discard";
  } catch {
    return "discard";
  }
}

const RETENTION_OPTIONS: { value: Retention; label: string; caption: string }[] = [
  { value: "discard", label: "Discard immediately", caption: "Images exist only in memory during analysis. The default." },
  { value: "keep-30-days", label: "Keep for 30 days", caption: "Allows a second opinion on the same sample. Requires a lawful basis." },
];

function RetentionCard() {
  const [retention, setRetention] = useState<Retention>(readStoredRetention);

  const handleChange = (value: Retention) => {
    setRetention(value);
    try {
      window.localStorage.setItem(RETENTION_STORAGE_KEY, value);
    } catch {
      // Preference just won't survive a reload under blocked storage.
    }
  };

  return (
    <div className="card-surface p-5">
      <h2 className="text-heading-section font-bold text-ink">Sample retention</h2>
      <div role="radiogroup" aria-label="Sample retention" className="mt-4 flex flex-col gap-3">
        {RETENTION_OPTIONS.map((option) => (
          <label
            key={option.value}
            className={`flex cursor-pointer items-start gap-3 rounded-control border p-4 transition-colors ${
              retention === option.value ? "border-sig bg-sig-dim/40" : "border-line bg-raised hover:bg-raised/70"
            }`}
          >
            <input
              type="radio"
              name="sample-retention"
              checked={retention === option.value}
              onChange={() => handleChange(option.value)}
              className="mt-1 size-4 accent-sig focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig"
            />
            <span className="flex flex-col">
              <span className="text-body text-ink">{option.label}</span>
              <span className="mt-0.5 text-hint text-ink-3">{option.caption}</span>
            </span>
          </label>
        ))}
      </div>
    </div>
  );
}

function MotionCard() {
  const { motionEnabled, setMotionEnabled } = useMotionPreference();

  return (
    <div className="card-surface flex items-center justify-between p-5">
      <div className="flex flex-col">
        <h2 className="text-heading-section font-bold text-ink">Motion</h2>
        <p className="mt-1 text-hint text-ink-3">Toggles the ambient backdrop behind this app.</p>
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={motionEnabled}
        onClick={() => setMotionEnabled(!motionEnabled)}
        className={`relative h-6 w-11 shrink-0 rounded-full transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sig focus-visible:ring-offset-2 focus-visible:ring-offset-base ${
          motionEnabled ? "bg-sig" : "bg-raised"
        }`}
      >
        <span
          className={`absolute top-0.5 size-5 rounded-full bg-base transition-transform ${
            motionEnabled ? "translate-x-[22px]" : "translate-x-0.5"
          }`}
        />
      </button>
    </div>
  );
}

// Wraps getCurrentModel()'s own nullable success value (null = genuinely no
// screenings yet, a real answer) so useDashboardResource's `data` slot --
// itself null while loading -- can tell the two apart. Without this, "still
// loading" and "loaded, no screenings yet" would collapse into the same
// `null` and the loading skeleton would never render.
async function fetchModelCard(signal?: AbortSignal): Promise<{ model: string | null }> {
  return { model: await getCurrentModel(signal) };
}

function ModelCard() {
  const { data, error, retry } = useDashboardResource(fetchModelCard);

  return (
    <div className="card-surface p-5">
      <h2 className="text-heading-section font-bold text-ink">Model</h2>
      <div className="mt-4">
        {error ? (
          <LoadFailure onRetry={retry} />
        ) : !data ? (
          <div className="h-6 w-40 animate-pulse rounded-[2px] bg-raised" aria-hidden="true" />
        ) : data.model === null ? (
          <p className="text-hint text-ink-3">No screenings yet -- the model in use will show here once one runs.</p>
        ) : (
          <Chip>{data.model}</Chip>
        )}
      </div>
    </div>
  );
}

export function SettingsPage() {
  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-heading-page font-bold text-ink">Settings</h1>
      <RetentionCard />
      <MotionCard />
      <ModelCard />
    </div>
  );
}
