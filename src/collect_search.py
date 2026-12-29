"""Search the public NCSS job index and cache candidate metadata.

Source: National College Students' Employment Service Platform (NCSS)
https://www.ncss.cn/student/jobs/index.html

Compliance notes
----------------
* only public, unauthenticated search pages are requested;
* requests are spaced by >= 0.65 s and retried with backoff;
* /robots.txt is fetched and archived before collection;
* raw results stay in data/private and are never committed;
* employer names, job IDs and URLs are removed before publication.
"""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    PRIVATE,
    RAW,
    PoliteSession,
    append_jsonl,
    compact_ws,
    ensure_dirs,
    now_iso,
    request_audit,
    stable_hash,
    write_json,
    write_jsonl,
)

SEARCH_URL = "https://www.ncss.cn/student/jobs/jobslist/ajax/"
SEARCH_DIR = RAW / "search"

# Query terms are deliberately split into the two occupational tracks named in
# the assignment.  The search API uses these as free-text title/body queries.
SECURITY_KEYWORDS = [
    "网络安全",
    "信息安全",
    "渗透测试",
    "安全运营",
    "安全开发",
    "安全研究",
    "安全运维",
    "安全服务",
    "等保测评",
    "安全评估",
    "数据安全",
    "云安全",
    "漏洞挖掘",
    "应用安全",
    "安全架构",
    "网络空间安全",
    "安全工程师",
    "安全分析",
    "威胁情报",
    "大模型安全",
    "安全测试工程师",
    "安全运营工程师",
    "安全研发工程师",
    "安全服务工程师",
    "安全技术工程师",
    "数据安全工程师",
    "云安全工程师",
    "安全管理员",
    "安全专家",
    "安全顾问",
    "等保测评师",
    "渗透测试工程师",
    "漏洞挖掘工程师",
    "安全研究员",
    "信息安全工程师",
    "网络安全工程师",
    "AI安全工程师",
    "安全架构师",
    "安全",
]

NETWORK_KEYWORDS = [
    "网络工程师",
    "网络运维工程师",
    "网络规划工程师",
    "网络管理员",
    "网络技术支持",
    "网络实施工程师",
]

SECURITY_TITLE = re.compile(
    r"网络安全|网络空间安全|信息网络安全|网络信息安全|信息安全|渗透测试|"
    r"漏洞挖掘|漏洞研究|漏洞分析|安全运营|安全研究|安全服务|安全开发|"
    r"安全运维|安全架构|安全分析|安全评估|安全测评|安全工程师|安全专家|"
    r"安全顾问|安全咨询|等保|等级保护|红队|蓝队|攻防|应急响应|威胁情报|"
    r"云安全|数据安全|应用安全|工控安全|物联网安全|移动安全|代码审计|"
    r"安全合规|安全监测|主机安全|终端安全|安全产品|安全测试|安全攻防|"
    r"安全技术|安全设计|安全审计|安全管理员|安全防护|安全岗|安全方向|"
    r"大模型安全|AI安全"
)
NETWORK_TITLE = re.compile(
    r"网络工程师|网络运维|网络规划|网络管理员|网络技术支持|网络实施|"
    r"网络架构|网络系统工程师|网络建设|传输网络|系统集成"
)
EXCLUDE_TITLE = re.compile(
    r"安全生产|生产安全|消防安全|食品安全|药品安全|施工安全|环境安全|"
    r"职业健康|安全员|安检|消防|防火|食品安全管理员|安全保卫|"
    r"注册安全工程师|建筑安全|交通安全|校园安全|安全生产管理|"
    r"反应安全评估|安全管理类|安全管理岗|教师|讲师|教授|副教授|"
    r"专任教师|辅导员|教学科研|科研岗|博士后|学院|大学|中学|小学|"
    r"安全销售|销售|课程顾问|主播"
)

# The official search API has a hard 20-row page size.  The caps below are
# intentionally modest: enough for a robust public sample, not a full-site
# crawl.
TARGETS = {"security": 760, "network": 160}
MAX_PAGES = {"security": 12, "network": 6}


def matches_track(title: str) -> str | None:
    title = compact_ws(title)
    if not title or EXCLUDE_TITLE.search(title):
        return None
    if SECURITY_TITLE.search(title):
        return "security"
    if NETWORK_TITLE.search(title):
        return "network"
    return None


def fetch_robots(client: PoliteSession) -> None:
    url = "https://www.ncss.cn/robots.txt"
    try:
        response = client.get(url, attempts=2)
        body = response.text
        # The endpoint currently returns the SPA HTML shell (HTTP 200) rather
        # than a robots document.  Detect that explicitly so we never pretend
        # that a directive was parsed when there was none.
        looks_like_html = "<html" in body[:500].lower() or "<!doctype" in body[:500].lower()
        summary = {
            "url": url,
            "status": response.status_code,
            "bytes": len(response.content),
            "is_machine_readable_robots": not looks_like_html,
            "retrieved_at": now_iso(),
            "policy": (
                "No machine-readable robots directives found; collection remains "
                "limited to public pages, unauthenticated requests and low rate."
                if looks_like_html
                else "Robots document retrieved; review before crawling."
            ),
        }
        write_json(PRIVATE / "robots_check.json", summary)
        # Keep the raw payload private (it is the site's HTML shell, not needed
        # for the public artifact).
        (RAW / "robots_response.bin").write_bytes(response.content)
        request_audit("robots", "robots.txt", response.status_code, len(response.content))
    except Exception as exc:  # pragma: no cover - network dependent
        write_json(
            PRIVATE / "robots_check.json",
            {"url": url, "error": str(exc), "retrieved_at": now_iso()},
        )


def candidate_row(item: dict, keyword: str, track: str) -> dict:
    return {
        "job_id": str(item.get("jobId") or ""),
        "title": compact_ws(item.get("jobName") or ""),
        "employer_internal": compact_ws(item.get("recName") or ""),
        "province": compact_ws(item.get("areaCodeName") or ""),
        "degree": compact_ws(item.get("degreeName") or ""),
        "salary_low": item.get("lowMonthPay"),
        "salary_high": item.get("highMonthPay"),
        "head_count": item.get("headCount"),
        "publish_date_ms": item.get("publishDate"),
        "update_date_ms": item.get("updateDate"),
        "source_name": compact_ws(item.get("sourcesNameCh") or ""),
        "source_type": str(item.get("sourcesType") or ""),
        "major": compact_ws(item.get("major") or ""),
        "track": track,
        "matched_keywords": [keyword],
    }


def main() -> None:
    ensure_dirs()
    SEARCH_DIR.mkdir(parents=True, exist_ok=True)
    started = now_iso()
    client = PoliteSession(minimum_interval=0.65)
    fetch_robots(client)

    by_id: dict[str, dict] = {}
    track_counts = {"security": 0, "network": 0}
    keyword_summary: dict[str, dict] = {}

    jobs = [("security", k) for k in SECURITY_KEYWORDS] + [
        ("network", k) for k in NETWORK_KEYWORDS
    ]

    for track, keyword in jobs:
        keyword_summary.setdefault(keyword, {"track": track, "pages": 0, "raw_items": 0, "matched": 0})
        for offset in range(1, MAX_PAGES[track] + 1):
            if track_counts[track] >= TARGETS[track]:
                break
            cache = SEARCH_DIR / f"{track}_{stable_hash(keyword)}_{offset}.json"
            payload: dict | None = None
            if cache.exists() and cache.stat().st_size > 50:
                try:
                    payload = json.loads(cache.read_text(encoding="utf-8"))
                except Exception:
                    payload = None
            if payload is None:
                params = {
                    "jobType": "",
                    "areaCode": "",
                    "jobName": keyword,
                    "monthPay": "",
                    "industrySectors": "",
                    "property": "",
                    "categoryCode": "",
                    "memberLevel": "",
                    "recruitType": "",
                    "offset": str(offset),
                    "limit": "20",
                    "keyUnits": "",
                    "degreeCode": "",
                    "sourcesName": "",
                    "sourcesType": "",
                }
                try:
                    response = client.get(SEARCH_URL, params=params, timeout=45)
                    cache.write_bytes(response.content)
                    request_audit("search", "student/jobs/jobslist/ajax", response.status_code, len(response.content))
                    payload = response.json()
                except Exception as exc:
                    print(f"ERROR search {keyword} page {offset}: {exc}", flush=True)
                    break
            data = payload.get("data") or {}
            items = data.get("list") or []
            if not items:
                break
            keyword_summary[keyword]["pages"] += 1
            keyword_summary[keyword]["raw_items"] += len(items)
            added_here = 0
            for item in items:
                row = candidate_row(item, keyword, track)
                if not row["job_id"]:
                    continue
                title_track = matches_track(row["title"])
                if title_track is None:
                    continue
                # Queries and title evidence must agree before a record enters
                # a track.  This keeps the two sampling quotas interpretable.
                if title_track != track:
                    continue
                row["track"] = title_track
                if row["job_id"] in by_id:
                    if keyword not in by_id[row["job_id"]]["matched_keywords"]:
                        by_id[row["job_id"]]["matched_keywords"].append(keyword)
                    continue
                by_id[row["job_id"]] = row
                track_counts[title_track] += 1
                keyword_summary[keyword]["matched"] += 1
                added_here += 1
            print(
                f"{track:8s} {keyword:12s} page={offset} items={len(items):2d} "
                f"new={added_here:2d} security={track_counts['security']} "
                f"network={track_counts['network']}",
                flush=True,
            )
            if len(items) < 20:
                break
            time.sleep(0.0)  # PoliteSession enforces the actual interval.
        if track_counts[track] >= TARGETS[track]:
            print(f"target reached for {track}", flush=True)

    rows = list(by_id.values())
    write_jsonl(PRIVATE / "candidates.jsonl", rows)
    summary = {
        "started_at": started,
        "finished_at": now_iso(),
        "keywords": keyword_summary,
        "unique_candidates": len(rows),
        "track_counts": track_counts,
        "targets": TARGETS,
        "search_scope": "public NCSS index, title-filtered, no login, no CAPTCHA workaround",
    }
    write_json(PRIVATE / "search_summary.json", summary)
    print(json.dumps({"unique": len(rows), "tracks": track_counts}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
