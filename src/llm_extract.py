"""Call a locally served open-source Qwen model to extract JD skills.

The model runs through llama.cpp's OpenAI-compatible HTTP endpoint on
127.0.0.1.  No cloud API is used.  Every prompt, raw response and parse
decision is retained for audit.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    CLEAN,
    EXTRACTED,
    append_jsonl,
    ensure_dirs,
    now_iso,
    read_jsonl,
    write_json,
    write_jsonl,
)
from taxonomy import (  # noqa: E402
    ROLES,
    ROLE_IDS,
    ROLE_LABEL,
    SKILLS,
    SKILL_IDS,
    SKILL_LABEL,
)

SKILL_NAME_TO_ID = {name: sid for sid, name, _ in SKILLS}
ROLE_NAME_TO_ID = {name: rid for rid, name in ROLES}

BASE_URL = "http://127.0.0.1:18080"
MODEL_NAME = "Qwen2.5-3B-Instruct (Q4_K_M, llama.cpp CPU)"
SYSTEM_PROMPT = """你是严谨的招聘 JD 信息抽取助手。只依据用户提供的 JD 原文抽取，不猜测、不补全、不引用外部知识。
必须输出一个 JSON 对象，字段为 skills、role、ai_related。
- skills：从技能清单中选择技能名称（不是编号），最多 10 个，按相关度排序；只选原文职责、任职要求或加分项中明确提到的技能；没有依据就留空，不要凑数。
- role：从岗位方向清单中选一个最贴近的名称。
- ai_related：仅当原文明确要求 AI/大模型安全、模型安全、提示词注入、AI 对抗等能力，或岗位主体职责就是 AI 安全时为 true；仅仅“使用 AI 工具提效”不算。
技能清单：
__SKILLS__
岗位方向：
__ROLES__
示例（只示意粒度和格式，不是本题答案）：
标题：安全运营工程师；正文：负责 SOC 告警研判、日志分析、应急响应，使用 Python 编写检测脚本。
输出：{"skills":["安全运营/SOC","日志/流量分析","应急响应/事件处置","Python/Shell 脚本"],"role":"安全运营/SOC","ai_related":false}
"""


def build_schema() -> dict:
    return {
        "name": "jd_extraction",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "skills": {
                    "type": "array",
                    "items": {"type": "string", "enum": [name for _, name, _ in SKILLS]},
                    "maxItems": 10,
                },
                "role": {"type": "string", "enum": [name for _, name in ROLES]},
                "ai_related": {"type": "boolean"},
            },
            "required": ["skills", "role", "ai_related"],
            "additionalProperties": False,
        },
    }


def build_messages(title: str, description: str) -> list[dict]:
    system = SYSTEM_PROMPT.replace(
        "__SKILLS__", "；".join(f"{sid}={name}" for sid, name, _ in SKILLS)
    ).replace("__ROLES__", "；".join(f"{rid}={name}" for rid, name in ROLES))
    user = (
        "请抽取下面这条招聘 JD。输出 JSON，不要解释。\n"
        f"标题：{title}\n"
        f"正文：{description[:2600]}"
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def extract_json(text: str) -> dict | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except Exception:
            return None
    return None


def normalise(obj: dict) -> tuple[dict, dict]:
    """Validate against the closed taxonomy, keeping audit information."""
    audit = {"invalid_skill_ids": [], "too_many_skills": False, "unknown_role": False}
    skills = obj.get("skills") if isinstance(obj.get("skills"), list) else []
    clean: list[str] = []
    for value in skills:
        raw_value = value
        if isinstance(value, str):
            value = value.strip()
            value = value.upper() if value.upper() in SKILL_IDS else value
        sid = value if value in SKILL_IDS else SKILL_NAME_TO_ID.get(value)
        if sid and sid not in clean:
            clean.append(sid)
        elif raw_value:
            audit["invalid_skill_ids"].append(str(raw_value))
    if len(clean) > 10:
        audit["too_many_skills"] = True
        clean = clean[:10]
    raw_role = obj.get("role")
    role = raw_role if raw_role in ROLE_IDS else ROLE_NAME_TO_ID.get(raw_role)
    if role is None:
        audit["unknown_role"] = True
        role = "R13"
    ai_related = obj.get("ai_related")
    if not isinstance(ai_related, bool):
        ai_related = str(ai_related).strip().lower() in {"true", "1", "yes"}
    return {"skills": clean, "role": role, "ai_related": bool(ai_related)}, audit


def call_model(messages: list[dict], schema: dict, timeout: int = 180) -> tuple[dict, dict, float]:
    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": 0.1,
        "top_p": 0.9,
        "max_tokens": 180,
        "repeat_penalty": 1.15,
        "response_format": {"type": "json_schema", "json_schema": schema},
        "cache_prompt": True,
    }
    started = time.perf_counter()
    response = requests.post(
        BASE_URL + "/v1/chat/completions",
        json=payload,
        timeout=timeout,
    )
    latency = time.perf_counter() - started
    response.raise_for_status()
    data = response.json()
    content = data["choices"][0]["message"]["content"]
    return data, {"content": content, "latency_seconds": round(latency, 3), "usage": data.get("usage")}, latency


def main() -> None:
    global BASE_URL, MODEL_NAME
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="0 means all jobs")
    parser.add_argument("--input", default=str(CLEAN / "jobs.jsonl"), help="JSONL input; default is clean jobs")
    parser.add_argument("--output", default=str(EXTRACTED / "extractions.jsonl"))
    parser.add_argument("--raw-output", default=str(EXTRACTED / "raw_responses.jsonl"))
    parser.add_argument("--base-url", default=BASE_URL)
    parser.add_argument("--model-name", default="qwen2.5-3b-instruct-q4_k_m")
    args = parser.parse_args()

    BASE_URL = args.base_url
    MODEL_NAME = args.model_name
    ensure_dirs()
    jobs = read_jsonl(Path(args.input))
    if args.limit:
        jobs = jobs[: args.limit]
    if not jobs:
        raise SystemExit("No cleaned jobs found")

    schema = build_schema()
    done: dict[str, dict] = {}
    out_path = Path(args.output)
    raw_path = Path(args.raw_output)
    if out_path.exists():
        done = {r["doc_id"]: r for r in read_jsonl(out_path) if r.get("status") == "ok"}

    output_rows = []
    started_at = now_iso()
    success = empty = parse_errors = 0
    for i, job in enumerate(jobs, 1):
        doc_id = job["doc_id"]
        if doc_id in done:
            output_rows.append(done[doc_id])
            continue
        messages = build_messages(job["title"], job["description"])
        attempts = []
        final = None
        final_audit = None
        for attempt in (1, 2):
            try:
                data, raw_info, latency = call_model(messages, schema)
                parsed = extract_json(raw_info["content"])
                if parsed is None:
                    attempts.append({"attempt": attempt, "parse": "error", "raw": raw_info})
                    # Second attempt asks the model to repair the format.
                    messages = messages + [
                        {"role": "assistant", "content": raw_info["content"][:1200]},
                        {"role": "user", "content": "请只输出一个合法 JSON 对象，字段为 skills、role、ai_related。"},
                    ]
                    parse_errors += 1
                    continue
                normalised, audit = normalise(parsed)
                attempts.append(
                    {
                        "attempt": attempt,
                        "parse": "ok",
                        "normalised": normalised,
                        "validation": audit,
                        "raw": raw_info,
                    }
                )
                if not normalised["skills"] and attempt == 1:
                    # A valid but empty list is the dominant failure mode for a
                    # small model.  Ask once more with explicit recall pressure.
                    messages = messages + [
                        {"role": "assistant", "content": raw_info["content"][:1200]},
                        {
                            "role": "user",
                            "content": (
                                "你的 skills 为空。请逐段检查“岗位职责、任职要求、加分项”，"
                                "只输出技能清单中确有原文依据的技能名称；若确实没有，则保持空数组并只输出合法 JSON。"
                            ),
                        },
                    ]
                    continue
                final, final_audit = normalised, audit
                break
            except Exception as exc:  # server unavailable / timeout
                attempts.append({"attempt": attempt, "parse": "exception", "error": repr(exc)[:500]})
                time.sleep(2)
        if final is None:
            final, final_audit = {"skills": [], "role": "R13", "ai_related": False}, {}
            if output_rows and doc_id in {r["doc_id"] for r in output_rows}:
                pass
        if not final["skills"]:
            empty += 1
        success += 1
        row = {
            "doc_id": doc_id,
            "track": job.get("track"),
            "status": "ok",
            "skills": final["skills"],
            "role": final["role"],
            "role_label": ROLE_LABEL.get(final["role"], ""),
            "ai_related": final["ai_related"],
            "attempts": len(attempts),
            "validation": final_audit,
            "extracted_at": now_iso(),
        }
        output_rows.append(row)
        append_jsonl(
            raw_path,
            {
                "doc_id": doc_id,
                "requested_at": now_iso(),
                "model": MODEL_NAME,
                "attempts": attempts,
                "final": final,
            },
        )
        if i % 10 == 0 or i == len(jobs):
            print(
                f"extract {i}/{len(jobs)} ok={success} empty={empty} parse_retries={parse_errors}",
                flush=True,
            )

    write_jsonl(out_path, output_rows)
    summary = {
        "started_at": started_at,
        "finished_at": now_iso(),
        "model": MODEL_NAME,
        "base_url": BASE_URL,
        "docs": len(output_rows),
        "empty_skills": empty,
        "parse_or_request_errors": parse_errors,
        "done_cached_before_run": len(done),
    }
    write_json(EXTRACTED / "extraction_summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
