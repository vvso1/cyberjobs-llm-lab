# 复现说明（Reproducibility）

## 1. 环境

- 系统：Windows 11，32 个逻辑 CPU，约 32 GB 内存；本实验使用 CPU 推理，未使用 GPU。
- Python：3.14.6（也应在 3.12+ 上工作；CI 使用 3.12 做公开数据校验）。
- 依赖：`pip install -r requirements.txt`。
- 本地模型：
  - 主模型：Qwen2.5-3B-Instruct，GGUF Q4_K_M，文件 2,104,932,768 字节；
  - 对照：Qwen2.5-1.5B-Instruct，GGUF Q4_K_M，文件 1,117,320,736 字节；
  - 推理：llama.cpp `b13738` Windows CPU 构建，`llama-server.exe`。
  - 模型下载：Qwen 官方 Hugging Face / ModelScope 模型卡（见参考文献 [3][4]）。模型权重不进入仓库。
- 数据快照：2026-12-27，NCSS 公开岗位。

## 2. 目录与数据边界

- 公开数据：`data/clean/jobs.jsonl`（203 条）、`data/eval/`（样本/标注/评测）、`data/extracted/`（模型输出）。
- 本地私有数据：`data/private/`（原始 HTML、jobId/雇主映射、请求日志、候选）。已在 `.gitignore` 中排除，**不要**提交。
- 公开仓库不包含模型权重、原始页面或雇主映射。

## 3. 从采集到清洗

```powershell
# 0) 安装依赖
python -m pip install -r requirements.txt

# 1) 搜索公开 NCSS 职位索引（只读、限速；缓存到 data/private）
python src/collect_search.py

# 2) 获取详情页（本快照使用前 775 个候选）
python src/fetch_details.py --limit 775

# 3) 清洗、去标识化、去重、生成公开数据和漏斗
python src/build_dataset.py

# 4) 按 seed 20261227 分层抽样 40 条（30 security + 10 network）
python src/make_sample.py
```

说明：

- 采集脚本会重新访问站点，结果会随时间和站点内容变化；本仓库的统计以冻结的 `data/` 为准。
- 由于站点更新，`collect_search.py` 重新运行时可能得到不同的候选数；`--limit 775` 是本次快照当年的本地抓取边界，不是未来必须复制的配额。
- `data/private` 不公开，因此“从原始 HTML 完全重建”的本地步骤需要自行抓取；公开的清洗/评测/分析层可直接由已附数据复现。

## 4. 本地模型

### 4.1 启动主模型（Qwen2.5-3B）

```powershell
vendor\llama\llama-server.exe `
  -m models\qwen2.5-3b-instruct-q4_k_m.gguf `
  --host 127.0.0.1 --port 18081 -c 4096 -t 16 -ngl 0 --no-webui `
  --alias qwen2.5-3b-instruct
```

### 4.2 抽取

```powershell
python src/llm_extract.py `
  --base-url http://127.0.0.1:18081 `
  --model-name qwen2.5-3b-instruct-q4_k_m `
  --output data/extracted/extractions.jsonl `
  --raw-output data/extracted/raw_responses.jsonl
```

### 4.3 1.5B 对照（只跑 40 条标注样本）

```powershell
vendor\llama\llama-server.exe -m models\qwen2.5-1.5b-instruct-q4_k_m.gguf --host 127.0.0.1 --port 18080 -c 4096 -t 16 -ngl 0 --no-webui --alias qwen2.5-1.5b-instruct
python src/llm_extract.py --input data/eval/sample.jsonl --base-url http://127.0.0.1:18080 --model-name qwen2.5-1.5b-instruct-q4_k_m --output data/extracted/extractions_1.5b_sample.jsonl --raw-output data/extracted/raw_responses_1.5b_sample.jsonl
```

### 4.4 解码参数

- temperature 0.1，top_p 0.9，max_tokens 180，repeat_penalty 1.15；
- JSON schema 约束输出字段：`skills`（最多 10 个技能名称）、`role`（13 选 1）、`ai_related`（布尔）；
- 提示词要求只依据 JD 原文，不得补全；每 10 条打印一次进度；
- 非法 ID/角色会被校验并记录；空技能会最多重试一次，重试记录在 `raw_responses.jsonl`；
- 本快照的主抽取模型为 Qwen2.5-3B，1.5B 仅用于“模型规模”对照。

## 5. 标注与评测

```powershell
# 标注文件 data/eval/gold_annotations.jsonl 已提供
python src/evaluate.py
```

- 样本：40 条，seed 20261227，30 security + 10 network。
- 标注：30 类硬技能多标签、13 类主方向单标签、`ai_related` 布尔；协议见 `docs/annotation_protocol.md`。
- 指标：40×30=1200 个文档-技能对；micro P/R/F1、macro F1、标签级指标、配对文档 bootstrap（2000 次）的 95% CI；角色准确率；AI 标记。
- 方法：Qwen2.5-3B、正则 baseline、空值恢复前主输出、并集/交集 hybrid、1.5B 对照。

## 6. 统计、聚类、图表

```powershell
python src/analyze.py
python src/make_figures.py
python scripts/build_report_docx.py
```

- `src/analyze.py` 产出 `reports/summary_stats.json`、`reports/jobs_with_features.jsonl`、`reports/tables/*.csv`。
- `src/make_figures.py` 产出 `reports/figures/*.png`。
- `scripts/build_report_docx.py` 将 `reports/report.md` 转为 `reports/大模型时代网络安全岗位研究_分析报告.docx`；需要 `python-docx`（已列入依赖）。
- 聚类：JD 用 30 维技能二值向量做 KMeans（k=3–7，按 silhouette 选 k，限制每簇 ≥ 8 条且最大簇 ≤ 60%）；技能簇用 Ward 层次聚类（n=5）处理 30×203 的技能-文档矩阵；所有参数与候选表写入 `reports/tables/jd_cluster_model.json`。技能簇会保留一个“泛安全”大簇，报告将其作为 3B 输出过宽的负面证据。
- 注意：目标岗位画像使用标题关键词定义的 24 条 SOC/运营岗子集，不使用 3B 的 role 预测；这样可以避免模型角色误分影响画像。模型角色分布仍作为实验对象报告。

## 7. 校验与打包

```powershell
python tools/validate.py
python tools/write_manifest.py
```

`tools/validate.py` 检查：≥200 条、字段完整、无 jobId/雇主字段、无邮箱/手机号/URL、样本/金标/预测数量、技能集合合法、指标表完整、至少 6 张图。

## 8. 复现边界

- 站点内容、招聘岗位和薪资会变化；重新采集不能保证完全复现 2026-12-27 的 203 条。
- 本快照的公开数据经过脱敏；原始映射不公开，防止重识别。
- 3B 模型的随机性很低（temperature 0.1），但不同 llama.cpp 构建/线程数可能有细微输出差异；冻结的 `data/extracted` 是本次结果。
- 本快照仍存在约 8 组“规范化文本近重复”的残余（按 0.98 阈值），已在报告限制中披露；请不要把它当作绝对无重复集合。
- 数据为 NCSS 校招/实习为主，不能外推到全部社招；network 类仅 15 条，仅用于对照。

## 9. 文件清单

| 路径 | 内容 |
|---|---|
| `src/` | 采集、解析、清洗、抽样、抽取、评测、统计、作图 |
| `data/clean/jobs.jsonl` | 203 条公开去标识化 JD |
| `data/eval/` | 样本、标注、指标、逐文档预测 |
| `data/extracted/` | 3B 全量抽取、1.5B 样本对照、原始响应 |
| `data/quality/` | 漏斗、脱敏报告、请求审计、robots 检查 |
| `reports/` | 中文报告、图表、统计表 |
| `docs/` | 数据字典、标注协议、伦理、复现、参考文献、岗位画像、学习路径 |
| `tools/` | 校验与清单 |
