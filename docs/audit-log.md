# 审计日志 `doc_audit_log`

## 字段

`actor`（操作人 user id）、`action`、`target_type`、`target_id`、`org_id`、`site_id`、`ip`、`user_agent`、`before_hash`、`after_hash`、`at`。

## action 白名单

`upload`、`issue_download_url`、`update_field`、`confirm`、`reject`、`approve_quote`、`export`。
`AuditWriter.record()` 拒绝白名单外的 action（`UnknownAuditAction`）。

## before_hash / after_hash

字段级规范化后 SHA-256（`app/services/hashing.py`）：

1. 取固定字段序 `HASH_FIELDS = (title, amount_cents, status, enterprise_id, body_text, original_object_key)`；
2. 字符串去首尾空白、内部空白折叠为一个空格；金额保持整数分；`None` → `null`；
3. 规整 JSON（`sort_keys=True`, 紧凑分隔符）后 `sha256` 十六进制。

同一内容恒得同一哈希；任一字段变化哈希即变。`upload` 的 `before_hash` 为 `null`。

## 不可变

数据库触发器，不是应用层校验：

- PostgreSQL：`BEFORE UPDATE` / `BEFORE DELETE`（行级）与 `BEFORE TRUNCATE`（语句级）执行 `doc_audit_log_immutable()`，
  `RAISE EXCEPTION 'doc_audit_log is append-only: % is forbidden on %', TG_OP, TG_TABLE_NAME`，`ERRCODE = insufficient_privilege`；
- SQLite：`RAISE(ABORT, ...)` 同上两个事件。

应用层也没有任何 UPDATE / DELETE 路径：`AuditLogRepository` 只有 `append()` 与 `list()`。

## 查询

`GET /api/doc/audit-logs?action=&target_id=&limit=&offset=`，仅站点负责人与系统管理员，按 `org_id` + `site_id` 过滤。

## 清理

因为禁止 DELETE，测试与演练的清理**只能**用 `DROP SCHEMA ... CASCADE`（PG）或重建数据库（SQLite）。
`tests/conftest.py` 与 `scripts/run_suite.py` 都按这个方式清理。
