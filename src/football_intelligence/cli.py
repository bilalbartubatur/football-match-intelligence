import argparse
import json

from .data import load_matches
from .evaluation import summarize, walk_forward
from .model import HistoricalCornerModel


def main():
    parser = argparse.ArgumentParser(description="Pre-match football statistics baseline")
    sub = parser.add_subparsers(dest="command", required=True)
    evaluate = sub.add_parser("evaluate", help="Run chronological walk-forward evaluation")
    evaluate.add_argument("csv")
    evaluate.add_argument("--min-history", type=int, default=30)
    evaluate.add_argument("--line", type=float, default=9.5)
    evaluate.add_argument("--output", default="evaluation.csv")
    predict = sub.add_parser("predict", help="Forecast a fixture using data before a date")
    predict.add_argument("csv")
    predict.add_argument("--home", required=True)
    predict.add_argument("--away", required=True)
    predict.add_argument("--date", required=True, help="Fixture date YYYY-MM-DD")
    args = parser.parse_args()
    frame = load_matches(args.csv)
    if args.command == "evaluate":
        result = walk_forward(frame, args.min_history, args.line)
        result.to_csv(args.output, index=False)
        print(json.dumps(summarize(result), indent=2))
        print(f"Per-match forecasts saved to {args.output}")
    else:
        import pandas as pd
        cutoff = pd.to_datetime(args.date, utc=True)
        history = frame[frame.date < cutoff]
        if history.empty:
            raise SystemExit("No historical matches exist before the requested date.")
        forecast = HistoricalCornerModel().fit(history).predict(args.home, args.away)
        print(json.dumps({
            "home_team": args.home,
            "away_team": args.away,
            "as_of_date": args.date,
            "home_corners_mean": round(forecast.home_mean, 3),
            "away_corners_mean": round(forecast.away_mean, 3),
            "total_corners_mean": round(forecast.total_mean, 3),
            "over_probabilities": forecast.over_probabilities,
            "warning": "Research baseline only; not a validated betting edge."
        }, indent=2))


if __name__ == "__main__":
    main()
