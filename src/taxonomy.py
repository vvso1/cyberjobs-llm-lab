"""Fixed skill and role taxonomy used by both the regex baseline and the LLM.

The taxonomy is intentionally close to the language of Chinese recruitment
ads and to NIST NICE work-role language.  It contains 30 hard-skill labels and
13 role labels.  Everything is explicit so the study can be reproduced.
"""
from __future__ import annotations

import re

SKILLS = [
    ("S01", "渗透测试/红队", "Web、主机、内网或应用渗透测试，红队评估与攻击模拟"),
    ("S02", "漏洞挖掘/利用", "漏洞发现、扫描、验证、利用、漏洞平台与 CVE"),
    ("S03", "代码审计", "源代码审计、静态分析、白盒审计"),
    ("S04", "攻防演练/红蓝对抗", "红蓝对抗、护网、CTF、攻防比赛、实战演练"),
    ("S05", "安全运营/SOC", "安全运营中心、告警研判、安全值守、安全监控"),
    ("S06", "日志/流量分析", "日志分析、流量分析、告警分析、SIEM、抓包"),
    ("S07", "应急响应/事件处置", "应急响应、安全事件处置、入侵排查、溯源"),
    ("S08", "威胁情报/样本分析", "威胁情报、恶意样本分析、逆向工程、IOC"),
    ("S09", "安全设备运营", "防火墙、WAF、IDS/IPS、EDR、态势感知等设备运维"),
    ("S10", "安全开发/工具研发", "安全平台、安全工具、安全产品组件研发"),
    ("S11", "安全测试/测评", "安全测试、安全测评、软件测评、合规测试"),
    ("S12", "应用安全/SDL", "应用安全、安全开发生命周期、威胁建模、安全编码"),
    ("S13", "Web安全", "Web 漏洞、OWASP、XSS、SQL 注入、CSRF、SSRF"),
    ("S14", "云安全/容器", "云平台安全、云原生、容器、Kubernetes"),
    ("S15", "数据安全/隐私", "数据安全、分类分级、脱敏、DLP、个人信息保护"),
    ("S16", "等保/合规", "等保、等级保护、ISO 27001、网络安全法、合规"),
    ("S17", "风险评估", "安全风险评估、风险分析、风险识别"),
    ("S18", "安全咨询/售前", "安全咨询、安全顾问、售前、安全解决方案"),
    ("S19", "安全架构/体系", "安全架构、安全体系、总体安全设计"),
    ("S20", "网络协议/路由交换", "TCP/IP、路由交换、VLAN、OSPF、BGP、VPN、网络规划与架构"),
    ("S21", "Linux/操作系统", "Linux、Windows、Unix、国产操作系统"),
    ("S22", "Python/Shell 脚本", "Python、Shell、Bash、PowerShell 等脚本能力"),
    ("S23", "Java/Go/C/C++ 等开发", "Java、Go、C/C++、PHP、Node.js 等开发语言"),
    ("S24", "数据库/SQL", "数据库管理与 SQL，常见数据库产品"),
    ("S25", "密码学/加密", "密码学、国密、PKI、加密算法、数字证书"),
    ("S26", "AI/大模型安全", "AI 安全、LLM 安全、提示词注入、模型安全、AIGC 安全"),
    ("S27", "安全自动化/SOAR/DevSecOps", "SOAR、安全编排、Ansible、CI/CD、DevSecOps"),
    ("S28", "身份认证/访问控制/零信任", "IAM、SSO、OAuth、RBAC、零信任、权限管理"),
    ("S29", "系统/网络运维", "系统运维、网络运维、网络管理、网络实施与监控"),
    ("S30", "安全培训/安全意识", "安全意识培训、安全宣传、安全课程"),
]
SKILL_IDS = [s[0] for s in SKILLS]
SKILL_LABEL = {s[0]: s[1] for s in SKILLS}
SKILL_DEFINITION = {s[0]: s[2] for s in SKILLS}

ROLES = [
    ("R01", "渗透测试/红队"),
    ("R02", "安全运营/SOC"),
    ("R03", "安全运维/系统运维"),
    ("R04", "安全研发/应用安全"),
    ("R05", "安全研究/漏洞"),
    ("R06", "安全合规/等保"),
    ("R07", "数据安全/隐私"),
    ("R08", "云安全"),
    ("R09", "AI安全"),
    ("R10", "安全咨询/售前"),
    ("R11", "安全测试/测评"),
    ("R12", "网络工程/网络运维"),
    ("R13", "其他"),
]
ROLE_IDS = [r[0] for r in ROLES]
ROLE_LABEL = dict(ROLES)

PATTERNS = {
    "S01": r"渗透测试|渗透工程师|渗透岗|渗透工程|penetration\s*test|pentest|红队(?:评估|测试)?|攻击队",
    "S02": r"漏洞(?:挖掘|扫描|检测|验证|利用|分析|研究|管理|发现)|漏扫|nuclei|nmap|awvs|nessus|fofa|shodan|0day|zero.?day|\bcve\b",
    "S03": r"代码审计|代码审查|代码安全审计|源码审计|源码审查|白盒测试|白盒审计|\bsast\b|fortify|checkmarx",
    "S04": r"红蓝对抗|红蓝队|红队|蓝队|攻防演练|攻防对抗|网络攻防|攻防渗透|护网|hvv|\bctf\b|ctf比赛|攻防比赛",
    "S05": r"安全运营|\bsoc\b|安全值守|安全监控|安全运营中心|运营值守|告警研判|安全运营工程师|安全运营岗",
    "S06": r"日志分析|日志审计|流量分析|流量监测|流量研判|告警分析|\bsiem\b|抓包|wireshark|tcpdump|全流量",
    "S07": r"应急响应|事件响应|事件处置|应急处理|应急处置|入侵排查|溯源分析|安全事件处置|应急演练",
    "S08": r"威胁情报|威胁情报分析|\bcti\b|\bioc\b|恶意样本|样本分析|病毒分析|木马分析|恶意代码|逆向工程|逆向分析|\bida\b|ghidra|脱壳",
    "S09": r"防火墙|\bwaf\b|\bids\b|\bips\b|\bedr\b|\bxdr\b|\bndr\b|态势感知|安全设备|抗ddos|堡垒机|上网行为管理",
    "S10": r"安全开发|安全工具开发|安全平台|安全研发|安全组件|安全产品研发|安全系统开发|安全工具研发",
    "S11": r"安全测试|安全测评|安全性测试|软件测评|安全检测|安全评估测试|安全测试工程师|等级测评",
    "S12": r"应用安全|\bsdl\b|安全开发生命周期|威胁建模|安全设计|应用安全工程师|安全编码",
    "S13": r"web安全|web应用安全|\bowasp\b|\bxss\b|sql注入|\bcsrf\b|\bssrf\b|web漏洞|top10",
    "S14": r"云安全|云平台安全|云原生安全|容器|kubernetes|\bk8s\b|docker",
    "S15": r"数据安全|数据分类分级|数据脱敏|数据防泄漏|\bdlp\b|隐私保护|个人信息保护|隐私合规|数据合规|数据安全治理",
    "S16": r"等保|等级保护|网络安全法|数据安全法|个人信息保护法|iso/?iec\s*27001|iso27001|iso\s*27001|iso\s*27701|gb/t\s*22239|合规审计|合规管理|安全合规|密码应用安全性评估|密评",
    "S17": r"风险评估|安全评估|风险分析|安全风险|风险评估报告|风险识别|风险评价",
    "S18": r"安全咨询|安全顾问|售前|解决方案|安全规划|咨询顾问|安全咨询师",
    "S19": r"安全架构|安全体系|安全架构设计|总体安全架构|安全技术架构|方案设计|安全设计|体系设计|安全总体设计",
    "S20": r"tcp/ip|tcpip|http协议|https协议|网络协议|计算机网络|网络基础|路由交换|路由|交换|osi|dns|vlan|vpn|网络原理|ospf|bgp|mpls|sdn|网络规划|网络架构|网络设计|网络部署|网络工程",
    "S21": r"linux|windows|操作系统|unix|ubuntu|centos|国产化操作系统|麒麟|统信",
    "S22": r"python|shell|脚本|bash|powershell|perl|awk|sed",
    "S23": r"java(?:script)?|go语言|golang|\bgo\b|c\+\+|c语言|c#|php|node\.?js|rust|后端开发|前端开发",
    "S24": r"数据库|sql|mysql|oracle|postgresql|mongodb|redis|sql\s*server|达梦|人大金仓",
    "S25": r"密码学|密码算法|国密|sm2|sm3|sm4|加密算法|公钥基础设施|pki|量子密码|后量子|对称加密|非对称加密|数字证书",
    "S26": r"大模型安全|ai安全|人工智能安全|模型安全|算法安全|llm|aigc|生成式人工智能|ai for security|security for ai|提示词注入|prompt注入|对抗样本|模型对抗|智能体安全|agent安全",
    "S27": r"自动化|soar|安全编排|playbook|批量处置|自动化运维|ansible|devsecops|ci/cd|devops|持续集成|持续交付|jenkins|gitlab|流水线",
    "S28": r"零信任|\bsdp\b|\biam\b|身份认证|身份管理|访问控制|权限管理|单点登录|\bsso\b|oauth|rbac|active directory|ad域",
    "S29": r"运维|系统运维|网络运维|it运维|日常运维|基础设施|系统管理|网络管理|服务器运维|机房|网络故障|网络优化|网络监控|网络实施|网络建设|网络技术支持|网络管理员",
    "S30": r"安全培训|安全意识|安全宣传|安全意识教育|安全意识培训|安全课程",
}
PATTERNS = {key: re.compile(value, re.IGNORECASE) for key, value in PATTERNS.items()}

AI_TERMS = re.compile(
    r"大模型|大语言模型|生成式人工智能|生成式\s*AI|\bLLM\b|\bAIGC\b|"
    r"提示词注入|prompt\s*注入|模型安全|AI\s*安全|人工智能安全|智能体安全|\bAgent\b",
    re.IGNORECASE,
)

ROLE_RULES = [
    ("R01", r"渗透测试|渗透工程师|红队|攻击队|安全攻防|攻防"),
    ("R05", r"安全研究|漏洞挖掘|漏洞研究|漏洞分析|样本分析|逆向"),
    ("R09", r"AI安全|人工智能安全|大模型安全|模型安全|安全研究员.*AI|Security for AI"),
    ("R08", r"云安全|云平台安全|云原生安全"),
    ("R07", r"数据安全|隐私保护|数据合规"),
    ("R06", r"等保|等级保护|合规|ISO\s*27001|安全咨询|安全顾问"),
    ("R04", r"安全开发|安全研发|应用安全|安全平台|安全工具|安全架构|安全产品"),
    ("R11", r"安全测试|安全测评|软件测评|等保测评|等级测评"),
    ("R02", r"安全运营|SOC|安全监控|安全值守|安全分析|事件响应|应急响应|威胁情报"),
    ("R12", r"网络工程|网络运维|网络工程师|网络管理员|网络规划|网络技术支持|网络实施"),
    ("R03", r"安全运维|系统运维|IT运维|运维"),
    ("R10", r"售前|解决方案|安全咨询|安全顾问|咨询"),
]
ROLE_RULES = [(rid, re.compile(pattern, re.IGNORECASE)) for rid, pattern in ROLE_RULES]


def regex_extract(text: str) -> list[str]:
    return [sid for sid in SKILL_IDS if PATTERNS[sid].search(text or "")]


def regex_role(text: str) -> str:
    for rid, pattern in ROLE_RULES:
        if pattern.search(text or ""):
            return rid
    return "R13"


def prompt_skill_list() -> str:
    return "；".join(f"{sid}={name}" for sid, name, _ in SKILLS)


def prompt_skill_definitions() -> str:
    return "\n".join(f"- {sid} {name}：{definition}" for sid, name, definition in SKILLS)


def prompt_role_list() -> str:
    return "；".join(f"{rid}={name}" for rid, name in ROLES)


if __name__ == "__main__":
    print(f"skills={len(SKILLS)} roles={len(ROLES)}")
    sample = "负责 SOC 告警研判、日志分析、应急响应，使用 Python 编写检测脚本，了解大模型安全。"
    print(regex_extract(sample))
    print(ROLE_LABEL[regex_role(sample)])
