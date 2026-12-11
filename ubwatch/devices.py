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
"""Parse UnifiedBus devices and select ports or port pairs."""

from collections import defaultdict
import re


DEVICE_FIELDS = {
    "ubctl_id": re.compile(r"\d+\b"),
    "chip_id": re.compile(r"\d+\b"),
    "die_id": re.compile(r"\d+\b"),
    "port_id": re.compile(r"0x[0-9a-fA-F]+\b"),
    "link_status": re.compile(r"\w+"),
}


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
