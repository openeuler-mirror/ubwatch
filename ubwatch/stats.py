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
"""Aggregate counter snapshots into interval and run statistics."""

from collections import defaultdict
from dataclasses import dataclass
import queue


@dataclass(frozen=True)
class MetricStats:
    total: float = 0.0
    seen: int = 0
    maximum: float = 0.0

    def with_sample(self, value):
        maximum = max(self.maximum, value) if self.seen else value
        return MetricStats(self.total + value, self.seen + 1, maximum)


def collect_interval(snapshot_queue, provider, stats, sample_period_sec):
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
            count *= sample_period_sec
        value = total / count * metric.scale
        interval_values[row_key][metric_key] = value
        key = row_key, metric_key
        stats[key] = stats.get(key, empty_stats).with_sample(value)
    return interval_values
