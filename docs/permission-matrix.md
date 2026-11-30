# 权限矩阵（8 权限点 × 5 角色）

来源：`app/iam/roles.py`（代码即事实），配置导出见 `config/iam-role-mapping.yaml`。

| 权限点 | 运营专员 | 财务 | 招商业务员 | 站点负责人 | 系统管理员 |
| --- | --- | --- | --- | --- | --- |
| doc.contract.upload | ✅ | ❌ | ❌ | ✅ | ❌ |
| doc.contract.view | ✅ | ✅ | ✅（限本人负责企业） | ✅ | ❌ |
| doc.contract.review | ✅ | ❌ | ❌ | ✅ | ❌ |
| doc.contract.confirm | ❌ | ✅ | ❌ | ✅ | ❌ |
| doc.review.assign | ❌ | ❌ | ❌ | ✅ | ❌ |
| doc.quote.create | ❌ | ❌ | ✅（限本人负责企业） | ✅ | ❌ |
| doc.quote.approve | ❌ | ✅ | ❌ | ✅ | ❌ |
| doc.quote.rule.manage | ❌ | ❌ | ❌ | ✅ | ✅ |

数据范围（仓储层 `DataScope`）：

| 角色 | contract | quote | quote_rule | 可读审计 |
| --- | --- | --- | --- | --- |
| 运营专员 | site | site | none | 否 |
| 财务 | site | site | none | 否 |
| 招商业务员 | owned（member_enterprise.owner_id = 本人） | owned | none | 否 |
| 站点负责人 | site | site | site | 是 |
| 系统管理员 | none（读不到合同正文） | site | org | 是 |

映射来源（返修 v2 后与订单【本单范围】默认映射逐条对齐，已写入 `roles.py` 的 `GRANT_RATIONALE`）：

- 运营专员＝上传、查看本 site、核对（`doc.contract.upload / view / review`），不含 `doc.review.assign`；
- 财务＝查看、确认合同、审批报价（`doc.contract.view / confirm`、`doc.quote.approve`），不含 `doc.contract.review`；核对与确认分属两个角色，不合并；
- 招商业务员＝仅本人负责企业的查看与创建报价（`doc.contract.view`、`doc.quote.create`），无核对、无确认、无审批；
- 站点负责人＝本 site 8 个权限点全部；
- 系统管理员＝只持有 `doc.quote.rule.manage`，读范围 none —— **看不到任何合同正文**。

`doc.review.assign` 属订单列出但未指定角色的运维权限，按「需求没写的一律不授予」只给站点负责人。
`tests/test_ac1_matrix.py` 的 `SPEC_GRANTS` 是这份规格的代码副本，两者不一致时测试直接失败。
