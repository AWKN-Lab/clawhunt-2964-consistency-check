"""AC3：在 YAML 中停用某条规则后该规则不再执行。"""

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from check_consistency import load_rules, run_rules  # noqa: E402
from fixture_db import build_db  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = ROOT / "config" / "rules.yaml"


def test_disabled_rule_is_skipped(tmp_path):
    db = build_db(tmp_path / "all.db", "all")
    data = yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))
    for rule in data["rules"]:
        if rule["id"] in ("R02", "R09"):
            rule["enabled"] = False
    disabled_path = tmp_path / "rules-disabled.yaml"
    disabled_path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    rules = load_rules(disabled_path)
    results = {r["rule_id"]: r for r in run_rules(db, rules)}
    for rule_id in ("R02", "R09"):
        assert results[rule_id]["enabled"] is False
        assert results[rule_id]["skipped"] is True
        assert results[rule_id]["violation_count"] == 0
    for rule_id in ("R01", "R03", "R04"):
        assert results[rule_id]["violation_count"] >= 1, rule_id
