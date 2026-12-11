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
import math
import os
import sys

from . import command_runner
from .devices import build_pairs, parse_ctl_output, port_key, select_ports
from .monitor import monitor
from .providers import MODES


REFRESH_INTERVAL_SEC = 3.0
DEFAULT_RUNTIME_SEC = 180.0
MIN_REFRESH_INTERVAL_SEC = 2.0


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

    output = command_runner.run_command(("ubctl", "ls"))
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
