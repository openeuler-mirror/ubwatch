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
"""Render monitoring tables and the final report."""

from collections import defaultdict


def clear_console():
    print("\033[2J\033[H", end="")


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
