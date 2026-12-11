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
"""Collect counter snapshots from the selected ports."""

from concurrent.futures import ThreadPoolExecutor
import queue
import time

from . import command_runner
from .devices import port_key


COLLECT_PERIOD_SEC = 1.0


def sample_port(port, provider, stop_ev):
    if stop_ev.is_set():
        return None
    command = provider.build_command(port)
    if not command:
        return None
    values = provider.parse(command_runner.run_command(command) or "")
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
