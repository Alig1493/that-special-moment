import { useEffect, useRef, useState } from "react";
import { filesFromClipboard, PASTE_SHORTCUT } from "../lib/clipboardImages";

type Props = { onUploaded?: () => void };

type PendingFile = {
  id: string;
  file: File;
  previewUrl: string;
};

function createPendingFiles(files: File[]): PendingFile[] {
  return files.map((file) => ({
    id: `${file.name}-${file.size}-${file.lastModified}-${crypto.randomUUID()}`,
    file,
    previewUrl: URL.createObjectURL(file),
  }));
}

const SAMPLE_IMAGES = [
  { path: "/samples/garden-backdrop.jpg", name: "garden-backdrop.jpg" },
  { path: "/samples/wedding-cake.jpg", name: "wedding-cake.jpg" },
  { path: "/samples/wedding-dress.jpg", name: "wedding-dress.jpg" },
  { path: "/samples/table-vibe.jpg", name: "table-vibe.jpg" },
] as const;

export default function UploadSection({ onUploaded }: Props) {
  const [pending, setPending] = useState<PendingFile[]>([]);
  const [uploading, setUploading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [loadingSamples, setLoadingSamples] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [importMessage, setImportMessage] = useState<string | null>(null);
  const [pasteZoneFocused, setPasteZoneFocused] = useState(false);
  const pendingRef = useRef(pending);
  pendingRef.current = pending;

  useEffect(() => {
    return () => {
      for (const item of pendingRef.current) {
        URL.revokeObjectURL(item.previewUrl);
      }
    };
  }, []);

  function stageFiles(files: File[]) {
    if (files.length === 0) return;
    setError(null);
    setPending((prev) => [...prev, ...createPendingFiles(files)]);
  }

  function clearPending() {
    for (const item of pending) {
      URL.revokeObjectURL(item.previewUrl);
    }
    setPending([]);
  }

  async function postFiles(files: File[]) {
    const formData = new FormData();
    for (const file of files) {
      formData.append("files", file);
    }

    const response = await fetch("/api/uploads", {
      method: "POST",
      body: formData,
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => null)) as { detail?: string } | null;
      throw new Error(body?.detail ?? "Upload failed");
    }

    await response.json();
    onUploaded?.();
  }

  function handleFileChange(event: React.ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files;
    if (!selected?.length) return;

    stageFiles(Array.from(selected));
    event.target.value = "";
  }

  async function loadSampleImages() {
    setLoadingSamples(true);
    setError(null);

    try {
      const files = await Promise.all(
        SAMPLE_IMAGES.map(async ({ path, name }) => {
          const response = await fetch(path);
          if (!response.ok) throw new Error(`Missing sample: ${name}`);
          const blob = await response.blob();
          return new File([blob], name, { type: blob.type || "image/jpeg" });
        }),
      );
      stageFiles(files);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load sample images.");
    } finally {
      setLoadingSamples(false);
    }
  }

  function handlePaste(event: React.ClipboardEvent<HTMLElement>) {
    if (uploading) return;

    const imageFiles = filesFromClipboard(event.clipboardData);
    if (imageFiles.length === 0) return;

    event.preventDefault();
    stageFiles(imageFiles);
  }

  async function handleUpload() {
    if (pending.length === 0 || uploading) return;

    setUploading(true);
    setError(null);
    setImportMessage(null);

    try {
      await postFiles(pending.map((item) => item.file));
      clearPending();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not upload images.");
    } finally {
      setUploading(false);
    }
  }

  async function handleZipImport(event: React.ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0];
    event.target.value = "";
    if (!selected || importing) return;

    setImporting(true);
    setError(null);
    setImportMessage(null);

    try {
      const formData = new FormData();
      formData.append("file", selected);

      const response = await fetch("/api/boards/default/import", {
        method: "POST",
        body: formData,
      });
      const body = (await response.json().catch(() => null)) as
        | { detail?: string; added?: unknown[]; skipped?: number }
        | null;

      if (!response.ok) {
        throw new Error(body?.detail ?? "Could not import board ZIP.");
      }

      const addedCount = body?.added?.length ?? 0;
      const skippedCount = body?.skipped ?? 0;
      const parts = [`Added ${addedCount} item${addedCount === 1 ? "" : "s"} to your board.`];
      if (skippedCount > 0) {
        parts.push(`${skippedCount} entr${skippedCount === 1 ? "y was" : "ies were"} skipped.`);
      }
      setImportMessage(parts.join(" "));
      onUploaded?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not import board ZIP.");
    } finally {
      setImporting(false);
    }
  }

  const pendingCount = pending.length;
  const pendingLabel =
    pendingCount === 1 ? "1 image ready to upload" : `${pendingCount} images ready to upload`;

  return (
    <section
      onPaste={(event) => handlePaste(event)}
      className="rounded-2xl border border-blush/20 bg-white p-6 shadow-sm"
    >
      <h2 className="font-display text-2xl mb-4">Upload inspiration</h2>
      <p className="text-muted text-sm mb-4">
        Choose photos, paste from clipboard, load our sample set, or import a saved board ZIP — then
        press Upload when you are ready.
      </p>

      <div className="flex flex-wrap gap-3">
        <label className="inline-flex cursor-pointer items-center gap-3 rounded-xl border border-dashed border-blush/40 bg-cream px-5 py-4 text-sm font-medium text-neutral-800 transition hover:border-sage hover:bg-white">
          <input
            type="file"
            accept="image/*"
            multiple
            disabled={uploading}
            onChange={handleFileChange}
            className="sr-only"
          />
          <span className="rounded-lg bg-blush/20 px-3 py-1 text-sage">Choose images</span>
        </label>

        <button
          type="button"
          disabled={uploading || loadingSamples}
          onClick={() => void loadSampleImages()}
          className="rounded-xl border border-sage/40 bg-white px-5 py-4 text-sm font-medium text-sage transition hover:bg-sage/5 disabled:opacity-50"
        >
          {loadingSamples ? "Loading samples…" : "Load sample images"}
        </button>

        <label className="inline-flex cursor-pointer items-center gap-3 rounded-xl border border-dashed border-sage/40 bg-white px-5 py-4 text-sm font-medium text-sage transition hover:border-sage hover:bg-sage/5">
          <input
            type="file"
            accept=".zip,application/zip,application/x-zip-compressed"
            disabled={uploading || importing}
            onChange={(event) => void handleZipImport(event)}
            className="sr-only"
          />
          <span className="rounded-lg bg-sage/10 px-3 py-1 text-sage">
            {importing ? "Importing…" : "Import board (ZIP)"}
          </span>
        </label>
      </div>

      <div
        role="button"
        tabIndex={0}
        aria-label={`Paste images from clipboard (${PASTE_SHORTCUT})`}
        onFocus={() => setPasteZoneFocused(true)}
        onBlur={() => setPasteZoneFocused(false)}
        onClick={(event) => {
          event.currentTarget.focus();
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            event.currentTarget.focus();
          }
        }}
        className={`mt-3 rounded-xl border border-dashed px-4 py-3 text-sm transition ${
          pasteZoneFocused
            ? "border-sage bg-sage/5 text-neutral-800 ring-2 ring-sage/30"
            : "border-blush/30 bg-cream/50 text-muted hover:border-blush/50 hover:bg-cream"
        } ${uploading ? "pointer-events-none opacity-50" : "cursor-pointer"}`}
      >
        Or paste from clipboard ({PASTE_SHORTCUT})
        {pasteZoneFocused ? (
          <span className="ml-2 text-sage">Ready — paste now</span>
        ) : (
          <span className="ml-2 text-muted/80">Click here, then paste</span>
        )}
      </div>

      {pendingCount > 0 ? (
        <div className="mt-4 rounded-xl border border-blush/20 bg-cream/40 p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm font-medium text-neutral-800">{pendingLabel}</p>
            <button
              type="button"
              disabled={uploading}
              onClick={clearPending}
              className="text-sm text-muted underline-offset-2 hover:text-sage hover:underline disabled:opacity-50"
            >
              Clear pending
            </button>
          </div>

          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
            {pending.map((item) => (
              <li
                key={item.id}
                className="overflow-hidden rounded-xl border border-blush/30 bg-white shadow-sm"
              >
                <img
                  src={item.previewUrl}
                  alt={item.file.name}
                  className="aspect-square w-full object-cover"
                />
                <p className="truncate px-2 py-2 text-xs text-muted" title={item.file.name}>
                  {item.file.name}
                </p>
              </li>
            ))}
          </ul>

          <button
            type="button"
            disabled={uploading}
            onClick={() => void handleUpload()}
            className="mt-4 rounded-xl bg-sage px-5 py-2.5 text-sm font-medium text-white transition hover:bg-sage/90 disabled:opacity-50"
          >
            {uploading ? "Uploading…" : "Upload"}
          </button>
        </div>
      ) : null}

      {importMessage ? <p className="mt-3 text-sm text-sage">{importMessage}</p> : null}
      {error ? <p className="mt-3 text-sm text-red-600">{error}</p> : null}
    </section>
  );
}
