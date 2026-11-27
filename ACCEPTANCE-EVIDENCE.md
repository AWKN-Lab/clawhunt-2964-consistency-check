# 验收证据（S4-GO-030，ClawHunt #2964）

样品仓库：https://github.com/AWKN-Lab/clawhunt-2964-consistency-check

实测环境：Python 3.12.3，pytest 9.2.0，PyYAML 6.0.1，SQLite（标准库）。
测试数据库只用虚构数据（`tests/fixture_db.py`），不含真实个人信息与企业信息。

## AC1：不少于 12 条核对规则，每条都是只读 SQL，脚本中没有 INSERT、UPDATE、DELETE

- 规则数：14 条（`config/rules.yaml`），金额 3、计数 3、状态流转 3、引用完整 2、软删除 1、时间 2。
- 每条规则 SQL 以 SELECT 开头、单条语句；脚本执行前校验（非 SELECT 或含多条语句即退出码 2）。
- 脚本与规则文件逐字扫描：`tests/test_report.py` 用 `\b(insert|update|delete)\b`
 （不分大小写）扫描 `scripts/check_consistency.py` 与全部规则 SQL，0 命中。
- 脚本以只读模式（`mode=ro`）打开业务库。
- 证据：`pytest` 全过（见下），`evidence/pytest-20261127.log`。

## AC2：每条规则至少 1 个虚构违规样例被检出，报告显示违规行数与前 20 条 id

- 干净库：14 条规则全部 0 违规（`test_clean_db_zero_violations`）。
- 全违规库：14 条规则每条至少检出 1 个样例；样例报告总违规 20 处：

| 规则 | 违规行数 | 违规 id（节选） |
| --- | --- | --- |
| R01 | 4 | ORD-002、ORD-003、OL-003、OL-004 |
| R02 | 1 | ORD-004 |
| R03 | 1 | ORD-005 |
| R04 | 2 | E-001、E-002 |
| R05 | 1 | E-005 |
| R06 | 1 | E-003 |
| R07 | 1 | O-002 |
| R08 | 1 | T-003 |
| R09 | 1 | F-002 |
| R10 | 3 | RG-004、RG-005、RG-006 |
| R11 | 1 | O-004 |
| R12 | 1 | CT-002 |
| R13 | 1 | ORD-006 |
| R14 | 1 | E-004 |

- 注：R04 的 E-001 是交叉效应——R10 的样例 RG-006 引用已删除会员 M-003，
  使 E-001 的 confirmed 计数由 2 变 3，与冗余字段 2 不一致；这是规则本身的
  正确行为，不是样例错误。
- 前 20 条截断：R01 造 25 条订单违规 + 25 条明细违规，报告总数 50，只列前 20 条 id
  （`test_report_shows_counts_and_first_20_ids`）。
- 报告样例：`evidence/sample-report.json`、`evidence/sample-report.md`
  （由 `reports/report.json` / `report.md` 复制，内容一致）。

## AC3：在 YAML 中停用某条规则后该规则不再执行（有测试覆盖）

- `tests/test_config.py`：把 R02、R09 的 `enabled` 改为 false 后重跑，
  两条规则 `enabled=false`、`skipped=true`、违规数 0，其余规则照常检出。
- 证据：`pytest` 全过。

## AC4：核对报告能推送到测试 webhook，地址从环境变量读取（附日志）

- `tests/test_webhook.py`：本地 HTTP 测试服务器收包 1 次，报告 JSON 含
  `rule_count=14`、`total_violations>=14`；`reports/push.log` 记
  `attempted=true`、`status=200`。
- 未设置 `CHECK_WEBHOOK_URL` 时跳过推送（`PUSH SKIPPED`），退出码仍为 0。
- 证据：`pytest` 全过。

## 测试结果

- pytest：25 passed（`evidence/pytest-20261127.log`，25 passed in 17.65s）。
- 变异自证：MUTATION CHECK: PASS（`evidence/mutation-20261127.log`）——
  A 相 25 passed；B 相把 R02 的 SQL 改成恒真后 3 failed（全与 R02 相关）；
  C 相还原后 rules.yaml SHA256 与 A 相一致（7fa93e5e…），25 passed。
- 一键复跑：`bash setup.sh`，SELFTEST: PASS（`evidence/selftest-setup-sh-20261127.log`）。
- MANIFEST：除 MANIFEST 自身、`reports/` 生成物与自测输出日志外全部文件
  `sha256sum -c` 全 OK。

## 已知限制

- 样品用 SQLite 验证规则逻辑，未在 PostgreSQL 16 上跑过；方言差异须在集成环境复核。
- webhook 只验证了本地测试服务器；真实值班群地址须中标后配置。
- /tmp 是 512MB tmpfs，本机常被旧轮次占满：测试临时目录与 pip 临时目录
  均已改放仓内（`--basetemp=.pytest-tmp`、`TMPDIR=.pip-tmp`），见 setup.sh；
  这两个目录与 `.venv`、`.pip-cache` 不进仓。
