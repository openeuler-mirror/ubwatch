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
"""Exercise query selection, sampling, statistics, and display without UB hardware."""

from contextlib import redirect_stdout
import io
import queue
import threading
import unittest
from unittest.mock import patch

from ubwatch import command_runner
from ubwatch.cli import main
from ubwatch.collector import COLLECT_PERIOD_SEC, sample_port
from ubwatch.devices import build_pairs, parse_ctl_output, select_ports
from ubwatch.display import print_report
from ubwatch.providers import MODES
from ubwatch.stats import collect_interval


DEVICE_LIST = """ubctl_id: 0
chip_id: 1
die_id: 0
port_id: 0x4
link_status: up
port_id: 0x5
link_status: up
port_id: 0x6
link_status: down
"""


class MonitoringTests(unittest.TestCase):
    def test_devices_and_pairs(self):
        ports = select_ports(parse_ctl_output(DEVICE_LIST))
        self.assertEqual([port["port_id"] for port in ports], ["0x4", "0x5"])
        self.assertEqual([pair["disp"] for pair in build_pairs(ports)], ["4&5"])
        self.assertEqual(build_pairs(ports[1:]), [])

    def test_query_modes(self):
        ports = select_ports(parse_ctl_output(DEVICE_LIST))
        common = ("-d", "0", "-c", "1")
        fixtures = {
            "mem_bw": (
                "wr_traffic: 16384\nrd_traffic: 8192",
                ("ubctl", "-m", "ba", "-p", "0x4", "-f", "mar_perf") + common + ("-t", "500"),
                {"wr": 1.0, "rd": 0.5},
            ),
            "mem_pkt": ("ub_mem_pkt_cnt", 300.0, 150.0),
            "urma_tp": ("ub_umoc_ntph_cnt", 200.0, 100.0),
            "urma_ctp": ("ub_umoc_ctph_cnt", 100.0, 50.0),
        }
        self.assertEqual(set(MODES), set(fixtures))
        for mode, fixture in fixtures.items():
            with self.subTest(mode=mode):
                if mode == "mem_bw":
                    output, command, expected = fixture
                else:
                    field, tx, rx = fixture
                    output = f"{field}(TX): {int(tx):#x}\n{field}(RX): {int(rx)}"
                    command = ("ubctl", "-m", "nl", "-p", "0x4", "-f", "pkt_stats") + common
                    expected = {"tx": tx, "rx": rx}
                provider = MODES[mode]
                with patch.object(command_runner, "run_command", return_value=output) as run:
                    key, values = sample_port(ports[0], provider, threading.Event())
                run.assert_called_once_with(command)
                snapshots = queue.Queue()
                snapshots.put({key: values})
                actual = collect_interval(snapshots, provider, {}, COLLECT_PERIOD_SEC)
                self.assertEqual(actual[key], expected)

    def test_report_uses_valid_intervals(self):
        port = select_ports(parse_ctl_output(DEVICE_LIST))[0]
        provider = MODES["mem_bw"]
        row = build_pairs([port])[0]
        key = row["key"]
        snapshots = queue.Queue()
        stats = {}
        for value in (16384, None, 32768):
            sample = {} if value is None else {"wr": value}
            snapshots.put({key: sample})
            collect_interval(snapshots, provider, stats, COLLECT_PERIOD_SEC)
        with redirect_stdout(io.StringIO()) as output:
            print_report("mem_bw", 6.0, [row], provider, stats)
        report = output.getvalue()
        average, maximum = report.split("Max:")
        self.assertIn("1.50", average)
        self.assertIn("2.00", maximum)
        self.assertIn("0.00", maximum)

    def test_help_does_not_run_ubctl(self):
        with patch("sys.argv", ["ubwatch.py", "--help"]), \
                patch.object(command_runner, "run_command") as run, \
                redirect_stdout(io.StringIO()) as output, self.assertRaises(SystemExit) as exit_info:
            main()
        self.assertEqual(exit_info.exception.code, 0)
        self.assertIn("{mem_bw,mem_pkt,urma_tp,urma_ctp}", output.getvalue())
        run.assert_not_called()
