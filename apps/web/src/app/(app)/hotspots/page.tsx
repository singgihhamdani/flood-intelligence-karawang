import { Suspense } from "react";

import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { HotspotsPageClient } from "@/features/hotspots/hotspots-page";

export default function HotspotsPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-7xl p-4 md:p-6">
          <DataStateBoundary state="loading" title="Menyiapkan halaman titik rawan..." />
        </div>
      }
    >
      <HotspotsPageClient />
    </Suspense>
  );
}
