from __future__ import annotations

import argparse
import json
from typing import Any

from .analyze import build_dashboard
from .collect import collect_official, collect_steamcharts_history, ensure_games
from .db import connect
from .paths import DOCS_DIR, load_config
from .report import write_outputs


def _print(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _report(conn, config) -> dict[str, Any]:
    data = build_dashboard(conn, config)
    return {"report": write_outputs(data), "stats": data["stats"]}


def command_init(_: argparse.Namespace) -> None:
    config = load_config()
    conn = connect()
    ensure_games(conn, config)
    history = collect_steamcharts_history(conn, config)
    official = collect_official(conn, config)
    report = _report(conn, config)
    conn.close()
    _print({"history": history, "official": official, "report": report})


def command_update(_: argparse.Namespace) -> None:
    config = load_config()
    conn = connect()
    ensure_games(conn, config)
    official = collect_official(conn, config)
    report = _report(conn, config)
    conn.close()
    _print({"official": official, "report": report})


def command_report(_: argparse.Namespace) -> None:
    config = load_config()
    conn = connect()
    ensure_games(conn, config)
    report = _report(conn, config)
    conn.close()
    _print(report)


def command_status(_: argparse.Namespace) -> None:
    config = load_config()
    conn = connect()
    ensure_games(conn, config)
    data = build_dashboard(conn, config)
    conn.close()
    _print(
        {
            "title": data["title"],
            "generated_at": data["generated_at"],
            "stats": data["stats"],
            "games": [
                {
                    "name": game["name"],
                    "current_players": game["current_players"],
                    "ranking": game["ranking_text"],
                    "update_news_30d": game["update_news_30d"],
                }
                for game in data["games"]
            ],
        }
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gamepulse", description="Steam player-heat and update radar")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="seed monthly history + collect official data + build report").set_defaults(func=command_init)
    sub.add_parser("update", help="collect official data + rebuild report").set_defaults(func=command_update)
    sub.add_parser("report", help="rebuild report from existing SQLite data").set_defaults(func=command_report)
    sub.add_parser("status", help="print current data summary").set_defaults(func=command_status)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
