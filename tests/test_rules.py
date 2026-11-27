"""AC1 / AC2：每条规则都能检出自己的违规样例；干净库 0 违规。"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from check_consistency import load_rules, run_rules  # noqa: E402
from fixture_db import ALL_RULES, VIOLATIONS, build_db  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = ROOT / "config" / "rules.yaml"


@pytest.fixture(scope="module")
def rules():
    return load_rules(RULES_PATH)


def test_rule_count_at_least_12(rules):
    assert len(rules) >= 12
    assert len({r["id"] for r in rules}) == len(rules)


def test_clean_db_zero_violations(tmp_path, rules):
    db = build_db(tmp_path / "clean.db", "clean")
    results = {r["rule_id"]: r for r in run_rules(db, rules)}
    assert set(results) == set(ALL_RULES)
    for rule_id, res in results.items():
        assert res["violation_count"] == 0, rule_id


@pytest.mark.parametrize("rule_id", ALL_RULES)
def test_each_rule_detects_its_violation(tmp_path, rules, rule_id):
    db = build_db(tmp_path / ("only-%s.db" % rule_id), rule_id)
    results = {r["rule_id"]: r for r in run_rules(db, rules)}
    assert results[rule_id]["violation_count"] >= 1, rule_id
    assert results[rule_id]["violation_ids"], rule_id


def test_all_violations_db_every_rule_fires(tmp_path, rules):
    db = build_db(tmp_path / "all.db", "all")
    results = {r["rule_id"]: r for r in run_rules(db, rules)}
    for rule_id in ALL_RULES:
        assert results[rule_id]["violation_count"] >= 1, rule_id


def test_expected_violation_ids(tmp_path, rules):
    """抽查三条规则的违规 id 与样例一致，不是随便报数。"""
    db = build_db(tmp_path / "ids.db", "all")
    results = {r["rule_id"]: r for r in run_rules(db, rules)}
    assert "ORD-004" in results["R02"]["violation_ids"]
    assert "E-003" in results["R06"]["violation_ids"]
    assert "T-003" in results["R08"]["violation_ids"]
    assert set(results["R10"]["violation_ids"]) >= {"RG-004", "RG-005", "RG-006"}
