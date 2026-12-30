# CyberJobs LLM Lab

**大模型时代网络工程 / 网络安全岗位：公开 JD 数据集、本地 Qwen 抽取评测与 SOC 学习路径**

《开源人工智能》课程作业（2026-12-27 数据快照）。本项目采集国家大学生就业服务平台（NCSS）的公开岗位，完成清洗、脱敏、去重、标注、本地开源大模型抽取评测、技能统计和岗位画像，并设计 32 周学习路径。

- **最终数据**：203 条唯一 JD（安全类 188、网络类 15）；≥200 条要求。
- **标注**：40 条分层抽样（30 security + 10 network），30 类技能、13 类岗位、AI 标记。
- **主模型**：Qwen2.5-3B-Instruct（Q4_K_M）在本机 CPU 经 llama.cpp 推理，无云端 API。
- **评测结论**：3B micro F1 **0.378**；正则 baseline **0.779**；1.5B **0.371**。3B 相对 1.5B 只提高 0.7 个百分点；3B 与正则之差 95% CI 为 **[−0.472, −0.335]**。
- **目标岗位**：安全运营/SOC（标题口径 24 条）；完整画像见 [docs/role_profile.md](docs/role_profile.md)。
- **学习路径**：32 周、5 阶段、每阶段有可验证产出；见 [docs/learning_path.md](docs/learning_path.md)。

> 本仓库是“可复现的研究脚手架 + 报告初稿”，由 AI 编程助手辅助生成代码、图表与文字。课程要求“禁止直接让大模型代写全部报告”，**提交前请务必按 [docs/author_review.md](docs/author_review.md) 复核标注、改写文字、确认贡献**。不要直接把它当作无需复核的成品提交。

## 快速查看

| 想了解 | 打开 |
|---|---|
| 完整中文分析报告（Word，含 10 张图与完整参考文献） | [reports/大模型时代网络安全岗位研究_分析报告.docx](reports/大模型时代网络安全岗位研究_分析报告.docx) |
| 完整中文分析报告（Markdown 源） | [reports/report.md](reports/report.md) |
| 可视化 | [reports/figures/](reports/figures/)（10 张） |
| 公开数据集 | [data/clean/jobs.jsonl](data/clean/jobs.jsonl) / [jobs.csv](data/clean/jobs.csv) |
| 金标与标注协议 | [data/eval/gold_annotations.jsonl](data/eval/gold_annotations.jsonl) / [docs/annotation_protocol.md](docs/annotation_protocol.md) |
| 评测指标 | [data/eval/metrics.json](data/eval/metrics.json) / [reports/tables/](reports/tables/) |
| 采集与脱敏审计 | [docs/collection_audit.md](docs/collection_audit.md) / [docs/data_ethics.md](docs/data_ethics.md) |
| 数据字段 | [docs/data_dictionary.md](docs/data_dictionary.md) |
| 复现 | [docs/reproducibility.md](docs/reproducibility.md) |
| 约束与复核 | [docs/author_review.md](docs/author_review.md) |

## 数据与合规（摘要）

- 数据源：[国家大学生就业服务平台（NCSS）](https://www.ncss.cn/student/jobs/index.html) 公开职位列表/详情页；只读、不登录、不绕验证码。
- 请求间隔搜索 ≥0.65 秒、详情 ≥0.7 秒；失败退避；896 条请求审计，全部 200 响应；`robots.txt` 返回 SPA HTML 外壳，记录为“未发现机器可读规则”，不误报为允许抓取。
- 827 个标题过滤候选 → 本轮 775 个进入详情 → 562 个正文完整 → 387 个通过相关性/边界 → 去重后 **203**。
- 去标识化：去掉 jobId/雇主/招聘 URL/联系人/邮箱/电话/地址；残留检查为 0（第三方厂商技能名单独计数，不作为雇主泄露）。
- 数据仅用于课程研究；原始页面和雇主映射留在本地 `data/private/`（已 `.gitignore`），不公开。源文本权利归原发布方。

详见 [docs/collection_audit.md](docs/collection_audit.md)、[docs/data_ethics.md](docs/data_ethics.md)。

## 方法与复现

```powershell
python -m pip install -r requirements.txt
python src/collect_search.py
python src/fetch_details.py --limit 775
python src/build_dataset.py
python src/make_sample.py
python src/evaluate.py
python src/analyze.py
python src/make_figures.py
python scripts/build_report_docx.py
python tools/validate.py
```

本地模型启动与 1.5B 对照命令见 [docs/reproducibility.md](docs/reproducibility.md)；模型权重不进入仓库。评测的 40 条金标在 `data/eval/gold_annotations.jsonl`，单标注者审计金标（audit gold），不是双人专家共识。

## 结果速览

| 指标（40 条金标，1200 个文档-技能对） | Qwen2.5-3B | Qwen2.5-1.5B | 正则 baseline |
|---|---:|---:|---:|
| micro precision | 0.466 | 0.525 | 0.777 |
| micro recall | 0.318 | 0.286 | 0.780 |
| **micro F1** | **0.378** | **0.371** | **0.779** |
| macro F1 | 0.254 | 0.243 | 0.694 |

- 3B 相对 1.5B 仅 +0.7 个百分点；相对正则 −40.1 个百分点（配对 bootstrap 95% CI [−0.472, −0.335]）。
- 3B 把 7 条金标“安全运维/系统运维”判成“安全运营/SOC”；模型可用于补充召回/解释，不应未经评测替代规则。
- AI/大模型安全关键词在 203 条中 14.3%，SOC 目标子集中仅 4.2%；属于新兴增量而非普遍硬门槛。

完整数字与错误分析见 [reports/report.md](reports/report.md)。

## 仓库结构

```text
src/              采集、解析、清洗、抽样、抽取、评测、统计、作图
data/clean/       203 条公开去标识化 JD
data/eval/        40 条样本、金标、预测、指标
data/extracted/   3B 全量/1.5B 样本抽取、原始响应
data/quality/     漏斗、脱敏、请求审计、robots/搜索/详情摘要
reports/          中文报告、10 张图、统计表
docs/             数据字典、标注协议、伦理、采集审计、复现、参考文献、岗位画像、学习路径
tools/            校验与 SHA-256 清单
scripts/          分析层一键复跑
.github/          CI 校验
```

## 已知限制

- 单平台、以校招/实习为主；不能代表全国全部社招岗位。
- network 类仅 15 条，只用于对照；目标 SOC 画像采用标题口径 24 条，未使用噪声较大的 3B role 预测。
- 金标为单标注者、40 条，无第二独立标注者；指标受标注口径影响。
- 去重后仍有约 8 组规范化文本近重复（0.98 阈值）；在 0.90 阈值下保留 203 条代表。
- 3B 模型能力有限；7B/9B、双人标注、否定/隐式技能测试集是后续工作。
- 本数据为课程研究快照，不用于商业招聘、自动筛选或个人画像。

## 引用与许可

- 若使用本仓库，请引用 `CyberJobs LLM Lab contributors. CyberJobs LLM Lab: 网络安全岗位 JD 数据集、本地大模型抽取评测与 SOC 学习路径 (v1.0), 2026.` 并同时引用 NCSS、Qwen、NIST、OWASP 等来源。
- 代码：[MIT](LICENSE)。去标识化数据、标注、图表：建议 [CC BY 4.0](DATA_LICENSE.md)。源 JD 文本权利归原发布方。
- 详细参考文献见 [docs/references.md](docs/references.md) 与 [docs/references.bib](docs/references.bib)。

## 最后提醒

本仓库最有价值的是 **数据、代码、评测可复现性、失败分析和证据链**，不是“AI 代写”的结论。请保留 `docs/author_review.md` 的复核流程，按课程要求重写报告并提交自己的判断。
