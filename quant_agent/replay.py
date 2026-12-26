"""Revalidate the entire synthetic rotation transcript without provider access."""
import json
from .rotation import simulate


def canonical(value):
    return json.dumps(value, default=str, sort_keys=True, allow_nan=False)


def replay_rotation(record):
    """Recompute requests, enforce menus and compare all portfolio outputs."""
    def read_role(role, inputs):
        item = record["roles"][role]
        if item["request"] != inputs:
            raise ValueError("request drift")
        return list(item["response"].values())

    if set(record["roles"]) != {"Bull", "Bear", "ResearchManager", "Risk", "FundManager"}:
        raise ValueError("invalid transcript")
    mode = record["mode"]
    if mode not in {"SYNTHETIC_EXTERNAL_REVIEW", "SYNTHETIC_OFFLINE"}:
        raise ValueError("invalid mode")
    result = simulate(reviewer=read_role, signal=record["signal"])
    if mode == "SYNTHETIC_OFFLINE":
        if result["trace"] != simulate(signal=record["signal"])["trace"]:
            raise ValueError("offline response drift")
    expected = {k: v for k, v in record.items() if k not in ("usage", "model")}
    result["mode"] = mode
    if canonical(result) != canonical(expected):
        raise ValueError("portfolio drift")
    return result
