import { FormEvent, useState } from "react";
import type { components } from "../api/types";

type Props = { onAdded?: () => void };
type BulkResponse = components["schemas"]["ReelUrlBulkResponse"];

const MAX_BULK_URLS = 20;

function parseBulkUrls(text: string): string[] {
  return text
    .split(/[\n,]+/)
    .map((line) => line.trim())
    .filter(Boolean);
}

export default function UrlSection({ onAdded }: Props) {
  const [bulkText, setBulkText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [bulkSummary, setBulkSummary] = useState<string | null>(null);
  const [bulkFailures, setBulkFailures] = useState<Array<{ url: string; reason: string }>>([]);
  const [loading, setLoading] = useState(false);

  async function handleBulkSubmit(event: FormEvent) {
    event.preventDefault();
    const urls = parseBulkUrls(bulkText);
    if (urls.length === 0) {
      setError("Paste one or more URLs, one per line or comma-separated");
      setBulkSummary(null);
      setBulkFailures([]);
      return;
    }
    if (urls.length > MAX_BULK_URLS) {
      setError(`Add up to ${MAX_BULK_URLS} links at a time`);
      setBulkSummary(null);
      setBulkFailures([]);
      return;
    }

    setLoading(true);
    setError(null);
    setBulkSummary(null);
    setBulkFailures([]);

    try {
      const response = await fetch("/api/reels/bulk", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ urls }),
      });
      if (!response.ok) {
        setError(response.status === 422 ? "Check your URLs and try again" : "Could not add links — try again");
        return;
      }

      const data = (await response.json()) as BulkResponse;
      const addedCount = data.added?.length ?? 0;
      const failed = data.failed ?? [];
      setBulkSummary(`Added ${addedCount} of ${urls.length}`);
      setBulkFailures(failed);

      if (addedCount > 0) {
        setBulkText("");
        onAdded?.();
      }
    } catch {
      setError("Could not reach the server");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="rounded-2xl border border-blush/20 bg-white p-6 shadow-sm">
      <h2 className="mb-4 font-display text-2xl">Paste reel URLs</h2>

      <form onSubmit={handleBulkSubmit} className="flex flex-col gap-3">
        <textarea
          value={bulkText}
          onChange={(e) => setBulkText(e.target.value)}
          placeholder={"Paste Instagram or Pinterest URLs, one per line or comma-separated\nhttps://instagram.com/reel/…\nhttps://pinterest.com/pin/…"}
          rows={5}
          className="w-full resize-y rounded-xl border border-neutral-200 px-4 py-3 text-sm leading-relaxed focus:outline-none focus:ring-2 focus:ring-sage/40 min-h-[7rem]"
          disabled={loading}
        />
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs text-muted">One or more links — up to {MAX_BULK_URLS} per batch</p>
          <button
            type="submit"
            disabled={loading}
            className="rounded-xl bg-sage px-5 py-2.5 text-sm font-medium text-white hover:bg-sage/90 disabled:opacity-50 sm:self-end"
          >
            {loading ? "Adding links…" : "Add all links"}
          </button>
        </div>
      </form>

      {bulkSummary ? <p className="mt-3 text-sm font-medium text-sage">{bulkSummary}</p> : null}
      {bulkFailures.length > 0 ? (
        <ul className="mt-2 space-y-1 text-sm text-red-600">
          {bulkFailures.map((failure) => (
            <li key={`${failure.url}-${failure.reason}`}>
              <span className="break-all">{failure.url}</span>: {failure.reason}
            </li>
          ))}
        </ul>
      ) : null}
      {error ? <p className="mt-3 text-sm text-red-600">{error}</p> : null}
    </section>
  );
}
