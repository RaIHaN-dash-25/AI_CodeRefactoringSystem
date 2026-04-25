from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt


def load_metrics(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def plot_service_confidence(metrics: dict) -> None:
    services = metrics.get("service_quality", [])
    names = [item["service_name"] for item in services]
    values = [item.get("confidence", 0.0) for item in services]
    plt.figure(figsize=(10, 5))
    plt.bar(names, values)
    plt.title("Service Confidence")
    plt.xlabel("Service")
    plt.ylabel("Confidence")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    plt.show()


def plot_dependencies(metrics: dict) -> None:
    services = metrics.get("service_quality", [])
    names = [item["service_name"] for item in services]
    outbound = [item.get("outbound_dependencies", 0) for item in services]
    inbound = [item.get("inbound_dependencies", 0) for item in services]

    plt.figure(figsize=(10, 5))
    plt.bar(names, outbound)
    plt.title("Outbound Dependencies per Service")
    plt.xlabel("Service")
    plt.ylabel("Outbound dependencies")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    plt.show()

    plt.figure(figsize=(10, 5))
    plt.bar(names, inbound)
    plt.title("Inbound Dependencies per Service")
    plt.xlabel("Service")
    plt.ylabel("Inbound dependencies")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    plt.show()


def plot_agent_timings(metrics: dict) -> None:
    timings = metrics.get("performance", {}).get("agent_timings_seconds", {})
    names = list(timings.keys())
    values = list(timings.values())
    plt.figure(figsize=(10, 5))
    plt.bar(names, values)
    plt.title("Agent Timings")
    plt.xlabel("Agent")
    plt.ylabel("Seconds")
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    plt.show()


def plot_risk_distribution(metrics: dict) -> None:
    services = metrics.get("service_quality", [])
    counts = {"low": 0, "medium": 0, "high": 0}
    for item in services:
        risk = item.get("extraction_risk", "low")
        counts[risk] = counts.get(risk, 0) + 1
    plt.figure(figsize=(7, 5))
    plt.bar(list(counts.keys()), list(counts.values()))
    plt.title("Extraction Risk Distribution")
    plt.xlabel("Risk")
    plt.ylabel("Service count")
    plt.tight_layout()
    plt.show()


def plot_overall_scores(metrics: dict) -> None:
    overall = metrics.get("overall_score", {})
    labels = [
        "coupling_score",
        "cohesion_score",
        "shared_file_score",
        "circular_dependency_score",
        "confidence_score",
    ]
    values = [overall.get(label, 0) for label in labels]
    plt.figure(figsize=(10, 5))
    plt.bar(labels, values)
    plt.title("Quality Score Breakdown")
    plt.xlabel("Metric")
    plt.ylabel("Score")
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    plt.show()


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "result/latest_run/result_analysis_metrics.json"
    metrics = load_metrics(path)
    plot_service_confidence(metrics)
    plot_dependencies(metrics)
    plot_agent_timings(metrics)
    plot_risk_distribution(metrics)
    plot_overall_scores(metrics)


if __name__ == "__main__":
    main()
