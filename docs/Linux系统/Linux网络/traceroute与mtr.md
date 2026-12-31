# traceroute与mtr常用命令

> 通用形式：`traceroute [选项] 目标 [包长]`　｜　`mtr [选项] 目标[:端口]`

两者都基于同一个原理：依次把探测包的 IP TTL 设为 1、2、3…，TTL 每经一跳减 1，减到 0 时路由器丢弃该包并回送 ICMP `Time Exceeded`（超时），于是逐跳暴露路径；到达终点时由目标主机返回 `Port Unreachable` / `ECHO_REPLY` / `RST` 等结束信号。

`traceroute` 是"一次性拍快照"，看**走哪条路**；
`mtr` 把 traceroute 和 ping 合在一起，持续刷新每一跳的**丢包率与延迟波动**，看**这条路质量好不好**。
mtr 更强，但Linux默认不装；traceroute 几乎每台机器都有。

| 维度    | traceroute           | mtr                                         |
| ----- | -------------------- | ------------------------------------------- |
| 工作方式  | 默认每跳 3 个包，跑完即退出      | 持续按秒轮询每跳，实时刷新统计                             |
| 核心信息  | 路径、每跳 RTT、ICMP 不可达标记 | 路径 + 每跳 `Loss% / Avg / Best / Wrst / StDev` |
| 交互/报表 | 无交互，靠 `-q` 加探测数      | 有 curses 交互界面，也有 `-r` 报告与 `-j/--json`       |
| 典型场景  | 快速看路径、绕路、防火墙拦截点      | 间歇性丢包、抖动、链路质量取证                             |

```bash
# 安装（按发行版选一条）
sudo apt install -y traceroute                 # Debian/Ubuntu
sudo apt install -y mtr-tiny                   # 无 GTK 依赖，保留全部选项
sudo apt install -y mtr                        # 带 GTK 图形界面（桌面环境）
sudo yum install -y traceroute mtr             # RHEL/CentOS 7
sudo dnf install -y traceroute mtr             # RHEL 8+/Fedora
```

---

### traceroute 选项速查

| 选项                 | 作用                                                     |
| ------------------ | ------------------------------------------------------ |
| `-I` / `--icmp`    | 用 ICMP ECHO 探测（等价于 ping 的报文，能 ping 通通常就能 traceroute 通） |
| `-T` / `--tcp`     | 用 TCP SYN 探测，**默认端口 80**，绕过只放行特定 TCP 端口的防火墙            |
| `-U` / `--udp`     | 固定目标端口的 UDP（默认 53）；**默认方法**是 UDP 递增端口 33434+           |
| `-p 端口`            | 目标端口：UDP 为端口基数、TCP 为固定目标端口、ICMP 为起始 sequence           |
| `-n`               | 不反查主机名，只显示数字 IP（最快，避免 PTR 查询拖慢）                        |
| `-f N` / `-m N`    | 起始 TTL / 最大跳数（默认 1 / 30）                               |
| `-q N`             | 每跳发 N 个探测包（默认 3；想粗看丢包可加大）                              |
| `-N N`             | 同时发出的探测包数（默认 16）；设备限速导致乱丢 `*` 时改 `-N 1`                |
| `-w 秒`             | 等响应的最大秒数（默认 5.0）；只给单值时关闭自适应超时                          |
| `-i 接口` / `-s 源IP` | 指定出接口 / 源 IP（多网卡、VPN、策略路由必用）                           |
| `-A`               | 做 AS 路径反查，在地址后附带 AS 号                                  |
| `-4` / `-6`        | 强制 IPv4 / IPv6（`traceroute6` 等价于 `traceroute -6`）      |

### traceroute 常见用法实例

```bash
# 1. 最基础：默认 UDP（33434 起递增端口），不做 DNS 反查更快
traceroute 8.8.8.8
traceroute -n 8.8.8.8

# 2. 防火墙拦了高位 UDP 端口时，先试 ICMP，再试 TCP 80 / 443 / 业务端口
traceroute -I -n 8.8.8.8
traceroute -T -n -p 80  www.example.com
traceroute -T -n -p 443 www.example.com
traceroute -T -n -p 25  mail.example.com       # 追踪邮件服务器用 25 更贴近真实路径

# 3. 多网卡 / VPN / 多运营商出口：指定从哪条链路出去
traceroute -i eth1 -n 8.8.8.8
traceroute -s 192.168.10.5 -n 8.8.8.8          # 源 IP 必须是本机地址
traceroute -4 -n www.example.com               # 强制 IPv4，避免解析到 IPv6 结果不符
traceroute -6 -n 2001:4860:4860::8888

# 4. 控制探测节奏：设备对 ICMP 限速、出现大量 * 时
traceroute -N 1 -q 3 -w 3 -n 8.8.8.8           # 串行发，最稳
traceroute -z 0.5 -n 8.8.8.8                   # 每包间隔 0.5 秒
traceroute -f 5 -m 20 -n 8.8.8.8               # 只看第 5~20 跳

# 5. 怀疑路径 MTU / 分片问题（与 ping -M do -s 1472 联动）
traceroute -F -n 1400 8.8.8.8                  # 置 DF，观察哪跳开始不通
traceroute --mtu -n 8.8.8.8                    # 自动发现路径 MTU，以 F=NUM 标注
```

**输出读法**：

```text
$ traceroute -n 8.8.8.8
traceroute to 8.8.8.8 (8.8.8.8), 30 hops max, 60 byte packets
 1  192.168.1.1  1.234 ms  1.056 ms  0.987 ms      ← 第一跳通常是本地网关
 2  10.20.0.1    8.112 ms  7.903 ms  8.045 ms
 3  *  *  *                                        ← 该跳未回 ICMP Time Exceeded
 4  202.97.xx.xx 32.110 ms 31.887 ms 32.401 ms
 5  8.8.8.8      35.221 ms 35.109 ms 35.312 ms     ← 到达终点
```

---

### mtr 选项速查

| 选项                           | 作用                                                         |
| ---------------------------- | ---------------------------------------------------------- |
| `-r` / `--report`            | 报告模式：跑满 `-c` 轮后打印统计并退出（适合留档、重定向、脚本）                        |
| `-w` / `--report-wide`       | 宽报告：**不截断主机名**（常与 `-r -b` 一起用）                             |
| `-c N` / `--report-cycles N` | 每轮约 1 秒，共 N 轮；报告模式下决定采样时长                                  |
| `-i 秒` / `--interval 秒`      | 发送间隔，默认 1 秒；**<1 秒需 root**                                 |
| `-n` / `--no-dns`            | 只显示数字 IP，不做 DNS 反查                                         |
| `-b` / `--show-ips`          | 同时显示主机名和 IP（报告模式建议配 `-w`）                                  |
| `-o 字段` / `--order 字段`       | 自定义列与顺序，如 `-o "LSD NBAW X"`（字段见下）                          |
| `--displaymode 0/1/2`        | 0 统计表（默认）、1 无时延条形图、2 带时延条形图                                |
| `-u` / `--udp`               | 用 UDP 探测（默认 ICMP ECHO）                                     |
| `-T` / `--tcp`               | 用 TCP SYN 探测（`-s` 包长会被忽略）                                  |
| `-S` / `--sctp`              | 用 SCTP 探测                                                  |
| `-P 端口` / `--port 端口`        | TCP/UDP/SCTP 的目标端口；也可写 `目标:端口`                             |
| `-s 字节` / `--psize 字节`       | 探测包大小，**含 IP 与 ICMP 头**；负值表示随机包长                           |
| `-I 接口` / `-a 源IP`           | 指定出接口 / 绑定源地址（不影响 DNS 请求）                                  |
| `-f N` / `-m N`              | 起始 TTL（默认 1）/ 最大跳数（默认 30）                                  |
| `-z` / `--aslookup`          | 每跳显示 AS 号（等价于 `--ipinfo 0`）                                |
| `-y 字段` / `--ipinfo 字段`      | IP 归属信息：`0` AS 号、`1` 前缀、`2` 国家、`3` RIR、`4` 分配日期，可逗号组合      |
| `-e` / `--mpls`              | 显示 ICMP 扩展里的 MPLS 标签                                       |
| `-E N` / `-U N`              | 最多显示的 ECMP 路径数（默认 8）/ 最多"未知主机"数（默认 5）                      |
| `-G 秒` / `--gracetime 秒`     | 最后一轮发出后继续等待响应的秒数（默认 5）                                     |
| `-C` / `--csv`               | CSV 输出（**分隔符实际是分号 `;`**）                                   |
| `-j` / `--json`              | JSON 输出（需编译时带 Jansson 库）                                   |
| `-x` / `--xml`               | XML 输出；`-l` / `--raw` 原始格式输出，适合归档                          |
| `-Q tos` / `-M mark`         | 设置 IP TOS / socket netfilter MARK（策略路由排障）                  |
| `-F 文件` / `--filename 文件`    | 从文件读取主机列表，逐台探测（`-` 表示 stdin）                               |
| `--report-on-exit`           | 退出 curses 后把最后的报告快照打印到终端                                   |
| `--compact` / `--scale`      | 紧凑模式 / 固定条形图时延刻度（如 `--scale 5:15:25:35:45:55:101:200:400`） |

`-o` 可用字段：`L` 丢包率、`S` 已发、`D` 已丢、`R` 已收、`N` 最新 RTT、`B` 最小、`A` 平均、`W` 最大、`V` 标准差、`G` 几何平均、`J` 当前抖动、`M` 平均抖动、`X` 最大抖动、`I` 到达间隔抖动。默认列为 `LRS N BAWV`。

### mtr 常见用法实例

```bash
# 1. 交互模式实时看（最常用）：Ctrl+C 退出，按 q 也可
mtr 8.8.8.8
mtr -n 8.8.8.8                                 # 不反查 DNS，反应更快
mtr -b -z 8.8.8.8                              # 同时显示 IP 与 AS 号，看清运营商归属

# 2. 报告模式：留档 / 贴工单 / 发给运营商（约 10 秒 + 5 秒宽限）
mtr -r -c 10 -n 8.8.8.8
mtr -rw -c 20 -b 8.8.8.8 > /tmp/mtr_$(date +%F).log   # 宽报告不截断主机名，带 IP
mtr -r -c 30 -i 0.5 -n 8.8.8.8                       # 需 root，半秒一轮加密采样

# 3. 业务端口/协议路径：ICMP 被拦时按真实业务探测（最贴近实际体验）
mtr -T -P 443 -r -c 10 -n www.example.com       # TCP SYN 到 443
mtr -T -P 25  -r -c 10 -n mail.example.com      # 邮件链路
mtr -u -P 53  -r -c 10 -n 8.8.8.8               # UDP 到 53

# 4. 指定出口与地址族
mtr -I eth1 -r -c 10 -n 8.8.8.8
mtr -a 192.168.10.5 -r -c 10 -n 8.8.8.8
mtr -4 -r -c 10 -n www.example.com
mtr -6 -r -c 10 -n 2001:4860:4860::8888

# 5. 运营商/骨干排障：AS 路径、IP 归属、MPLS
mtr -r -c 10 -z -y 1,2 -n 8.8.8.8               # AS 号 + 前缀 + 国家码
mtr -e -n 8.8.8.8                               # 显示 MPLS 标签

# 6. 机器可读输出（脚本采集 / 对接监控系统）
mtr -r -c 10 -j -n 8.8.8.8 > mtr.json
mtr -r -c 10 -C -n 8.8.8.8 > mtr.csv            # 分号分隔
mtr -r -c 10 -x -n 8.8.8.8 > mtr.xml

# 7. 批量巡检多台目标
printf '8.8.8.8\n1.1.1.1\n223.5.5.5\n' | mtr -r -c 5 -n -F - | tee /tmp/mtr_batch.log
```

**报告模式输出示例**：

```text
$ mtr -r -c 10 -n 8.8.8.8
HOST: myhost                      Loss%   Snt   Last   Avg  Best  Wrst StDev
  1.|-- 192.168.1.1                 0.0%    10    1.2   1.1   0.9   1.4   0.2
  2.|-- 10.20.0.1                    0.0%    10    8.1   8.0   7.8   8.5   0.2
  3.|-- 202.97.xx.xx                 0.0%    10   31.8  32.1  31.2  33.4   0.7
  4.|-- 8.8.8.8                      0.0%    10   35.2  35.1  34.9  35.6   0.2
```

> `-c 10` 表示每跳各发 10 个探测包，默认 `-i 1` 即约 10 秒跑完；`-s` 的包长**含 IP 与 ICMP 头**，这和 `ping -s`（仅 ICMP 数据部分）口径不同，别直接照搬 `ping -s 1472`。


### 结果解读

1. **先看终点，再逐跳往回看**：若终点 `Loss% = 0%` 且延迟稳定，中间跳再难看也基本不是链路故障。
2. **中间跳丢包 ≠ 真的丢包**：路由器对 ICMP/Time Exceeded 普遍做**限速或低优先级调度**（man page 的 BUGS 明确提示）。判据是**后续跳是否继续丢包**：第 3 跳 20% 而第 4、5 跳 0%，多半是第 3 跳在限 ICMP，业务流量没丢；从第 3 跳起一直丢到终点，问题才大概率在第 3→4 跳这段。
3. **同一跳反复出现多个 IP**：ECMP 等价多路径负载分担，正常现象；用 `mtr -E` 控制展示的路径条数。
4. **看延迟的"增量"而非绝对值**：跨运营商 30→80 ms 是正常互联时延；某一跳突然比前一跳高出几十上百毫秒且后续持续，才是拥塞或绕路的信号；同时看 `StDev` / `Jitter` 判断抖动。
5. **按真实业务协议复现**：ICMP 通但业务慢/断时，用 `mtr -T -P <业务端口>` 或 `traceroute -T -p <端口>`，绕开"ICMP 放行、TCP 被策略限制"的假象。
6. **与前面的笔记联动**：`ping` 定"通不通/丢多少" → `traceroute`/`mtr` 定"哪一段出问题" → `tcpdump -nn icmp` 验证本机是否真的收到 `time exceeded` / `port unreachable`（判断是中间设备静默还是本机侧过滤）。

### 没装 mtr 时：用 traceroute 顶替的实战套路

服务器不便装包时，用 `traceroute` 也能覆盖大部分 mtr 场景：

```bash
# 1. 每跳加探测数：用 * 的比例粗估丢包（-q 10 相当于每跳 10 次采样）
traceroute -n -q 10 -w 2 8.8.8.8

# 2. 定时刷新看路径是否漂移、某跳是否间歇性超时
watch -n 5 'traceroute -n -q 3 -w 2 8.8.8.8'

# 3. 定点统计"第 N 跳"的超时率（连续 20 次只取第 3 跳）
for i in $(seq 1 20); do
  traceroute -n -f 3 -m 3 -q 1 -w 2 8.8.8.8 | awk '$1==3 {print $0}'
done | tee /tmp/hop3.log
grep -c '\*' /tmp/hop3.log                     # 统计该跳超时次数

# 4. 串行慢发，避开限速导致的假丢包
traceroute -N 1 -q 5 -z 0.3 -n 8.8.8.8

```

## 九、常见坑与 Windows 对照

- **全是 `*`，但业务正常**：路径上防火墙只放行 TCP/业务端口，丢弃 ICMP 或高位 UDP；换 `-I` 或 `-T -p <端口>` 试。
- **卡在首行不动**：DNS 反查慢，先加 `-n` 或直接写 IP。
- **末尾几跳出现重复 IP / 莫名多出一跳**：并发 `-N 16` 造成响应乱序或设备限速；用 `-N 1` 复测确认，别误判成环路。
- **`-s` 口径不同**：`mtr -s` 和 `traceroute` 的包长都含 IP 头，`ping -s` 只算 ICMP 数据部分；MTU 排查时别混用。
- **mtr 权限**：依赖 `mtr-packet` 的 raw socket，报权限错误时加 `sudo`，或检查该二进制的 setuid 位；`-i <1` 也需 root。
- **traceroute 实现差异**：本文基于 Linux iputils；GNU inetutils 的 `-I` 等选项支持有限，macOS/BSD 的 `-m/-w/-p` 语义与 Linux 有差别，跨主机写脚本前先 `man traceroute` 确认。

| 需求 | Linux (iputils / mtr) | Windows |
| --- | --- | --- |
| 基础追踪 | `traceroute -n <目标>` / `mtr <目标>` | `tracert <目标>` |
| 不解析主机名 | `-n` | `tracert -d <目标>` |
| 最大跳数 | `-m 20` | `tracert -h 20 <目标>` |
| 单次超时 | `traceroute -w 2`（mtr 无单包超时项，靠 `-i` 间隔 / `-G` 宽限） | `tracert -w 2000`（毫秒） |
| 指定协议端口 | `traceroute -T -p 443` / `mtr -T -P 443` | 无对应项，用 `Test-NetConnection -Port 443` |
| 持续质量统计 | `mtr -r -c 30 <目标>` | 无内置等效，需第三方工具 |
