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
"""Define the ubctl queries and parse counters for each mode."""

from dataclasses import dataclass
import re


SAMPLE_INTERVAL_MS = 500
BYTES_PER_COUNT = 64
BYTES_PER_MB = 1048576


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
