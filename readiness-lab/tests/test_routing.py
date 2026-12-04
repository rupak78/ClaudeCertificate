"""Routing rules: pure function tests, including every null / failure path."""

import math

import pytest

from triage_mcp.config import Config
from triage_mcp.routing import DIAGNOSTIC_ONLY, HUMAN_AND_DIAGNOSTIC, route_alert

CFG = Config()  # min_match_count=5, false_positive_rate_threshold=0.5


def ok(match_count, fp_rate):
    return {"status": "ok", "match_count": match_count, "false_positive_rate": fp_rate}


# ---------------------------------------------------------------- rule 1


@pytest.mark.parametrize("severity", ["high", "HIGH", " critical "])
def test_high_severity_goes_to_human_even_with_reassuring_history(severity):
    r = route_alert(severity, ok(50, 0.99), CFG)  # 99% false positives, but severity wins
    assert (r["route"], r["rule"], r["page_human"]) == (HUMAN_AND_DIAGNOSTIC, 1, True)


def test_high_severity_with_no_pattern_data():
    assert route_alert("high", None, CFG)["rule"] == 1


@pytest.mark.parametrize("severity", [None, "", "urgent", 3, "med"])
def test_unknown_severity_fails_safe(severity):
    r = route_alert(severity, ok(50, 0.99), CFG)
    assert (r["route"], r["rule"]) == (HUMAN_AND_DIAGNOSTIC, 1)
    assert "unknown" in r["reason"]


def test_tool_failed_pattern_none_fails_safe():
    r = route_alert("low", None, CFG)
    assert (r["route"], r["rule"]) == (HUMAN_AND_DIAGNOSTIC, 1)
    assert "failed" in r["reason"]


@pytest.mark.parametrize("pattern", ["oops", [], 42])
def test_non_dict_pattern_fails_safe(pattern):
    assert route_alert("low", pattern, CFG)["rule"] == 1


@pytest.mark.parametrize("status", ["no_data", "error", None, "OK"])
def test_pattern_status_not_ok_fails_safe(status):
    r = route_alert("low", {"status": status, "match_count": None, "false_positive_rate": None}, CFG)
    assert (r["route"], r["rule"]) == (HUMAN_AND_DIAGNOSTIC, 1)


def test_missing_status_key_fails_safe():
    assert route_alert("low", {"match_count": 10, "false_positive_rate": 0.1}, CFG)["rule"] == 1


@pytest.mark.parametrize("count", [None, -1, 2.5, "7", True])
def test_invalid_match_count_fails_safe(count):
    assert route_alert("low", ok(count, 0.1), CFG)["rule"] == 1


@pytest.mark.parametrize("rate", [None, math.nan, math.inf, -0.1, 1.5, "0.8", True])
def test_matches_but_invalid_false_positive_rate_never_falls_through(rate):
    # With 10 matches the rate is needed. None / NaN must not be read as "below 50%".
    r = route_alert("low", ok(10, rate), CFG)
    assert (r["route"], r["rule"]) == (HUMAN_AND_DIAGNOSTIC, 1)
    assert "false_positive_rate" in r["reason"]


def test_invalid_rate_with_few_matches_also_fails_safe():
    assert route_alert("low", ok(3, None), CFG)["rule"] == 1


# ---------------------------------------------------------------- rule 2


def test_zero_matches_is_valid_data_and_goes_to_diagnostic_only():
    r = route_alert("low", ok(0, None), CFG)  # rate is legitimately None here
    assert (r["route"], r["rule"], r["page_human"], r["run_diagnostic"]) == (DIAGNOSTIC_ONLY, 2, False, True)
    assert r["note"] and "verify" in r["note"].lower()


def test_zero_matches_differs_from_missing_data():
    zero = route_alert("low", ok(0, None), CFG)
    missing = route_alert("low", {"status": "no_data", "match_count": None}, CFG)
    assert zero["route"] == DIAGNOSTIC_ONLY and missing["route"] == HUMAN_AND_DIAGNOSTIC


@pytest.mark.parametrize("count,expected_rule", [(1, 2), (4, 2), (5, 3)])
def test_match_count_boundary(count, expected_rule):
    assert route_alert("medium", ok(count, 0.1), CFG)["rule"] == expected_rule


@pytest.mark.parametrize("rate,expected_rule", [(0.49, 3), (0.5, 2), (0.51, 2), (1.0, 2), (0.0, 3)])
def test_false_positive_rate_boundary(rate, expected_rule):
    assert route_alert("medium", ok(10, rate), CFG)["rule"] == expected_rule


def test_diagnostic_only_carries_verify_note_and_no_page():
    r = route_alert("low", ok(10, 0.8), CFG)
    assert r["route"] == DIAGNOSTIC_ONLY and r["page_human"] is False and r["note"]


# ---------------------------------------------------------------- rule 3 and ordering


def test_usually_real_goes_to_human_and_diagnostic():
    r = route_alert("medium", ok(12, 0.1), CFG)
    assert (r["route"], r["rule"], r["page_human"], r["note"]) == (HUMAN_AND_DIAGNOSTIC, 3, True, None)


def test_first_match_wins_few_matches_beats_low_rate():
    assert route_alert("low", ok(2, 0.0), CFG)["rule"] == 2


def test_diagnostic_always_runs():
    for sev, pattern in [("high", None), ("low", ok(0, None)), ("low", ok(9, 0.9)), ("low", ok(9, 0.1))]:
        assert route_alert(sev, pattern, CFG)["run_diagnostic"] is True


# ---------------------------------------------------------------- config


def test_thresholds_come_from_config():
    strict = Config(min_match_count=10, false_positive_rate_threshold=0.2)
    assert route_alert("low", ok(7, 0.0), strict)["rule"] == 2      # 7 < 10
    assert route_alert("low", ok(12, 0.25), strict)["rule"] == 2    # 25% >= 20%
    assert route_alert("low", ok(12, 0.1), strict)["rule"] == 3


def test_custom_high_severities():
    cfg = Config(high_severities=("high", "critical", "medium"))
    assert route_alert("medium", ok(50, 0.9), cfg)["rule"] == 1


def test_config_validation_and_file_loading(tmp_path):
    from triage_mcp.config import load_config

    with pytest.raises(ValueError):
        Config(min_match_count=0)
    with pytest.raises(ValueError):
        Config(false_positive_rate_threshold=1.5)
    f = tmp_path / "c.json"
    f.write_text('{"min_match_count": 8}')
    assert load_config(f).min_match_count == 8
    f.write_text('{"min_match_cnt": 8}')
    with pytest.raises(ValueError, match="Unknown config keys"):
        load_config(f)
