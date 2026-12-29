# 数据字典

## 1. `data/clean/jobs.jsonl` / `jobs.csv`

每条记录是一条去标识化后的招聘 JD。JSONL 一行一条；CSV 为 UTF-8 with BOM，便于 Excel 打开。

| 字段 | 类型 | 说明 |
|---|---|---|
| `doc_id` | string | 公开文档 ID，形如 `CJ0001`，按稳定排序生成；不来自原始 jobId |
| `track` | string | `security`（网络安全类）或 `network`（网络工程/网络运维类） |
| `title` | string | 岗位标题；已去除企业名/品牌 |
| `description` | string | 岗位正文；已去除企业名、联系方式、URL、详细地址，保留职责/要求/加分项 |
| `province` | string | 省级地区 |
| `degree` | string | 学历要求（平台字段） |
| `salary_min_k` | number/null | 月薪下限（K/月，平台字段） |
| `salary_max_k` | number/null | 月薪上限（K/月，平台字段） |
| `salary_text` | string | 由薪资、学历、发布日期组合的可读文本；仅作展示 |
| `publish_date` | string | 发布日期（YYYY-MM-DD） |
| `update_date` | string | 更新日期（YYYY-MM-DD） |
| `source_platform` | string | 固定为 `国家大学生就业服务平台（NCSS）` |
| `is_internship` | bool | 标题含“实习/校招/应届”等词的启发式标记 |
| `description_chars` | int | 公开正文长度（字符） |
| `near_dup_group_size` | int | 近重复合并时该代表所属组大小；1 表示未合并 |

**不包含**：原始 `jobId`、雇主名称、雇主标识、招聘链接、联系人、邮箱、电话、微信/QQ、详细地址。原始映射仅保存在本地 `data/private/doc_map.jsonl`，不进入公开仓库。

## 2. `data/extracted/extractions.jsonl`

| 字段 | 类型 | 说明 |
|---|---|---|
| `doc_id` | string | 公共文档 ID |
| `track` | string | 轨道 |
| `status` | string | `ok` |
| `skills` | array<string> | 模型抽取的 30 类硬技能 ID，最多 10 个，去重 |
| `role` | string | 模型预测的主岗位方向 ID（R01–R13） |
| `role_label` | string | 岗位方向中文名 |
| `ai_related` | bool | 模型判断是否明确涉及 AI/大模型安全 |
| `attempts` | int | 调用/重试次数（含空值重试） |
| `validation` | object | 非法 ID、超量、未知角色等校验信息 |
| `extracted_at` | string | 抽取时间（UTC） |

`data/extracted/raw_responses.jsonl` 保存每次尝试的模型原始响应、耗时与 token 用量，用于审计。

## 3. `data/eval/`

| 文件 | 说明 |
|---|---|
| `sample.jsonl` | 40 条分层随机抽样文档（30 security + 10 network） |
| `sample_method.json` | 种子、抽样方法、总体/样本轨道计数 |
| `gold_annotations.jsonl` | 标注集：`doc_id`, `skills`, `role`, `ai_related`, 备注、证据摘要 |
| `annotation_packet.md` | 标注时使用的只读文档包（不含模型输出） |
| `predictions_llm.jsonl` | 40 条样本上的模型预测 |
| `predictions_regex.jsonl` | 40 条样本上的正则 baseline 预测 |
| `predictions_primary.jsonl` | 空值恢复前的主提示输出（敏感性分析） |
| `metrics.json` | 汇总指标、标签级指标、配对 bootstrap 区间、角色与 AI 标记结果 |
| `per_document.jsonl` | 每条样本的 TP/FP/FN、漏标与多标 |

## 4. `data/quality/`

| 文件 | 说明 |
|---|---|
| `funnel.json` | 候选 → 详情完整 → 正文长度 → 相关性 → 去重 → 最终样本的漏斗，以及残余 PII 检查 |
| `redaction_report.json` | 脱敏规则、替换计数、残余检查 |
| `request_audit.jsonl` | 采集/模型请求审计：时间、端点、状态、字节数；jobId 仅以 SHA-256 前 12 位记录 |
| `robots_check.json` | `robots.txt` 访问结果与解释（该站当前返回 HTML 外壳） |

## 5. 类别与标签

- 30 个硬技能、13 个岗位方向的完整定义见 `src/taxonomy.py` 与 `docs/annotation_protocol.md`。
- 类别是课程研究用的固定词表，不是 O*NET 或 NICE 的官方分类；报告讨论了其局限。

## 6. 许可与隐私

- 代码：MIT；去标识化数据/标注/图表：建议 CC BY 4.0。
- 原始 JD 文本权利归原发布方。数据仅用于课程研究；不得重新识别雇主或个人，不得商用。
