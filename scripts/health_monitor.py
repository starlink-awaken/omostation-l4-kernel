#!/usr/bin/env python3
"""L4 Domain 健康监控脚本。

定期检查 KEMS 健康状态，输出报告。

使用方式:
    python scripts/health_monitor.py
    python scripts/health_monitor.py --output json
    python scripts/health_monitor.py --output markdown
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

# 添加 src 到 path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from l4_kernel.config_loader import load_overrides_from_config
from l4_kernel.health import DomainHealth
from l4_kernel.kems import KemsPlane
from l4_kernel.registry import DomainRegistry

CONFIG_PATH = Path(__file__).parent.parent / "l4_domain_paths.toml"


def check_health(output_format: str = "text") -> dict:
    """检查所有域的健康状态。"""
    registry = DomainRegistry(path_overrides=load_overrides_from_config(CONFIG_PATH))
    health = DomainHealth(registry)

    document_domains = registry.list_document_domains()
    result = {
        "schema": "l4-health-observation/v1",
        "timestamp": datetime.now(UTC).isoformat(),
        "total_domains": len(registry.list_all()),
        "document_domains": len(document_domains),
        "domains": [],
        "unobserved_domains": [],
    }

    # Preserve observed rows for the historical trend consumer, but make the
    # expected document-domain denominator and unobserved IDs explicit.
    for d in document_domains:
        try:
            if not d.exists():
                result["unobserved_domains"].append({"id": d.id, "reason": "path_unavailable"})
                continue

            kems = KemsPlane(d.path)
            state = kems.read_state()
            status = kems.read_status()
            signals = kems.read_signals()
            # YAML can parse successfully to a non-mapping or mixed signal rows.
            # Do not let one malformed document abort observation of other domains.
            if (
                not isinstance(state, dict)
                or not isinstance(status, dict)
                or any(not isinstance(signal, dict) for signal in signals)
            ):
                result["unobserved_domains"].append({"id": d.id, "reason": "observation_failed"})
                continue
            freshness = health.check_freshness(d.id)
            if type(freshness.get("fresh")) is not bool:
                result["unobserved_domains"].append({"id": d.id, "reason": "freshness_unavailable"})
                continue

            domain_info = {
                "id": d.id,
                "name": d.name,
                "exists": True,
                "fresh": freshness["fresh"],
                "issue_count": freshness["issue_count"],
                "issues": freshness["issues"],
                "has_state": bool(state),
                "has_status": bool(status),
                "signal_count": len(signals) if signals else 0,
                "capabilities": d.capabilities,
            }
            domain_info["observation_ready"] = (
                domain_info["fresh"]
                and domain_info["issue_count"] == 0
                and domain_info["has_state"]
                and domain_info["has_status"]
            )
            result["domains"].append(domain_info)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            # A disappeared or malformed source is not a healthy empty domain.
            # Do not expose raw document paths or contents through the report.
            result["unobserved_domains"].append({"id": d.id, "reason": "observation_failed"})

    observed = len(result["domains"])
    declared = result["document_domains"]
    missing = len(result["unobserved_domains"])
    ready = sum(1 for d in result["domains"] if d["observation_ready"])
    result["coverage"] = {
        "declared_document_domains": declared,
        "observed_document_domains": observed,
        "unobserved_document_domains": missing,
        "observed_ready_domains": ready,
        "observed_not_ready_domains": observed - ready,
        "complete": declared > 0 and observed == declared and missing == 0,
    }
    reasons = []
    if declared == 0:
        reasons.append("no_document_domains_declared")
    if missing:
        reasons.append("document_domain_coverage_incomplete")
    if any(not d["has_state"] or not d["has_status"] for d in result["domains"]):
        reasons.append("required_state_or_status_evidence_missing")
    result["data_quality"] = "unavailable" if observed == 0 else "degraded" if reasons else "live"
    result["degraded_reasons"] = reasons

    # Retain the historical freshness-based counters and rate for compatibility.
    # They refer only to observed rows, not all declared domains or system L4.
    result["healthy_count"] = sum(1 for d in result["domains"] if d["fresh"])
    result["unhealthy_count"] = observed - result["healthy_count"]
    result["health_rate"] = f"{result['healthy_count'] / observed * 100:.1f}%" if observed else "N/A"

    return result


def output_text(result: dict) -> None:
    """输出文本格式。"""
    print("=" * 80)
    print("L4 Domain 健康监控报告")
    print("=" * 80)
    print(f"\n时间: {result['timestamp']}")
    print(f"总域数: {result['total_domains']}")
    print(f"DocumentDomain: {result['document_domains']}")
    print(f"已观测域新鲜率: {result['health_rate']}")
    print(f"文档域观测覆盖: {result['coverage']['observed_document_domains']}/{result['document_domains']}")
    print(f"当前数据质量: {result['data_quality']}")
    for domain in result["unobserved_domains"]:
        print(f"  未观测: {domain['id']} ({domain['reason']})")

    print("\n## 域健康状态")
    for d in result["domains"]:
        status = "✅" if d["observation_ready"] else "⚠️"
        print(f"  {d['id']}: {status} ({d['issue_count']} 个问题)")
        if d["issues"]:
            for issue in d["issues"]:
                print(f"    - {issue['level']} {issue['message']}")

    print("\n## KEMS 面配置")
    for d in result["domains"]:
        missing = []
        if not d["has_state"]:
            missing.append("state")
        if not d["has_status"]:
            missing.append("status")
        if d["signal_count"] == 0:
            missing.append("signals")

        if missing:
            print(f"  {d['id']}: 缺少 {missing}")
        else:
            print(f"  {d['id']}: ✅ 完整 ({d['signal_count']} 条信号)")


def output_json(result: dict) -> None:
    """输出 JSON 格式。"""
    print(json.dumps(result, indent=2, ensure_ascii=False))


def output_markdown(result: dict) -> None:
    """输出 Markdown 格式。"""
    print("# L4 Domain 健康监控报告")
    print("")
    print(f"> 时间: {result['timestamp']}")
    print("")
    print("## 总览")
    print("")
    print(f"- 总域数: {result['total_domains']}")
    print(f"- DocumentDomain: {result['document_domains']}")
    print(f"- 已观测域新鲜率: {result['health_rate']}")
    print(f"- 文档域观测覆盖: {result['coverage']['observed_document_domains']}/{result['document_domains']}")
    print(f"- 当前数据质量: {result['data_quality']}")
    for domain in result["unobserved_domains"]:
        print(f"- 未观测: {domain['id']} ({domain['reason']})")
    print("")
    print("## 域健康状态")
    print("")
    print("| 域 | 状态 | 问题数 | 信号数 |")
    print("|----|------|--------|--------|")
    for d in result["domains"]:
        status = "✅" if d["observation_ready"] else "⚠️"
        print(f"| {d['id']} | {status} | {d['issue_count']} | {d['signal_count']} |")

    print("")
    print("## KEMS 面配置")
    print("")
    print("| 域 | state | status | signals |")
    print("|----|-------|--------|---------|")
    for d in result["domains"]:
        state = "✅" if d["has_state"] else "❌"
        status = "✅" if d["has_status"] else "❌"
        signals = "✅" if d["signal_count"] > 0 else "❌"
        print(f"| {d['id']} | {state} | {status} | {signals} |")


def main():
    parser = argparse.ArgumentParser(description="L4 Domain 健康监控")
    parser.add_argument(
        "--output",
        choices=["text", "json", "markdown"],
        default="text",
        help="输出格式",
    )
    args = parser.parse_args()

    result = check_health()

    if args.output == "text":
        output_text(result)
    elif args.output == "json":
        output_json(result)
    elif args.output == "markdown":
        output_markdown(result)

    # Exit 1 denotes a completed report with a non-ready or incomplete observation.
    # The HTTP consumer must preserve a valid JSON report in this case.
    if result["data_quality"] != "live" or result["coverage"]["observed_not_ready_domains"] > 0:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
