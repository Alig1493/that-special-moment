import { useCallback, useEffect, useRef, useState, type MouseEvent } from "react";
import ImageLightbox from "./ImageLightbox";

export type BoardItem = {
  id: string;
  kind: "image" | "reel_url";
  asset_id?: string | null;
  thumbnail_url?: string | null;
  source_url?: string | null;
};

type Props = {
  items: BoardItem[];
  onRefresh?: () => void;
};

type EnlargeHandler = (src: string, alt: string) => void;

const UPLOAD_SAMPLE_FALLBACK: Record<string, string> = {
  "/uploads/example-garden-backdrop.jpg": "/samples/garden-backdrop.jpg",
  "/uploads/example-wedding-cake.jpg": "/samples/wedding-cake.jpg",
  "/uploads/example-wedding-dress.jpg": "/samples/wedding-dress.jpg",
  "/uploads/example-table-vibe.jpg": "/samples/table-vibe.jpg",
};

function sampleFallbackForUpload(url: string): string | undefined {
  return UPLOAD_SAMPLE_FALLBACK[url];
}

function imageDisplayUrl(item: BoardItem): string | null {
  if (item.thumbnail_url) {
    return item.thumbnail_url;
  }
  if (item.asset_id?.startsWith("example-")) {
    return `/uploads/${item.asset_id}.jpg`;
  }
  if (item.asset_id) {
    return `/uploads/${item.asset_id}.jpg`;
  }
  return null;
}

function BoardImage({
  src,
  alt,
  className,
  onEnlarge,
  onLoadError,
}: {
  src: string;
  alt: string;
  className?: string;
  onEnlarge?: EnlargeHandler;
  onLoadError?: () => void;
}) {
  const [displaySrc, setDisplaySrc] = useState(src);

  useEffect(() => {
    setDisplaySrc(src);
  }, [src]);

  const image = (
    <img
      src={displaySrc}
      alt={alt}
      className={className}
      onError={() => {
        const fallback = sampleFallbackForUpload(src);
        if (fallback && displaySrc !== fallback) {
          setDisplaySrc(fallback);
          return;
        }
        onLoadError?.();
      }}
    />
  );

  if (!onEnlarge) {
    return image;
  }

  return (
    <button
      type="button"
      onClick={() => onEnlarge(displaySrc, alt)}
      className="h-full w-full cursor-zoom-in focus:outline-none focus-visible:ring-2 focus-visible:ring-sage/50"
      aria-label={`Enlarge ${alt}`}
    >
      {image}
    </button>
  );
}

function TrashIcon({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      <path d="M3 6h18" />
      <path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6" />
      <path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2" />
      <line x1="10" x2="10" y1="11" y2="17" />
      <line x1="14" x2="14" y1="11" y2="17" />
    </svg>
  );
}

function DeleteButton({
  itemId,
  onDeleted,
}: {
  itemId: string;
  onDeleted?: () => void;
}) {
  const [deleting, setDeleting] = useState(false);

  async function handleDelete(event: MouseEvent) {
    event.preventDefault();
    event.stopPropagation();
    if (deleting) return;

    setDeleting(true);
    try {
      const response = await fetch(`/api/boards/default/items/${itemId}`, {
        method: "DELETE",
      });
      if (!response.ok) {
        throw new Error("Could not remove item.");
      }
      onDeleted?.();
    } catch {
      // MVP: silent failure; board refresh on success only
    } finally {
      setDeleting(false);
    }
  }

  return (
    <button
      type="button"
      onClick={handleDelete}
      disabled={deleting}
      className="absolute right-2 top-2 z-20 rounded-full bg-white/90 p-1.5 text-muted shadow-sm transition hover:bg-red-50 hover:text-red-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-400/50 disabled:cursor-not-allowed disabled:opacity-50"
      aria-label="Remove from board"
    >
      <TrashIcon className="h-4 w-4" />
    </button>
  );
}

function SelectionToggle({
  selected,
  disabled,
  onToggle,
}: {
  selected: boolean;
  disabled?: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      onClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        if (!disabled) onToggle();
      }}
      disabled={disabled}
      aria-pressed={selected}
      aria-label={selected ? "Deselect for wedding vision" : "Select for wedding vision"}
      className={`absolute left-2 top-2 z-20 flex h-7 w-7 items-center justify-center rounded-full border-2 shadow-sm transition focus:outline-none focus-visible:ring-2 focus-visible:ring-sage/50 disabled:cursor-not-allowed disabled:opacity-40 ${
        selected
          ? "border-sage bg-sage text-white"
          : "border-blush/60 bg-white/90 text-muted hover:border-sage/60 hover:text-sage"
      }`}
    >
      {selected ? (
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="h-3.5 w-3.5"
          aria-hidden
        >
          <path d="M20 6 9 17l-5-5" />
        </svg>
      ) : (
        <span className="h-2.5 w-2.5 rounded-full bg-blush/40" aria-hidden />
      )}
    </button>
  );
}

function ImageCard({
  item,
  onEnlarge,
  onDelete,
  selectable,
  selected,
  onToggleSelect,
}: {
  item: BoardItem;
  onEnlarge: EnlargeHandler;
  onDelete?: () => void;
  selectable: boolean;
  selected: boolean;
  onToggleSelect: () => void;
}) {
  const displayUrl = imageDisplayUrl(item);
  const isExample =
    displayUrl?.includes("/uploads/example-") ?? item.asset_id?.startsWith("example-") ?? false;

  return (
    <article
      className={`group relative aspect-square rounded-xl bg-white shadow-sm overflow-hidden transition ${
        selected ? "ring-2 ring-sage ring-offset-1 ring-offset-cream" : "ring-1 ring-blush/20"
      }`}
    >
      <SelectionToggle
        selected={selected}
        disabled={!selectable}
        onToggle={onToggleSelect}
      />
      <DeleteButton itemId={item.id} onDeleted={onDelete} />
      {isExample ? (
        <span className="absolute bottom-2 left-2 z-10 rounded-full bg-white/90 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-sage shadow-sm">
          Example
        </span>
      ) : null}
      {displayUrl ? (
        <BoardImage
          src={displayUrl}
          alt="Board inspiration"
          className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.02]"
          onEnlarge={onEnlarge}
        />
      ) : (
        <div className="h-full w-full flex items-center justify-center bg-cream text-xs text-muted p-4 text-center">
          Image
        </div>
      )}
    </article>
  );
}

function linkLabel(sourceUrl: string | null | undefined): string {
  if (!sourceUrl) return "Link";
  try {
    return new URL(sourceUrl).hostname.replace(/^www\./, "");
  } catch {
    return sourceUrl;
  }
}

function isInstagramUrl(sourceUrl: string | null | undefined): boolean {
  if (!sourceUrl) return false;
  try {
    return new URL(sourceUrl).hostname.replace(/^www\./, "") === "instagram.com";
  } catch {
    return sourceUrl.includes("instagram.com");
  }
}

function LinkPreviewFallback({
  sourceUrl,
  label,
}: {
  sourceUrl: string | null | undefined;
  label: string;
}) {
  const instagram = isInstagramUrl(sourceUrl);

  return (
    <div
      className={
        instagram
          ? "flex h-full w-full flex-col items-center justify-center gap-2 bg-gradient-to-br from-purple-500/25 via-pink-500/20 to-orange-400/25 p-4 text-center"
          : "flex h-full w-full flex-col items-center justify-center gap-2 bg-gradient-to-br from-cream to-blush/20 p-4 text-center"
      }
    >
      {instagram ? (
        <span className="rounded-full bg-gradient-to-r from-purple-600 to-pink-500 px-3 py-1 text-[10px] font-semibold uppercase tracking-wider text-white shadow-sm">
          Instagram
        </span>
      ) : (
        <span className="rounded-full bg-white px-3 py-1 text-[10px] uppercase tracking-wider text-sage shadow-sm">
          Reel link
        </span>
      )}
      <p className="line-clamp-2 text-xs font-medium text-neutral-800">{label}</p>
      {sourceUrl ? (
        <p className="max-w-full truncate text-[10px] text-muted">{sourceUrl}</p>
      ) : null}
    </div>
  );
}

function LinkCard({
  item,
  onEnlarge,
  onDelete,
  selectable,
  selected,
  onToggleSelect,
}: {
  item: BoardItem;
  onEnlarge: EnlargeHandler;
  onDelete?: () => void;
  selectable: boolean;
  selected: boolean;
  onToggleSelect: () => void;
}) {
  const href = item.source_url ?? "#";
  const label = linkLabel(item.source_url);
  const [previewFailed, setPreviewFailed] = useState(false);

  useEffect(() => {
    setPreviewFailed(false);
  }, [item.thumbnail_url]);

  const showThumbnail = Boolean(item.thumbnail_url) && !previewFailed;

  return (
    <article
      className={`group relative flex aspect-square flex-col rounded-xl bg-white shadow-sm overflow-hidden transition ${
        selected ? "ring-2 ring-sage ring-offset-1 ring-offset-cream" : "ring-1 ring-blush/20"
      }`}
    >
      <SelectionToggle
        selected={selected}
        disabled={!selectable}
        onToggle={onToggleSelect}
      />
      <DeleteButton itemId={item.id} onDeleted={onDelete} />
      {showThumbnail ? (
        <>
          <div className="relative h-3/4 w-full overflow-hidden">
            <BoardImage
              src={item.thumbnail_url!}
              alt={`${label} preview`}
              className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.02]"
              onEnlarge={(src, alt) => onEnlarge(src, alt)}
              onLoadError={() => setPreviewFailed(true)}
            />
          </div>
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            className="flex flex-1 items-center gap-2 px-3 py-2 text-xs text-neutral-700 transition hover:bg-cream/60"
          >
            <span
              className={`inline-block h-2 w-2 rounded-full ${isInstagramUrl(item.source_url) ? "bg-gradient-to-r from-purple-500 to-pink-500" : "bg-sage"}`}
              aria-hidden
            />
            <span className="truncate font-medium">{label}</span>
          </a>
        </>
      ) : (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          className="flex h-full flex-col transition hover:bg-cream/40"
        >
          <LinkPreviewFallback sourceUrl={item.source_url} label={label} />
        </a>
      )}
    </article>
  );
}

type LightboxImage = { src: string; alt: string };

function DownloadBoardButton() {
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleDownload() {
    if (downloading) return;

    setDownloading(true);
    setError(null);

    try {
      const response = await fetch("/api/boards/default/export");
      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(body?.detail ?? "Could not download board.");
      }

      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "mood-board.zip";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not download board.");
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="flex flex-col items-end gap-1">
      <button
        type="button"
        disabled={downloading}
        onClick={() => void handleDownload()}
        className="inline-flex items-center gap-1.5 rounded-xl border border-sage/40 bg-white px-4 py-2.5 text-sm font-medium text-sage shadow-sm transition hover:border-sage hover:bg-sage/5 focus:outline-none focus-visible:ring-2 focus-visible:ring-sage/50 focus-visible:ring-offset-2 focus-visible:ring-offset-cream disabled:cursor-not-allowed disabled:opacity-50"
      >
        {downloading ? "Preparing ZIP…" : "Download board"}
      </button>
      {error ? <p className="text-xs text-red-600">{error}</p> : null}
    </div>
  );
}

function ClearBoardButton({ onCleared }: { onCleared?: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const [clearing, setClearing] = useState(false);
  const cancelRef = useRef<HTMLButtonElement>(null);

  const handleCancel = useCallback(() => {
    if (!clearing) setConfirming(false);
  }, [clearing]);

  useEffect(() => {
    if (!confirming) return;

    cancelRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") handleCancel();
    };
    document.addEventListener("keydown", handleKeyDown);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = previousOverflow;
    };
  }, [confirming, handleCancel]);

  async function handleConfirm() {
    if (clearing) return;

    setClearing(true);
    try {
      const response = await fetch("/api/boards/default/items", {
        method: "DELETE",
      });
      if (!response.ok) {
        throw new Error("Could not clear board.");
      }
      setConfirming(false);
      onCleared?.();
    } catch {
      // MVP: silent failure; board refresh on success only
    } finally {
      setClearing(false);
    }
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setConfirming(true)}
        disabled={clearing}
        className="inline-flex items-center gap-1.5 rounded-xl border border-red-300 bg-red-50 px-4 py-2.5 text-sm font-medium text-red-600 shadow-sm transition hover:border-red-400 hover:bg-red-100 hover:text-red-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-400/50 focus-visible:ring-offset-2 focus-visible:ring-offset-cream disabled:cursor-not-allowed disabled:opacity-50"
      >
        <TrashIcon className="h-4 w-4 shrink-0" />
        Clear board
      </button>
      {confirming ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="clear-board-confirm-title"
        >
          <button
            type="button"
            className="absolute inset-0 bg-neutral-900/50 backdrop-blur-sm"
            aria-label="Cancel clearing board"
            onClick={handleCancel}
            disabled={clearing}
          />
          <div className="relative z-10 w-full max-w-sm rounded-2xl border border-red-200 bg-white p-6 shadow-xl">
            <p
              id="clear-board-confirm-title"
              className="text-center text-sm font-medium text-neutral-800"
            >
              Remove all items from your mood board?
            </p>
            <div className="mt-5 flex flex-wrap justify-center gap-2">
              <button
                ref={cancelRef}
                type="button"
                onClick={handleCancel}
                disabled={clearing}
                className="rounded-lg px-4 py-2 text-sm font-medium text-muted transition hover:bg-cream hover:text-neutral-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirm}
                disabled={clearing}
                className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {clearing ? "Clearing…" : "Yes, clear board"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}

export default function BoardGrid({ items, onRefresh }: Props) {
  const [synthesizing, setSynthesizing] = useState(false);
  const [synthError, setSynthError] = useState<string | null>(null);
  const [synthImageUrl, setSynthImageUrl] = useState<string | null>(null);
  const [lightboxImage, setLightboxImage] = useState<LightboxImage | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(() => new Set());

  const synthesizableItems = items.filter((item) => item.thumbnail_url);
  const selectedCount = selectedIds.size;
  const canSynthesize = selectedCount > 0 && !synthesizing;

  useEffect(() => {
    const validIds = new Set(items.map((item) => item.id));
    setSelectedIds((prev) => {
      const next = new Set([...prev].filter((id) => validIds.has(id)));
      return next.size === prev.size ? prev : next;
    });
  }, [items]);

  function toggleSelection(itemId: string) {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(itemId)) {
        next.delete(itemId);
      } else {
        next.add(itemId);
      }
      return next;
    });
  }

  function selectAllSynthesizable() {
    setSelectedIds(new Set(synthesizableItems.map((item) => item.id)));
  }

  function clearSelection() {
    setSelectedIds(new Set());
  }

  async function handleSynthesize() {
    if (selectedCount === 0) return;

    setSynthesizing(true);
    setSynthError(null);

    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 32_000);

    try {
      const response = await fetch("/api/boards/default/synthesize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ item_ids: [...selectedIds] }),
        signal: controller.signal,
      });
      const body = (await response.json().catch(() => null)) as
        | { detail?: string; image_url?: string }
        | null;

      if (!response.ok) {
        const detail =
          typeof body?.detail === "string"
            ? body.detail
            : "Could not generate wedding vision.";
        if (response.status === 504) {
          throw new Error(
            `${detail} Try again with fewer board images, or check OPENROUTER_IMAGE_MODEL / OPENROUTER_SUBJECT_IMAGE_MODEL in .env.`,
          );
        }
        if (response.status === 502) {
          throw new Error(
            `Image model error: ${detail} Update OPENROUTER_IMAGE_MODEL or OPENROUTER_SUBJECT_IMAGE_MODEL in .env if needed.`,
          );
        }
        throw new Error(detail);
      }
      if (!body?.image_url) {
        throw new Error("No image returned from synthesis.");
      }

      setSynthImageUrl(body.image_url);
      onRefresh?.();
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setSynthError(
          "Request timed out before the server responded — try again with fewer board images.",
        );
      } else {
        setSynthError(err instanceof Error ? err.message : "Could not generate wedding vision.");
      }
    } finally {
      window.clearTimeout(timeoutId);
      setSynthesizing(false);
    }
  }

  async function handleBoardCleared() {
    setSelectedIds(new Set());
    setSynthImageUrl(null);
    setSynthError(null);
    onRefresh?.();
  }

  return (
    <section>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <h2 className="font-display text-2xl">Your board</h2>
        <div className="flex flex-col items-end gap-1.5">
          {synthesizableItems.length > 0 ? (
            <div className="flex items-center gap-2 text-xs text-muted">
              <button
                type="button"
                onClick={selectAllSynthesizable}
                className="underline-offset-2 hover:text-sage hover:underline"
              >
                Select all
              </button>
              <span aria-hidden>·</span>
              <button
                type="button"
                onClick={clearSelection}
                disabled={selectedCount === 0}
                className="underline-offset-2 hover:text-sage hover:underline disabled:cursor-not-allowed disabled:opacity-40"
              >
                Clear
              </button>
            </div>
          ) : null}
          <DownloadBoardButton />
        </div>
      </div>

      {synthesizing ? (
        <div className="mb-6 rounded-xl border border-blush/30 bg-cream/60 px-4 py-6 text-center text-sm text-muted">
          Combining your inspiration into one wedding look…
        </div>
      ) : null}

      {synthImageUrl ? (
        <div className="mb-6 overflow-hidden rounded-2xl border border-sage/30 bg-white shadow-sm">
          <p className="border-b border-blush/20 px-4 py-2 text-xs font-medium uppercase tracking-wide text-sage">
            Your wedding vision
          </p>
          <button
            type="button"
            onClick={() =>
              setLightboxImage({ src: synthImageUrl, alt: "Synthesized wedding vision" })
            }
            className="block w-full cursor-zoom-in focus:outline-none focus-visible:ring-2 focus-visible:ring-sage/50"
            aria-label="Enlarge wedding vision"
          >
            <img
              src={synthImageUrl}
              alt="Synthesized wedding vision"
              className="max-h-[480px] w-full object-cover"
            />
          </button>
        </div>
      ) : null}

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
        {items.length === 0 ? (
          <div className="aspect-square rounded-xl border border-dashed border-neutral-200 bg-white/60 flex items-center justify-center text-sm text-muted p-4 text-center col-span-full">
            Upload photos or paste reel links to add to your mood board.
          </div>
        ) : (
          items.map((item) => {
            const selectable = Boolean(item.thumbnail_url);
            const selected = selectedIds.has(item.id);
            const cardProps = {
              item,
              onEnlarge: (src: string, alt: string) => setLightboxImage({ src, alt }),
              onDelete: onRefresh,
              selectable,
              selected,
              onToggleSelect: () => toggleSelection(item.id),
            };

            return item.kind === "reel_url" ? (
              <LinkCard key={item.id} {...cardProps} />
            ) : (
              <ImageCard key={item.id} {...cardProps} />
            );
          })
        )}
      </div>

      <div className="mt-4 flex flex-col items-end gap-2">
        {synthError ? <p className="text-sm text-red-600">{synthError}</p> : null}
        <div className="flex flex-wrap items-center justify-end gap-2">
          <button
            type="button"
            disabled={!canSynthesize}
            onClick={handleSynthesize}
            className="rounded-xl bg-sage px-5 py-2.5 text-sm font-medium text-white transition hover:bg-sage/90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {synthesizing
              ? "Generating vision…"
              : selectedCount > 0
                ? `Generate from ${selectedCount} selected`
                : "Generate wedding vision"}
          </button>
          {items.length > 0 ? <ClearBoardButton onCleared={handleBoardCleared} /> : null}
        </div>
      </div>

      {lightboxImage ? (
        <ImageLightbox
          src={lightboxImage.src}
          alt={lightboxImage.alt}
          onClose={() => setLightboxImage(null)}
        />
      ) : null}
    </section>
  );
}
