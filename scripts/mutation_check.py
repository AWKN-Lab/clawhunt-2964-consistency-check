"""变异自证：删掉一条规则的核心判定后，对应测试必须变红；还原后全绿。

A 相：pytest 全过。
B 相：把 R02 的 SQL 改成恒真（明细合计永远等于主表），
      test_rules 里 R02 的检出断言必须失败。
C 相：还原 rules.yaml，pytest 全过，且 rules.yaml 的 SHA256 与 A 相一致。
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "config" / "rules.yaml"
PYTEST = [sys.executable, "-m", "pytest", "-q", "--basetemp=.pytest-tmp", "tests"]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_pytest() -> subprocess.CompletedProcess:
    return subprocess.run(PYTEST, cwd=str(ROOT), capture_output=True, text=True, timeout=600)


def main() -> int:
    original = RULES.read_text(encoding="utf-8")
    original_sha = sha256(RULES)
    print("MUTATION A: original rules.yaml sha256=%s" % original_sha)
    proc_a = run_pytest()
    print(proc_a.stdout.strip().splitlines()[-1] if proc_a.stdout.strip() else proc_a.stderr[-500:])
    if proc_a.returncode != 0:
        print("MUTATION CHECK: FAIL (A 相未全过）")
        return 1
    mutated = original.replace(
        "WHERE COALESCE(l.s, 0) <> o.amount_cents",
        "WHERE 1 = 0  -- MUTATED: R02 恒不报违规",
    )
    assert mutated != original, "变异替换未命中"
    RULES.write_text(mutated, encoding="utf-8")
    try:
        proc_b = run_pytest()
        tail = proc_b.stdout.strip().splitlines()
        print("MUTATION B: returncode=%d" % proc_b.returncode)
        for line in tail[-5:]:
            print("  " + line)
        if proc_b.returncode == 0:
            print("MUTATION CHECK: FAIL（B 相仍全过，测试没抓住变异）")
            return 1
        if "R02" not in proc_b.stdout:
            print("MUTATION CHECK: FAIL（B 相失败与 R02 无关）")
            return 1
    finally:
        RULES.write_text(original, encoding="utf-8")
    restored_sha = sha256(RULES)
    print("MUTATION C: restored rules.yaml sha256=%s (match=%s)"
          % (restored_sha, restored_sha == original_sha))
    if restored_sha != original_sha:
        print("MUTATION CHECK: FAIL（还原后哈希不一致）")
        return 1
    proc_c = run_pytest()
    print(proc_c.stdout.strip().splitlines()[-1] if proc_c.stdout.strip() else proc_c.stderr[-500:])
    if proc_c.returncode != 0:
        print("MUTATION CHECK: FAIL（C 相未全过）")
        return 1
    print("MUTATION CHECK: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
