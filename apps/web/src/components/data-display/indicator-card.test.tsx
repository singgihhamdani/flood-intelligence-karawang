import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { IndicatorCard } from "./indicator-card";

afterEach(() => {
  cleanup();
});

describe("IndicatorCard data-truthful invariants", () => {
  it("never renders a numeric value when status is unavailable (even if value=0 is passed)", () => {
    render(
      <IndicatorCard
        label="Titik Rawan Terkonfirmasi"
        status="unavailable"
        value={0}
        unit="lokasi"
        unavailableReason="Menunggu impor PD-08 dan PD-13."
      />,
    );

    expect(screen.getAllByText("Data belum tersedia").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Menunggu impor PD-08 dan PD-13.")).toBeInTheDocument();
    expect(screen.queryByText(/^0$/)).not.toBeInTheDocument();
  });

  it("renders formatted value, unit, data origin, and prototype non-official badge when available", () => {
    render(
      <IndicatorCard
        label="Fasilitas Penting"
        status="available"
        value={1928}
        unit="titik"
        source="OSM Overpass"
        period="Snapshot 2026"
        dataOrigin="reported"
        prototypeSource={true}
        updatedAt="2026-12-16T08:00:00Z"
      />,
    );

    expect(screen.getByText("1.928")).toBeInTheDocument();
    expect(screen.getByText("titik")).toBeInTheDocument();
    expect(screen.getByText("Laporan")).toBeInTheDocument();
    expect(screen.getByText("Non-resmi (prototype)")).toBeInTheDocument();
    expect(screen.getByText("16 Des 2026, 15:00 WIB")).toBeInTheDocument();
  });

  it("renders an accessible navigation link and micro-action when href is provided", () => {
    render(
      <IndicatorCard
        label="Kejadian Banjir Tercatat"
        status="unavailable"
        value={null}
        href="/hotspots?tab=events"
        actionLabel="Catat kejadian manual"
        unavailableReason="Belum ada catatan kejadian diimpor."
      />,
    );

    const link = screen.getByRole("link", {
      name: "Kejadian Banjir Tercatat — Catat kejadian manual",
    });
    expect(link).toHaveAttribute("href", "/hotspots?tab=events");
    expect(screen.getByText("Catat kejadian manual")).toBeInTheDocument();
  });
});
