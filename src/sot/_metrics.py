"""One-shot metrics as JSON: ``sot --json``.

What the overview shows, for scripts, cron and CI. Sizes are bytes, rates are
bytes per second, and anything the machine doesn't report is ``null``.
"""

from __future__ import annotations

import json
import platform
import socket
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from typing import Any, NamedTuple

import psutil

from .__about__ import __version__
from ._collectors import ProcessSampler, inet_connections
from ._gpu import read_gpu
from .disk.volumes import get_volume_info
from .info.cli import get_os_info
from .widgets.cpu import get_cpu_model, get_current_freq, get_current_temps
from .widgets.network import _autoselect_interface

# Goes up when a field is renamed, removed or changes meaning, not when one is added.
SCHEMA_VERSION = 1

# CPU load and transfer rates are measured between two readings this far apart.
INTERVAL = 1.0
TOP_PROCESSES = 10
# What some fan controllers report when they don't know the speed.
_FAN_UNKNOWN = 65535


class _Counters(NamedTuple):
    """Running totals; two readings give the rates."""

    taken: float
    net: dict[str, Any]
    disk: Any


def _read(reader, default=None):
    """Call a reader that not every machine supports."""
    try:
        return reader()
    except Exception:
        return default


def _sensor(name: str) -> Any:
    # psutil only defines the sensors_* functions the platform has.
    return _read(lambda: getattr(psutil, name)())


def _counters() -> _Counters:
    return _Counters(
        time.monotonic(),
        _read(lambda: psutil.net_io_counters(pernic=True), {}),
        _read(psutil.disk_io_counters),
    )


def _rate(after: int, before: int, elapsed: float) -> float:
    # Counters go back to zero when an interface restarts.
    return round(max(0, after - before) / elapsed, 1) if elapsed > 0 else 0.0


def _host() -> dict:
    return {
        "hostname": platform.node(),
        "os": get_os_info(),
        "kernel": platform.release(),
        "architecture": platform.machine(),
        "uptime_seconds": int(time.time() - psutil.boot_time()),
    }


def _cpu(percent: float, per_thread: list[float]) -> dict:
    temps = _read(get_current_temps)
    fans = [
        fan.current
        for group in (_sensor("sensors_fans") or {}).values()
        for fan in group
    ]
    load = _read(psutil.getloadavg)
    return {
        "model": _read(get_cpu_model),
        "cores": psutil.cpu_count(logical=False),
        "threads": psutil.cpu_count(logical=True),
        "percent": percent,
        "percent_per_thread": per_thread,
        "load_average": [round(value, 2) for value in load] if load else None,
        "frequency_mhz": _read(get_current_freq),
        "temperature_c": temps[0] if temps else None,
        "fan_rpm": fans[0] if fans and fans[0] != _FAN_UNKNOWN else None,
    }


def _memory() -> dict:
    mem = psutil.virtual_memory()
    swap = _read(psutil.swap_memory)
    return {
        "total_bytes": mem.total,
        "available_bytes": mem.available,
        "used_bytes": mem.used,
        "free_bytes": mem.free,
        "cached_bytes": getattr(mem, "cached", None),
        "percent": mem.percent,
        "swap": swap
        and {
            "total_bytes": swap.total,
            "used_bytes": swap.used,
            "free_bytes": swap.free,
            "percent": swap.percent,
        },
    }


def _gpus() -> list[dict]:
    # A list, so reading more than the first GPU won't change the format.
    gpu = _read(read_gpu)
    if gpu is None:
        return []
    return [
        {
            "name": gpu.name,
            "cores": gpu.cores,
            "percent": gpu.util_percent,
            "memory_used_bytes": gpu.mem_used,
            "memory_total_bytes": gpu.mem_total,
            "temperature_c": gpu.temp_c,
            "power_watts": gpu.power_w,
        }
    ]


def _usage(usage) -> dict:
    return {
        "total_bytes": usage.total,
        "used_bytes": usage.used,
        "free_bytes": usage.free,
        "percent": round(usage.percent, 1),
    }


def _disks(mountpoint: str | None) -> list[dict]:
    return [
        {
            "id": volume["disk_id"],
            "name": volume["volume_name"],
            **_usage(volume["usage"]),
            "partitions": [
                {
                    "device": part["device"],
                    "mountpoint": part["mountpoint"],
                    "filesystem": part["fstype"],
                    **_usage(part["usage"]),
                }
                for part in volume["partitions"]
            ],
        }
        for volume in get_volume_info()
        if mountpoint is None
        or any(part["mountpoint"] == mountpoint for part in volume["partitions"])
    ]


def _disk_io(before: _Counters, after: _Counters) -> dict | None:
    if before.disk is None or after.disk is None:
        return None
    elapsed = after.taken - before.taken
    return {
        "read_bytes": after.disk.read_bytes,
        "written_bytes": after.disk.write_bytes,
        "read_bytes_per_second": _rate(
            after.disk.read_bytes, before.disk.read_bytes, elapsed
        ),
        "written_bytes_per_second": _rate(
            after.disk.write_bytes, before.disk.write_bytes, elapsed
        ),
    }


def _network(before: _Counters, after: _Counters, interface: str | None) -> dict:
    stats = _read(psutil.net_if_stats, {})
    addresses = _read(psutil.net_if_addrs, {})
    elapsed = after.taken - before.taken

    interfaces = []
    for name, io in after.net.items():
        if interface not in (None, name):
            continue
        first = before.net.get(name, io)
        interfaces.append(
            {
                "name": name,
                "up": stats[name].isup if name in stats else None,
                "ipv4": [
                    a.address
                    for a in addresses.get(name, [])
                    if a.family == socket.AF_INET
                ],
                "ipv6": [
                    a.address
                    for a in addresses.get(name, [])
                    if a.family == socket.AF_INET6
                ],
                "received_bytes": io.bytes_recv,
                "sent_bytes": io.bytes_sent,
                "received_bytes_per_second": _rate(
                    io.bytes_recv, first.bytes_recv, elapsed
                ),
                "sent_bytes_per_second": _rate(
                    io.bytes_sent, first.bytes_sent, elapsed
                ),
            }
        )
    return {"primary": interface or _autoselect_interface(), "interfaces": interfaces}


def _connections() -> dict:
    connections, complete = inet_connections()
    return {
        "total": len(connections),
        "by_status": dict(Counter(c["status"] for c in connections).most_common()),
        # False when only this user's sockets could be read (macOS without root).
        "all_users": complete,
    }


def _process(row: dict) -> dict:
    # No command line: it can hold passwords and tokens, and this output ends up in logs.
    memory = row["memory_info"]
    return {
        "pid": row["pid"],
        "name": row["name"],
        "user": row["username"],
        "status": row["status"],
        "cpu_percent": row["cpu_percent"],
        "memory_bytes": memory.rss if memory else None,
        "threads": row["num_threads"],
    }


def _processes(rows: list[dict]) -> dict:
    # Other users' processes can hide their CPU and memory; those can't be ranked.
    processes = [_process(row) for row in rows]

    def top(key: str) -> list[dict]:
        known = [p for p in processes if p[key] is not None]
        return sorted(known, key=lambda p: p[key], reverse=True)[:TOP_PROCESSES]

    return {
        "total": len(processes),
        "top_cpu": top("cpu_percent"),
        "top_memory": top("memory_bytes"),
    }


def _battery() -> dict | None:
    battery = _sensor("sensors_battery")
    if battery is None:
        return None
    return {"percent": battery.percent, "plugged_in": battery.power_plugged}


def collect_metrics(
    interface: str | None = None, mountpoint: str | None = None
) -> dict:
    """Current metrics, after watching the machine for ``INTERVAL`` seconds.

    ``interface`` and ``mountpoint`` narrow the network and disk lists.
    """
    sampler = ProcessSampler(max_age=0)
    # The first CPU readings only mark where the measurement starts.
    sampler.sample()
    psutil.cpu_percent()
    psutil.cpu_percent(percpu=True)
    before = _counters()
    time.sleep(INTERVAL)
    after = _counters()
    cpu_percent = psutil.cpu_percent()
    per_thread = psutil.cpu_percent(percpu=True)
    processes = sampler.sample()

    return {
        "schema_version": SCHEMA_VERSION,
        "sot_version": __version__,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": _host(),
        "cpu": _cpu(cpu_percent, per_thread),
        "memory": _memory(),
        "gpus": _gpus(),
        "disks": _disks(mountpoint),
        "disk_io": _disk_io(before, after),
        "network": _network(before, after, interface),
        "connections": _connections(),
        "processes": _processes(processes),
        "battery": _battery(),
    }


def print_metrics(interface: str | None = None, mountpoint: str | None = None) -> int:
    """Print the metrics as JSON. Errors go to stderr, so stdout is JSON or empty."""
    if interface and interface not in psutil.net_if_stats():
        print(f"❌ Network interface '{interface}' not found.", file=sys.stderr)
        return 1
    if mountpoint and mountpoint not in {
        p.mountpoint for p in psutil.disk_partitions()
    }:
        print(f"❌ Disk mountpoint '{mountpoint}' not found.", file=sys.stderr)
        return 1
    print(json.dumps(collect_metrics(interface, mountpoint), indent=2))
    return 0
