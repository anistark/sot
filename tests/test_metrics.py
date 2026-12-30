"""``sot --json``: one JSON document on stdout, whatever the machine reports."""

import json
from collections import Counter
from types import SimpleNamespace

import fake_system
import psutil
import pytest
from fake_system import GIB

from sot import _metrics
from sot._app import run
from sot._gpu import GpuSample
from sot.disk import volumes


@pytest.fixture
def machine(monkeypatch):
    """The fake machine, whose counters grow between the two readings."""
    fake_system.install(monkeypatch)
    clock = SimpleNamespace(now=100.0)

    def sleep(seconds):
        clock.now += seconds

    def grown(per_second):
        return GIB + int(per_second * (clock.now - 100))

    fakes = {
        "net_io_counters": lambda pernic=False: {
            "eth0": SimpleNamespace(bytes_recv=grown(3000), bytes_sent=grown(500)),
            "lo": SimpleNamespace(bytes_recv=GIB, bytes_sent=GIB),
        },
        "disk_io_counters": lambda perdisk=False: SimpleNamespace(
            read_bytes=grown(8000), write_bytes=grown(200)
        ),
        "net_if_stats": lambda: {
            "eth0": SimpleNamespace(isup=True),
            "lo": SimpleNamespace(isup=True),
        },
        "swap_memory": lambda: SimpleNamespace(
            total=2 * GIB, used=GIB // 2, free=GIB * 3 // 2, percent=25.0
        ),
        "getloadavg": lambda: (1.234, 0.5, 0.25),
    }
    for name, fake in fakes.items():
        monkeypatch.setattr(psutil, name, fake, raising=False)
    monkeypatch.setattr(
        _metrics,
        "time",
        SimpleNamespace(monotonic=lambda: clock.now, time=lambda: 3600.0, sleep=sleep),
    )
    monkeypatch.setattr(_metrics, "get_cpu_model", lambda: "Test CPU")
    monkeypatch.setattr(_metrics, "get_current_freq", lambda: 3200.0)
    monkeypatch.setattr(_metrics, "get_current_temps", lambda: None)
    monkeypatch.setattr(_metrics, "read_gpu", lambda: None)
    monkeypatch.setattr(_metrics, "get_volume_info", lambda: fake_system.VOLUMES)
    monkeypatch.setattr(
        _metrics, "inet_connections", lambda: (fake_system.CONNECTIONS, False)
    )
    return monkeypatch


def _output(capsys, *args):
    assert run(["--json", *args]) == 0
    return json.loads(capsys.readouterr().out)


def test_reports_the_machine(machine, capsys):
    data = _output(capsys)

    assert data["schema_version"] == 1
    assert data["host"]["uptime_seconds"] == 3600
    assert data["cpu"]["percent"] == 40.0
    assert data["cpu"]["percent_per_thread"] == [25.0, 50.0, 10.0, 75.0]
    assert data["cpu"]["load_average"] == [1.23, 0.5, 0.25]
    assert data["memory"]["total_bytes"] == 16 * GIB
    assert data["memory"]["swap"]["percent"] == 25.0
    assert [d["id"] for d in data["disks"]] == ["disk1", "disk2"]
    assert data["disks"][0]["partitions"][0]["mountpoint"] == "/"
    assert data["connections"]["total"] == len(fake_system.CONNECTIONS)
    assert data["connections"]["by_status"]["ESTABLISHED"] == 9
    assert data["connections"]["all_users"] is False


def test_rates_are_per_second(machine, capsys):
    machine.setattr(_metrics, "INTERVAL", 2.0)
    data = _output(capsys)

    eth0 = data["network"]["interfaces"][0]
    assert eth0["received_bytes_per_second"] == 3000.0
    assert eth0["sent_bytes_per_second"] == 500.0
    assert data["disk_io"]["read_bytes_per_second"] == 8000.0
    assert data["disk_io"]["written_bytes_per_second"] == 200.0


def test_a_restarted_counter_is_not_a_negative_rate():
    assert _metrics._rate(after=10, before=5000, elapsed=1.0) == 0.0


def test_what_the_machine_lacks_is_null(machine, capsys):
    machine.setattr(psutil, "disk_io_counters", lambda: None)
    machine.delattr(psutil, "sensors_fans")
    machine.delattr(psutil, "sensors_battery")
    data = _output(capsys)

    assert data["disk_io"] is None
    assert data["battery"] is None
    assert data["gpus"] == []
    assert data["cpu"]["temperature_c"] is None
    assert data["cpu"]["fan_rpm"] is None


def test_sensors(machine, capsys):
    machine.setattr(_metrics, "get_current_temps", lambda: [61.0, 58.0])
    machine.setattr(_metrics, "read_gpu", lambda: GpuSample("GPU", util_percent=7.0))
    machine.setattr(
        psutil, "sensors_fans", lambda: {"fan": [SimpleNamespace(current=1200)]}
    )
    machine.setattr(
        psutil,
        "sensors_battery",
        lambda: SimpleNamespace(percent=80, power_plugged=False),
    )
    data = _output(capsys)

    assert data["cpu"]["temperature_c"] == 61.0
    assert data["cpu"]["fan_rpm"] == 1200
    assert data["gpus"][0]["percent"] == 7.0
    assert data["battery"] == {"percent": 80, "plugged_in": False}


def test_processes_are_ranked_without_their_command_lines(machine, capsys):
    hidden = {
        **fake_system.PROCESSES[0],
        "pid": 606,
        "cpu_percent": None,
        "memory_info": None,
    }
    secret = fake_system._proc(707, "curl", 99.0, 1, cmd=["curl", "-u", "me:hunter2"])
    machine.setattr(
        "sot._collectors.get_process_list",
        lambda: [*fake_system.PROCESSES, hidden, secret],
    )
    assert run(["--json"]) == 0
    out = capsys.readouterr().out
    processes = json.loads(out)["processes"]

    assert processes["total"] == 7
    assert [p["pid"] for p in processes["top_cpu"]][:3] == [707, 101, 202]
    assert processes["top_memory"][0]["name"] == "postgres"
    assert 606 not in [p["pid"] for p in processes["top_cpu"]]
    assert "hunter2" not in out


def test_net_and_disk_narrow_the_output(machine, capsys):
    machine.setattr(
        psutil,
        "disk_partitions",
        lambda all=False: [
            SimpleNamespace(mountpoint="/"),
            SimpleNamespace(mountpoint="/Volumes/Backup"),
        ],
    )
    data = _output(capsys, "--net", "lo", "--disk", "/Volumes/Backup")

    assert data["network"]["primary"] == "lo"
    assert [i["name"] for i in data["network"]["interfaces"]] == ["lo"]
    assert [d["id"] for d in data["disks"]] == ["disk2"]


@pytest.mark.parametrize("args", [["--net", "nope0"], ["--disk", "/nope"]])
def test_an_unknown_name_fails_with_nothing_on_stdout(machine, capsys, args):
    assert run(["--json", *args]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "not found" in captured.err


@pytest.mark.parametrize("args", [["ps"], ["--disk"]])
def test_combinations_that_mean_nothing_are_refused(capsys, args):
    with pytest.raises(SystemExit) as exit_info:
        run(["--json", *args])
    assert exit_info.value.code == 2
    assert capsys.readouterr().out == ""


def test_a_broken_config_or_theme_does_not_matter(machine, capsys, tmp_path):
    config = tmp_path / "config" / "sot" / "config.toml"
    config.parent.mkdir(parents=True)
    config.write_text("theme = [")
    machine.setenv("SOT_THEME", "nope")
    assert _output(capsys)["schema_version"] == 1


def test_on_the_real_machine(capsys, monkeypatch):
    monkeypatch.setattr(_metrics, "INTERVAL", 0.1)
    data = _output(capsys)

    assert data["memory"]["total_bytes"] > 0
    assert data["cpu"]["threads"] == len(data["cpu"]["percent_per_thread"])
    assert data["processes"]["total"] > 0


def _partition(device, mountpoint):
    return SimpleNamespace(
        device=device, mountpoint=mountpoint, fstype="btrfs", opts="rw"
    )


def test_a_filesystem_mounted_twice_is_counted_once(monkeypatch):
    mounts = [_partition("/dev/sda3", "/"), _partition("/dev/sda3", "/home")]
    monkeypatch.setattr(psutil, "disk_partitions", lambda: mounts)
    monkeypatch.setattr(
        psutil, "disk_usage", lambda _: fake_system._usage(100 * GIB, 60 * GIB)
    )
    monkeypatch.setattr(psutil, "disk_io_counters", lambda perdisk=False: {})
    (disk,) = volumes.get_volume_info()

    assert disk["usage"].used == 60 * GIB
    assert Counter(p["mountpoint"] for p in disk["partitions"]) == {"/": 1, "/home": 1}


def test_a_dead_mount_does_not_hide_the_others(monkeypatch):
    def usage(mountpoint):
        if mountpoint == "/mnt/nas":
            raise OSError(116, "Stale file handle")
        return fake_system._usage(100 * GIB, 60 * GIB)

    mounts = [_partition("nas:/share", "/mnt/nas"), _partition("/dev/sda3", "/")]
    monkeypatch.setattr(psutil, "disk_partitions", lambda: mounts)
    monkeypatch.setattr(psutil, "disk_usage", usage)
    monkeypatch.setattr(psutil, "disk_io_counters", lambda perdisk=False: {})

    assert [d["disk_id"] for d in volumes.get_volume_info()] == ["sda"]
