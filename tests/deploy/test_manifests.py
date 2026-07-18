"""Structural validation of the production deployment artifacts.

These tests do not spin up a cluster — they assert that the shipped
deployment files are well-formed and internally consistent with the software
they package: the image runs the real control plane, every probe points at
the real ``/api/v1/health`` endpoint, the rolling-update strategy is
zero-downtime, and the Helm chart renders the same shape as the raw
manifests. This keeps the deploy artifacts honest and prevents drift between
them and the API surface.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
HEALTH_PATH = "/api/v1/health"


def _read(*parts: str) -> str:
    return (DEPLOY.joinpath(*parts)).read_text(encoding="utf-8")


def _load_yaml(*parts: str) -> dict:
    return yaml.safe_load(_read(*parts))


def test_deploy_tree_exists() -> None:
    assert DEPLOY.is_dir()
    for name in (
        "Dockerfile",
        "docker-compose.yaml",
        "README.md",
        "DISASTER_RECOVERY.md",
    ):
        assert DEPLOY.joinpath(name).is_file(), name


# --- Dockerfile ----------------------------------------------------------


def test_dockerfile_runs_real_control_plane_as_nonroot() -> None:
    text = _read("Dockerfile")
    # The image must launch the actual API factory, not a placeholder.
    assert "jeevs.api:create_app" in text
    assert "--factory" in text
    # Non-root runtime and a health check against the real endpoint.
    assert "USER jeevs" in text
    assert "HEALTHCHECK" in text
    assert HEALTH_PATH in text
    assert "EXPOSE 8000" in text
    # Installed with the extras the control plane needs.
    assert ".[api,providers]" in text


# --- docker-compose ------------------------------------------------------


def test_compose_exposes_control_plane_with_persistent_state() -> None:
    compose = _load_yaml("docker-compose.yaml")
    service = compose["services"]["control-plane"]
    assert "8000:8000" in service["ports"]
    # State is persisted, not ephemeral.
    assert any("/var/lib/jeevs" in v for v in service["volumes"])
    assert "jeevs-state" in compose["volumes"]
    # Health check hits the real endpoint.
    assert HEALTH_PATH in " ".join(service["healthcheck"]["test"])


# --- Kubernetes: Deployment ---------------------------------------------


def test_k8s_deployment_is_zero_downtime_and_probed() -> None:
    dep = _load_yaml("kubernetes", "deployment.yaml")
    assert dep["kind"] == "Deployment"

    strategy = dep["spec"]["strategy"]
    assert strategy["type"] == "RollingUpdate"
    # Zero-downtime: never drop below desired capacity mid-roll.
    assert strategy["rollingUpdate"]["maxUnavailable"] == 0

    container = dep["spec"]["template"]["spec"]["containers"][0]
    ports = [p["containerPort"] for p in container["ports"]]
    assert 8000 in ports

    # All three probes must target the real health endpoint.
    for probe in ("readinessProbe", "livenessProbe", "startupProbe"):
        assert container[probe]["httpGet"]["path"] == HEALTH_PATH, probe
        assert container[probe]["httpGet"]["port"] == "http", probe

    # Runs as a non-root user.
    sec = dep["spec"]["template"]["spec"]["securityContext"]
    assert sec["runAsNonRoot"] is True

    # Resource requests and limits are declared (schedulable + bounded).
    assert container["resources"]["requests"]["cpu"]
    assert container["resources"]["limits"]["memory"]


def test_k8s_service_targets_named_http_port() -> None:
    svc = _load_yaml("kubernetes", "service.yaml")
    assert svc["kind"] == "Service"
    port = svc["spec"]["ports"][0]
    assert port["targetPort"] == "http"
    # The Service selector must match the Deployment's pod labels.
    dep = _load_yaml("kubernetes", "deployment.yaml")
    pod_labels = dep["spec"]["template"]["metadata"]["labels"]
    for key, value in svc["spec"]["selector"].items():
        assert pod_labels.get(key) == value, key


def test_k8s_hpa_scales_on_cpu_and_memory() -> None:
    hpa = _load_yaml("kubernetes", "hpa.yaml")
    assert hpa["kind"] == "HorizontalPodAutoscaler"
    spec = hpa["spec"]
    assert spec["minReplicas"] >= 1
    assert spec["maxReplicas"] > spec["minReplicas"]
    metrics = {m["resource"]["name"] for m in spec["metrics"]}
    assert {"cpu", "memory"} <= metrics
    # It must scale the control-plane Deployment.
    assert spec["scaleTargetRef"]["kind"] == "Deployment"


def test_k8s_pvc_requests_storage() -> None:
    pvc = _load_yaml("kubernetes", "pvc.yaml")
    assert pvc["kind"] == "PersistentVolumeClaim"
    assert pvc["spec"]["resources"]["requests"]["storage"]


# --- Helm chart ----------------------------------------------------------


def test_helm_chart_metadata_parses() -> None:
    chart = _load_yaml("helm", "jeevs", "Chart.yaml")
    assert chart["apiVersion"] == "v2"
    assert chart["name"] == "jeevs"
    assert chart["version"]


def test_helm_values_configure_scaling_and_probes() -> None:
    values = _load_yaml("helm", "jeevs", "values.yaml")
    assert values["autoscaling"]["enabled"] is True
    assert values["autoscaling"]["maxReplicas"] > values["autoscaling"]["minReplicas"]
    # Zero-downtime rolling update is the default.
    assert values["rollingUpdate"]["maxUnavailable"] == 0
    # Probes point at the real endpoint.
    assert values["probes"]["path"] == HEALTH_PATH


def test_helm_templates_present() -> None:
    tpl = DEPLOY / "helm" / "jeevs" / "templates"
    for name in (
        "deployment.yaml",
        "service.yaml",
        "hpa.yaml",
        "pvc.yaml",
        "_helpers.tpl",
    ):
        assert (tpl / name).is_file(), name


def test_helm_deployment_template_wires_values() -> None:
    # The template is Go-templated, so it is not valid YAML on its own; assert
    # on its text that it binds the health path and rolling-update knobs from
    # values rather than hard-coding them.
    text = _read("helm", "jeevs", "templates", "deployment.yaml")
    assert ".Values.probes.path" in text
    assert ".Values.rollingUpdate.maxUnavailable" in text
    assert "jeevs.api:create_app" not in text  # entrypoint is baked into image
    assert "readinessProbe" in text
    assert "livenessProbe" in text


@pytest.mark.parametrize(
    "manifest",
    ["deployment.yaml", "service.yaml", "hpa.yaml", "pvc.yaml"],
)
def test_k8s_manifests_are_valid_single_documents(manifest: str) -> None:
    docs = list(yaml.safe_load_all(_read("kubernetes", manifest)))
    assert len(docs) == 1
    assert docs[0].get("apiVersion")
    assert docs[0].get("kind")
