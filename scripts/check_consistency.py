"""业务数据一致性日检脚本（S4-GO-030）。

每日定时运行，对业务库做只读核对：每条规则一条 SELECT，
输出违规行数与前 20 条违规 id，写入核对报告（JSON + Markdown），
可把报告推送到值班群（webhook 地址从环境变量 CHECK_WEBHOOK_URL 读取）。

本脚本只读业务库：规则 SQL 在执行前校验，只接受单条 SELECT；
脚本自身不对业务库做任何写操作。

用法：
    python scripts/check_consistency.py --db <sqlite 文件> \
        --rules config/rules.yaml --report-dir reports [--push]

退出码：0 = 核对完成（即使检出违规也为 0，违规数见报告）；
        2 = 运行出错（缺库文件、规则文件非法、某条 SQL 非 SELECT）。
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import yaml

MAX_IDS = 20


def load_rules(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    rules = data.get("rules") or []
    if not isinstance(rules, list) or not rules:
        raise ValueError("rules.yaml 中没有规则")
    for rule in rules:
        if not rule.get("id") or not rule.get("sql"):
            raise ValueError("规则缺少 id 或 sql：%r" % (rule,))
    return rules


def render_sql(rule: dict) -> str:
    sql = rule["sql"].strip()
    if "{allowed_transitions}" in sql:
        allowed = rule.get("allowed_transitions") or []
        if not allowed:
            raise ValueError("规则 %s 缺少 allowed_transitions" % rule["id"])
        quoted = ", ".join("'%s'" % a.replace("'", "''") for a in allowed)
        sql = sql.replace("{allowed_transitions}", quoted)
    return sql


def check_sql_readonly(sql: str, rule_id: str) -> None:
    body = sql.strip()
    if body.endswith(";"):
        body = body[:-1].strip()
    if ";" in body:
        raise ValueError("规则 %s 的 SQL 含多条语句" % rule_id)
    if not body[:6].upper() == "SELECT":
        raise ValueError("规则 %s 的 SQL 不是 SELECT" % rule_id)


def run_rules(db_path: Path, rules: list[dict]) -> list[dict]:
    if not db_path.exists():
        raise FileNotFoundError("库文件不存在：%s" % db_path)
    conn = sqlite3.connect("file:%s?mode=ro" % db_path, uri=True)
    results = []
    try:
        for rule in rules:
            if not rule.get("enabled", True):
                results.append({
                    "rule_id": rule["id"],
                    "name": rule.get("name", ""),
                    "group": rule.get("group", ""),
                    "enabled": False,
                    "violation_count": 0,
                    "violation_ids": [],
                    "skipped": True,
                })
                continue
            sql = render_sql(rule)
            check_sql_readonly(sql, rule["id"])
            rows = conn.execute(sql).fetchall()
            ids = [str(r[0]) for r in rows]
            results.append({
                "rule_id": rule["id"],
                "name": rule.get("name", ""),
                "group": rule.get("group", ""),
                "enabled": True,
                "violation_count": len(ids),
                "violation_ids": ids[:MAX_IDS],
                "skipped": False,
            })
    finally:
        conn.close()
    return results


def write_report(report_dir: Path, results: list[dict]) -> tuple[Path, Path]:
    report_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    total = sum(r["violation_count"] for r in results if r["enabled"])
    payload = {
        "generated_at": now,
        "rule_count": len(results),
        "enabled_rule_count": sum(1 for r in results if r["enabled"]),
        "total_violations": total,
        "rules": results,
    }
    json_path = report_dir / "report.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    lines = ["# 业务数据一致性核对报告", "",
             "生成时间（UTC）：%s" % now, "",
             "规则总数：%d，启用：%d，违规总数：%d"
             % (len(results), payload["enabled_rule_count"], total), "",
             "| 规则 | 名称 | 违规行数 | 前 20 条违规 id |",
             "| --- | --- | ---: | --- |"]
    for r in results:
        status = "停用" if r["skipped"] else ""
        ids = "、".join(r["violation_ids"]) if r["violation_ids"] else "—"
        lines.append("| %s | %s%s | %d | %s |"
                     % (r["rule_id"], r["name"], ("（" + status + "）" if status else ""),
                        r["violation_count"], ids))
    md_path = report_dir / "report.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path


def push_report(webhook_url: str, payload: dict) -> dict:
    req = urllib.request.Request(
        webhook_url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return {"status": resp.status, "body": resp.read().decode("utf-8", "replace")[:500]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="业务数据一致性日检脚本")
    parser.add_argument("--db", required=True, help="SQLite 业务库文件路径")
    parser.add_argument("--rules", required=True, help="规则 YAML 配置路径")
    parser.add_argument("--report-dir", required=True, help="报告输出目录")
    parser.add_argument("--push", action="store_true",
                        help="把报告推送到 CHECK_WEBHOOK_URL")
    args = parser.parse_args(argv)
    try:
        rules = load_rules(Path(args.rules))
        results = run_rules(Path(args.db), rules)
    except (FileNotFoundError, ValueError, sqlite3.Error) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2
    json_path, md_path = write_report(Path(args.report_dir), results)
    total = sum(r["violation_count"] for r in results if r["enabled"])
    print("CHECK DONE: rules=%d enabled=%d total_violations=%d"
          % (len(results), sum(1 for r in results if r["enabled"]), total))
    print("REPORT: %s" % json_path)
    print("REPORT: %s" % md_path)
    push_log = {"attempted": False}
    if args.push:
        webhook_url = os.environ.get("CHECK_WEBHOOK_URL", "").strip()
        if not webhook_url:
            print("PUSH SKIPPED: 未配置 CHECK_WEBHOOK_URL 环境变量")
            push_log = {"attempted": False, "reason": "CHECK_WEBHOOK_URL not set"}
        else:
            try:
                payload = json.loads(json_path.read_text(encoding="utf-8"))
                outcome = push_report(webhook_url, payload)
                print("PUSH OK: webhook status=%s" % outcome["status"])
                push_log = {"attempted": True, "status": outcome["status"],
                            "body": outcome["body"]}
            except Exception as exc:  # noqa: BLE001 - 推送失败记日志，不改退出码
                print("PUSH FAILED: %s" % exc, file=sys.stderr)
                push_log = {"attempted": True, "error": str(exc)}
    (Path(args.report_dir) / "push.log").write_text(
        json.dumps(push_log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
