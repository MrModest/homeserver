#!/usr/bin/python3
"""Publish SMART and ZFS health for the node exporter textfile collector."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys


ATA_ATTRIBUTES = {
    5: "reallocated_sectors",
    187: "reported_uncorrectable_errors",
    197: "pending_sectors",
    198: "offline_uncorrectable_sectors",
}

NVME_FIELDS = {
    "percentage_used": "nvme_percent_used",
    "media_errors": "nvme_media_errors",
    "critical_warning": "nvme_critical_warning",
}


def smartctl(*arguments):
    result = subprocess.run(
        ["/usr/sbin/smartctl", "-j", *arguments],
        capture_output=True,
        timeout=15,
    )
    # smartctl also returns nonzero for failing health and logged device errors.
    return json.loads(result.stdout), result.returncode


def escape_label(value):
    return str(value).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def metric(name, value, **labels):
    label_pairs = [f'{key}="{escape_label(label)}"' for key, label in labels.items()]
    return f"homeserver_{name}{{{','.join(label_pairs)}}} {value}"


def collect_drive(drive):
    name = drive["name"]
    device_type = drive["type"]
    arguments = ["-a"]
    if device_type != "nvme":
        arguments += ["-n", "standby"]
    # A passive scan can list direct SATA drives as SCSI. Let smartctl
    # autodetect those, while retaining explicit types for bridges and HBAs.
    if device_type != "scsi":
        arguments += ["-d", device_type]
    try:
        reading, _ = smartctl(*arguments, name)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"{name}: {error}", file=sys.stderr)
        reading = {}

    passed = reading.get("smart_status", {}).get("passed")
    status = int(passed) if isinstance(passed, bool) else -1
    yield metric(
        "smart_status",
        status,
        device=name,
        model=reading.get("model_name", ""),
        protocol=reading.get("device", {}).get("protocol", ""),
    )

    readings = {
        "temperature_celsius": reading.get("temperature", {}).get("current"),
        "power_on_hours": reading.get("power_on_time", {}).get("hours"),
    }
    for attribute in reading.get("ata_smart_attributes", {}).get("table", []):
        if attribute["id"] in ATA_ATTRIBUTES:
            readings[ATA_ATTRIBUTES[attribute["id"]]] = attribute["raw"]["value"]
    nvme = reading.get("nvme_smart_health_information_log", {})
    for field, column in NVME_FIELDS.items():
        readings[column] = nvme.get(field)

    for field, value in readings.items():
        if isinstance(value, int):
            yield metric(f"smart_{field}", value, device=name)

    tests = reading.get("ata_smart_self_test_log", {}).get("standard", {}).get("table", [])
    for test in tests:
        # Aborted and interrupted tests have no pass/fail verdict. Keep the
        # last completed verdict visible while another test is in progress.
        passed = test.get("status", {}).get("passed")
        if isinstance(passed, bool):
            yield metric("smart_selftest_failed", int(not passed), device=name)
            break


def collect_smart():
    scan, exit_code = smartctl("--scan")
    if exit_code:
        raise RuntimeError(f"smartctl scan failed with status {exit_code}")
    for drive in scan.get("devices", []):
        yield from collect_drive(drive)


ZFS_DEVICE = re.compile(r"\s*(/dev/\S+)\s+\S+\s+(\d+|-)\s+(\d+|-)\s+(\d+|-)")
ZFS_SCRUB = re.compile(r"scan:\s+scrub repaired (\S+) in .+ with (\d+) errors? on ")


def collect_zfs():
    status = subprocess.run(
        ["/usr/sbin/zpool", "status", "-pP"],
        capture_output=True,
        check=True,
        text=True,
        timeout=15,
        env={**os.environ, "LC_ALL": "C"},
    ).stdout
    pool = None
    for line in status.splitlines():
        line = line.strip()
        if line.startswith("pool:"):
            pool = line.removeprefix("pool:").strip()
        if pool is None:
            continue
        if line.startswith("errors:"):
            yield metric("zfs_data_errors", int(line != "errors: No known data errors"), pool=pool)
        if scrub := ZFS_SCRUB.match(line):
            repaired, errors = scrub.groups()
            yield metric("zfs_scrub_errors", int(errors), pool=pool)
            yield metric("zfs_scrub_repaired", int(repaired not in ("0", "0B")), pool=pool)
        if vdev := ZFS_DEVICE.match(line):
            path, *counts = vdev.groups()
            for kind, count in zip(("read", "write", "checksum"), counts):
                if count != "-":
                    yield metric("zfs_device_errors", int(count), pool=pool,
                                 device=Path(path).name, kind=kind)


def publish(filename, metrics):
    output = Path(os.environ["STATE_DIRECTORY"]) / filename
    readings = "\n".join(metrics)
    staging = output.with_suffix(".tmp")
    staging.write_text(readings + "\n", encoding="utf-8")
    staging.replace(output)


if __name__ == "__main__":
    try:
        publish("smart.prom", collect_smart())
    finally:
        publish("zfs-health.prom", collect_zfs())
