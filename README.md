# 会员空间平台 · 业务数据一致性日检脚本（S4-GO-030）

ClawHunt #2964 样品仓库：上线后每日定时运行的业务数据一致性核对脚本，
及早发现计算或流转错误。

## 一键复跑

```bash
bash setup.sh
```

全部通过时打印 `SELFTEST: PASS`（环境 -> pytest -> 清单核验 -> 自测跑脚本 -> 变异自证）。

## 结构

| 路径 | 说明 |
| --- | --- |
| `scripts/check_consistency.py` | 日检脚本：读规则 YAML，对业务库做只读核对，写报告，可推送值班群 |
| `config/rules.yaml` | 14 条核对规则（金额 3、计数 3、状态流转 3、引用完整 2、软删除 1、时间 2） |
| `tests/` | pytest 测试：每条规则检出、干净库 0 违规、停用规则、报告前 20 条 id、webhook 推送 |
| `tests/fixture_db.py` | 虚构测试数据库构造器（干净基线 + 每条规则 1 组违规样例） |
| `scripts/mutation_check.py` | 变异自证：删 R02 判定后对应测试变红，还原后全绿 |
| `evidence/` | 实测输出原文（pytest 日志、变异日志、自测日志、核对报告样例） |
| `MANIFEST` | 清单：除自身与生成物外全部文件 SHA256 |

## 用法

```bash
python scripts/check_consistency.py --db <业务库 sqlite 文件> \
  --rules config/rules.yaml --report-dir reports [--push]
```

- 退出码 0 = 核对完成（检出违规也为 0，违规数见报告）；2 = 运行出错。
- 报告：`reports/report.json`（每条规则的违规行数与前 20 条违规 id）与 `reports/report.md`。
- 推送：加 `--push` 且设置环境变量 `CHECK_WEBHOOK_URL` 后，
  把报告 JSON POST 到该地址；推送结果记在 `reports/push.log`。
  未设置地址时跳过推送，不报错。
- 定时运行示例（每天 06:00）：

```cron
0 6 * * * /usr/bin/python3 /opt/consistency-check/scripts/check_consistency.py --db /var/lib/member-space/business.db --rules /opt/consistency-check/config/rules.yaml --report-dir /var/log/consistency-check --push
```

## 规则（14 条，全部只读 SELECT）

| 规则 | 组 | 内容 |
| --- | --- | --- |
| R01 | 金额 | 金额字段为以“分”为单位的非负整数（订单与明细） |
| R02 | 金额 | 明细合计等于主表金额 |
| R03 | 金额 | 币种字段只允许 CNY / USD / HKD |
| R04 | 计数 | 活动报名人数冗余字段等于有效报名记录数 |
| R05 | 计数 | 候补人数等于候补状态记录数 |
| R06 | 计数 | 剩余名额不为负 |
| R07 | 状态流转 | 商机状态只出现在允许的状态集合内 |
| R08 | 状态流转 | 状态变更历史中的每次转换都在允许转换表中 |
| R09 | 状态流转 | 已关闭商机不得有关闭时间之后的跟进记录 |
| R10 | 引用完整 | 报名记录指向的活动与会员均存在且未删除 |
| R11 | 引用完整 | 商机关联的企业存在 |
| R12 | 软删除 | 已删除企业的联系人不得作为活跃对接人 |
| R13 | 时间 | created_at 不晚于 updated_at |
| R14 | 时间 | 活动结束时间晚于开始时间 |

## 只读保证

- 每条规则 SQL 在执行前校验：单条语句、以 SELECT 开头；脚本以只读模式
  （`mode=ro`）打开业务库，脚本自身不对业务库做任何写操作。
- `scripts/check_consistency.py` 与 `config/rules.yaml` 中不含写操作语句；
  `tests/test_report.py` 会逐字扫描核对（见 ACCEPTANCE-EVIDENCE.md）。

## 停用规则

把 `config/rules.yaml` 里某条规则的 `enabled` 改为 `false`，
该规则不再执行（报告里标“停用”，违规数记 0），有测试覆盖
（`tests/test_config.py`）。

## 数据与保密

只用虚构测试数据（`tests/fixture_db.py`），不出现客户名称与任何真实个人信息。
生产对接点：业务库为 PostgreSQL 16 时，把 `sqlite3` 连接换成真实库的只读连接、
SQL 方言按 PostgreSQL 复核（本样品用 SQLite 验证规则逻辑）；
S2-CRM 依赖用接口桩或 mock 先行，对接点见下。

## 对接点（须中标后与核心团队确认）

1. 业务库真实表结构与本样品的 10 张表字段差异（表名、金额字段名、状态枚举值）。
2. 定时任务的执行时间与运行节点（cron 还是调度器）。
3. 值班群 webhook 地址（从环境变量 `CHECK_WEBHOOK_URL` 读取，不进代码与配置）。
4. 报告接收方：只写文件，还是同时推送值班群。
5. 允许的状态集合与允许转换表是否与样品一致（R07、R08 的清单在 `config/rules.yaml` 内）。
6. 币种约定值是否只有 CNY / USD / HKD（R03）。

## 已知限制

- 样品用 SQLite 验证规则逻辑，未在 PostgreSQL 16 上跑过；方言差异须在集成环境复核。
- webhook 推送只验证了本地测试服务器；真实值班群地址须中标后配置。
- 脚本不建表、不改数据；发现违规只报告，不自动修复。
