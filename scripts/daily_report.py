from __future__ import annotations

import csv
import io
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from football_intelligence.model import HistoricalCornerModel

BASE = "https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/ENG_1_premier-league"
RESULTS_URL = f"{BASE}/results_2627.csv"
FIXTURES_URL = f"{BASE}/fixtures_2627.csv"
OUT = Path("reports/latest.md")


def read_csv(url: str) -> pd.DataFrame:
    request = urllib.request.Request(url, headers={"User-Agent": "football-match-intelligence/0.1"})
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read().decode("utf-8-sig")
    return pd.read_csv(io.StringIO(raw))


def main() -> None:
    results = read_csv(RESULTS_URL)
    fixtures = read_csv(FIXTURES_URL)
    required = {"date", "home", "away", "home_corners", "away_corners"}
    missing = required - set(results.columns)
    if missing:
        raise ValueError(f"Upstream results missing columns: {sorted(missing)}")

    results = results.dropna(subset=["date", "home", "away", "home_corners", "away_corners"]).copy()
    results["date"] = pd.to_datetime(results["date"], utc=True, errors="coerce")
    results["home_corners"] = pd.to_numeric(results["home_corners"], errors="coerce")
    results["away_corners"] = pd.to_numeric(results["away_corners"], errors="coerce")
    results = results.dropna(subset=["date", "home_corners", "away_corners"])
    results = results[(results.home_corners >= 0) & (results.away_corners >= 0)]
    history = results.rename(columns={"home": "home_team", "away": "away_team"})[
        ["date", "home_team", "away_team", "home_corners", "away_corners"]
    ].sort_values("date")

    now = pd.Timestamp(datetime.now(timezone.utc)).normalize()
    history = history[history.date < now]
    if len(history) < 30:
        raise RuntimeError(f"Only {len(history)} usable historical matches; need at least 30.")

    fixtures["date"] = pd.to_datetime(fixtures["date"], utc=True, errors="coerce")
    fixtures = fixtures.dropna(subset=["date", "home", "away"])
    fixtures = fixtures[fixtures.date >= now].sort_values(["date", "time"] if "time" in fixtures else ["date"])
    model = HistoricalCornerModel().fit(history)

    lines = [
        "# Premier League — otomatik korner raporu",
        "",
        f"Üretim zamanı (UTC): {datetime.now(timezone.utc):%Y-%m-%d %H:%M}",
        f"Kaynak: [open-matchday]({BASE}/results_2627.csv) — ücretsiz, API anahtarsız.",
        f"Kullanılan geçmiş maç: {len(history)}",
        "",
        "> Bu rapor istatistiksel ön elemedir; doğrulanmış bahis avantajı değildir. Bu veri kaynağında canlı bahis oranı yoktur. Oran görülmeden 'oyna' kararı verilmez.",
        "",
    ]

    if fixtures.empty:
        lines += ["Şu anda listelenmiş gelecek fikstür bulunamadı."]
    else:
        lines += ["| Tarih | Maç | Beklenen korner | 8.5 Üst | 9.5 Üst | 10.5 Üst | 9.5 için adil oran* |",
                  "|---|---|---:|---:|---:|---:|---:|"]
        for f in fixtures.itertuples(index=False):
            forecast = model.predict(str(f.home), str(f.away))
            p85 = forecast.over_probabilities[8.5]
            p95 = forecast.over_probabilities[9.5]
            p105 = forecast.over_probabilities[10.5]
            fair = (1 / p95) if p95 > 0 else float("inf")
            date = f.date.strftime("%d.%m.%Y")
            lines.append(
                f"| {date} | {f.home} – {f.away} | {forecast.total_mean:.2f} | "
                f"{p85:.1%} | {p95:.1%} | {p105:.1%} | {fair:.2f} |"
            )
        lines += ["", "*Adil oran = model olasılığının başa baş oranı (marj ve model belirsizliği hariç). Gerçek oran bundan yüksek olsa bile tek başına bahis önerisi sayılmaz."]

    lines += [
        "",
        "## Veri kalitesi notu",
        f"- Kaynaktan alınan oynanmış maçların köşeleri boş olmayan {len(history)} satırı kullanıldı.",
        "- Tahminler yalnızca rapor üretim tarihinden önce tamamlanmış maçları kullanır.",
        "- Aynı gün oynanacak maçların sonuçları modele dahil edilmez.",
        "- Model şu an basit takım-içi geçmiş ortalamaları kullanan başlangıç modelidir; henüz gerçek bahis kârlılığı kanıtlanmamıştır.",
        "",
        "Veri kaynağı: [open-matchday GitHub deposu](https://github.com/oladeeayo/open-matchday). Kişisel/ticari olmayan kullanım ve kaynak atfı koşullarına tabidir.",
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}; history={len(history)}; upcoming={len(fixtures)}")


if __name__ == "__main__":
    main()
