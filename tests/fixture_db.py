"""虚构测试数据库构造器（S4-GO-030）。

只用虚构数据：企业、会员、活动、商机均为编造的测试名，
不含任何真实个人信息或企业信息。

build_db(path, violations)：建一张干净库（全部规则 0 违规），
再按 violations 指定的规则各加违规样例。
violations 取值："clean"（全干净）、"all"（14 条规则各加样例）、
或某条规则 id（如 "R04"，只加该条的样例）。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE companies (id TEXT PRIMARY KEY, name TEXT, deleted_at TEXT);
CREATE TABLE members (id TEXT PRIMARY KEY, name TEXT, company_id TEXT, deleted_at TEXT);
CREATE TABLE contacts (id TEXT PRIMARY KEY, company_id TEXT, name TEXT, is_active_contact INTEGER);
CREATE TABLE events (id TEXT PRIMARY KEY, title TEXT, start_time TEXT, end_time TEXT,
    capacity INTEGER, registered_count INTEGER, waitlist_count INTEGER, deleted_at TEXT);
CREATE TABLE registrations (id TEXT PRIMARY KEY, event_id TEXT, member_id TEXT, status TEXT);
CREATE TABLE opportunities (id TEXT PRIMARY KEY, company_id TEXT, status TEXT, closed_at TEXT);
CREATE TABLE opp_transitions (id TEXT PRIMARY KEY, opportunity_id TEXT,
    from_status TEXT, to_status TEXT, changed_at TEXT);
CREATE TABLE followups (id TEXT PRIMARY KEY, opportunity_id TEXT, created_at TEXT, note TEXT);
CREATE TABLE orders (id TEXT PRIMARY KEY, member_id TEXT, amount_cents INTEGER,
    currency TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE order_lines (id TEXT PRIMARY KEY, order_id TEXT, amount_cents INTEGER);
"""

# 干净基线：14 条规则全部 0 违规。
CLEAN = [
    ("companies", ("C-001", "虚构企业甲", None)),
    ("companies", ("C-002", "虚构企业乙", None)),
    ("members", ("M-001", "测试会员-001", "C-001", None)),
    ("members", ("M-002", "测试会员-002", "C-002", None)),
    ("contacts", ("CT-001", "C-001", "测试联系人-001", 1)),
    ("events", ("E-001", "测试活动甲", "2026-11-01T09:00:00", "2026-11-01T12:00:00",
                50, 2, 1, None)),
    ("registrations", ("RG-001", "E-001", "M-001", "confirmed")),
    ("registrations", ("RG-002", "E-001", "M-002", "confirmed")),
    ("registrations", ("RG-003", "E-001", "M-001", "waitlisted")),
    ("opportunities", ("O-001", "C-001", "negotiating", None)),
    ("opp_transitions", ("T-001", "O-001", "new", "contacted", "2026-11-01T09:00:00")),
    ("opp_transitions", ("T-002", "O-001", "contacted", "negotiating", "2026-11-02T09:00:00")),
    ("followups", ("F-001", "O-001", "2026-11-02T10:00:00", "测试跟进")),
    ("orders", ("ORD-001", "M-001", 10000, "CNY", "2026-11-01T09:00:00", "2026-11-01T10:00:00")),
    ("order_lines", ("OL-001", "ORD-001", 6000)),
    ("order_lines", ("OL-002", "ORD-001", 4000)),
]

# 每条规则的违规样例（只加样例本身，不动干净基线；样例之间互不干扰）。
VIOLATIONS = {
    # R01：负数金额 + 非整数金额（明细合计与主表一致，不触发 R02）。
    "R01": [
        ("orders", ("ORD-002", "M-001", -500, "CNY", "2026-11-01T09:00:00", "2026-11-01T10:00:00")),
        ("order_lines", ("OL-003", "ORD-002", -500)),
        ("orders", ("ORD-003", "M-001", 10.5, "CNY", "2026-11-01T09:00:00", "2026-11-01T10:00:00")),
        ("order_lines", ("OL-004", "ORD-003", 10.5)),
    ],
    # R02：明细 6000+3000=9000，主表 10000。
    "R02": [
        ("orders", ("ORD-004", "M-001", 10000, "CNY", "2026-11-01T09:00:00", "2026-11-01T10:00:00")),
        ("order_lines", ("OL-005", "ORD-004", 6000)),
        ("order_lines", ("OL-006", "ORD-004", 3000)),
    ],
    # R03：币种 EUR 不在约定值内。
    "R03": [
        ("orders", ("ORD-005", "M-001", 100, "EUR", "2026-11-01T09:00:00", "2026-11-01T10:00:00")),
        ("order_lines", ("OL-007", "ORD-005", 100)),
    ],
    # R04：报名人数写 5，实际 confirmed 只有 1 条。
    "R04": [
        ("events", ("E-002", "测试活动乙", "2026-11-02T09:00:00", "2026-11-02T12:00:00",
                    50, 5, 0, None)),
        ("registrations", ("RG-007", "E-002", "M-001", "confirmed")),
    ],
    # R05：候补人数写 0，实际 waitlisted 有 1 条（自带活动，不依赖 R04 的样例）。
    "R05": [
        ("events", ("E-005", "测试活动戊", "2026-11-04T09:00:00", "2026-11-04T12:00:00",
                    50, 0, 0, None)),
        ("registrations", ("RG-008", "E-005", "M-002", "waitlisted")),
    ],
    # R06：容量 2，已报 3（3 条 confirmed 与 registered_count 一致，不触发 R04）。
    "R06": [
        ("events", ("E-003", "测试活动丙", "2026-11-03T09:00:00", "2026-11-03T12:00:00",
                    2, 3, 0, None)),
        ("registrations", ("RG-009", "E-003", "M-001", "confirmed")),
        ("registrations", ("RG-010", "E-003", "M-002", "confirmed")),
        ("registrations", ("RG-011", "E-003", "M-001", "confirmed")),
    ],
    # R07：商机状态 sleeping 不在允许集合内。
    "R07": [
        ("opportunities", ("O-002", "C-001", "sleeping", None)),
    ],
    # R08：contacted->won 跳过 negotiating，不在允许转换表内。
    "R08": [
        ("opp_transitions", ("T-003", "O-001", "contacted", "won", "2026-11-03T09:00:00")),
    ],
    # R09：已关闭商机在关闭时间之后还有跟进记录。
    "R09": [
        ("opportunities", ("O-003", "C-001", "closed", "2026-11-05T10:00:00")),
        ("followups", ("F-002", "O-003", "2026-11-06T09:00:00", "关闭后跟进")),
    ],
    # R10：报名指向不存在的活动 / 不存在的会员 / 已删除会员。
    "R10": [
        ("registrations", ("RG-004", "E-999", "M-001", "confirmed")),
        ("registrations", ("RG-005", "E-001", "M-999", "confirmed")),
        ("members", ("M-003", "测试会员-003", "C-001", "2026-11-01T00:00:00")),
        ("registrations", ("RG-006", "E-001", "M-003", "confirmed")),
    ],
    # R11：商机关联的企业不存在。
    "R11": [
        ("opportunities", ("O-004", "C-999", "new", None)),
    ],
    # R12：已删除企业的联系人仍是活跃对接人。
    "R12": [
        ("companies", ("C-003", "虚构企业丙", "2026-11-01T00:00:00")),
        ("contacts", ("CT-002", "C-003", "测试联系人-002", 1)),
    ],
    # R13：created_at 晚于 updated_at。
    "R13": [
        ("orders", ("ORD-006", "M-001", 100, "CNY", "2026-11-02T10:00:00", "2026-11-02T09:00:00")),
        ("order_lines", ("OL-008", "ORD-006", 100)),
    ],
    # R14：活动结束时间早于开始时间。
    "R14": [
        ("events", ("E-004", "测试活动丁", "2026-12-01T10:00:00", "2026-12-01T09:00:00",
                    10, 0, 0, None)),
    ],
}

ALL_RULES = ["R%02d" % n for n in range(1, 15)]


def build_db(path: Path, violations: str = "clean") -> Path:
    if violations == "all":
        wanted = ALL_RULES
    elif violations == "clean":
        wanted = []
    else:
        wanted = [violations]
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(str(path))
    try:
        conn.executescript(SCHEMA)
        for table, row in CLEAN:
            conn.execute("INSERT INTO %s VALUES (%s)" % (table, ",".join("?" * len(row))), row)
        for rule_id in wanted:
            for table, row in VIOLATIONS[rule_id]:
                conn.execute("INSERT INTO %s VALUES (%s)" % (table, ",".join("?" * len(row))), row)
        conn.commit()
    finally:
        conn.close()
    return path
