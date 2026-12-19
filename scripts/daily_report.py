from __future__ import annotations

import io
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from football_intelligence.evaluation import summarize, walk_forward
from football_intelligence.model import HistoricalCornerModel

BASE = "https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/ENG_1_premier-league"
RESULTS_URL = f"{BASE}/results_2627.csv"
FIXTURES_URL = f"{BASE}/fixtures_2627.csv"
OUT = Path("reports/latest.md")
MIN_HISTORY = 30
LOOKAHEAD_DAYS = 7


def read_csv(url: str) -> pd.DataFrame:
    request = urllib.request.Request(
        url, headers={"User-Agent": "football-match-intelligence/0.2"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read().decode("utf-8-sig")
    return pd.read_csv(io.StringIO(raw))


def main() -> None:
    raw_results = read_csv(RESULTS_URL)
    fixtures = read_csv(FIXTURES_URL)
    required = {"date", "home", "away", "home_corners", "away_corners"}
    missing = required - set(raw_results.columns)
    if missing:
        raise ValueError(f"Upstream results missing columns: {sorted(missing)}")
    fixture_required = {"date", "home", "away"}
    missing_fixtures = fixture_required - set(fixtures.columns)
    if missing_fixtures:
        raise ValueError(f"Upstream fixtures missing columns: {sorted(missing_fixtures)}")

    report_date = pd.Timestamp(datetime.now(UTC)).normalize()
    report_end = report_date + pd.Timedelta(days=LOOKAHEAD_DAYS)
    total_result_rows = len(raw_results)
    results = raw_results.dropna(
        subset=["date", "home", "away", "home_corners", "away_corners"]
    ).copy()
    results["date"] = pd.to_datetime(results["date"], utc=True, errors="coerce")
    results["home_corners"] = pd.to_numeric(results["home_corners"], errors="coerce")
    results["away_corners"] = pd.to_numeric(results["away_corners"], errors="coerce")
    results = results.dropna(subset=["date", "home_corners", "away_corners"])
    results = results[
        (results.home_corners >= 0)
        & (results.away_corners >= 0)
        & (results.home_corners.mod(1) == 0)
        & (results.away_corners.mod(1) == 0)
    ]
    results = results.drop_duplicates(subset=["date", "home", "away"])
    results = results[results.date < report_date]
    if len(results) < MIN_HISTORY:
        raise RuntimeError(
            f"Only {len(results)} usable completed matches; need at least {MIN_HISTORY}."
        )

    history = results.rename(columns={"home": "home_team", "away": "away_team"})[
        ["date", "home_team", "away_team", "home_corners", "away_corners"]
    ].sort_values("date").reset_index(drop=True)

    fixtures["date"] = pd.to_datetime(fixtures["date"], utc=True, errors="coerce")
    fixtures = fixtures.dropna(subset=["date", "home", "away"]).copy()
    fixtures = fixtures[
        (fixtures.date >= report_date) & (fixtures.date <= report_end)
    ]
    fixtures = fixtures.drop_duplicates(subset=["date", "home", "away"])
    fixtures = fixtures.sort_values(
        ["date", "time"] if "time" in fixtures else ["date"]
    )

    known_teams = set(history.home_team) | set(history.away_team)
    fixture_teams = set(fixtures.home) | set(fixtures.away)
    unknown_teams = sorted(fixture_teams - known_teams)
    if unknown_teams:
        raise RuntimeError(
            "Fixtures contain teams absent from completed league history: "
            + ", ".join(unknown_teams)
        )

    model = HistoricalCornerModel().fit(history)
    backtest = walk_forward(history, min_history=MIN_HISTORY, line=9.5)
    diagnostics = summarize(backtest)
    model_beats_baseline = (
        diagnostics.get("matches_evaluated", 0) >= 100
        and diagnostics.get("mae_total_corners", float("inf"))
        < diagnostics.get("baseline_mae_total_corners", float("-inf"))
        and diagnostics.get("rmse_total_corners", float("inf"))
        < diagnostics.get("baseline_rmse_total_corners", float("-inf"))
        and diagnostics.get("brier_over", float("inf"))
        < diagnostics.get("baseline_brier_over", float("-inf"))
        and diagnostics.get("log_loss_over", float("inf"))
        < diagnostics.get("baseline_log_loss_over", float("-inf"))
    )

    source_counts = (
        results["source"].fillna("unknown").value_counts().to_dict()
        if "source" in results.columns
        else {}
    )
    source_text = ", ".join(
        f"{name}: {count}" for name, count in sorted(source_counts.items())
    ) or "source breakdown unavailable"

    lines = [
        "# Premier League — korner araştırma raporu",
        "",
        f"Üretim zamanı (UTC): {datetime.now(UTC):%Y-%m-%d %H:%M}",
        f"Lig kapsamı: yalnızca Premier League, 2026/27 sezonu; sonraki {LOOKAHEAD_DAYS} gün.",
        f"Veri: [open-matchday]({RESULTS_URL}) — ücretsiz, API anahtarsız.",
        f"Geçerli geçmiş maç: {len(history)} / ham sonuç satırı: {total_result_rows}.",
        f"Sonuç satırı sağlayıcı dağılımı: {source_text}.",
        f"Negatif binom aşırı yayılım parametresi (eğitim verisinden): {model.dispersion:.3f}.",
        "",
        "> Önemli: Bu bir araştırma tahminidir. Olasılıklar henüz bağımsız bir test sezonunda kalibre edilmiş değildir. Bu rapor tek başına bahis önerisi veya kârlılık iddiası değildir.",
        "",
    ]
    if not model_beats_baseline:
        lines += [
            "> MODEL KAPISI KAPALI: Model, lig ortalaması baseline'ını tüm temel ölçümlerde geçemedi. Adil oran ve bahis sinyali üretilmiyor; olasılıklar yalnızca araştırma amaçlı gösteriliyor.",
            "",
        ]

    if fixtures.empty:
        lines.append(f"Önümüzdeki {LOOKAHEAD_DAYS} gün için fikstür bulunamadı.")
    else:
        lines += [
            "## Önümüzdeki 7 günün fikstür tahminleri",
            "",
        ]
        if model_beats_baseline:
            lines += [
                "| Tarih | Saat* | Maç | Ev korner | Dep korner | Toplam | 8.5 Üst | 9.5 Üst | 10.5 Üst | 9.5 adil oran** |",
                "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        else:
            lines += [
                "| Tarih | Saat* | Maç | Ev korner | Dep korner | Toplam | 8.5 Üst | 9.5 Üst | 10.5 Üst |",
                "|---|---:|---|---:|---:|---:|---:|---:|---:|",
            ]
        for fixture in fixtures.itertuples(index=False):
            forecast = model.predict(str(fixture.home), str(fixture.away))
            p85 = forecast.over_probabilities[8.5]
            p95 = forecast.over_probabilities[9.5]
            p105 = forecast.over_probabilities[10.5]
            kickoff = getattr(fixture, "time", "—")
            row = (
                f"| {fixture.date:%d.%m.%Y} | {kickoff} | "
                f"{fixture.home} – {fixture.away} | {forecast.home_mean:.2f} | "
                f"{forecast.away_mean:.2f} | {forecast.total_mean:.2f} | "
                f"{p85:.1%} | {p95:.1%} | {p105:.1%}"
            )
            if model_beats_baseline:
                fair = (1 / p95) if p95 > 0 else float("inf")
                row += f" | {fair:.2f} |"
            else:
                row += " |"
            lines.append(row)
        lines += [
            "",
            "*Kaynak saatleri CET-1 sabit saat standardındadır; resmî başlama saatiyle teyit edilmelidir.",
        ]
        if model_beats_baseline:
            lines.append("**Adil oran, model olasılığının matematiksel tersidir; bahis marjı ve model belirsizliği hariçtir.")

    lines += [
        "",
        "## Geçmişe dönük zaman sıralı test",
        "",
        f"- Test edilen maç: {diagnostics.get('matches_evaluated', 0)}",
        f"- Toplam korner MAE: {diagnostics.get('mae_total_corners', float('nan')):.3f}",
        f"- Toplam korner RMSE: {diagnostics.get('rmse_total_corners', float('nan')):.3f}",
        f"- Lig ortalaması baseline MAE / RMSE: {diagnostics.get('baseline_mae_total_corners', float('nan')):.3f} / {diagnostics.get('baseline_rmse_total_corners', float('nan')):.3f}",
        f"- 9.5 üst Brier skoru: {diagnostics.get('brier_over', float('nan')):.4f} (düşük daha iyi)",
        f"- 9.5 üst log loss: {diagnostics.get('log_loss_over', float('nan')):.4f} (düşük daha iyi)",
        f"- Lig ortalaması baseline Brier / Log Loss: {diagnostics.get('baseline_brier_over', float('nan')):.4f} / {diagnostics.get('baseline_log_loss_over', float('nan')):.4f}",
        f"- Gerçekleşen 9.5 üst oranı: {diagnostics.get('observed_over_rate', float('nan')):.1%}",
        f"- Ortalama tahmin edilen 9.5 üst olasılığı: {diagnostics.get('mean_predicted_over_probability', float('nan')):.1%}",
        "",
        "Bu test aynı sezonun geçmiş maçlarında genişleyen pencereyle yapılır; bağımsız sezon testi yerine geçmez. ROI, CLV ve bookmaker marjı bu veri setinde bulunmadığından hesaplanmaz.",
        "",
        "## Veri kalitesi ve kapsam",
        f"- Köşe istatistiği bulunan satır: {len(history)} / {total_result_rows} ({len(history) / max(total_result_rows, 1):.1%}).",
        "- Aynı tarihli maçlar tahmin edilirken o tarihin sonuçları eğitim verisine alınmaz.",
        "- Eksik köşe verisi sıfır kabul edilmez; geçersiz ve yinelenen satırlar dışarıda bırakılır.",
        "- Kaynak verisi günlük yenilenir; canlı skor veya canlı bahis oranı sağlamaz.",
        "- Kaynak dosyasındaki sağlayıcı alanı sonuç satırını belirtir; korner istatistiği için üst veri dokümantasyonundaki ayrı kaynak notları geçerlidir.",
        "- Şut ve isabetli şut alanları kaynakta bulunsa da bu sürümde tahmin modeli olarak kullanılmıyor.",
        "- Kadro, sakatlık, hava, taktik, oran ve kapanış çizgisi verileri henüz entegre değildir.",
        "",
        "Veri atfı: [open-matchday](https://github.com/oladeeayo/open-matchday). Kaynağın ticari olmayan kullanım koşullarına tabidir.",
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        f"Wrote {OUT}; history={len(history)}; upcoming={len(fixtures)}; "
        f"walk_forward={diagnostics.get('matches_evaluated', 0)}"
    )


if __name__ == "__main__":
    main()
