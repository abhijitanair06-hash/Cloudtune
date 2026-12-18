from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SYSTEMD_DIR = REPOSITORY_ROOT / "deploy" / "systemd"


def test_monitor_service_runs_without_privileges_and_uses_a_protected_env_file():
    service = (SYSTEMD_DIR / "cloudtune-monitor.service").read_text(encoding="utf-8")

    assert "Type=oneshot" in service
    assert "DynamicUser=yes" in service
    assert "NoNewPrivileges=yes" in service
    assert "CapabilityBoundingSet=" in service
    assert "ProtectSystem=strict" in service
    assert "ProtectHome=yes" in service
    assert "EnvironmentFile=/etc/cloudtune-monitor.env" in service
    assert "cloudtune_monitor.py" in service
    assert "https://" not in service.lower()


def test_monitor_timer_uses_a_bounded_one_minute_interval():
    timer = (SYSTEMD_DIR / "cloudtune-monitor.timer").read_text(encoding="utf-8")

    assert "OnBootSec=1min" in timer
    assert "OnUnitInactiveSec=1min" in timer
    assert "AccuracySec=10s" in timer
    assert "Unit=cloudtune-monitor.service" in timer
    assert "WantedBy=timers.target" in timer
