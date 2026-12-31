"""Synthetic source coverage contract for the health report CLI."""

from datetime import UTC, datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

from l4_kernel.registry import _BUILTIN_DOMAINS


@pytest.fixture
def monitor(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts" / "health_monitor.py"
    spec = spec_from_file_location("health_monitor", path)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    config = tmp_path / "domain_paths.toml"
    config.write_text(
        "[domain_paths]\n" + "\n".join(f'{domain.id} = "{tmp_path / domain.id}"' for domain in _BUILTIN_DOMAINS) + "\n"
    )
    monkeypatch.setattr(module, "CONFIG_PATH", config)
    return module


def _seed_control(path):
    control = path / "_control"
    control.mkdir(parents=True)
    now = datetime.now(UTC).isoformat()
    (control / "STATE.md").write_text(f'---\nlast-reviewed: "{now}"\n---\n')
    (control / "STATUS.md").write_text("---\nstatus: OK\n---\n")
    (control / "signals.md").write_text(f'---\nsignals:\n  - ts: "{now}"\n---\n')
    return control


def test_unavailable_is_not_empty_healthy(monitor):
    report = monitor.check_health()
    assert report["data_quality"] == "unavailable"
    assert report["coverage"]["observed_document_domains"] == 0
    assert report["coverage"]["unobserved_document_domains"] == report["document_domains"] > 0
    assert report["health_rate"] == "N/A"


@pytest.mark.parametrize(
    "filename,malformed",
    [
        ("STATE.md", "---\n- wrong shape\n---\n"),
        ("STATUS.md", "---\n- wrong shape\n---\n"),
        ("signals.md", "---\nsignals:\n  - wrong shape\n---\n"),
    ],
)
def test_one_malformed_domain_preserves_other_observations(monitor, tmp_path, filename, malformed):
    docs = [d for d in _BUILTIN_DOMAINS if d.domain_type == "document"]
    for d in docs:
        _seed_control(tmp_path / d.id)
    (tmp_path / docs[0].id / "_control" / filename).write_text(malformed)
    report = monitor.check_health()
    assert report["data_quality"] == "degraded"
    assert report["unobserved_domains"] == [{"id": docs[0].id, "reason": "observation_failed"}]
    assert report["coverage"]["observed_ready_domains"] == len(docs) - 1
    assert not report["coverage"]["complete"]


def test_missing_required_state_distinct_from_unobserved(monitor, tmp_path):
    docs = [d for d in _BUILTIN_DOMAINS if d.domain_type == "document"]
    for d in docs:
        _seed_control(tmp_path / d.id)
    (tmp_path / docs[0].id / "_control" / "STATE.md").unlink()
    report = monitor.check_health()
    assert report["data_quality"] == "degraded"
    assert report["coverage"]["observed_not_ready_domains"] == 1
    assert report["coverage"]["complete"]
    assert report["healthy_count"] == len(docs)  # legacy freshness, not readiness
