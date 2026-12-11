# ubwatch

English | [简体中文](./README_cn.md)

ubwatch monitors traffic on hosts equipped with UnifiedBus (UB) hardware. It
uses `ubctl` to read device counters and reports UB memory (MEM) read and write
bandwidth, MEM packet rates, and Unified Remote Memory Access (URMA) TP and CTP
packet rates.

## Prerequisites

Open a terminal on the UB host you want to monitor. A terminal is the window
where you enter commands. Copy one command at a time, paste it into the terminal,
and press Enter. Commands starting with `sudo` require administrator privileges.
If prompted, enter your account password and press Enter. The terminal may show
no characters while you type.

### Check the UB environment and tools

The target host needs UB hardware, a compatible driver, and support for `ubctl`
on its Linux system. Check the operating system and architecture to select the
appropriate `ubctl` installation method, and confirm that Python and Git are
installed.

```sh
cat /etc/os-release
uname -m
python3 --version
git --version
```

Find the Linux distribution name in the `/etc/os-release` output and follow
the corresponding `ubctl` installation instructions below.
ubwatch requires Python 3.8 or later. Use Git to download the source.
If Python or Git is missing on openEuler, run `sudo dnf install python3 git`.

### Install ubctl on openEuler

Run this command when your enabled software repositories provide `ubctl`.
openEuler builds the `ubctl` package for `aarch64`; run `dnf info ubctl`
to see whether your repositories provide it and which version is available.

```sh
sudo dnf install ubctl
```

If your system provides the `yum` compatibility command, you can also run
`sudo yum install ubctl`.

### Install ubctl on other Linux distributions

Use a `ubctl` build from your OS or hardware supplier that matches your kernel
and UnifiedBus driver. Project and version information is available in the
[official ubctl source repository](https://gitcode.com/openeuler/ubctl).

### Check that the device is available

After installation, run the command below. It should list devices and ports,
with at least one port you want to monitor showing link status `up`. If the
command is missing or the output lists no usable ports, ask your administrator
to check the installation, driver, and links.

```sh
sudo ubctl ls
```

## Run from Source

1. Download the ubwatch source. When the command succeeds, a folder named
   `ubwatch` appears in your current directory.

   ```sh
   git clone https://gitcode.com/openeuler/ubwatch.git
   ```

2. Enter the folder and view the help. The help lists all four query modes and
   the available options.

   ```sh
   cd ubwatch
   python3 ubwatch.py --help
   ```

3. Run a MEM bandwidth query. The table refreshes about every 2 seconds, and
   a summary appears when the query ends after 10 seconds.

   ```sh
   sudo python3 ubwatch.py mem_bw -t 10 -i 2
   ```

You can also view the help through the module entry point from the same folder.

```sh
python3 -m ubwatch --help
```

## Query Modes and Options

Select one query mode per run. `TX` means transmit, `RX` means receive, and
`pkt/s` means packets per second.

| Mode | Measurement | Output scope | Unit |
| --- | --- | --- | --- |
| `mem_bw` | MEM read and write bandwidth | Per port pair | MB/s |
| `mem_pkt` | MEM packet transmit and receive rates | Per port | pkt/s |
| `urma_tp` | URMA TP packet transmit and receive rates | Per port | pkt/s |
| `urma_ctp` | URMA CTP packet transmit and receive rates | Per port | pkt/s |

| Option | Meaning | Default |
| --- | --- | --- |
| `-t`, `--time` | Total run time in seconds | 180 |
| `-i`, `--interval` | Table refresh interval in seconds | 3 |

The refresh interval must be at least 2 seconds. The run time must be at least
as long as the refresh interval.

## Examples

Run the query you need from the `ubwatch` folder. The first line shows elapsed
time, configured run time, and refresh interval. In the table, `Chip` identifies
the chip and `Ports` identifies the port or port pair. The numbers below are
illustrative. Your results depend on the device and traffic.

### MEM read and write bandwidth

`Wr` is write bandwidth and `Rd` is read bandwidth. `4&5` identifies a port pair.

```sh
sudo python3 ubwatch.py mem_bw -t 10 -i 2
```

```text
[Time: 2.0s / 10.0s] [Interval: 2.0s]

Chip    Ports       Wr(MB/s)    Rd(MB/s)
----------------------------------------
1       4&5         1.00        0.50
```

### MEM packet rates

```sh
sudo python3 ubwatch.py mem_pkt -t 10 -i 2
```

```text
[Time: 2.0s / 10.0s] [Interval: 2.0s]

Chip    Ports       Pkt TX(pkt/s)  Pkt RX(pkt/s)
------------------------------------------------
1       4           300.00         150.00
```

### URMA TP packet rates

```sh
sudo python3 ubwatch.py urma_tp -t 10 -i 2
```

```text
[Time: 2.0s / 10.0s] [Interval: 2.0s]

Chip    Ports       TP TX(pkt/s)  TP RX(pkt/s)
----------------------------------------------
1       4           200.00        100.00
```

### URMA CTP packet rates

```sh
sudo python3 ubwatch.py urma_ctp -t 10 -i 2
```

```text
[Time: 2.0s / 10.0s] [Interval: 2.0s]

Chip    Ports       CTP TX(pkt/s)  CTP RX(pkt/s)
------------------------------------------------
1       4           100.00         50.00
```

At the end of the run, the tool reports the average (`Average`) and maximum
(`Max`) of valid refresh results. To stop early and see the summary, press
`Ctrl+C` in the terminal where the tool is running.

## Offline Tests

Run the tests from the source folder that contains `ubwatch.py`. The tests use
simulated `ubctl` output and cover port selection and pairing, all four queries,
summary statistics, and help output. They require no UB hardware or administrator
privileges.

```sh
python3 -m unittest discover -s tests -v
```

## Project Layout

| Path | Purpose |
| --- | --- |
| `ubwatch.py` | Compatibility entry point for running from source |
| `ubwatch/` | Python package with the CLI, device discovery, collection, statistics, and output |
| `tests/` | Offline unit tests |
| `pyproject.toml` | Python build configuration and the installed `ubwatch` entry point |
| `MANIFEST.in` | Files to include in the source distribution |

## License

ubwatch is licensed under the Mulan Permissive Software License, Version 2
(MulanPSL-2.0). See [LICENSE](LICENSE).
