#!/usr/bin/env python3
# Copyright (c) 2026 Huawei Technologies Co., Ltd. All rights reserved.
#
# ubwatch is licensed under Mulan PSL v2.
# You can use this software according to the terms and conditions of the Mulan PSL v2.
# You may obtain a copy of Mulan PSL v2 at:
#     http://license.coscl.org.cn/MulanPSL2
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FIT FOR A PARTICULAR
# PURPOSE.
# See the Mulan PSL v2 for more details.
"""Monitor UnifiedBus bandwidth or packet rates with ubctl."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import math
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time


SAMPLE_INTERVAL_MS = 500
REFRESH_INTERVAL_SEC = 3.0
DEFAULT_RUNTIME_SEC = 180.0
MIN_REFRESH_INTERVAL_SEC = 2.0
COLLECT_PERIOD_SEC = 1.0
BYTES_PER_COUNT = 64
BYTES_PER_MB = 1048576
QUEUE_SIZE = 100
COMMAND_TIMEOUT_SEC = 5.0

DEVICE_FIELDS = {
    "ubctl_id": re.compile(r"\d+\b"),
    "chip_id": re.compile(r"\d+\b"),
    "die_id": re.compile(r"\d+\b"),
    "port_id": re.compile(r"0x[0-9a-fA-F]+\b"),
    "link_status": re.compile(r"\w+"),
}


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    unit: str
    kind: str = "window"
    scale: float = 1.0
    optional: bool = False


class Provider:
    scope = "port"
    command = ()
    metrics = ()

    def build_command(self, device):
        return tuple(arg.format(**device) for arg in self.command)

    def parse(self, output):
        raise NotImplementedError


class MemBandwidth(Provider):
    scope = "pair"
    command = (
        "ubctl", "-m", "ba", "-p", "{port_id}", "-f", "mar_perf",
        "-d", "{die_id}", "-c", "{chip_id}", "-t", str(SAMPLE_INTERVAL_MS),
    )
    metrics = (
        Metric("wr", "Wr", "MB/s", scale=BYTES_PER_COUNT / BYTES_PER_MB),
        Metric("rd", "Rd", "MB/s", scale=BYTES_PER_COUNT / BYTES_PER_MB),
    )

    def parse(self, output):
        fields = {"wr_traffic": "wr", "rd_traffic": "rd"}
        values = {}
        for line in output.splitlines():
            field, _, value = line.partition(":")
            key = fields.get(field.strip())
            if key is not None:
                try:
                    values[key] = int(value)
                except ValueError:
                    continue
        return values


def parse_packet_fields(output, field_name):
    pattern = re.compile(rf"{re.escape(field_name)}\((TX|RX)\):\s*(0x[0-9a-fA-F]+|\d+)")
    values = {}
    for line in output.splitlines():
        match = pattern.fullmatch(line.strip())
        if match:
            direction, value = match.groups()
            base = 16 if value.startswith("0x") else 10
            try:
                values[direction.lower()] = int(value, base)
            except ValueError:
                continue
    return values


class PacketProvider(Provider):
    command = (
        "ubctl", "-m", "nl", "-p", "{port_id}", "-f", "pkt_stats",
        "-d", "{die_id}", "-c", "{chip_id}",
    )

    def parse(self, output):
        return parse_packet_fields(output, self.field_name)


class MemPackets(PacketProvider):
    field_name = "ub_mem_pkt_cnt"
    metrics = (
        Metric("tx", "Pkt TX", "pkt/s", kind="counter"),
        Metric("rx", "Pkt RX", "pkt/s", kind="counter"),
    )


class UrmaTpPackets(PacketProvider):
    field_name = "ub_umoc_ntph_cnt"
    metrics = (
        Metric("tx", "TP TX", "pkt/s", kind="counter"),
        Metric("rx", "TP RX", "pkt/s", kind="counter"),
    )


class UrmaCtpPackets(PacketProvider):
    field_name = "ub_umoc_ctph_cnt"
    metrics = (
        Metric("tx", "CTP TX", "pkt/s", kind="counter"),
        Metric("rx", "CTP RX", "pkt/s", kind="counter"),
    )


MODES = {
    "mem_bw": MemBandwidth(),
    "mem_pkt": MemPackets(),
    "urma_tp": UrmaTpPackets(),
    "urma_ctp": UrmaCtpPackets(),
}


def run_command(command):
    try:
        result = subprocess.run(
            command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, errors="replace", check=True, timeout=COMMAND_TIMEOUT_SEC,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def clear_console():
    print("\033[2J\033[H", end="")


def append_device(devices, current, port):
    if port is not None and "chip_id" in current and "die_id" in current:
        devices.append({"ubctl_id": current.get("ubctl_id"), **current, **port})


def parse_ctl_output(output):
    devices = []
    current = {}
    port = None
    for line in output.splitlines():
        field, _, value = line.strip().partition(":")
        pattern = DEVICE_FIELDS.get(field)
        if pattern is None:
            continue
        match = pattern.match(value.lstrip())
        if match is None:
            continue
        value = match.group()
        if field == "ubctl_id":
            append_device(devices, current, port)
            current = {field: value}
            port = None
        elif field in ("chip_id", "die_id"):
            if field in current and current[field] != value:
                append_device(devices, current, port)
                port = None
            current[field] = value
        elif field == "port_id":
            append_device(devices, current, port)
            port = {field: value.lower(), "link_status": "up"}
        elif port is not None:
            port[field] = value.lower()
    append_device(devices, current, port)
    return devices


def select_ports(devices):
    return sorted(
        (device for device in devices if device["link_status"] == "up"),
        key=lambda device: (int(device["chip_id"]), int(device["die_id"]), int(device["port_id"], 16)),
    )


def port_key(port, scope):
    chip = port["chip_id"]
    die = port["die_id"]
    port_id = port["port_id"]
    if scope == "pair":
        return chip, die, int(port_id, 16) // 2
    return chip, port_id, die


def build_pairs(ports):
    groups = defaultdict(list)
    for port in ports:
        groups[port_key(port, "pair")].append(port)

    pairs = []
    for key, group in groups.items():
        group.sort(key=lambda port: int(port["port_id"], 16))
        representative = group[0]
        if int(representative["port_id"], 16) % 2:
            continue
        pairs.append({
            "key": key, "chip": key[0], "rep": representative,
            "disp": "&".join(port["port_id"][2:] for port in group),
        })
    return pairs


def sample_port(port, provider, stop_ev):
    if stop_ev.is_set():
        return None
    command = provider.build_command(port)
    if not command:
        return None
    values = provider.parse(run_command(command) or "")
    return port_key(port, provider.scope), values


def collector_thread(ports, provider, snapshot_queue, stop_ev):
    with ThreadPoolExecutor(max_workers=len(ports)) as pool:
        while not stop_ev.is_set():
            started = time.monotonic()
            futures = [pool.submit(sample_port, port, provider, stop_ev) for port in ports]
            snapshot = {}
            for future in futures:
                result = future.result()
                if result is not None:
                    key, values = result
                    snapshot[key] = values
            if stop_ev.is_set():
                break
            try:
                snapshot_queue.put(snapshot, timeout=COLLECT_PERIOD_SEC)
            except queue.Full:
                pass
            stop_ev.wait(max(COLLECT_PERIOD_SEC - (time.monotonic() - started), 0.1))


@dataclass(frozen=True)
class MetricStats:
    total: float = 0.0
    seen: int = 0
    maximum: float = 0.0

    def with_sample(self, value):
        maximum = max(self.maximum, value) if self.seen else value
        return MetricStats(self.total + value, self.seen + 1, maximum)


def collect_interval(snapshot_queue, provider, stats):
    totals = defaultdict(int)
    counts = defaultdict(int)
    while True:
        try:
            snapshot = snapshot_queue.get_nowait()
        except queue.Empty:
            break
        for row_key, values in snapshot.items():
            for metric_key, value in values.items():
                key = row_key, metric_key
                totals[key] += value
                counts[key] += 1

    interval_values = defaultdict(dict)
    metrics = {metric.key: metric for metric in provider.metrics}
    empty_stats = MetricStats()
    for (row_key, metric_key), total in totals.items():
        metric = metrics[metric_key]
        count = counts[row_key, metric_key]
        if metric.kind == "counter":
            count *= COLLECT_PERIOD_SEC
        value = total / count * metric.scale
        interval_values[row_key][metric_key] = value
        key = row_key, metric_key
        stats[key] = stats.get(key, empty_stats).with_sample(value)
    return interval_values


def metric_column(metric):
    label = f"{metric.label}({metric.unit})"
    return label, max(len(label) + 2, 12)


def render_header(provider):
    columns = [f"{'Chip':<8}{'Ports':<12}"]
    for metric in provider.metrics:
        label, width = metric_column(metric)
        columns.append(f"{label:<{width}}")
    return "".join(columns).rstrip()


def render_row(row, provider, values):
    columns = [f"{row['chip']:<8}{row['disp']:<12}"]
    for metric in provider.metrics:
        _, width = metric_column(metric)
        value = values.get(metric.key)
        if value is None:
            cell = "-" if metric.optional else "0.00"
        else:
            cell = f"{value:.2f}"
        columns.append(f"{cell:<{width}}")
    return "".join(columns).rstrip()


def print_table(rows, provider, values):
    header = render_header(provider)
    print(header)
    print("-" * len(header))
    for row in rows:
        print(render_row(row, provider, values.get(row["key"], {})))


def print_report(mode, duration, rows, provider, stats):
    print("FINAL PERFORMANCE REPORT")
    print(f"Mode: {mode}  Duration: {duration:.2f} s")
    averages = defaultdict(dict)
    maxima = defaultdict(dict)
    for (row_key, metric_key), metric_stats in stats.items():
        averages[row_key][metric_key] = metric_stats.total / metric_stats.seen
        maxima[row_key][metric_key] = metric_stats.maximum
    print("Average:")
    print_table(rows, provider, averages)
    print("Max:")
    print_table(rows, provider, maxima)


def monitor(args, provider, rows, ports):
    snapshot_queue = queue.Queue(maxsize=QUEUE_SIZE)
    stop_ev = threading.Event()
    stats = {}
    stop_signals = [signal.SIGTERM, signal.SIGINT]
    if hasattr(signal, "SIGHUP"):
        stop_signals.append(signal.SIGHUP)

    def stop_monitor(_signum, _frame):
        for signum in stop_signals:
            signal.signal(signum, signal.SIG_IGN)
        print()
        raise SystemExit(0)

    previous_handlers = {}
    start = time.monotonic()
    deadline = start + args.time
    refresh_at = min(start + args.interval, deadline)
    completed = False
    try:
        for signum in stop_signals:
            previous_handlers[signum] = signal.signal(signum, stop_monitor)
        threading.Thread(
            target=collector_thread, args=(ports, provider, snapshot_queue, stop_ev), daemon=True,
        ).start()
        while True:
            time.sleep(max(refresh_at - time.monotonic(), 0.0))
            elapsed = time.monotonic() - start
            values = collect_interval(snapshot_queue, provider, stats)
            clear_console()
            print(f"[Time: {elapsed:.1f}s / {args.time}s] [Interval: {args.interval}s]")
            print()
            print_table(rows, provider, values)
            sys.stdout.flush()
            if refresh_at >= deadline:
                completed = True
                break
            refresh_at = min(refresh_at + args.interval, deadline)
    finally:
        for signum in previous_handlers:
            signal.signal(signum, signal.SIG_IGN)
        stop_ev.set()
        if not completed:
            collect_interval(snapshot_queue, provider, stats)
        clear_console()
        print_report(args.mode, time.monotonic() - start, rows, provider, stats)
        sys.stdout.flush()
        sys.stderr.flush()
        for signum, previous in previous_handlers.items():
            signal.signal(signum, previous)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES, help="metric to monitor")
    parser.add_argument("-t", "--time", type=float, default=DEFAULT_RUNTIME_SEC, help="run time in seconds")
    parser.add_argument("-i", "--interval", type=float, default=REFRESH_INTERVAL_SEC, help="refresh interval in seconds")
    args = parser.parse_args()

    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        print("[Error] Root privileges required to read UB counters.", file=sys.stderr)
        return 1
    if not math.isfinite(args.interval) or args.interval < MIN_REFRESH_INTERVAL_SEC:
        print("Invalid Refresh Interval", file=sys.stderr)
        return 1
    if not math.isfinite(args.time) or args.time < args.interval:
        print("Invalid Runtime", file=sys.stderr)
        return 1

    output = run_command(("ubctl", "ls"))
    if not output:
        print("[Error] No UB device found", file=sys.stderr)
        return 0
    devices = parse_ctl_output(output)
    if not devices:
        print("[Error] Failed to parse UB devices", file=sys.stderr)
        return 0
    ports = select_ports(devices)
    if not ports:
        print("[Error] No available port", file=sys.stderr)
        return 0

    provider = MODES[args.mode]
    if provider.scope == "pair":
        rows = build_pairs(ports)
        if not rows:
            print("[Error] No available port", file=sys.stderr)
            return 0
        ports = [row["rep"] for row in rows]
    else:
        rows = [
            {"key": port_key(port, "port"), "chip": port["chip_id"], "disp": port["port_id"][2:]}
            for port in ports
        ]
    monitor(args, provider, rows, ports)
    return 0


if __name__ == "__main__":
    sys.exit(main())
