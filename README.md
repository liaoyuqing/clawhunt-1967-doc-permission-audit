# clawhunt-1967-doc-permission-audit

会员空间平台 · 文档自动化模块（合同字段识别 / 报价单）的 **权限矩阵、仓储层数据范围与审计日志**。
对应工单 【S5-DOC-028】。全部数据为虚构测试数据，不含任何真实企业或个人信息。

- 8 个权限点注册到 S2-IAM：`doc.contract.upload / view / review / confirm`、`doc.review.assign`、`doc.quote.create / approve`、`doc.quote.rule.manage`
- 5 个默认角色：运营专员 / 财务 / 招商业务员 / 站点负责人 / 系统管理员（**管理员不能查看合同正文**），映射逐条取自订单【本单范围】，没有判断性授权
- 数据范围按 `org_id` / `site_id` / 负责人（`owner_id`）在**仓储层**统一过滤，路由层不写 if
- 统一社会信用代码（USCC）在列表与导出接口掩码，保留前 2 位与后 2 位
- 审计表 `doc_audit_log` 由**数据库触发器**禁止 UPDATE / DELETE / TRUNCATE

## 目录

```
app/
  iam/            权限点注册(permissions.py)、角色映射(roles.py)、principal、S2-IAM 桩(s2_stub.py)
  repositories/   DataScope 数据范围 + 各仓储（合同/企业/报价/规则/审计），所有读路径必经 apply_scope
  services/       masking.py(唯一掩码实现)、hashing.py(before/after hash)、audit.py、documents.py
  api/            合同、报价规则、审核队列、审计查询、导出
  db_objects.py   触发器与外键 DDL 的唯一来源（PG plpgsql + SQLite RAISE 两套）
alembic/versions/0001_doc_tables_and_audit_triggers.py
config/iam-role-mapping.yaml   S2-IAM 注册用配置（可用脚本校验与代码一致）
tests/            AC1~AC4 + 审计服务 + 仓储层单测
scripts/          run_suite.py(证据日志)、pg_schema.py(独立 schema)、export_iam_config.py
docs/evidence/    pytest 原始输出（PostgreSQL 16.16 全量 + 分项）
docs/checks/      返修 v2 证据：PostgreSQL 16 上 8×5 矩阵与全量套件的独立副本
```

## 运行

```bash
python -m venv .venv && .venv/Scripts/activate   # Windows；Linux 用 .venv/bin/activate
pip install -r requirements.txt

# 1) 离线回归：SQLite（未设置 AUDIT_TEST_DSN 时自动回落）
python -m pytest

# 2) 必须实测：真实 PostgreSQL 16（触发器拒绝 UPDATE/DELETE/TRUNCATE）
#    DSN 只放在环境变量里，仓库任何文件都不含口令
export AUDIT_TEST_DSN='postgresql+psycopg://<user>:<password>@<host>:<port>/<database>'
python -m pytest

# 3) 生成证据日志 docs/evidence/*.log（每个用例名与耗时）；--postgres 时
#    AC1 矩阵与全量套件还会另存一份到 docs/checks/
python scripts/run_suite.py --postgres     # 或 --sqlite
```

PostgreSQL 下每个用例使用独立 schema（`tests/conftest.py` 内 `CREATE SCHEMA` + `search_path`），
结束时 `DROP SCHEMA ... CASCADE` 清理 —— 审计表禁止 DELETE，所以清理**只能**靠 DROP SCHEMA。
`scripts/run_suite.py` 为整轮证据再建一个总 schema，同样以 CASCADE 销毁。

## 接口

| 方法 | 路径 | 权限点 | 说明 |
| --- | --- | --- | --- |
| GET | `/api/doc/contracts` | doc.contract.view | 列表（不含正文与原件 key），按 DataScope 过滤 |
| GET | `/api/doc/contracts/{id}` | doc.contract.view | 详情；不可见与不存在**都是** 404 且响应体同构 |
| POST | `/api/doc/contracts` | doc.contract.upload | 上传登记，写 `upload` 审计 |
| PATCH | `/api/doc/contracts/{id}` | doc.contract.review | 改字段，写 `update_field` 审计（before/after hash） |
| POST | `/api/doc/contracts/{id}/assign-review` | doc.review.assign | 派审核 |
| POST | `/api/doc/contracts/{id}/confirm` | doc.contract.confirm | 确认，写 `confirm` |
| POST | `/api/doc/contracts/{id}/reject` | doc.contract.review | 驳回，写 `reject` |
| POST | `/api/doc/contracts/{id}/download-url` | doc.contract.view | 签发原件下载地址，写 `issue_download_url` |
| GET | `/api/doc/enterprises` | doc.contract.view | 会员企业列表，USCC **掩码** |
| GET/POST | `/api/doc/quote-rules` | doc.quote.rule.manage | 报价规则表 |
| GET | `/api/doc/review-queue` | doc.review.assign | 待核对队列 |
| GET | `/api/doc/quotes` | doc.contract.view | 报价单列表（同 DataScope） |
| POST | `/api/doc/quotes` | doc.quote.create | 创建报价单 |
| POST | `/api/doc/quotes/{id}/approve` | doc.quote.approve | 审批报价，写 `approve_quote` |
| GET | `/api/doc/audit-logs` | 站点负责人 / 系统管理员 | 审计查询，按 site 过滤 |
| GET | `/api/doc/exports/enterprises.csv` | doc.contract.view | 导出（USCC 同样掩码），写 `export` |

所有错误统一为 `{"error": {"code", "message", "http_status", "request_id"}}`，不含任何业务字段；
"无权限" 与 "不存在" 对**不可见资源**一律 404 且响应体一致（`request_id` 除外）。

## 与 S2-IAM 的对接点

`app/iam/s2_stub.py` 是 S2-IAM 的接口桩：

- `S2IamStub.issue(claims)` 模拟登录签发 token；
- `S2IamStub.verify(token)` 是**真实适配器必须实现的部分**：校验签名并返回 `Claims(sub, name, org_id, site_id, role)`；
- 接入方式：实现 `IamBackend` 协议并调用 `set_backend()`，其余代码（路由 / 仓储 / 服务）对 S2-IAM 无感知。

真实部署时 token 校验密钥从环境变量读取；桩里的常量密钥只用于本地与测试。

## 数据库

`alembic.ini` **不含任何 DSN**，`alembic/env.py` 从 `AUDIT_TEST_DSN` / `AUDIT_DSN` 读取：

```bash
export AUDIT_DSN='postgresql+psycopg://<user>:<password>@<host>:<port>/<database>'
alembic upgrade head      # 建表 + 外键 + doc_audit_log 三个触发器
alembic downgrade base
```

触发器（PostgreSQL，`app/db_objects.py`）：`doc_audit_log_immutable()` 以 plpgsql `RAISE EXCEPTION ... ERRCODE insufficient_privilege` 拒绝，
挂 `trg_doc_audit_log_no_update`（BEFORE UPDATE ROW）、`trg_doc_audit_log_no_delete`（BEFORE DELETE ROW）、`trg_doc_audit_log_no_truncate`（BEFORE TRUNCATE STATEMENT）。
SQLite 回落用 `RAISE(ABORT, ...)` 建同样的 UPDATE / DELETE 两个触发器。

## 已知边界

1. S2-IAM 以接口桩代替，真实 token 校验待接入（见上）。
2. `doc_contract.enterprise_id` / `doc_quote.enterprise_id` 在 ORM 层是普通字符串列，外键约束由迁移安装（`fk_doc_contract_enterprise` / `fk_doc_quote_enterprise`）—— 之所以不在 ORM 声明 ForeignKey，是因为 DataScope 的 owned 过滤要 JOIN `member_enterprise`，声明级外键会让 SQLAlchemy 抛 `AmbiguousForeignKeysError`。
3. 触发器的 TRUNCATE 保护只在 PostgreSQL 存在（SQLite 无 TRUNCATE 语句）。
4. 上传接口只接收元数据与对象 key，不处理二进制流；对象存储接入不在本单范围。
5. 审计表只增不删，因此开发/测试环境的清理一律用 DROP SCHEMA（PG）或重建库（SQLite），不存在 "清空审计表" 的操作。
