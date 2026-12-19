from __future__ import annotations

import io
import json
import os
import time
import urllib.request
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from zoneinfo import ZoneInfo

import pandas as pd

from football_intelligence.evaluation import summarize, walk_forward
from football_intelligence.model import HistoricalTeamCountModel
from football_intelligence.odds import (
    OddsAPIError,
    UKOddsClient,
    match_event,
    remove_overround,
)
from football_intelligence.paper import (
    add_predictions,
    load_ledger,
    settle_predictions,
    summarize_paper,
)

BASE = "https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/ENG_1_premier-league"
RESULTS_URL = f"{BASE}/results_2627.csv"
FIXTURES_URL = f"{BASE}/fixtures_2627.csv"
BUILD_URL = "https://raw.githubusercontent.com/oladeeayo/open-matchday/master/build_summary.json"
OFFICIAL_FIXTURES_URL = "https://www.premierleague.com/en/news/4675097"
OUT = Path("reports/latest.md")
PAPER_OUT = Path("reports/paper_predictions.csv")
MIN_HISTORY = 30
LOOKAHEAD_DAYS = 7
MIN_BACKTEST_MATCHES = 100
STAT_CONFIG = {
    "corners": {
        "home": "home_corners",
        "away": "away_corners",
        "line": 9.5,
        "label": "Korner",
    },
    "shots": {
        "home": "home_shots",
        "away": "away_shots",
        "line": 23.5,
        "label": "Şut",
    },
    "shots_on_target": {
        "home": "home_target",
        "away": "away_target",
        "line": 8.5,
        "label": "İsabetli şut",
    },
}


def read_text(url: str) -> str:
    request = urllib.request.Request(
        url, headers={"User-Agent": "football-match-intelligence/1.0"}
    )
    last_error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read().decode("utf-8-sig")
        except (URLError, TimeoutError, UnicodeDecodeError) as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2**attempt)
    raise RuntimeError(f"Could not download upstream data: {url}") from last_error


def read_csv(url: str) -> pd.DataFrame:
    return pd.read_csv(io.StringIO(read_text(url)))


def parse_source_kickoff(date_value, time_value) -> datetime | None:
    """Source times use a fixed UTC+1 convention, not Europe/London local time."""
    if pd.isna(date_value) or pd.isna(time_value) or not str(time_value).strip():
        return None
    date_text = pd.Timestamp(date_value).strftime("%Y-%m-%d")
    time_text = str(time_value).strip()
    try:
        source_local = datetime.strptime(
            f"{date_text} {time_text}", "%Y-%m-%d %H:%M"
        ).replace(tzinfo=timezone(timedelta(hours=1)))
    except ValueError:
        return None
    return source_local.astimezone(UTC)


def prepare_stat_history(
    results: pd.DataFrame,
    home_column: str,
    away_column: str,
    cutoff: pd.Timestamp,
) -> tuple[pd.DataFrame, dict]:
    required = {"date", "home", "away", home_column, away_column}
    missing = required - set(results.columns)
    if missing:
        raise ValueError(f"Upstream results missing columns: {sorted(missing)}")

    selected_columns = ["date", "home", "away", home_column, away_column]
    if home_column == "home_target" and {"home_shots", "away_shots"}.issubset(results.columns):
        selected_columns.extend(["home_shots", "away_shots"])
    frame = results[selected_columns].copy()
    frame["date"] = pd.to_datetime(frame["date"], utc=True, errors="coerce")
    frame["home"] = frame["home"].astype("string").str.strip()
    frame["away"] = frame["away"].astype("string").str.strip()
    frame = frame.dropna(subset=["date", "home", "away"])
    frame = frame[
        frame["home"].ne("") & frame["away"].ne("") & frame["home"].ne(frame["away"])
    ]
    frame = frame[frame["date"] < cutoff]

    invalid_count = 0
    for column in (home_column, away_column):
        original = frame[column]
        numeric = pd.to_numeric(original, errors="coerce").astype("float64")
        bad_text = original.notna() & numeric.isna()
        values = numeric.to_numpy(dtype=float, na_value=float("nan"))
        invalid = bad_text.to_numpy() | (
            np_isfinite(values) & ((values < 0) | (values % 1 != 0))
        )
        invalid_count += int(invalid.sum())
        numeric.loc[invalid] = float("nan")
        frame[column] = numeric

    if home_column == "home_target":
        for target_column, shots_column in (
            ("home_target", "home_shots"),
            ("away_target", "away_shots"),
        ):
            if shots_column in frame:
                target_values = pd.to_numeric(frame[target_column], errors="coerce")
                shot_values = pd.to_numeric(frame[shots_column], errors="coerce")
                impossible = target_values.notna() & shot_values.notna() & (
                    target_values > shot_values
                )
                invalid_count += int(impossible.sum())
                frame.loc[impossible, target_column] = float("nan")

    before = len(frame)
    frame = frame.dropna(subset=[home_column, away_column])
    frame = frame.drop_duplicates(subset=["date", "home", "away"])
    history = frame.rename(columns={
        "home": "home_team",
        "away": "away_team",
    })[["date", "home_team", "away_team", home_column, away_column]]
    coverage = {
        "available": len(history),
        "candidate_rows": before,
        "invalid_values": invalid_count,
    }
    return history.sort_values("date").reset_index(drop=True), coverage


def np_isfinite(values):
    import numpy as np
    return np.isfinite(values)


def load_source_metadata() -> dict:
    try:
        return json.loads(read_text(BUILD_URL))
    except (RuntimeError, json.JSONDecodeError, UnicodeDecodeError):
        return {}


def fetch_corner_odds(fixtures: pd.DataFrame, now: datetime) -> tuple[dict, str]:
    api_key = os.getenv("UKODDS_API_KEY", "").strip()
    if not api_key:
        return {}, "Oran API anahtarı ayarlanmamış; oranlar alınmadı."
    if fixtures.empty:
        return {}, "Yakın başlama saatli maç olmadığı için oran sorgusu yapılmadı."

    client = UKOddsClient(api_key)
    near_fixtures = fixtures[
        fixtures["kickoff_utc"].map(lambda kickoff: kickoff <= now + timedelta(hours=48))
    ]
    if near_fixtures.empty:
        return {}, "Ücretsiz kota korunması için yalnızca sonraki 48 saatte başlayacak maçlar sorgulanır."

    try:
        events = client.list_prematch_events(
            near_fixtures["kickoff_utc"].min().date(),
            near_fixtures["kickoff_utc"].max().date(),
        )
        odds_by_fixture = {}
        for fixture in near_fixtures.itertuples(index=False):
            event = match_event(events, str(fixture.home), str(fixture.away))
            key = (str(fixture.home), str(fixture.away))
            if event is None:
                odds_by_fixture[key] = []
                continue
            odds_by_fixture[key] = client.total_corner_odds(event["event_id"])
        return odds_by_fixture, (
            "UK Odds API ücretsiz katmanı: 10Bet ve BetFred; yalnızca maç toplam korneri "
            "ve sonraki 48 saat içindeki fikstürler sorgulanır."
        )
    except OddsAPIError as exc:
        return {}, f"Oran sağlayıcısı yanıt vermedi: {exc}"


def odds_timestamp_is_fresh(value, now: datetime) -> bool:
    if not value:
        return False
    captured = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(captured):
        return False
    age = pd.Timestamp(now) - captured
    return timedelta(minutes=-5) <= age <= timedelta(hours=1)


def format_forecast(forecast, line: float) -> str:
    probability = forecast.over_probabilities[line]
    return (
        f"{forecast.home_mean:.1f}/{forecast.away_mean:.1f} "
        f"({forecast.total_mean:.1f}; P(>{line:.1f}) {probability:.1%}; "
        f"nH/nA {forecast.home_sample}/{forecast.away_sample})"
    )


def main() -> None:
    now = datetime.now(UTC)
    today = pd.Timestamp(now.date(), tz="UTC")

    raw_results = read_csv(RESULTS_URL)
    all_results = raw_results.copy()
    raw_fixtures = read_csv(FIXTURES_URL)
    metadata = load_source_metadata()

    fixture_required = {"date", "home", "away", "time"}
    missing_fixtures = fixture_required - set(raw_fixtures.columns)
    if missing_fixtures:
        raise ValueError(f"Upstream fixtures missing columns: {sorted(missing_fixtures)}")

    results_dates = pd.to_datetime(raw_results["date"], utc=True, errors="coerce")
    if results_dates.isna().any():
        raise ValueError("Upstream results contain invalid dates.")
    latest_result_date = results_dates.max()
    raw_results = raw_results.loc[results_dates < today].copy()

    histories = {}
    models = {}
    diagnostics = {}
    for name, config in STAT_CONFIG.items():
        history, coverage = prepare_stat_history(
            raw_results, config["home"], config["away"], today
        )
        if len(history) < MIN_HISTORY:
            histories[name] = (history, coverage)
            continue
        model = HistoricalTeamCountModel(config["home"], config["away"]).fit(history)
        models[name] = model
        backtest = walk_forward(
            history,
            min_history=MIN_HISTORY,
            line=config["line"],
            home_column=config["home"],
            away_column=config["away"],
        )
        diagnostics[name] = summarize(backtest)
        coverage["backtest_matches"] = diagnostics[name].get("matches_evaluated", 0)
        coverage["model_dispersion"] = model.dispersion
        histories[name] = (history, coverage)

    if "corners" not in models:
        raise RuntimeError("Insufficient valid Premier League corner history.")

    fixtures = raw_fixtures.copy()
    fixtures["date"] = pd.to_datetime(fixtures["date"], utc=True, errors="coerce")
    fixtures["home"] = fixtures["home"].astype("string").str.strip()
    fixtures["away"] = fixtures["away"].astype("string").str.strip()
    fixtures = fixtures.dropna(subset=["date", "home", "away", "time"])
    fixtures = fixtures[
        fixtures["home"].ne("") & fixtures["away"].ne("") & fixtures["home"].ne(fixtures["away"])
    ].copy()
    fixtures["kickoff_utc"] = [
        parse_source_kickoff(date_value, time_value)
        for date_value, time_value in zip(fixtures["date"], fixtures["time"])
    ]
    fixtures = fixtures.dropna(subset=["kickoff_utc"])
    fixtures = fixtures[
        (fixtures["kickoff_utc"] > now)
        & (fixtures["kickoff_utc"] <= now + timedelta(days=LOOKAHEAD_DAYS))
    ]
    fixtures = fixtures.drop_duplicates(subset=["date", "home", "away"])
    fixtures = fixtures.sort_values("kickoff_utc").reset_index(drop=True)

    known_teams = set(histories["corners"][0]["home_team"]) | set(
        histories["corners"][0]["away_team"]
    )
    unknown_teams = sorted(
        (set(fixtures["home"]) | set(fixtures["away"])) - known_teams
    )
    if unknown_teams:
        raise RuntimeError(
            "Upcoming fixtures contain teams absent from historical data: "
            + ", ".join(unknown_teams)
        )

    ledger = load_ledger(PAPER_OUT)
    ledger = settle_predictions(ledger, all_results, STAT_CONFIG, now.isoformat())
    ledger = add_predictions(ledger, fixtures, models, STAT_CONFIG, now.isoformat())
    PAPER_OUT.parent.mkdir(parents=True, exist_ok=True)
    paper_temporary = PAPER_OUT.with_suffix(".csv.tmp")
    ledger.to_csv(paper_temporary, index=False)
    paper_temporary.replace(PAPER_OUT)
    paper_diagnostics = summarize_paper(ledger)
    settled_count = int(ledger["actual_total"].notna().sum())
    pending_count = int(ledger["actual_total"].isna().sum())

    build_time = pd.to_datetime(metadata.get("generated_utc"), utc=True, errors="coerce")
    build_age_hours = (
        (pd.Timestamp(now) - build_time).total_seconds() / 3600
        if not pd.isna(build_time)
        else None
    )
    result_age_days = (today - latest_result_date.normalize()).days
    stale_warnings = []
    if build_age_hours is None:
        stale_warnings.append("Kaynak build zaman damgası doğrulanamadı.")
    elif build_age_hours > 36:
        stale_warnings.append(f"Kaynak derlemesi {build_age_hours:.1f} saattir güncellenmemiş.")
    if result_age_days > 8:
        stale_warnings.append(f"Son tamamlanmış maç verisi {result_age_days} gün eski.")

    lines = [
        "# Premier League — maç istatistikleri araştırma raporu",
        "",
        f"Üretim zamanı: {now:%Y-%m-%d %H:%M} UTC",
        f"Kapsam: yalnızca Premier League 2026/27; üretim anından sonraki {LOOKAHEAD_DAYS} gün.",
        f"Sonuç verisi: [open-matchday]({RESULTS_URL})",
        f"Fikstür verisi: [open-matchday]({FIXTURES_URL})",
        f"Resmî fikstür kontrolü: [Premier League]({OFFICIAL_FIXTURES_URL})",
        f"Kaynak son derleme: {metadata.get('generated_utc', 'bilinmiyor')}",
        f"Kaynakta son tamamlanmış maç tarihi: {latest_result_date:%Y-%m-%d} ({result_age_days} gün önce).",
        "",
        "> Bu rapor maç öncesi istatistik araştırmasıdır. Model olasılıkları bahis tavsiyesi değildir; henüz bağımsız sezon doğrulaması ve ileriye dönük kâğıt üzerinde takip tamamlanmamıştır.",
        "",
    ]
    if stale_warnings:
        lines += ["## Veri uyarıları", ""] + [f"- {warning}" for warning in stale_warnings] + [""]
    odds_by_fixture, odds_status = fetch_corner_odds(fixtures, now)

    if fixtures.empty:
        lines += [f"Önümüzdeki {LOOKAHEAD_DAYS} gün içinde henüz başlamamış fikstür bulunamadı.", ""]
    else:
        lines += [
            "## Yaklaşan maçlar",
            "",
            "| Tarih | Türkiye saati | İngiltere saati | Maç | Korner: ev/deplasman (toplam; üst olasılığı) | Şut: ev/deplasman (toplam; üst olasılığı) | İsabetli şut: ev/deplasman (toplam; üst olasılığı) |",
            "|---|---:|---:|---|---:|---:|---:|",
        ]
        for fixture in fixtures.itertuples(index=False):
            kickoff = fixture.kickoff_utc
            tr_time = kickoff.astimezone(ZoneInfo("Europe/Istanbul")).strftime("%d.%m %H:%M")
            uk_time = kickoff.astimezone(ZoneInfo("Europe/London")).strftime("%d.%m %H:%M")
            forecasts = {}
            for name, model in models.items():
                forecasts[name] = model.predict(
                    str(fixture.home),
                    str(fixture.away),
                    lines=(STAT_CONFIG[name]["line"],),
                )
            corners = format_forecast(forecasts["corners"], 9.5)
            shots = (
                format_forecast(forecasts["shots"], 23.5)
                if "shots" in forecasts else "Yetersiz veri"
            )
            sot = (
                format_forecast(forecasts["shots_on_target"], 8.5)
                if "shots_on_target" in forecasts else "Yetersiz veri"
            )
            if "shots" in forecasts and "shots_on_target" in forecasts:
                shot_forecast = forecasts["shots"]
                sot_forecast = forecasts["shots_on_target"]
                if (
                    sot_forecast.home_mean > shot_forecast.home_mean
                    or sot_forecast.away_mean > shot_forecast.away_mean
                ):
                    sot = "Tutarlılık kontrolü başarısız"
            lines.append(
                f"| {kickoff:%d.%m.%Y} | {tr_time} | {uk_time} | "
                f"{fixture.home} – {fixture.away} | {corners} | {shots} | {sot} |"
            )
        lines += [
            "",
            "Saatler kaynak dosyanın sabit UTC+1 saatinden Türkiye ve İngiltere yerel saatlerine çevrilmiştir. Resmî fikstür değişiklikleri ayrıca kontrol edilmelidir.",
            "nH/nA, ev sahibi takımın iç saha ve deplasman takımının deplasman maç sayısıdır. Olasılıklar henüz kalibre edilmiş bahis olasılıkları değildir.",
            "",
        ]

    lines += ["## Gerçek maç toplam korner oranları", "", f"- {odds_status}", ""]
    if not odds_by_fixture:
        lines.append("- Bu rapor çalışmasında doğrulanmış bookmaker oranı alınamadı.")
    else:
        odds_rows = []
        for fixture in fixtures.itertuples(index=False):
            key = (str(fixture.home), str(fixture.away))
            records = odds_by_fixture.get(key, [])
            grouped = {}
            for record in records:
                if not odds_timestamp_is_fresh(record.get("captured_at"), now):
                    continue
                group_key = (
                    record.get("bookmaker_code"),
                    record["bookmaker_name"],
                    record["line"],
                )
                grouped.setdefault(group_key, {})[record["selection"].lower()] = record
            for (_bookmaker_code, bookmaker, line), prices in sorted(
                grouped.items(),
                key=lambda item: (str(item[0][1]), item[0][2], str(item[0][0])),
            ):
                over = prices.get("over")
                under = prices.get("under")
                if over is None and under is None:
                    continue
                no_vig = "—"
                model_probability = "—"
                if over is not None and under is not None:
                    no_vig = f"{remove_overround(over['odds'], under['odds']):.1%}"
                    model_probability = (
                        f"{models['corners'].predict(str(fixture.home), str(fixture.away), lines=(line,)).over_probabilities[line]:.1%}"
                    )
                over_price = f"{over['odds']:.2f}" if over else "—"
                under_price = f"{under['odds']:.2f}" if under else "—"
                captured = (over or under).get("captured_at") or "zaman damgası yok"
                odds_rows.append(
                    f"| {fixture.home} – {fixture.away} | {line:.1f} | {bookmaker} | "
                    f"{over_price} | {under_price} | {no_vig} | {model_probability} | {captured} |"
                )
        if odds_rows:
            lines += [
                "| Maç | Çizgi | Bookmaker | Üst | Alt | Marjdan arındırılmış üst | Model üst olasılığı | Alınma zamanı |",
                "|---|---:|---|---:|---:|---:|---:|---|",
                *odds_rows,
            ]
        else:
            lines.append("- Yakın maçlar için toplam korner marketi bulunamadı.")
    lines += [
        "",
        "Yalnızca zaman damgası son bir saat içinde olan fiyatlar gösterilir. Marjdan arındırılmış olasılık aynı bookmaker ve aynı çizgideki üst/alt fiyatlarından hesaplanır. Model olasılıkları doğrulanmış bahis avantajı değildir; bu tablo tek başına bahis kararı oluşturmaz.",
        "",
    ]

    lines += [
        "## İleriye dönük kâğıt üzerinde test",
        "",
        f"- Kaydedilmiş ilk tahmin: {len(ledger)}",
        f"- Sonuçla eşleşip kapanan tahmin: {settled_count}",
        f"- Bekleyen tahmin: {pending_count}",
        "- Aynı maç/istatistik/çizgi için ilk kaydedilen tahmin değiştirilmez; maç sonucu kaynakta görününce kapanır.",
        "",
    ]
    for name, config in STAT_CONFIG.items():
        result = paper_diagnostics.get(name)
        if result:
            lines += [
                f"### {config['label']}",
                f"- Kapanan maç: {result['matches_settled']}",
                f"- İleri test MAE: {result['mae_total']:.3f}; lig ortalaması MAE: {result['baseline_mae_total']:.3f}",
                f"- İleri test Brier: {result['brier_over']:.4f}; Poisson Brier: {result['poisson_brier_over']:.4f}; lig ortalaması Brier: {result['baseline_brier_over']:.4f}",
                "",
            ]
        else:
            lines += [f"### {config['label']}", "- Henüz sonuçla kapanmış ileri test maçı yok.", ""]

    lines += [
        "## Bahis kararı",
        "",
        "- **NO BET / yalnızca araştırma.** Bu sürüm otomatik bahis önerisi veya kupon talimatı üretmez.",
        f"- İleriye dönük testte kapanan tahmin sayısı: {settled_count}; güvenilir bir karar eşiği için henüz yeterli değil.",
        "- Yalnızca tek sezon verisi mevcut; bağımsız sezon testi ve olasılık kalibrasyonu tamamlanmadı.",
        "- Gerçek oranlar olsa bile model bu doğrulama şartları tamamlanmadan bahis avantajı ilan etmeyecek.",
        "",
    ]

    lines += ["## Model doğrulaması", ""]
    for name, config in STAT_CONFIG.items():
        coverage = histories[name][1] if isinstance(histories.get(name), tuple) else {
            "available": 0, "candidate_rows": len(raw_results), "invalid_values": 0
        }
        result = diagnostics.get(name, {})
        lines += [
            f"### {config['label']}",
            f"- Geçerli geçmiş maç: {coverage.get('available', 0)} / {len(raw_results)}",
            f"- Zaman sıralı test maç sayısı: {result.get('matches_evaluated', 0)}",
        ]
        if result.get("matches_evaluated", 0):
            enough_test_matches = result.get("matches_evaluated", 0) >= MIN_BACKTEST_MATCHES
            beats_league = (
                result.get("mae_total", float("inf")) < result.get("baseline_mae_total", float("-inf"))
                and result.get("rmse_total", float("inf")) < result.get("baseline_rmse_total", float("-inf"))
                and result.get("brier_over", float("inf")) < result.get("baseline_brier_over", float("-inf"))
                and result.get("log_loss_over", float("inf")) < result.get("baseline_log_loss_over", float("-inf"))
            )
            beats_poisson = (
                result.get("brier_over", float("inf")) < result.get("poisson_brier_over", float("-inf"))
                and result.get("log_loss_over", float("inf")) < result.get("poisson_log_loss_over", float("-inf"))
            )
            if not enough_test_matches:
                status = "test örneği henüz yetersiz"
            elif beats_league and beats_poisson:
                status = "lig ortalaması ve Poisson karşılaştırmasını geçti"
            elif beats_league:
                status = "lig ortalamasını geçti, Poisson karşılaştırmasını geçemedi"
            else:
                status = "lig ortalaması karşılaştırmasını geçemedi"
            lines.append(f"- Baseline karşılaştırması: {status}.")
            lines += [
                f"- MAE / RMSE: {result.get('mae_total', float('nan')):.3f} / {result.get('rmse_total', float('nan')):.3f}",
                f"- Lig ortalaması MAE / RMSE: {result.get('baseline_mae_total', float('nan')):.3f} / {result.get('baseline_rmse_total', float('nan')):.3f}",
                f"- Negatif binom Brier / Log Loss: {result.get('brier_over', float('nan')):.4f} / {result.get('log_loss_over', float('nan')):.4f}",
                f"- Poisson Brier / Log Loss: {result.get('poisson_brier_over', float('nan')):.4f} / {result.get('poisson_log_loss_over', float('nan')):.4f}",
                f"- Lig ortalaması Brier / Log Loss: {result.get('baseline_brier_over', float('nan')):.4f} / {result.get('baseline_log_loss_over', float('nan')):.4f}",
                f"- Gerçekleşen üst oranı / ortalama tahmin: {result.get('observed_over_rate', float('nan')):.1%} / {result.get('mean_predicted_over_probability', float('nan')):.1%}",
            ]
        else:
            lines.append("- Yeterli test örneği bulunamadı.")
        if coverage.get("invalid_values", 0):
            lines.append(f"- Geçersiz istatistik gözlemi: {coverage['invalid_values']}")
        lines.append("")

    lines += [
        "## Karar ve kapsam sınırları",
        "- Bu sürüm yalnızca takım korneri, toplam şut ve toplam isabetli şut tahminlerini araştırma amaçlı üretir.",
        "- Model, aynı sezon içindeki geçmiş veride lig ortalaması baseline'ı ile karşılaştırılır; bu bağımsız sezon testi değildir.",
        "- Gerçek toplam korner oranları yalnızca UK Odds API anahtarı GitHub Actions secret olarak eklenirse çekilir; ücretsiz katman 10Bet ve BetFred ile sınırlıdır. Türkiye bahis şirketleri bu kaynakta garanti edilmez.",
        "- Oran akışı kapalıysa fiyat veya EV üretilmez. Modelin bağımsız doğrulaması tamamlanmadan bahis önerisi verilmez.",
        "- Kaynakta topa sahip olma ve pas istatistikleri yoktur; bunlar tahmin edilmiş gibi gösterilmez.",
        "- Oyuncu bazlı şut, kadro, sakatlık, taktik ve canlı veri henüz bu botta yoktur.",
        "- Aynı günün sonuçları o günkü maç tahminlerinde eğitim verisine alınmaz; başlama saati geçmiş maçlar rapordan çıkarılır.",
        "- Kaynak günlük derlenir; canlı skor kaynağı değildir. Veriler sağlayıcıların kendi koşullarına tabidir.",
        "",
        "Veri atfı: [open-matchday](https://github.com/oladeeayo/open-matchday). Kişisel/bilgilendirme amaçlı kullanım; sağlayıcı hakları ve kullanım koşulları geçerlidir.",
        "Oran atfı: [UK Odds API](https://docs.ukoddsapi.com/) — yalnızca anahtar etkinleştirilmişse."
    ]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUT.with_suffix(".md.tmp")
    temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temporary.replace(OUT)
    print(
        f"Wrote {OUT}; fixtures={len(fixtures)}; "
        + "; ".join(
            f"{name}={histories[name][1]['available'] if isinstance(histories.get(name), tuple) else 0}"
            for name in STAT_CONFIG
        )
        + f"; paper_settled={settled_count}; paper_pending={pending_count}"
    )


if __name__ == "__main__":
    main()
