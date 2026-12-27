"""Separate verifier for computing_math/k8s_migration_1.

It runs as root in a fresh VM of the Task image that holds only the declared artifact, the
agent's output/ (without .terraform, node_modules or Terraform state), and no agent process.
v1.1's weights are kept: hard gates give 0; the static part is 0.70 (Helm completeness 0.20,
configuration 0.25, Terraform 0.10, CI/CD 0.10, snapshots 0.05) and the live part 0.30 (pods
0.12, endpoints, app, HPA and NetworkPolicy 0.045 each).

- k8sscore/chart.py: hard gates, render, completeness and the 18 configuration checks.
- k8sscore/terraform.py: the four structural checks and the native init/validate gate.
- k8sscore/ci.py: the five workflow stages.
- k8sscore/report.py: the content of the four snapshots.
- k8sscore/live.py: the chart re-deployed from output/images/webapp-images.tar on the
  evaluator's own offline Minikube and probed there.

Helm's render and Terraform read the submission as the unprivileged ale-scorer account, never as
root; the cluster runs as root in this VM. Faults of the evaluator (its cluster not starting,
Terraform's mirror unusable) raise, so they fail verification instead of becoming a score;
everything the submission causes is a score. v1.1 ran the verifier from a directory the agent
could write, with the agent's kubectl, terraform, HOME and cluster, so planted programs could
print any score.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

STAGE = Path(__file__).resolve().parent
sys.path.insert(0, str(STAGE))

from orbit_verify import write  # noqa: E402
from k8sscore import chart, ci, live, report, terraform  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/computing_math/k8s_migration_1/base/output")
WEIGHTS = {
    "helm": 0.20, "config": 0.25, "terraform": 0.10, "cicd": 0.10, "report": 0.05,
    "live_pods": 0.12, "live_endpoints": 0.045, "live_app": 0.045, "live_hpa": 0.045, "live_netpol": 0.045,
}
APP_FAILURES = {
    'rendered_items': 'The browser did not display the expected items.',
    'nodeport_seed': 'The NodePort API did not return all seed items.',
    'ingress_seed': 'The Ingress API did not return all seed items.',
    'post': 'The frontend POST did not confirm the new item.',
    'both_routes_list_post': 'The new item could not be read back through both routes.',
    'sql_rows': 'PostgreSQL did not confirm the seed rows and new item.',
    'bound_storage': 'The PostgreSQL data directory lacked the required bound claim.',
    'survived_replacement': 'A new Ready DB pod and retained rows could not both be confirmed.',
}


def finish(components, gate, detail):
    reward = 0.0 if gate else sum(WEIGHTS[name] * components[name] for name in WEIGHTS)
    result = {"reward": min(1.0, max(0.0, round(reward, 6)))}
    result.update({name: float(components.get(name, 0.0)) for name in WEIGHTS})
    result["hard_gate"] = gate or ""
    deployment = detail.get('live', {})
    milestones = deployment.get('app', {}).get('milestones', {})
    result['functional_migration'] = float(components.get('live_app', 0))
    result['app_milestones_passed'] = sum(passed is True for passed in milestones.values())
    result['app_milestones_assessed'] = sum(passed is not None for passed in milestones.values())
    result['unrounded_reward'] = result['reward']
    detail['snapshot_evidence'] = 'Self-reported capture content; fresh deployment measured separately.'
    detail['application_status'] = ('passed' if components.get('live_app') else
                                    'failed' if milestones else 'not assessed')
    detail['application_failures'] = [APP_FAILURES[name] for name, passed in milestones.items() if passed is False]
    detail['application_not_assessed'] = [name for name in APP_FAILURES if milestones.get(name) is None]
    if not milestones:
        detail['application_not_assessed_reason'] = gate or deployment.get('reason', 'Live checks not reached')
    # The evidence as plain JSON (tuples become lists, anything else its text).
    result["detail"] = json.loads(json.dumps(detail, default=str))
    write(result)


def main():
    work = Path(tempfile.mkdtemp(prefix="k8s-verify-", dir="/var/tmp"))
    work.chmod(0o755)
    try:
        components = {name: 0.0 for name in WEIGHTS}
        detail = {}
        chart_dir = OUTPUT / "helm" / "webapp-chart"
        gate = chart.gate(chart_dir)
        if gate:
            return finish(components, f"hard_gate: {gate}", detail)
        rendered, docs, error = chart.render(chart_dir, work / "render")
        if not rendered:
            return finish(components, f"hard_gate: helm template failed ({error[:300]})", detail)
        gate = chart.plaintext_gate(chart_dir, docs)
        if gate:
            return finish(components, f"hard_gate: Secret encoding or plaintext: {gate}", detail)

        components["helm"], detail["helm"] = chart.completeness(docs)
        components["config"], detail["config"] = chart.configuration(docs)
        detail['configuration_sources'] = chart.config_sources(docs)
        (work / "terraform").mkdir()
        components["terraform"], detail["terraform"] = terraform.score(OUTPUT, work / "terraform")
        def render_deploy(namespace, overrides, release=chart.RELEASE):
            with tempfile.TemporaryDirectory(dir=work) as directory:
                rendered, manifests, _error = chart.render(chart_dir, Path(directory), namespace, overrides, release)
                return manifests if rendered else []

        components["cicd"], detail["cicd"] = ci.score(OUTPUT / ".github" / "workflows" / "deploy.yml", docs, render_deploy)
        components["report"], detail["report"] = report.score(OUTPUT / "verification")

        (work / "live").mkdir(mode=0o700)
        items, detail["live"] = live.score(OUTPUT, docs, work / "live", STAGE)
        for name, value in items.items():
            components[f"live_{name}"] = value
        return finish(components, "", detail)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
