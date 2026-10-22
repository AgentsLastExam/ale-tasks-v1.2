"""Run the original Kubernetes verifier against the solver's live cluster."""

import json
import subprocess
from pathlib import Path
from ale_verify import write

ROOT = Path("/home/user/k8s_migration_1/base")


def main() -> None:
    scratch = ROOT / "eval_data/_eval_tmp"
    scratch.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            "python3.12",
            "verify_k8s_migration.py",
            "--output-dir",
            str(ROOT / "output"),
            "--eval-tmp-dir",
            str(scratch),
            "--kubectl",
            str(ROOT / "software/kubectl"),
            "--terraform",
            str(ROOT / "software/terraform"),
            "--json-only",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode and (not result.stdout.strip()):
        raise RuntimeError(f"Kubernetes verifier crashed: {result.stderr[:400]}")
    try:
        payload = json.loads(result.stdout.strip())
    except json.JSONDecodeError as exc:
        raise RuntimeError("Kubernetes verifier did not produce JSON") from exc
    if payload.get("infrastructure_error"):
        raise RuntimeError(payload["infrastructure_error"])
    breakdown = payload.get("breakdown", {})
    components = {
        name: item["score"]
        for name, item in breakdown.items()
        if isinstance(item, dict) and "score" in item
    }
    services = breakdown.get("services_live", {})
    service_detail = services.get("detail", {}) if isinstance(services, dict) else {}
    components["services_populated"] = service_detail.get("populated", {})
    receipt = scratch / "live-probes.json"
    if receipt.is_file():
        data = json.loads(receipt.read_text())
        for observation in data.get("observations", []):
            command = observation.get("command", [])
            if "get" not in command:
                continue
            resource = command[command.index("get") + 1]
            if resource not in {"deployments,statefulsets,services", "endpoints", "pods"}:
                continue
            try:
                items = json.loads(observation.get("stdout", "{}")).get("items", [])
            except (TypeError, ValueError):
                continue
            if resource == "endpoints":
                components["frontend_endpoint_ports"] = [
                    {
                        "addresses": len(subset.get("addresses", [])),
                        "ports": subset.get("ports", []),
                    }
                    for item in items
                    if item.get("metadata", {}).get("name") == "frontend-service"
                    for subset in item.get("subsets", [])
                ]
            elif resource == "pods":
                components["frontend_pod_states"] = [
                    {
                        "phase": item.get("status", {}).get("phase"),
                        "reason": item.get("status", {}).get("reason"),
                        "ready": [
                            status.get("ready")
                            for status in item.get("status", {}).get("containerStatuses", [])
                        ],
                        "restarts": [
                            status.get("restartCount")
                            for status in item.get("status", {}).get("containerStatuses", [])
                        ],
                        "waiting_reasons": [
                            status.get("state", {}).get("waiting", {}).get("reason")
                            for status in item.get("status", {}).get("containerStatuses", [])
                        ],
                    }
                    for item in items
                    if item.get("metadata", {}).get("name", "").startswith("frontend-")
                ]
            else:
                components["frontend_service_ports"] = [
                    item.get("spec", {}).get("ports", [])
                    for item in items
                    if item.get("kind") == "Service"
                    and item.get("metadata", {}).get("name") == "frontend-service"
                ]
    verification = {}
    verification["v1_1_score"] = {
        "score": float(payload.get("score", 0.0)),
        "raw_value": components,
    }
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
