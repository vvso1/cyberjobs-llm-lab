"""Filter, de-identify, de-duplicate and publish the JD dataset."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    CLEAN,
    PRIVATE,
    QUALITY,
    compact_ws,
    ensure_dirs,
    now_iso,
    read_jsonl,
    stable_hash,
    write_json,
    write_jsonl,
)

# Explicit cybersecurity evidence used for the relevance gate.  One weak hit
# is not enough: jobs whose body only says "安全" are rejected.
CYBER_TERMS = [
    "网络安全", "信息安全", "网络空间安全", "渗透测试", "渗透", "漏洞挖掘",
    "漏洞挖掘与利用", "漏洞研究", "漏洞扫描", "漏洞修复", "安全运营",
    "安全运维", "安全开发", "安全研究", "安全服务", "安全架构", "安全分析",
    "安全评估", "安全测评", "安全审计", "安全加固", "安全设备", "安全策略",
    "安全合规", "数据安全", "云安全", "应用安全", "Web安全", "主机安全",
    "终端安全", "等保", "等级保护", "应急响应", "事件响应", "威胁情报",
    "红队", "蓝队", "红蓝对抗", "攻防演练", "代码审计", "风险评估", "日志分析",
    "流量分析", "访问控制", "零信任", "渗透工程师", "安全测试", "安全监测",
    "安全产品", "安全解决方案", "安全咨询", "安全培训", "安全意识", "SIEM",
    "SOC", "WAF", "IDS", "IPS", "防火墙", "漏洞", "密码学", "加密",
    "身份认证", "权限管理", "安全基线", "安全巡检", "安全应急",
]
NETWORK_TERMS = [
    "路由", "交换", "TCP/IP", "VLAN", "OSPF", "BGP", "MPLS", "SDN", "VPN",
    "防火墙", "负载均衡", "网络设备", "网络规划", "网络设计", "网络部署",
    "网络运维", "网络管理", "网络优化", "网络监控", "网络故障", "网络协议",
    "无线网络", "数据中心网络", "网络架构", "华为", "华三", "H3C", "思科",
    "Cisco", "网络工程师", "网络建设", "网络实施", "网络技术支持", "系统集成",
    "网络系统", "网络工程", "网络管理员", "交换机", "路由器",
]
NON_CYBER_CONTEXT = re.compile(
    r"安全生产|生产安全|消防安全|食品安全|施工安全|环境安全|职业健康|安全员|"
    r"安检|消防|防火|安全保卫|注册安全工程师|建筑安全|交通安全|校园安全|"
    r"内容审核|电话销售|课程顾问|招生顾问|保险销售"
)
# Functional safety / RAMS is a different discipline.  A title such as
# "功能安全开发工程师" can share tokens with "安全" but is not cybersecurity.
FUNCTIONAL_SAFETY = re.compile(
    r"功能安全|预期功能安全|SOTIF|ISO\s*26262|ISO\s*21448|RAMS|故障树|事件树|FMEA"
)
# Environmental / occupational / construction safety ("EHS") shares the word
# "安全" with cybersecurity.  A small number of EHS ads remain possible even
# after title filtering, so require cyber-specific evidence when EHS terms
# dominate the description.  The rule avoids rejecting a real security JD that
# merely mentions "安全生产" in company boilerplate.
EHS_CONTEXT = re.compile(
    r"安全生产|安全环保|环保|环境工程|职业健康|危险源|施工现场|工地|安全工程|"
    r"建筑工程|化工|特种设备|事故调查|三同时|安全员|特种作业|劳保用品|"
    r"安全技术操作规程|安全标准化|EHS|HSE"
)
CYBER_CORE = re.compile(
    r"网络安全|网络空间安全|信息安全|渗透测试|渗透工程师|漏洞挖掘|漏洞扫描|"
    r"漏洞检测|漏洞分析|漏洞验证|等保|等级保护|防火墙|WAF|IDS|IPS|SOC|"
    r"安全运营|安全运维|安全开发|安全服务|安全设备|数据安全|云安全|应用安全|"
    r"代码审计|应急响应|威胁情报|日志分析|流量分析|终端安全|主机安全|攻击|"
    r"入侵|黑客|密码学|加密|访问控制|零信任|安全架构|安全加固|安全基线|"
    r"安全监测|安全研究|安全测试|安全审计|可信计算|CISP|CISSP"
)

REGION_PREFIXES = [
    "北京", "上海", "天津", "重庆", "广东", "广州", "深圳", "浙江", "杭州",
    "江苏", "南京", "苏州", "四川", "成都", "湖北", "武汉", "湖南", "长沙",
    "陕西", "西安", "河南", "郑州", "山东", "济南", "青岛", "福建", "厦门",
    "安徽", "合肥", "河北", "石家庄", "辽宁", "沈阳", "大连", "吉林", "长春",
    "黑龙江", "哈尔滨", "江西", "南昌", "广西", "南宁", "云南", "昆明",
    "贵州", "贵阳", "海南", "海口", "山西", "太原", "内蒙古", "呼和浩特",
    "新疆", "乌鲁木齐", "甘肃", "兰州", "宁夏", "银川", "青海", "西宁",
    "西藏", "拉萨", "中国",
]
COMPANY_SUFFIXES = [
    "股份有限公司", "有限责任公司", "集团有限公司", "有限公司", "分公司",
    "集团", "公司", "科技", "信息技术", "信息科技", "网络科技", "网络技术",
    "安全技术", "技术服务", "技术开发", "技术", "研究院", "研究所", "学院",
    "大学", "中心", "银行", "医院", "实业", "咨询", "服务", "认证", "检测",
]
COMMON_CORES = {
    "网络安全", "信息安全", "数据安全", "网络", "安全", "科技", "信息",
    "网络工程", "技术服务", "信息技术", "有限公司", "股份有限公司", "集团",
    "技术", "中国", "认证", "检测", "系统集成", "安全服务",
}
PLACEHOLDER_EMAIL = "[邮箱已脱敏]"
PLACEHOLDER_PHONE = "[电话已脱敏]"
PLACEHOLDER_URL = "[链接已移除]"
PLACEHOLDER_EMPLOYER = "[企业]"


def ms_to_date(value) -> str:
    if not value:
        return ""
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        return ""


def evidence_count(text: str, terms: list[str]) -> tuple[int, list[str]]:
    found = [term for term in terms if term and term in text]
    # Avoid double counting cases where one term is a substring of another.
    found.sort(key=len, reverse=True)
    distinct: list[str] = []
    for term in found:
        if not any(term in longer for longer in distinct):
            distinct.append(term)
    return len(distinct), distinct


def brand_candidates(employer: str) -> list[str]:
    """Generate conservative strings that could identify the employer."""
    if not employer:
        return []
    names = {employer.strip()}
    text = re.sub(r"[（(].*?[)）]", "", employer)
    text = re.sub(r"[\s·•/|,，;；]+", "", text)
    changed = True
    while changed:
        changed = False
        for prefix in REGION_PREFIXES:
            if text.startswith(prefix) and len(text) > len(prefix) + 1:
                text = text[len(prefix):]
                changed = True
        for suffix in COMPANY_SUFFIXES:
            if text.endswith(suffix) and len(text) > len(suffix) + 1:
                text = text[: -len(suffix)]
                changed = True
    if text and len(text) >= 3:
        names.add(text)
    # A short brand often sits before an industry word.
    for marker in ("认证", "检测", "科技", "信息", "网络", "安全", "技术", "电子",
                   "电气", "通信", "软件", "数据", "智能", "实业", "咨询", "服务"):
        if marker in text:
            prefix = text.split(marker, 1)[0]
            if 2 <= len(prefix) <= 6:
                names.add(prefix)
    result = []
    for name in sorted(names, key=len, reverse=True):
        if len(name) >= 2 and name not in COMMON_CORES:
            result.append(name)
    return result


def anonymize(text: str, employer: str, replacement_log: dict[str, int]) -> str:
    text = text or ""
    for name in brand_candidates(employer):
        if name in text:
            count = text.count(name)
            text = text.replace(name, PLACEHOLDER_EMPLOYER)
            replacement_log["employer"] = replacement_log.get("employer", 0) + count
    # URLs before e-mail so that URLs containing @ are not left behind.
    new = re.sub(r"https?://[^\s，,；;）)]+", PLACEHOLDER_URL, text)
    if new != text:
        replacement_log["url"] = replacement_log.get("url", 0) + 1
    text = new
    new = re.sub(r"www\.[^\s，,；;）)]+", PLACEHOLDER_URL, text)
    if new != text:
        replacement_log["url"] = replacement_log.get("url", 0) + 1
    text = new
    new = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", PLACEHOLDER_EMAIL, text)
    if new != text:
        replacement_log["email"] = replacement_log.get("email", 0) + len(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text))
    text = new
    # Mainland mobile numbers, landline numbers and ID-like long numbers.
    new = re.sub(r"(?<!\d)1[3-9]\d{9}(?!\d)", PLACEHOLDER_PHONE, text)
    new = re.sub(r"(?<!\d)0\d{2,3}[-－ ]?\d{7,8}(?!\d)", PLACEHOLDER_PHONE, new)
    new = re.sub(r"(?<!\d)\d{17}[\dXx](?!\d)", PLACEHOLDER_PHONE, new)
    if new != text:
        replacement_log["phone"] = replacement_log.get("phone", 0) + 1
    text = new
    # Contact labels: keep the label, remove the value.
    new = re.sub(
        r"((?:联系人|联系方式|咨询电话|联系电话|手机|电话|微信|QQ|邮箱|电子邮箱|简历投递)\s*[:：]?\s*)"
        r"([A-Za-z0-9\u4e00-\u9fa5@._+\- ]{2,40})",
        lambda m: m.group(1) + "[联系方式已脱敏]",
        text,
    )
    new = re.sub(
        r"((?:单位地址|公司地址|工作地址|联系地址|地址)\s*[:：]\s*)"
        r"([^\n；;。]{2,80})",
        lambda m: m.group(1) + "[地址已脱敏]",
        new,
    )
    text = compact_ws(new)
    return text


def public_salary(row: dict) -> tuple[float | None, float | None, str]:
    low, high = row.get("salary_low"), row.get("salary_high")
    try:
        low = float(low) if low is not None else None
    except (TypeError, ValueError):
        low = None
    try:
        high = float(high) if high is not None else None
    except (TypeError, ValueError):
        high = None
    parts = []
    if low and high:
        if low == high:
            parts.append(f"{low:g}K/月")
        else:
            parts.append(f"{low:g}-{high:g}K/月")
    elif low:
        parts.append(f"≥{low:g}K/月")
    elif high:
        parts.append(f"≤{high:g}K/月")
    degree = row.get("degree") or ""
    if degree:
        parts.append(degree)
    publish = ms_to_date(row.get("publish_date_ms") or row.get("update_date_ms"))
    if publish:
        parts.append(f"发布 {publish}")
    return low, high, " | ".join(parts) if parts else "未说明"


def main() -> None:
    ensure_dirs()
    candidates = read_jsonl(PRIVATE / "details_parsed.jsonl")
    if not candidates:
        raise SystemExit("No details_parsed.jsonl. Run fetch_details.py first.")

    funnel = {
        "candidates_collected": len(candidates),
        "detail_ok": 0,
        "description_ge_60": 0,
        "rejected_title_or_short": 0,
        "rejected_relevance": 0,
        "rejected_non_cyber_context": 0,
        "evidence_passed": 0,
        "exact_duplicates": 0,
        "near_duplicates": 0,
        "final_docs": 0,
    }
    rejection_counts: dict[str, int] = defaultdict(int)
    replacement_log: dict[str, int] = {}
    provenance = []
    staged = []

    for row in candidates:
        if not row.get("detail_ok"):
            funnel["rejected_title_or_short"] += 1
            continue
        funnel["detail_ok"] += 1
        title = compact_ws(row.get("detail_title") or row.get("title") or "")
        desc = compact_ws(row.get("detail_description") or "")
        if len(desc) < 60:
            funnel["rejected_title_or_short"] += 1
            rejection_counts["description_too_short"] += 1
            continue
        funnel["description_ge_60"] += 1
        # Apply the non-cyber gate to the title only.  Company boilerplate in
        # a legitimate security JD often mentions "安全生产" or "消防"; using
        # it on the body rejected many valid security roles in earlier runs.
        if NON_CYBER_CONTEXT.search(title):
            funnel["rejected_non_cyber_context"] += 1
            rejection_counts["non_cyber_context"] += 1
            continue
        if FUNCTIONAL_SAFETY.search(title) or (
            FUNCTIONAL_SAFETY.search(desc[:160])
            and not re.search(r"网络安全|信息安全|网络空间安全", title + desc[:160])
        ):
            funnel["rejected_non_cyber_context"] += 1
            rejection_counts["functional_safety"] += 1
            continue
        ehs_hits = len(set(EHS_CONTEXT.findall(desc)))
        cyber_hits = len(set(CYBER_CORE.findall(desc)))
        if ehs_hits >= 2 and cyber_hits < 2:
            funnel["rejected_non_cyber_context"] += 1
            rejection_counts["ehs_safety"] += 1
            continue
        track = row.get("track") or "security"
        if track == "network":
            n, hits = evidence_count(desc, NETWORK_TERMS)
            threshold = 2
        else:
            n, hits = evidence_count(desc, CYBER_TERMS)
            threshold = 2
        if n < threshold:
            funnel["rejected_relevance"] += 1
            rejection_counts[f"{track}_low_evidence"] += 1
            continue
        funnel["evidence_passed"] += 1
        employer = row.get("employer_internal") or ""
        anon_title = anonymize(title, employer, replacement_log)
        anon_desc = anonymize(desc, employer, replacement_log)
        if len(anon_desc) < 60:
            funnel["rejected_title_or_short"] += 1
            rejection_counts["description_empty_after_redaction"] += 1
            continue
        low, high, salary_text = public_salary(row)
        publish = ms_to_date(row.get("publish_date_ms"))
        update = ms_to_date(row.get("update_date_ms"))
        is_intern = bool(re.search(r"实习|校招|应届", title))
        staged.append(
            {
                "title": anon_title,
                "description": anon_desc,
                "province": row.get("province") or "",
                "degree": row.get("degree") or "",
                "salary_min_k": low,
                "salary_max_k": high,
                "salary_text": salary_text,
                "publish_date": publish,
                "update_date": update,
                "source_platform": "国家大学生就业服务平台（NCSS）",
                "track": track,
                "is_internship": is_intern,
                "description_chars": len(anon_desc),
                "evidence_hits": "|".join(hits[:8]),
                "_employer": employer,
                "_job_id": row.get("job_id"),
                "_source_type": row.get("source_type"),
                "_publish_ms": row.get("publish_date_ms") or 0,
            }
        )
        provenance.append({"job_id": row.get("job_id"), "doc_hash": stable_hash(anon_title + "|" + anon_desc)})

    # Exact duplicates on the normalised public text.
    exact_seen: dict[str, dict] = {}
    for row in staged:
        key = hashlib.sha256((row["title"] + "|" + row["description"]).encode("utf-8")).hexdigest()
        if key in exact_seen:
            funnel["exact_duplicates"] += 1
            if len(row["description"]) > len(exact_seen[key]["description"]):
                exact_seen[key] = row
        else:
            exact_seen[key] = row
    unique = list(exact_seen.values())

    # Near-duplicate groups: char TF-IDF cosine >= 0.90, connected components;
    # keep the longest description in each component.
    near_groups = []
    if len(unique) > 1:
        vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)
        matrix = vectorizer.fit_transform([r["description"] for r in unique])
        sims = cosine_similarity(matrix)
        parent = list(range(len(unique)))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        for i in range(len(unique)):
            for j in range(i + 1, len(unique)):
                if sims[i, j] >= 0.90:
                    union(i, j)
        groups: dict[int, list[int]] = defaultdict(list)
        for i in range(len(unique)):
            groups[find(i)].append(i)
        seen_groups: set[int] = set()
        keep_indices = []
        for root, indices in groups.items():
            if len(indices) > 1:
                funnel["near_duplicates"] += len(indices) - 1
                near_groups.append(
                    {
                        "group_size": len(indices),
                        "kept_hash": stable_hash(unique[max(indices, key=lambda i: len(unique[i]["description"]))]["description"]),
                    }
                )
            keep = max(indices, key=lambda i: len(unique[i]["description"]))
            keep_indices.append(keep)
        keep_set = set(keep_indices)
        for root, indices in groups.items():
            if len(indices) > 1:
                unique[max(indices, key=lambda i: len(unique[i]["description"]))]["_near_group_size"] = len(indices)
        unique = [row for i, row in enumerate(unique) if i in keep_set]

    # Deterministic public order and identifiers.
    unique.sort(key=lambda r: (r["track"], r["publish_date"], hashlib.sha256((r["title"] + r["description"]).encode()).hexdigest()), reverse=True)
    public_rows = []
    private_map = []
    for i, row in enumerate(unique, 1):
        doc_id = f"CJ{i:04d}"
        group_size = row.get("_near_group_size", 1)
        public_rows.append(
            {
                "doc_id": doc_id,
                "track": row["track"],
                "title": row["title"],
                "description": row["description"],
                "province": row["province"],
                "degree": row["degree"],
                "salary_min_k": row["salary_min_k"],
                "salary_max_k": row["salary_max_k"],
                "salary_text": row["salary_text"],
                "publish_date": row["publish_date"],
                "update_date": row["update_date"],
                "source_platform": row["source_platform"],
                "is_internship": row["is_internship"],
                "description_chars": row["description_chars"],
                "near_dup_group_size": group_size,
            }
        )
        private_map.append(
            {
                "doc_id": doc_id,
                "job_id": row.get("_job_id"),
                "employer": row.get("_employer"),
                "source_type": row.get("_source_type"),
                "doc_hash": stable_hash(row["title"] + "|" + row["description"]),
            }
        )

    funnel["final_docs"] = len(public_rows)
    write_jsonl(CLEAN / "jobs.jsonl", public_rows)
    write_jsonl(PRIVATE / "doc_map.jsonl", private_map)
    write_jsonl(PRIVATE / "rejections.jsonl", [{"reason": k, "count": v} for k, v in sorted(rejection_counts.items())])

    with (CLEAN / "jobs.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(public_rows[0].keys()))
        writer.writeheader()
        writer.writerows(public_rows)

    # Residual PII checks over the final public text.  Employer leakage is
    # checked per document against that document's own employer only; a vendor
    # name (Huawei, H3C, QAX, etc.) appearing as a skill/certification is not
    # the hiring employer.
    residual = {"email": 0, "phone": 0, "url": 0, "own_employer": 0, "third_party_brand_mentions": 0}
    employer_by_doc = {m["doc_id"]: m.get("employer") or "" for m in private_map}
    all_employer_names = set()
    for employer in employer_by_doc.values():
        for name in brand_candidates(employer):
            if name and name != PLACEHOLDER_EMPLOYER:
                all_employer_names.add(name)
    for row in public_rows:
        text = row["title"] + " " + row["description"]
        residual["email"] += len(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text))
        residual["phone"] += len(re.findall(r"(?<!\d)1[3-9]\d{9}(?!\d)", text))
        residual["url"] += len(re.findall(r"https?://|www\.", text))
        own_names = brand_candidates(employer_by_doc.get(row["doc_id"], ""))
        residual["own_employer"] += sum(1 for name in own_names if name in text)
        residual["third_party_brand_mentions"] += sum(1 for name in all_employer_names if name in text)

    write_json(
        QUALITY / "funnel.json",
        {
            "generated_at": now_iso(),
            "funnel": funnel,
            "rejections": dict(rejection_counts),
            "residual_pii": residual,
            "public_fields": list(public_rows[0].keys()),
            "near_duplicate_groups": near_groups,
        },
    )
    write_json(
        QUALITY / "redaction_report.json",
        {
            "generated_at": now_iso(),
            "replacements": replacement_log,
            "residual_checks": residual,
            "rules": {
                "employer": "exact employer / conservative brand-core replacement",
                "email": "regex -> [邮箱已脱敏]",
                "phone": "mobile, landline, ID-like number -> [电话已脱敏]",
                "url": "http(s) and www -> [链接已移除]",
                "contact_labels": "value after 联系人/电话/微信/邮箱/地址 -> placeholder",
            },
            "published_private_fields": ["job_id", "employer", "source_type"],
        },
    )
    print(json.dumps({"final_docs": len(public_rows), "funnel": funnel, "residual": residual}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
