# ubwatch

[English](./README.md) | 简体中文

ubwatch 用于监测配备灵衢（UnifiedBus，UB）硬件的主机流量。它通过 `ubctl`
读取设备计数器，提供 UB memory（MEM）读写带宽、MEM 报文速率，以及
Unified Remote Memory Access（URMA）的 TP 和 CTP 报文速率。

## 前置准备

在要监控的 UB 主机上打开终端。终端是输入命令的窗口。下面的命令一次复制一行，
每次粘贴后按回车执行。以 `sudo` 开头的命令需要管理员权限。如果提示输入密码，
输入当前用户的密码后按回车，输入的字符可能不会显示在屏幕上。

### 确认 UB 环境和工具

目标主机需要配有 UB 硬件和配套驱动，并能在当前 Linux 系统上运行 `ubctl`。
查看系统名称和架构，以便选择对应的 `ubctl` 安装方式，同时确认 Python 和 Git 已安装。

```sh
cat /etc/os-release
uname -m
python3 --version
git --version
```

从 `/etc/os-release` 的输出中找到目标主机的 Linux 发行版名称，再按下面对应的
步骤安装 `ubctl`。ubwatch 需要 Python 3.8 或更高版本，Git 用来下载源码。
如果 openEuler 缺少 Python 或 Git，可以执行 `sudo dnf install python3 git`。

### 在 openEuler 安装 ubctl

当已启用的软件源提供 `ubctl` 时，运行下面的命令。openEuler 为 `aarch64`
构建了 `ubctl` 包，可用 `dnf info ubctl` 确认软件源是否提供以及具体版本。

```sh
sudo dnf install ubctl
```

如果系统提供 `yum` 兼容命令，也可以用 `sudo yum install ubctl` 安装。

### 在其他 Linux 发行版安装 ubctl

使用系统或硬件供应方提供的、与当前内核和 UnifiedBus 驱动匹配的 `ubctl`。
可以在 [ubctl 官方源码仓](https://gitcode.com/openeuler/ubctl) 查看项目和版本信息。

### 检查设备是否可用

安装完成后运行下面的命令。输出应列出设备和端口，至少有一个要监控的端口的链路状态为
`up`。如果命令找不到，或输出中没有可用端口，请先让管理员检查安装、驱动和链路。

```sh
sudo ubctl ls
```

## 从源码运行

1. 下载 ubwatch 源码。执行成功后，当前目录中会出现一个 `ubwatch` 文件夹。

   ```sh
   git clone https://gitcode.com/openeuler/ubwatch.git
   ```

2. 进入该文件夹并查看帮助。帮助会列出四种查询模式和可用参数。

   ```sh
   cd ubwatch
   python3 ubwatch.py --help
   ```

3. 运行一次 MEM 带宽查询。表格约每 2 秒刷新一次，10 秒后结束并输出汇总。

   ```sh
   sudo python3 ubwatch.py mem_bw -t 10 -i 2
   ```

也可以在同一个目录用模块入口查看帮助。

```sh
python3 -m ubwatch --help
```

## 查询模式与参数

每次运行选择一种查询模式。`TX` 表示发送，`RX` 表示接收，
`pkt/s` 表示每秒报文数。

| 模式 | 指标 | 显示范围 | 单位 |
| --- | --- | --- | --- |
| `mem_bw` | MEM 读写带宽 | 按端口对 | MB/s |
| `mem_pkt` | MEM 报文发送和接收速率 | 按端口 | pkt/s |
| `urma_tp` | URMA TP 报文发送和接收速率 | 按端口 | pkt/s |
| `urma_ctp` | URMA CTP 报文发送和接收速率 | 按端口 | pkt/s |

| 参数 | 含义 | 默认值 |
| --- | --- | --- |
| `-t`、`--time` | 总运行时间，单位为秒 | 180 |
| `-i`、`--interval` | 表格刷新间隔，单位为秒 | 3 |

刷新间隔至少为 2 秒，运行时间必须大于或等于刷新间隔。

## 运行示例

从 `ubwatch` 文件夹执行所需的查询命令。输出首行显示已运行时间、设定的运行时间
和刷新间隔。表格中 `Chip` 是芯片编号，`Ports` 是端口或端口对。
以下数值用于演示输出格式，实际结果取决于设备和流量。

### MEM 读写带宽

`Wr` 表示写带宽，`Rd` 表示读带宽。示例中的 `4&5` 是一对端口。

```sh
sudo python3 ubwatch.py mem_bw -t 10 -i 2
```

```text
[Time: 2.0s / 10.0s] [Interval: 2.0s]

Chip    Ports       Wr(MB/s)    Rd(MB/s)
----------------------------------------
1       4&5         1.00        0.50
```

### MEM 报文速率

```sh
sudo python3 ubwatch.py mem_pkt -t 10 -i 2
```

```text
[Time: 2.0s / 10.0s] [Interval: 2.0s]

Chip    Ports       Pkt TX(pkt/s)  Pkt RX(pkt/s)
------------------------------------------------
1       4           300.00         150.00
```

### URMA TP 报文速率

```sh
sudo python3 ubwatch.py urma_tp -t 10 -i 2
```

```text
[Time: 2.0s / 10.0s] [Interval: 2.0s]

Chip    Ports       TP TX(pkt/s)  TP RX(pkt/s)
----------------------------------------------
1       4           200.00        100.00
```

### URMA CTP 报文速率

```sh
sudo python3 ubwatch.py urma_ctp -t 10 -i 2
```

```text
[Time: 2.0s / 10.0s] [Interval: 2.0s]

Chip    Ports       CTP TX(pkt/s)  CTP RX(pkt/s)
------------------------------------------------
1       4           100.00         50.00
```

运行结束后，工具会输出有效刷新结果的平均值（`Average`）和最大值（`Max`）。
如果想提前停止，在运行工具的终端按 `Ctrl+C`，也会输出汇总。

## 离线测试

在包含 `ubwatch.py` 的源码目录运行测试。测试使用模拟的 `ubctl` 输出，
覆盖端口筛选和配对、四种查询、统计汇总及帮助输出，无需 UB 硬件或管理员权限。

```sh
python3 -m unittest discover -s tests -v
```

## 目录结构

| 路径 | 用途 |
| --- | --- |
| `ubwatch.py` | 从源码运行的兼容入口 |
| `ubwatch/` | Python 包，包含命令行、设备发现、采集、统计和输出 |
| `tests/` | 离线单元测试 |
| `pyproject.toml` | Python 构建配置和安装后的 `ubwatch` 入口 |
| `MANIFEST.in` | 源码归档需要包含的文件 |

## 许可证

ubwatch 采用木兰宽松许可证，第 2 版（MulanPSL-2.0）。详见 [LICENSE](LICENSE)。
