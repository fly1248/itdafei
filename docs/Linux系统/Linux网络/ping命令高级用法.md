# ping 命令高级用法

我们的ping命令可能是使用频率最高的网络诊断命令(没有之一)，我注意到ping命令其实除了最常见的直接ping某个地址之外，还有一些比较实用的高级用法。但由于命令写法比较复杂，使用频次不够，时间长了容易忘记，所有有必要整理为笔记。

> 通用形式：`ping [选项] 目标`
> Linux 下由 iputils 提供，本文以 Linux iputils 为主；macOS/BSD 与 Windows 的选项有差异，文末附 Windows 对照。
> ping 用 ICMP ECHO_REQUEST/ECHO_REPLY 工作，是**只读探测**，但 `-f`、`-l`、毫秒级高频会给网络带来负载，生产链路慎用。

## 一、常用高级选项速查

| 选项          | 作用                                                                                    |
| ----------- | ------------------------------------------------------------------------------------- |
| `-c N`      | 发满 N 个探测包后停止                                                                          |
| `-w 秒`      | 总时长上限，到点就退出（比 `-c` 更适合"跑满一天"）                                                         |
| `-W 秒`      | 单次等待应答的超时（支持小数，如 `-W 0.5`；`0` 表示无限等）                                                  |
| `-i 秒`      | 发送间隔，默认 1 秒；毫秒级高频需 root（新版本阈值 2 ms，老版本 0.2 s）                                         |
| `-D`        | 每行前打印 Unix 时间戳（秒.微秒），长时间挂机必加                                                          |
| `-O`        | 发出下一包前报告尚未收到应答的序号（`no answer yet for icmp_seq=N`）                                     |
| `-n`        | 只显示数字 IP，不做 DNS 反查（避免长日志被 PTR 查询拖慢或干扰）                                                |
| `-q`        | 静默模式，只在开始和结束打印汇总行                                                                     |
| `-U`        | 打印完整用户态到用户态时延；默认打印的是内核层往返时延                                                           |
| `-j`        | JSON 格式输出（新版 iputils 支持，实验性，方便脚本解析）                                                   |
| `-s 字节`     | ICMP 数据部分大小，默认 56（加 8 字节 ICMP 头 = 64 字节 ICMP 报文，再加 20 字节 IP 头 = 84 字节 IP 包、98 字节以太网帧） |
| `-I 接口或IP`  | 指定源接口、源 IP 或 VRF，用于多网卡/多线路/VPN 选路                                                     |
| `-t TTL`    | 设置 IP TTL，可探测经过的跳数或验证 TTL 是否被中间设备篡改                                                   |
| `-4` / `-6` | 强制 IPv4 / IPv6                                                                        |
| `-a`        | 收到应答时响铃                                                                               |

> 中途想看当前统计又不想中断：`kill -QUIT <ping的PID>`，ping 会打印一次当前统计后继续运行（见 man ping）。

---

## 二、后台长 ping 一天（诊断全天拥塞）

```bash
nohup ping -n -O -i 1 -w 86400 8.8.8.8 | awk '{print strftime("%F %T"), $0; fflush()}' > /tmp/ping_test.log 2>&1 &
echo $! > /tmp/ping_test.pid

# 日志输出参考：
2026-10-30 09:21:13 64 bytes from 8.8.8.8: icmp_seq=1 ttl=118 time=12.3 ms
```

- `-w 86400`：按**时长**跑满 24 小时；`-c 86400` 是按**发包数**，默认 1 秒间隔时恰好约一天，但一旦改了 `-i` 就不再对应一天，长时挂机优先用 `-w`。
- `-n`：不做 DNS 反查；`-D`：每行带 Unix 时间戳，便于和业务日志对齐；`-O`：丢包时当场标出序号，不用等结束汇总。
- `echo $! > /tmp/ping_test.pid`：`$!` 是 shell 特殊变量，保存**最近一个后台进程的 PID**；写入 pid 文件后，即使 SSH 已断开，也能用下面的命令查存活、出中途统计或终止。`$!` 必须紧跟 `&` 那条命令读取，否则会被后续其他后台进程覆盖。
- 确认还在跑、实时看日志、按需收尾：

```bash
ps -p $(cat /tmp/ping_test.pid) -o pid,etime,cmd
tail -f /tmp/ping_test.log
kill -QUIT $(cat /tmp/ping_test.pid)   # 输出当前统计，不终止
kill $(cat /tmp/ping_test.pid)         # 提前结束（结束时也会打印汇总）
```

快速统计（不依赖额外工具）：

```bash
# 总体：应答数、平均/最大 RTT、超过 50 ms 的次数
awk '
/bytes from/ { for(i=1;i<=NF;i++) if($i ~ /^time=/) {split($i,a,"="); r=a[2]+0;
  n++; s+=r; if(r>m)m=r; if(r>50)sp++; break} }
END { printf "应答 %d | 平均 %.2f ms | 最大 %.2f ms | >50ms %d 次\n", n, (n?s/n:0), m, sp }
' /tmp/ping_test.log

# 只看最终汇总行
grep -E "packets transmitted|round-trip" /tmp/ping_test.log

# 按小时聚合（需要 gawk，Ubuntu 默认 mawk 需先装 gawk）
gawk '
/bytes from/ { for(i=1;i<=NF;i++) if($i ~ /^time=/) {split($i,a,"="); r=a[2]+0; break}
  h=strftime("%Y-%m-%d %H", int($1)); n[h]++; s[h]+=r; if(r>m[h])m[h]=r }
END { for(h in n) printf "%s  包数=%d  平均=%.2f ms  最大=%.2f ms\n", h, n[h], s[h]/n[h], m[h] }
' /tmp/ping_test.log | sort
```

---

## 三、次数、时长、频率与输出控制

```bash
ping -c 10 8.8.8.8                 # 发 10 个包结束，最常用
ping -w 30 8.8.8.8                 # 跑 30 秒，不管发了多少包
ping -c 100 -w 30 8.8.8.8          # 两者同时用：以先到者为准，脚本里可防卡死
ping -W 0.5 -c 10 8.8.8.8          # 单次等待 0.5 秒即视为丢包，快速探测
ping -i 0.2 -c 50 8.8.8.8          # 每 0.2 秒一次（5 pps），普通用户可用
sudo ping -i 0.01 -c 200 8.8.8.8   # 100 pps 高频采样，需 root
ping -A 8.8.8.8                    # 自适应：网络中最多留一个未应答包，RTT 变化大时自动加速
ping -q -c 100 8.8.8.8             # 只输出两行统计，适合脚本和简报
ping -D -O -U -n -i 1 -w 3600 8.8.8.8  # 排障型长 ping 的黄金组合
```

`-w` 与 `-c` 同时指定时，`ping` 会等到 `deadline` 到期、**或** `-c` 指定数量的应答全部收到才退出；因此全天探测用 `-w` 语义更清晰。

---

## 四、指定源地址、网卡与路径

多网卡、VPN、策略路由、多运营商线路场景下，不指定源接口很容易"测的不是那条链路"：

```bash
ping -I eth1 8.8.8.8               # 从 eth1 发出，验证备份/管理网出口
ping -I 192.168.10.5 8.8.8.8       # 指定源 IP（该 IP 必须在本机）
ping -B -I 192.168.10.5 8.8.8.8    # 锁定源 IP，禁止中途按路由改源
ping -r -I eth0 192.168.1.1        # 绕过路由表直达同网段主机（无默认路由时排障）
ping -4 www.example.com            # 强制 IPv4，避免解析到 IPv6 后结果不符
ping -6 2001:4860:4860::8888       # IPv6；链路本地地址要带接口：ping fe80::1%eth0
ping -t 4 8.8.8.8                  # TTL=4，观察前几跳是否放行 ICMP
```

---

## 五、MTU / PMTU 黑洞排查（最经典的高级用法）

**症状**：小包能通，大包不通；网页能开但 HTTPS 登录卡死、VPN/备份传输停在握手阶段——常见于中间链路 MTU 偏小且 ICMP "需要分片"报文被防火墙丢弃，导致 PMTU 发现失败。

**做法**：置 DF 位（禁止分片）逐步加大包长，找出能通的最大尺寸：

```bash
# 标准以太网 MTU 1500 的理论上限：1500 - 20(IP头) - 8(ICMP头) = 1472
ping -M do -s 1472 -c 3 8.8.8.8

# 不通则二分缩小，例如 1400 / 1350 ...
ping -M do -s 1372 -c 3 8.8.8.8
# 若 1372 通而 1400 不通，实际路径 MTU ≈ 1372 + 28 = 1400

# IPv6：1500 - 40(IPv6头) - 8(ICMPv6头) = 1452
ping -6 -M do -s 1452 -c 3 2001:4860:4860::8888
```

- `-M do` 置 DF 并按内核 PMTU 缓存检查；若怀疑缓存有误可用 `-M probe`（旧版为 `-M protect`）绕过缓存直接探测。
- `-M dont` 允许分片，可用来对比"允许分片能通、禁止分片不通"，确认问题确实出在分片上。
- 定位到路径 MTU 后，在业务侧调 TCP MSS（如 `MSS = PMTU - 40`）或调整隧道接口 MTU。

---

## 六、脚本巡检与退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 至少收到一个应答（**有丢包也可能是 0**） |
| `1` | 完全无应答；或同时指定 `-c`/`-w` 时，deadline 前未收满 `-c` 个应答 |
| `2` | 参数错误、权限不足等其他错误 |

```bash
# 批量巡检：退出码只看"通不通"，丢包率要从汇总行解析
for host in 10.0.0.1 10.0.0.2 10.0.0.5; do
  out=$(ping -n -q -c 5 -W 1 "$host" 2>&1)
  if [ $? -eq 0 ]; then
    echo "$host : $(echo "$out" | grep 'packet loss')"
  else
    echo "$host : UNREACHABLE"
  fi
done
```

脚本里务必给 `-c` 和 `-W`（或 `-w`），否则防火墙静默丢包时会一直挂住；网络监控请优先用专门的探测工具（smokeping、Prometheus blackbox_exporter、Zabbix ICMP item），而不是长期脚本循环调 ping。

---

## 附：Windows 对照与常见坑

| 需求        | Linux (iputils)           | Windows              |
| --------- | ------------------------- | -------------------- |
| 持续 ping   | `ping -w 86400` / 不加 `-c` | `ping -t`（Ctrl+C 停止） |
| 指定次数      | `ping -c 10`              | `ping -n 10`         |
| 包大小       | `ping -s 1472 -M do`      | `ping -l 1472 -f`    |
| 指定源 IP    | `ping -I <IP>`            | `ping -S <IP>`       |
| TTL       | `ping -t 4`               | `ping -i 4`          |
| 单次超时      | `ping -W 1`（秒）            | `ping -w 1000`（毫秒）   |
| 禁止 DNS 反查 | `ping -n`                 | 默认即不反查；`-a` 才反查      |

其他容易踩的坑：

- **只显示 `PING ...` 卡住不动**：多为 DNS 解析慢，先加 `-n` 或直接用 IP。
- **全部超时但业务正常**：目标主机或中间防火墙禁了 ICMP（云安全组、Windows 防火墙的"文件和打印机共享(回显请求)"规则）；改用 `nc -zv` / `Test-NetConnection` 测具体端口。
- **`-W` 不是总超时**：单次应答等待用 `-W`，总时长用 `-w`，别写反。
- **权限不足**：`-f`、`-l > 3`、毫秒级 `-i` 需要 root 或 `CAP_NET_RAW`；Docker 容器默认常无此能力，需 `--cap-add=NET_RAW`。
