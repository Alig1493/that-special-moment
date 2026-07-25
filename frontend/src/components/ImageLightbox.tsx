import { useCallback, useEffect } from "react";

type Props = {
  src: string;
  alt: string;
  onClose: () => void;
};

export default function ImageLightbox({ src, alt, onClose }: Props) {
  const handleKeyDown = useCallback(
    (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    },
    [onClose],
  );

  useEffect(() => {
    document.addEventListener("keydown", handleKeyDown);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = previousOverflow;
    };
  }, [handleKeyDown]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-8"
      role="dialog"
      aria-modal="true"
      aria-label={alt}
    >
      <button
        type="button"
        className="absolute inset-0 bg-neutral-900/75 backdrop-blur-sm"
        aria-label="Close image"
        onClick={onClose}
      />

      <figure className="relative z-10 flex max-h-full max-w-full flex-col items-center">
        <button
          type="button"
          onClick={onClose}
          className="absolute -right-1 -top-1 z-20 flex h-11 w-11 items-center justify-center rounded-full bg-white text-neutral-700 shadow-lg ring-1 ring-blush/30 transition hover:bg-cream sm:-right-2 sm:-top-2"
          aria-label="Close"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="h-5 w-5"
            aria-hidden
          >
            <path d="M18 6 6 18" />
            <path d="m6 6 12 12" />
          </svg>
        </button>

        <img
          src={src}
          alt={alt}
          className="max-h-[min(85vh,100dvh-6rem)] max-w-[min(calc(100vw-2rem),72rem)] rounded-xl bg-white object-contain shadow-2xl ring-1 ring-blush/25"
          onClick={(event) => event.stopPropagation()}
        />
      </figure>
    </div>
  );
}
