import { useCallback, useEffect, useState } from "react";
import BoardGrid, { type BoardItem } from "../components/BoardGrid";
import CoupleHeadshotsSection from "../components/CoupleHeadshotsSection";
import UploadSection from "../components/UploadSection";
import UrlSection from "../components/UrlSection";

export default function BoardPage() {
  const [items, setItems] = useState<BoardItem[]>([]);

  const refreshBoard = useCallback(() => {
    fetch("/api/boards/default")
      .then((r) => r.json())
      .then((data: { items: BoardItem[] }) => setItems(data.items ?? []))
      .catch(() => setItems([]));
  }, []);

  useEffect(() => {
    refreshBoard();
  }, [refreshBoard]);

  return (
    <div className="min-h-screen">
      <header className="border-b border-blush/30 bg-white/80 backdrop-blur px-6 py-8 text-center">
        <h1 className="font-script font-normal text-4xl md:text-6xl text-neutral-900 text-balance">
          That Special Moment
        </h1>
        <p className="text-muted mt-2 max-w-xl mx-auto">
          Upload inspiration photos and paste reel links to shape your wedding vibe.
        </p>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-10 space-y-10">
        <CoupleHeadshotsSection />
        <UploadSection onUploaded={refreshBoard} />
        <UrlSection onAdded={refreshBoard} />
        <BoardGrid items={items} onRefresh={refreshBoard} />
      </main>
    </div>
  );
}
