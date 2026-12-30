# tcpdump 常用命令

> 通用形式：`tcpdump [选项] [过滤表达式]`
> 选项放前面、过滤表达式放后面；Linux 下抓包一般需要 root / sudo。

## 一、最常用选项

| 选项 | 作用 |
| --- | --- |
| `-i 接口` | 指定网卡；`-i any` 抓所有网卡 |
| `-nn` | 不解析主机名和端口名，最快也最常用 |
| `-v` / `-vv` | 显示 TTL、包长、TCP 标志等；配合 `-w` 时每秒报告抓包数 |
| `-c N` | 抓满 N 个包自动退出 |
| `-w 文件` | 保存为 pcap 文件，不再逐行打印 |
| `-r 文件` | 读取 pcap 离线分析 |
| `-s 字节` | 只抓每个包前 N 字节，长时间抓包控体积用（见第五节） |

`-n` 只禁止地址解析，`-nn` 连端口名（如 5060 → sip）也不解析，日常直接用 `-nn`。

## 二、按主机 / 网段 / 端口过滤

```bash
# 主机与方向
tcpdump -i eth0 -nn host 192.168.1.10          # 与该主机相关的所有收发包
tcpdump -i eth0 -nn src host 192.168.1.10      # 只看源 IP 是它（出方向）
tcpdump -i eth0 -nn dst host 192.168.1.10      # 只看目标 IP 是它（进方向）
tcpdump -i eth0 -nn net 192.168.1.0/24         # 整个网段

# 端口与协议
tcpdump -i eth0 -nn udp port 5060              # UDP 5060：常见 SIP 信令
tcpdump -i eth0 -nn tcp port 5060              # TCP 5060：SIP over TCP
tcpdump -i eth0 -nn udp portrange 10000-20000  # UDP 端口段：RTP 媒体流常用
tcpdump -i eth0 -nn tcp portrange 28002-28009  # TCP 端口段（本环境业务端口）
tcpdump -i eth0 -nn icmp                       # ping 等 ICMP 报文
```

## 三、组合条件

用 `and` / `or` / `not` 连接；带括号的表达式要加单引号，避免被 shell 解释。

```bash
tcpdump -i eth0 -nn 'net 192.168.1.0/24 and icmp'
tcpdump -i eth0 -nn 'udp port 5060 or udp portrange 10000-20000'
tcpdump -i eth0 -nn 'host 192.168.1.10 and tcp port 28002'
tcpdump -i eth0 -nn 'not port 22'              # 排除 SSH 本身的抓包流量
```

## 四、存盘与回放

```bash
# 先用 -c 抓少量包验证过滤条件，确认无误再长时间抓
tcpdump -i eth0 -nn -vv -c 100 -w /tmp/capture.pcap 'host 192.168.1.10 and tcp port 28002'

# 对已存文件二次筛选，不用重新抓包
tcpdump -nn -r /tmp/capture.pcap 'tcp port 28002'
```

`-w` 保存的是原始 pcap，可直接用 Wireshark 打开；此时屏幕不再逐行打印包内容，加 `-v` 可看每秒抓包数，确认确实在抓。

## 五、场景：长时间抓包文件过大，只抓每个包前几十字节

**问题**： tcpdump 默认 `-s 262144`（完整抓包，老版本为 65535）。长时间挂机抓包，几小时就可能产生数 GB 文件；而排查连通性、超时、重传、端口通信时，真正需要的往往只是**时间戳、源目 IP、端口、TCP 标志位、序列号、窗口**这些头部信息，载荷完全用不上。

**做法**：用 `-s <snaplen>`（快照长度）限定每个包只保留前 N 字节，后面的载荷直接丢弃：

```bash
# 仅保留头部，适合长时间抓连接/重传/端口流量
tcpdump -i eth0 -nn -s 64 -w /tmp/traffic.pcap
# 带 TCP 选项（MSS/时间戳/SACK）或 IPv6 时留余量，更稳妥
tcpdump -i eth0 -nn -s 96 -w /tmp/traffic.pcap
```

**snaplen 怎么选**（以太网 14 + IPv4 20 + TCP 20 = 54 字节）：

- `-s 64`：二层头 + IPv4 头 + TCP/UDP 头（IP、端口、标志位、序列号）→ 连通性、重传、流量统计
- `-s 96`：上述 + 常见 TCP 选项，兼顾 IPv6（14 + 40 + 20 = 74）→ 通用推荐，长时间挂抓
- `-s 512` / `-s 0`：部分或全部载荷；`-s 0` 表示恢复默认 262144 完整抓包 → 需要看 SIP/HTTP/DNS 内容、应用层报错

例如要分析 SIP 注册/呼叫的详细报文内容，就不能裁太短：

```bash
tcpdump -i eth0 -nn -s 0 -w /tmp/sip.pcap 'udp port 5060 or udp portrange 10000-20000'
```

**注意**：

- 被截断的包在 tcpdump 输出里带 `[|tcp]` 之类标记，在 Wireshark 里显示 `Packet size limited during capture`；包长字段仍是原始长度，但**看不到载荷，也无法重组 TCP 流**。要看应用层内容时别裁太短。
- 体积不会严格按 `64/1500` 等比缩小（pcap 每包另有 16 字节文件头，小包本身也不足 64 字节），但通常能省下绝大部分磁盘空间。
- 若仍需长时间抓且要兜底防爆盘，配合文件轮转限制总量：

```bash
# 每 100 MB 切一个文件，最多保留 10 个（约 1 GB），循环覆盖最旧的
tcpdump -i eth0 -nn -s 96 -C 100 -W 10 -w /tmp/traffic.pcap
# Linux 下可再加 -z gzip，自动压缩轮转后的文件
```

`-C` 默认单位是 100 万字节（也支持 `100M` 这类带后缀写法），`-W` 需与 `-C` 配合使用。
