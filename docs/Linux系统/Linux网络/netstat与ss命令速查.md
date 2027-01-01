# Linux netstat 与 ss 速查

Linux 下定位网络端口使用情况和相关进程少不了使用 netstat 命令和 ss 命令。在备份故障的排错实践中这两个命令使用的频率也相当高。所以有必要整理一些相关的命令。

> 定位：**netstat**（net-tools，老系统/习惯用法）与 **ss**（iproute2，现代替代，更快，信息更多）。
> 两者大部分场景一一对应，新系统优先用 `ss`。
> 提示：`-p` 显示进程需要 **root/sudo**，否则 PID/程序名列为空。

---

## 一、netstat 最常用

### 1. 查看本机监听端口及所属进程（第一高频）
```bash
netstat -tulnp
```
`-t` TCP、`-u` UDP、`-l` 仅监听、`-n` 不解析域名、`-p` 显示进程。
排查"谁占了端口"的入口命令。

### 2. 按端口号定位占用者
```bash
netstat -tulnp | grep :8080
```
输出含 `LISTEN 12345/java` 即可顺藤摸瓜。等价：`ss -ltnp 'sport = :8080'`。

### 3. 查看所有连接（含已建立/等待状态）
```bash
netstat -antp
```
`-a` 全部、`-t` TCP、`-n` 数字地址、`-p` 进程。UDP 用 `-anup`。

### 4. TCP 状态分布统计（查 TIME_WAIT 堆积）
```bash
netstat -ant | grep '^tcp' | awk '{print $6}' | sort | uniq -c | sort -rn
```
快速看 ESTABLISHED / TIME_WAIT / CLOSE_WAIT 各有多少，CLOSE_WAIT 偏多往往是对端没关连接、本端程序没 close。

### 5. 路由表
```bash
netstat -rn
```
`-r` 路由、`-n` 不解析。等价于 `ip route`。

### 6. 网卡接口收发统计
```bash
netstat -i
netstat -ie    # 带错误/丢包细节，类似 ifconfig
```
看 RX/TX 包数、RX-ERR、RX-DRP、TX-ERR，判断网卡层面丢包。

### 7. 协议栈统计（重传、丢包、校验错误）
```bash
netstat -s | grep -iE 'retrans|drop|error'
```
Tcp 段的 `retransmitted segments`、`segments retransmited`、`checksum errors` 是网络质量核心指标。

---

## 二、ss 最常用

### 1. 查看监听端口及进程（替代 netstat -tulnp）
```bash
ss -tulnp
```

### 2. 查看已建立的 TCP 连接及进程
```bash
ss -tnp
```
只看已建立：`ss -tn state established`；带进程加 `-p`。

### 3. 连接状态汇总（一条命令替代 netstat 管道统计）
```bash
ss -s
```
输出 Total sockets 及 TCP(estab/closed/orphaned/timewait) 摘要，排查连接数暴涨首选。

### 4. 按状态筛选连接
```bash
ss -tn state established
ss -tan state time-wait | wc -l    # 统计 TIME_WAIT 数量
ss -tan state close-wait
```
常用状态名：`established`、`syn-sent`、`time-wait`、`close-wait`、`listen`。

### 5. 按地址 / 端口过滤
```bash
ss -tnp 'dport = :443'              # 目标端口 443
ss -tnp 'sport = :22'               # 源端口 22
ss -tn dst 10.0.0.5                 # 目标地址
ss -tn src 10.0.0.5                 # 源地址
ss -ltnp 'sport = :8080'            # 谁在监听 8080
```
过滤表达式用单引号包住，避免 `=` 和空格被 shell 吃掉。多条件用括号：`ss -tnp '( dport = :80 or sport = :80 )'`。

### 6. 查看连接内部 TCP 指标（RTT / cwnd / 重传）
```bash
ss -tni
```
在普通列后追加 rtt、cwnd、retrans、snd/rcv 等字段，用来判断单条连接慢在哪。

### 7. 只过滤 IPv4 / IPv6，或强杀连接
```bash
ss -4tlnp          # 只看 IPv4
ss -6tlnp          # 只看 IPv6
sudo ss -K dst 10.0.0.5 dport = :80   # 强制关闭匹配的连接（慎用）
```
`-4/-6` 适合双栈主机定位；`-K`（kill）需要 root，属排查/应急手段。

---

## 三、参数速记

| 参数 | 含义 | 参数 | 含义 |
|---|---|---|---|
| `-t` | TCP | `-u` | UDP |
| `-l` | 仅监听 | `-a` | 全部（监听+已连接） |
| `-n` | 数字形式，不解析域名/服务名 | `-p` | 显示进程 PID/程序名 |
| `-r` | 路由表 | `-i` | 接口统计 |
| `-s` | 协议/连接统计 | `-4 / -6` | 仅 IPv4 / IPv6 |
| `-e` | 扩展信息（inode 等） | `-o` | 计时器信息 |
| `-K`（ss） | 强杀连接 | `-c`（netstat） | 持续刷新输出 |

## 四、netstat → ss 对照

| 目的 | netstat | ss |
|---|---|---|
| 监听端口 + 进程 | `netstat -tulnp` | `ss -tulnp` |
| 所有连接 | `netstat -anp` | `ss -anp` |
| 状态统计 | `netstat -ant \| awk '{print $6}' \| sort \| uniq -c` | `ss -s` |
| 按状态看连接 | `netstat -ant \| grep ESTABLISHED` | `ss -tn state established` |
| 路由表 | `netstat -rn` | `ip route` |
| 接口统计 | `netstat -i` | `ip -s link` |
| 协议统计 | `netstat -s` | `ss -s`（偏连接）/ `nstat` |

## 五、备忘

- 新系统（RHEL 8+/Ubuntu 20+）默认可能没装 `netstat`，装 `net-tools` 才有；`ss` 随 `iproute2` 自带。
- 高并发下 `netstat` 逐条读 `/proc/net/*`，会卡；用 `ss` 更稳。
- `-p` 看不到进程名：确认是否 `sudo`，以及进程是否在别的 netns（容器）里。
