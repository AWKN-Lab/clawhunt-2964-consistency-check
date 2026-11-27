"""AC1（续）：脚本只含只读 SQL；AC2（续）：报告含违规行数与前 20 条 id。"""

import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from check_consistency import load_rules, run_rules, write_report  # noqa: E402
from fixture_db import build_db  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_consistency.py"
RULES_PATH = ROOT / "config" / "rules.yaml"
FORBIDDEN = re.compile(r"\b(insert|update|delete)\b", re.IGNORECASE)


def test_script_has_no_write_statements():
    src = SCRIPT.read_text(encoding="utf-8")
    assert FORBIDDEN.search(src) is None


def test_rules_yaml_has_no_write_statements():
    rules = load_rules(RULES_PATH)
    for rule in rules:
        sql = rule["sql"]
        assert FORBIDDEN.search(sql) is None, rule["id"]
        assert sql.strip()[:6].upper() == "SELECT", rule["id"]


def test_report_shows_counts_and_first_20_ids(tmp_path):
    """R01 造 25 条违规：报告总数 25，只列前 20 条 id。"""
    db_path = tmp_path / "many.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        "CREATE TABLE orders (id TEXT PRIMARY KEY, member_id TEXT, amount_cents INTEGER,"
        " currency TEXT, created_at TEXT, updated_at TEXT);"
        "CREATE TABLE order_lines (id TEXT PRIMARY KEY, order_id TEXT, amount_cents INTEGER);"
        "CREATE TABLE events (id TEXT PRIMARY KEY, title TEXT, start_time TEXT, end_time TEXT,"
        " capacity INTEGER, registered_count INTEGER, waitlist_count INTEGER, deleted_at TEXT);"
        "CREATE TABLE registrations (id TEXT PRIMARY KEY, event_id TEXT, member_id TEXT, status TEXT);"
        "CREATE TABLE members (id TEXT PRIMARY KEY, name TEXT, company_id TEXT, deleted_at TEXT);"
        "CREATE TABLE companies (id TEXT PRIMARY KEY, name TEXT, deleted_at TEXT);"
        "CREATE TABLE contacts (id TEXT PRIMARY KEY, company_id TEXT, name TEXT, is_active_contact INTEGER);"
        "CREATE TABLE opportunities (id TEXT PRIMARY KEY, company_id TEXT, status TEXT, closed_at TEXT);"
        "CREATE TABLE opp_transitions (id TEXT PRIMARY KEY, opportunity_id TEXT,"
        " from_status TEXT, to_status TEXT, changed_at TEXT);"
        "CREATE TABLE followups (id TEXT PRIMARY KEY, opportunity_id TEXT, created_at TEXT, note TEXT);"
    )
    for n in range(25):
        oid = "ORD-NEG-%02d" % n
        conn.execute("INSERT INTO orders VALUES (?,?,?,?,?,?)",
                     (oid, "M-001", -1, "CNY", "2026-11-01T09:00:00", "2026-11-01T10:00:00"))
        conn.execute("INSERT INTO order_lines VALUES (?,?,?)", ("OL-NEG-%02d" % n, oid, -1))
    conn.commit()
    conn.close()
    rules = load_rules(RULES_PATH)
    results = run_rules(db_path, rules)
    r01 = next(r for r in results if r["rule_id"] == "R01")
    assert r01["violation_count"] == 50  # 25 条订单 + 25 条明细
    assert len(r01["violation_ids"]) == 20
    json_path, md_path = write_report(tmp_path / "reports", results)
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["total_violations"] == 50
    assert payload["rules"][0]["violation_count"] == 50
    assert len(payload["rules"][0]["violation_ids"]) == 20
    md = md_path.read_text(encoding="utf-8")
    assert "50" in md and "ORD-NEG-00" in md


def test_full_report_matches_fixture(tmp_path):
    db = build_db(tmp_path / "all.db", "all")
    rules = load_rules(RULES_PATH)
    results = run_rules(db, rules)
    json_path, _ = write_report(tmp_path / "reports", results)
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["rule_count"] == 14
    assert payload["enabled_rule_count"] == 14
    assert payload["total_violations"] == sum(
        r["violation_count"] for r in payload["rules"])
    assert payload["total_violations"] >= 14
