import { useCallback, useEffect, useRef, useState, type MouseEvent } from "react";
import { filesFromClipboard, PASTE_SHORTCUT } from "../lib/clipboardImages";

type Headshots = {
  bride_url: string | null;
  groom_url: string | null;
};

type Role = "bride" | "groom";

function cacheBustUrl(url: string | null): string | null {
  if (!url) return null;
  const sep = url.includes("?") ? "&" : "?";
  return `${url}${sep}v=${Date.now()}`;
}

function withCacheBust(data: Headshots): Headshots {
  return {
    bride_url: cacheBustUrl(data.bride_url),
    groom_url: cacheBustUrl(data.groom_url),
  };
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

const ROLES: { role: Role; label: string; hint: string }[] = [
  { role: "bride", label: "Bride", hint: "Choose photo or paste from clipboard" },
  { role: "groom", label: "Groom", hint: "Choose photo or paste from clipboard" },
];

function HeadshotSlot({
  role,
  label,
  hint,
  imageUrl,
  uploading,
  deleting,
  onUpload,
  onDelete,
}: {
  role: Role;
  label: string;
  hint: string;
  imageUrl: string | null;
  uploading: boolean;
  deleting: boolean;
  onUpload: (role: Role, file: File) => Promise<void>;
  onDelete: (role: Role) => Promise<void>;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [pasteFocused, setPasteFocused] = useState(false);

  async function handleChange(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || uploading || deleting) return;
    await onUpload(role, file);
  }

  function handlePaste(event: React.ClipboardEvent<HTMLElement>) {
    if (uploading || deleting) return;

    const imageFiles = filesFromClipboard(event.clipboardData);
    if (imageFiles.length === 0) return;

    event.preventDefault();
    void onUpload(role, imageFiles[0]);
  }

  function openFilePicker(event: MouseEvent) {
    event.preventDefault();
    event.stopPropagation();
    if (uploading || deleting) return;
    inputRef.current?.click();
  }

  const busy = uploading || deleting;

  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm font-medium text-neutral-800">{label}</p>
      <button
        type="button"
        tabIndex={busy ? -1 : 0}
        disabled={busy}
        aria-label={`${hint} (${PASTE_SHORTCUT})`}
        onFocus={() => setPasteFocused(true)}
        onBlur={() => setPasteFocused(false)}
        onPaste={handlePaste}
        onClick={(event) => {
          const target = event.target as HTMLElement;
          if (target.closest("[data-choose-photo]") || target.closest("[data-remove-headshot]")) {
            return;
          }
          event.currentTarget.focus();
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            event.currentTarget.focus();
          }
        }}
        className={`group relative aspect-square overflow-hidden rounded-xl border border-dashed transition disabled:cursor-not-allowed disabled:opacity-50 ${
          pasteFocused
            ? "border-sage bg-sage/5 ring-2 ring-sage/30"
            : "border-blush/40 bg-cream hover:border-sage hover:bg-white"
        }`}
      >
        {imageUrl ? (
          <>
            <img
              src={imageUrl}
              alt={`${label} headshot`}
              className="h-full w-full object-cover transition group-hover:opacity-90"
            />
            <span className="pointer-events-none absolute inset-0 flex items-center justify-center bg-neutral-900/0 transition group-hover:bg-neutral-900/35">
              <span
                data-choose-photo
                onClick={openFilePicker}
                className="pointer-events-auto scale-95 rounded-lg bg-white/95 px-3 py-1.5 text-xs font-medium text-sage opacity-0 shadow-sm transition group-hover:scale-100 group-hover:opacity-100"
              >
                Replace photo
              </span>
            </span>
          </>
        ) : (
          <span className="flex h-full w-full flex-col items-center justify-center gap-2 px-3 text-center text-xs text-muted">
            <span
              data-choose-photo
              onClick={openFilePicker}
              className="rounded-lg bg-blush/20 px-2 py-1 text-sage hover:bg-blush/30"
            >
              Choose photo
            </span>
            <span>
              {pasteFocused ? (
                <>
                  Ready — paste now <span className="text-sage">({PASTE_SHORTCUT})</span>
                </>
              ) : (
                <>Or click here, then paste ({PASTE_SHORTCUT})</>
              )}
            </span>
          </span>
        )}
        {imageUrl && !busy ? (
          <button
            type="button"
            data-remove-headshot
            onClick={(event) => {
              event.preventDefault();
              event.stopPropagation();
              void onDelete(role);
            }}
            className="absolute right-2 top-2 z-20 rounded-full bg-white/90 p-1.5 text-muted shadow-sm transition hover:bg-red-50 hover:text-red-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-400/50"
            aria-label={`Remove ${label.toLowerCase()} headshot`}
          >
            <TrashIcon className="h-4 w-4" />
          </button>
        ) : null}
        {uploading ? (
          <span className="absolute inset-0 flex items-center justify-center bg-white/70 text-xs font-medium text-sage">
            Uploading…
          </span>
        ) : null}
        {deleting ? (
          <span className="absolute inset-0 flex items-center justify-center bg-white/70 text-xs font-medium text-muted">
            Removing…
          </span>
        ) : null}
      </button>
      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        className="sr-only"
        disabled={busy}
        onChange={(event) => void handleChange(event)}
      />
    </div>
  );
}

export default function CoupleHeadshotsSection() {
  const [headshots, setHeadshots] = useState<Headshots>({ bride_url: null, groom_url: null });
  const [uploadingRole, setUploadingRole] = useState<Role | null>(null);
  const [deletingRole, setDeletingRole] = useState<Role | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refreshHeadshots = useCallback(async () => {
    try {
      const response = await fetch("/api/couple/headshots");
      if (!response.ok) return;
      const data = (await response.json()) as Headshots;
      setHeadshots(data);
    } catch {
      // MVP: keep last known previews on refresh failure
    }
  }, []);

  useEffect(() => {
    void refreshHeadshots();
  }, [refreshHeadshots]);

  async function handleUpload(role: Role, file: File) {
    setUploadingRole(role);
    setError(null);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await fetch(`/api/couple/headshots/${role}`, {
        method: "POST",
        body: formData,
      });
      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(body?.detail ?? "Could not upload headshot.");
      }
      const data = (await response.json()) as Headshots;
      setHeadshots(withCacheBust(data));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not upload headshot.");
    } finally {
      setUploadingRole(null);
    }
  }

  async function handleDelete(role: Role) {
    setDeletingRole(role);
    setError(null);

    try {
      const response = await fetch(`/api/couple/headshots/${role}`, {
        method: "DELETE",
      });
      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(body?.detail ?? "Could not remove headshot.");
      }
      const data = (await response.json()) as Headshots;
      setHeadshots(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove headshot.");
    } finally {
      setDeletingRole(null);
    }
  }

  const hasBoth = Boolean(headshots.bride_url && headshots.groom_url);

  return (
    <section className="rounded-2xl border border-blush/20 bg-white p-6 shadow-sm">
      <h2 className="font-display text-2xl mb-2">Bride &amp; groom headshots</h2>
      <p className="text-muted text-sm mb-4">
        Upload or paste portraits of the couple — they will appear as the subjects in your generated
        wedding vision. Click a slot to focus it, then paste ({PASTE_SHORTCUT}). Hover a photo to
        replace it, or use the trash icon to remove.
      </p>

      <div className="grid grid-cols-2 gap-4 max-w-md">
        {ROLES.map(({ role, label, hint }) => (
          <HeadshotSlot
            key={role}
            role={role}
            label={label}
            hint={hint}
            imageUrl={headshots[`${role}_url` as keyof Headshots]}
            uploading={uploadingRole === role}
            deleting={deletingRole === role}
            onUpload={handleUpload}
            onDelete={handleDelete}
          />
        ))}
      </div>

      {hasBoth ? (
        <p className="mt-3 text-xs text-sage">Both headshots saved — ready for wedding vision.</p>
      ) : (
        <p className="mt-3 text-xs text-muted">
          Upload both headshots for best results when generating your wedding vision.
        </p>
      )}

      {error ? <p className="mt-3 text-sm text-red-600">{error}</p> : null}
    </section>
  );
}
