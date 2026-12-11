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
"""Schedule collection and refreshes, and handle shutdown."""

import queue
import signal
import sys
import threading
import time

from .collector import COLLECT_PERIOD_SEC, collector_thread
from .display import clear_console, print_report, print_table
from .stats import collect_interval


QUEUE_SIZE = 100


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
            values = collect_interval(
                snapshot_queue, provider, stats, COLLECT_PERIOD_SEC,
            )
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
            collect_interval(snapshot_queue, provider, stats, COLLECT_PERIOD_SEC)
        clear_console()
        print_report(args.mode, time.monotonic() - start, rows, provider, stats)
        sys.stdout.flush()
        sys.stderr.flush()
        for signum, previous in previous_handlers.items():
            signal.signal(signum, previous)
