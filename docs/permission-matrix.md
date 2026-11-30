# 权限矩阵（8 权限点 × 5 角色）

来源：`app/iam/roles.py`（代码即事实），配置导出见 `config/iam-role-mapping.yaml`。

| 权限点 | 运营专员 | 财务 | 招商业务员 | 站点负责人 | 系统管理员 |
| --- | --- | --- | --- | --- | --- |
| doc.contract.upload | ✅ | ❌ | ❌ | ✅ | ❌ |
| doc.contract.view | ✅ | ✅ | ✅（限本人负责企业） | ✅ | ❌ |
| doc.contract.review | ✅ | ✅ | ✅（限本人负责企业） | ✅ | ❌ |
| doc.contract.confirm | ❌ | ✅ | ❌ | ✅ | ❌ |
| doc.review.assign | ✅ | ❌ | ❌ | ✅ | ❌ |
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

判断说明（已写入 `roles.py` 的 `GRANT_RATIONALE`）：

- 财务 "确认合同" 前必须先核对字段，因此财务同时持有 `doc.contract.review`；
- 运营专员 负责"核对"，并需要把合同派进审核队列，因此持有 `doc.contract.review` 与 `doc.review.assign`；
- 招商业务员 对本人负责企业的合同可核对（`doc.contract.review`），但不能确认；
- 系统管理员 只持有 `doc.quote.rule.manage`，读范围 none —— **看不到任何合同正文**。
