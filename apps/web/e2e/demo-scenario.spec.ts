import { expect, test } from "@playwright/test";

const ANALYST_EMAIL = process.env.DEMO_ANALYST_EMAIL ?? "analyst@karawang.local";
const ANALYST_PASSWORD = process.env.DEMO_ANALYST_PASSWORD ?? "KarawangAnalyst#2026";
const SKIP_MUTATIONS = process.env.PLAYWRIGHT_SKIP_MUTATIONS === "true";

test.describe("PROTOTYPE_PLAN §7 — Skenario Demo 9 Langkah", () => {
  test("menjalankan alur end-to-end tanpa error pada 1366x768", async ({ page }) => {
    const pageErrors: string[] = [];
    const apiServerErrors: string[] = [];

    page.on("pageerror", (err) => {
      pageErrors.push(err.message);
    });
    page.on("response", (resp) => {
      if (resp.url().includes("/api/v1/") && resp.status() >= 500) {
        apiServerErrors.push(`${resp.status()} ${resp.url()}`);
      }
    });

    // 1. Login sebagai analyst
    await test.step("1. Login sebagai analyst", async () => {
      await page.goto("/login");
      await expect(page.getByText("Prototype — data non-resmi")).toBeVisible();
      await page.locator("#email").fill(ANALYST_EMAIL);
      await page.locator("#password").fill(ANALYST_PASSWORD);
      await page.getByRole("button", { name: /^Masuk$/ }).click();
      await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 20_000 });

      const protoBanner = page.getByRole("status", { name: "Banner status prototype" });
      await expect(protoBanner).toContainText("Prototype — data non-resmi");
    });

    // 2. Overview
    await test.step("2. Overview: KPI, 5 desa teratas, status data, modal keterbatasan", async () => {
      await page.goto("/overview");
      await expect(
        page.getByRole("heading", { name: /Overview — Kabupaten Karawang/ }),
      ).toBeVisible();
      await expect(page.getByText("Prototype P5")).toBeVisible();
      await expect(page.getByText(/dataset terimpor/)).toBeVisible();
      await expect(page.getByText("5 Desa Teratas (Permukiman & Campuran)")).toBeVisible();
      await expect(page.getByText("Antrean Review & Verifikasi Analis")).toBeVisible();

      // Buka & tutup ringkasan keterbatasan prototype via Escape
      await page.getByRole("button", { name: "Keterbatasan" }).click();
      const dialog = page.getByRole("dialog", { name: /Ringkasan Keterbatasan Prototype/ });
      await expect(dialog).toBeVisible();
      await expect(dialog).toContainText("Bukan peta resmi rawan banjir BPBD/BNPB");
      await page.keyboard.press("Escape");
      await expect(dialog).toBeHidden();
    });

    // 3. Map Explorer (3D / fallback, preset kamera, layer, opacity, legenda, metadata)
    await test.step("3. Map Explorer: 3D/fallback, preset kamera, layer, legenda & metadata", async () => {
      await page.goto("/map");
      await expect(page.getByLabel("Manajer Layer Peta")).toBeVisible();

      // Pastikan shell map-centric tidak menimbulkan scroll vertikal di 1366x768
      const overflowPx = await page.evaluate(
        () => document.documentElement.scrollHeight - window.innerHeight,
      );
      expect(overflowPx).toBeLessThanOrEqual(2);

      // Tunggu daftar layer tersedia
      const firstEnabledCheckbox = page
        .locator('aside input[type="checkbox"]:not([disabled])')
        .first();
      await expect(firstEnabledCheckbox).toBeVisible();

      // Aktifkan 3D (hormati fallback 2D bila WebGL lemah / SwiftShader)
      const overrideBtn = page.getByRole("button", { name: "Tetap coba 3D" });
      const btn3d = page.getByRole("button", { name: "3D", exact: true });
      if (await overrideBtn.isVisible().catch(() => false)) {
        await overrideBtn.click();
      } else if (await btn3d.isEnabled()) {
        await btn3d.click();
      }

      if (await btn3d.isEnabled()) {
        await expect(page.locator("#terrain-exag")).toBeVisible();
      }

      // Uji preset kamera: Pesisir Utara, Koridor Citarum, DAS Citarum, Dari Atas
      const presetSelect = page.locator("#camera-preset-select");
      await expect(presetSelect).toBeVisible();
      await presetSelect.selectOption("pesisir_utara");
      await presetSelect.selectOption("koridor_citarum");
      await presetSelect.selectOption("citarum");
      await presetSelect.selectOption("topdown");

      // Nyalakan layer batas/DAS/sungai/titik rawan bila belum aktif
      const targetLabels = ["DAS", "Sungai", "Titik Rawan"];
      for (const keyword of targetLabels) {
        const cb = page.locator(
          `aside input[type="checkbox"][aria-label*="${keyword}"]:not([disabled])`,
        );
        if ((await cb.count()) > 0 && !(await cb.first().isChecked())) {
          await cb.first().check();
        }
      }

      // Ubah opacity pada salah satu layer aktif
      const opacitySlider = page.locator('aside input[type="range"][id^="opacity-"]').first();
      if (await opacitySlider.isVisible()) {
        await opacitySlider.fill("75");
      }

      // Verifikasi legenda & panel metadata
      await expect(page.getByRole("button", { name: /Legenda \(\d+\)/ })).toBeVisible();
      await page.locator('aside button[aria-label^="Lihat metadata"]').first().click();
      await expect(page.getByLabel("Panel Metadata Layer dan Inspector Fitur")).toBeVisible();
      await expect(page.getByText("Keterbatasan Data")).toBeVisible();
    });

    // 4. Filter titik rawan: permukiman & kelas bukti >= terindikasi satelit
    await test.step("4. Filter titik rawan (permukiman, >= terindikasi satelit)", async () => {
      await page.goto("/hotspots");
      await expect(page.getByRole("heading", { name: "Titik Rawan Genangan" })).toBeVisible();
      await expect(page.getByText("Permukiman & Campuran (Aktif)")).toBeVisible();
      await expect(page.getByText("Poligon Sawah (Terpisah)")).toBeVisible();

      await page.getByLabel("Filter konteks lahan").selectOption("settlement");
      await page.getByLabel("Filter kelas bukti").selectOption("at_least_satellite");
      await expect(page.locator("button", { hasText: "KRW-HS-" }).first()).toBeVisible();
    });

    // 5. Detail titik rawan
    await test.step("5. Detail titik rawan: frekuensi deskriptif, E3, paparan & alasan", async () => {
      await page.locator("button", { hasText: "KRW-HS-" }).first().click();
      await expect(page.getByText("Alasan Klasifikasi (Transparan)")).toBeVisible();
      await expect(page.getByText("Bukti E1 — Arsip Sentinel-1 (3 Tahun)")).toBeVisible();
      await expect(page.getByText("Deskriptif · Bukan probabilitas")).toBeVisible();
      await expect(page.getByText(/Terdeteksi pada \d+ dari \d+ akuisisi/)).toBeVisible();
      await expect(page.getByText("Indikator Fisik E3 (Topografi & Sungai)")).toBeVisible();
      await expect(page.getByText("Estimasi Paparan di Poligon Ini")).toBeVisible();
      await expect(page.getByText(/Bukan data korban terdampak aktual/)).toBeVisible();
    });

    // 6. Review dengan alasan wajib (round-trip aman: under_review -> unreviewed)
    await test.step("6. Review analis dengan alasan wajib & audit", async () => {
      if (SKIP_MUTATIONS) {
        return;
      }

      // Pilih kandidat berstatus unreviewed agar transisi round-trip selalu bersih
      await page.getByLabel("Filter status review").selectOption("unreviewed");
      const candidate = page.locator("button", { hasText: "KRW-HS-" }).first();
      await expect(candidate).toBeVisible();
      await candidate.click();

      const statusSelect = page.locator("#review-status-select");
      await expect(statusSelect).toBeVisible();
      await statusSelect.selectOption("under_review");
      await page
        .locator("#review-reason-input")
        .fill("Smoke test Playwright P5 — uji transisi review ber-audit.");
      await page.getByRole("button", { name: "Simpan Keputusan Review" }).click();
      await expect(
        page.getByText("Review tersimpan dan tercatat permanen di audit log."),
      ).toBeVisible();

      // Tunggu detail memuat ulang status under_review sehingga opsi unreviewed tersedia
      await expect(statusSelect.locator('option[value="unreviewed"]')).toBeAttached();
      await statusSelect.selectOption("unreviewed");
      await page
        .locator("#review-reason-input")
        .fill("Smoke test Playwright P5 — kembalikan ke status awal.");
      await page.getByRole("button", { name: "Simpan Keputusan Review" }).click();
      await expect(statusSelect.locator('option[value="under_review"]')).toBeAttached();
    });

    // 7. Peringkat desa -> terbang ke peta
    await test.step("7. Peringkat desa -> klik Terbang -> peta membuka bbox desa", async () => {
      await page.getByRole("tab", { name: /Peringkat Desa/ }).click();
      await expect(page.getByText("Peringkat Desa / Kelurahan Transparan")).toBeVisible();
      const flyLink = page.getByRole("link", { name: /^Terbang ke Desa/ }).first();
      await expect(flyLink).toBeVisible();
      await flyLink.click();
      await page.waitForURL((url) => url.pathname === "/map" && url.searchParams.has("bbox"));
      await expect(page.getByLabel("Manajer Layer Peta")).toBeVisible();
    });

    // 8. Curah hujan (sub-DAS hulu vs hilir & kecamatan)
    await test.step("8. Curah hujan: periode, sub-DAS hulu vs hilir & kecamatan", async () => {
      await page.goto("/rainfall");
      await expect(page.getByRole("heading", { name: /Curah Hujan — DAS Citarum/ })).toBeVisible();
      await expect(page.getByText(/Saguling–Cirata–Jatiluhur/)).toBeVisible();
      await expect(
        page.getByText("Perbandingan Hulu vs Zona Waduk vs Hilir vs DAS Lokal"),
      ).toBeVisible();

      await page.getByRole("button", { name: "1 Tahun" }).click();
      await page.getByRole("button", { name: /^Kecamatan \(/ }).click();
      await expect(page.locator("main svg").first()).toBeVisible();
    });

    // 9. Katalog Data
    await test.step("9. Katalog Data: sumber, periode, resolusi, lisensi, QA & label non-resmi", async () => {
      await page.goto("/data");
      await expect(page.getByRole("heading", { name: /Katalog Data & Kualitas/ })).toBeVisible();
      await expect(page.getByText("Sumber Non-resmi (Prototype)")).toBeVisible();
      await expect(page.getByText(/Lisensi:/).first()).toBeVisible();
      await expect(page.getByText(/Resolusi:/).first()).toBeVisible();

      const firstDatasetBtn = page.locator("main button[aria-pressed]").first();
      await expect(firstDatasetBtn).toBeVisible();
      await firstDatasetBtn.click();
      await expect(page.getByText("Metadata, Versi & Hasil QA")).toBeVisible();
      await expect(page.getByText(/Pemeriksaan Kualitas \(\d+\)/)).toBeVisible();
    });

    expect(pageErrors, `Uncaught page errors: ${pageErrors.join("; ")}`).toEqual([]);
    expect(apiServerErrors, `API 5xx errors: ${apiServerErrors.join("; ")}`).toEqual([]);
  });

  test("halaman modul lanjutan menampilkan status Coming later secara jujur", async ({ page }) => {
    for (const route of ["/forecasting", "/early-warning", "/scenarios"]) {
      await page.goto(route);
      await expect(page.getByText("Prototype — data non-resmi")).toBeVisible();
      await expect(
        page.getByText(/Dijadwalkan pada|Data belum tersedia|Coming later/).first(),
      ).toBeVisible();
    }
  });
});
