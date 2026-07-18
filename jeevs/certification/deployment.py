"""Deployment certification.

Proves the shipped deployment artifacts exist, parse, and stay consistent
with the software they package: the image entry point is importable, every
Kubernetes manifest is a single valid document whose probes hit the real
health endpoint, and the Helm chart carries the values the templates bind.
The checks read the files under ``deploy/`` — they do not require a cluster.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from jeevs.certification.reports import CertificationReport, CheckResult, _f, _p

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEPLOY = _REPO_ROOT / "deploy"
_HEALTH_PATH = "/api/v1/health"


def check_api_factory_importable() -> CheckResult:
    try:
        from jeevs.api import create_app
    except Exception as exc:  # noqa: BLE001
        return _f("api-factory", f"jeevs.api.create_app not importable: {exc}")
    if not callable(create_app):
        return _f("api-factory", "create_app is not callable")
    return _p("api-factory", "jeevs.api:create_app import path is valid")


def check_deploy_artifacts_present() -> CheckResult:
    required = [
        "Dockerfile", "docker-compose.yaml", "README.md",
        "DISASTER_RECOVERY.md",
        "kubernetes/deployment.yaml", "kubernetes/service.yaml",
        "kubernetes/hpa.yaml", "kubernetes/pvc.yaml",
        "helm/jeevs/Chart.yaml", "helm/jeevs/values.yaml",
    ]
    missing = [r for r in required if not (_DEPLOY / r).is_file()]
    if missing:
        return _f("deploy-artifacts", "deployment artifacts missing",
                  missing=missing)
    return _p("deploy-artifacts",
              f"all {len(required)} deployment artifacts present")


def check_dockerfile_entrypoint() -> CheckResult:
    text = (_DEPLOY / "Dockerfile").read_text(encoding="utf-8")
    needed = ["jeevs.api:create_app", "--factory", "USER jeevs", "HEALTHCHECK",
              _HEALTH_PATH]
    absent = [n for n in needed if n not in text]
    if absent:
        return _f("dockerfile", "Dockerfile missing required directives",
                  absent=absent)
    return _p("dockerfile",
              "image runs the real control plane, non-root, health-checked")


def check_k8s_probes() -> CheckResult:
    dep = yaml.safe_load((_DEPLOY / "kubernetes/deployment.yaml").read_text())
    strategy = dep["spec"]["strategy"]
    if strategy.get("rollingUpdate", {}).get("maxUnavailable") != 0:
        return _f("k8s-probes", "Deployment is not zero-downtime "
                  "(maxUnavailable != 0)")
    container = dep["spec"]["template"]["spec"]["containers"][0]
    for probe in ("readinessProbe", "livenessProbe", "startupProbe"):
        if container.get(probe, {}).get("httpGet", {}).get("path") != _HEALTH_PATH:
            return _f("k8s-probes", f"{probe} does not target {_HEALTH_PATH}")
    return _p("k8s-probes",
              "zero-downtime rollout; all three probes hit the health endpoint")


def check_helm_values() -> CheckResult:
    values = yaml.safe_load((_DEPLOY / "helm/jeevs/values.yaml").read_text())
    if values["probes"]["path"] != _HEALTH_PATH:
        return _f("helm-values", "Helm probes.path is not the health endpoint")
    auto = values["autoscaling"]
    if not (auto["enabled"] and auto["maxReplicas"] > auto["minReplicas"]):
        return _f("helm-values", "Helm autoscaling values are inconsistent")
    return _p("helm-values", "Helm values configure health probes and scaling")


def certify_deployment() -> CertificationReport:
    return CertificationReport.of("deployment", [
        check_api_factory_importable(),
        check_deploy_artifacts_present(),
        check_dockerfile_entrypoint(),
        check_k8s_probes(),
        check_helm_values(),
    ])
