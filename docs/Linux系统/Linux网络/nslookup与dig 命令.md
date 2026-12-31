# nslookup 与 dig 命令速查

> 通用形式：`nslookup [-选项] 域名 [DNS服务器]`　｜　`dig [@DNS服务器] 域名 [记录类型] [+查询选项]`
>
> 两者默认都读 `/etc/resolv.conf` 里的 nameserver，默认查 A 记录。
> `nslookup` 几乎所有系统都自带，`dig` 功能更强、输出更清晰，但常需安装：
>
> ```bash
> sudo apt install -y dnsutils    # Debian / Ubuntu（新版本包名 bind9-dnsutils）
> sudo dnf install -y bind-utils  # RHEL / CentOS / Fedora
> ```
>
> **速选**：只想知道「解析成什么」→ `nslookup` 够用；要看 TTL、标志位、权威/递归链路、写脚本 → 用 `dig`。

## 一、nslookup

### 1. 基本正向查询（默认 A 记录）

```bash
nslookup example.com
```

输出分两段：上面是本机使用的 DNS（`Server` / `Address`），下面是答案；看到 `Non-authoritative answer` 表示来自缓存或递归服务器，属正常现象。

### 2. 指定 DNS 服务器查询（排查「本地解析异常，公网是否正常」）

```bash
nslookup example.com 8.8.8.8          # 对比公共 DNS 与 /etc/resolv.conf 的结果
nslookup example.com 192.168.1.1      # 直接问内网 DNS / 自建 DNS
```

DNS 服务器也可写主机名；未指定端口时走 UDP/TCP 53。

### 3. 查询指定记录类型

```bash
nslookup -type=MX  example.com        # 邮件交换记录（也支持 -q=MX、-querytype=MX）
nslookup -type=NS  example.com        # 权威名称服务器
nslookup -type=TXT example.com        # TXT：SPF / 域名验证串
nslookup -type=AAAA example.com       # IPv6 地址
```

常用类型：`A / AAAA / CNAME / MX / NS / PTR / SOA / TXT / SRV`。

### 4. 反向解析（IP → 域名，PTR 记录）

```bash
nslookup 8.8.8.8                      # 省略类型时自动按 PTR 查
nslookup -type=PTR 8.8.8.8
```

IPv6 反查同样直接给地址即可，nslookup 会自动构造 `ip6.arpa` 名称。

### 5. 交互模式（连续查多个域名 / 切换服务器）

```bash
nslookup
> server 8.8.8.8                      # 切换 DNS 服务器
> set type=MX                         # 切换查询类型
> example.com
> set type=A
> www.example.com
> exit
```

排查内网 DNS 时，可在交互模式里连续试多个域名和服务器，省去重复敲选项。

### 6. 调试模式（看查询报文、标志位与 TTL）

```bash
nslookup -debug example.com           # 打印发出的查询报文和应答头（含 TTL、authoritative 标志）
nslookup -d2 example.com              # 更详细，含完整应答报文
```

适合确认「到底问了哪台服务器、有没有带递归标志、TTL 剩多少」。

### 7. 强制走 TCP / 指定非标准端口

```bash
nslookup -vc -type=TXT example.com    # -vc（virtual circuit）强制 TCP，排查 UDP 截断或 53/TCP 放通
nslookup -port=5353 example.com 127.0.0.1   # 测试监听在非标准端口的 DNS
```

> `nslookup` 已被 ISC 标记为废弃工具，功能与输出可读性都不如 `dig`，但胜在「到处都有」。

## 二、dig

### 1. 基本查询与输出判读

```bash
dig example.com
```

重点看四处：`status: NOERROR`（`NXDOMAIN`=域名不存在、`SERVFAIL`=服务器解析失败）；`flags` 中的 `aa`（权威应答）/ `tc`（响应被 UDP 截断）；`ANSWER SECTION` 里的 TTL 与结果；末尾 `Query time` 和 `SERVER`（实际回答的服务器）。

### 2. 只要结果（脚本 / 快速取 IP）

```bash
dig +short example.com                # 仅输出答案，如一行行 IP
dig +short example.com MX             # 只要 MX 记录
dig +noall +answer example.com        # 稍完整：保留 TTL 和记录类型，去掉版本/注释/统计
```

### 3. 查询指定记录类型

```bash
dig example.com AAAA                  # IPv6
dig example.com MX                    # 邮件交换
dig example.com TXT                   # SPF / 验证记录
dig example.com NS                    # 权威 NS
dig example.com SOA                   # SOA 序列号、主从同步参数
dig example.com CNAME                 # 别名
```

类型可放域名前或后；也可用 `-t MX` 写法。注意 `ANY` 现已常被服务器限制或拒绝，排查时按具体类型查更可靠。

### 4. 指定查询的 DNS 服务器

```bash
dig @8.8.8.8 example.com              # 对比公共 DNS
dig @192.168.1.1 example.com          # 指定内网 DNS
dig @a.iana-servers.net example.com +norecurse   # 直接问权威服务器，应答带 aa 标志
```

`@` 后跟服务器 IP 或可解析的主机名；不写则依次使用 `/etc/resolv.conf` 中的服务器。

### 5. 反向解析（PTR）

```bash
dig -x 8.8.8.8 +short                 # 输出 dns.google.
dig -x 192.168.1.10                   # 查内网 IP 的 PTR，验证反查区域配置
```

### 6. 从根服务器追踪完整解析链路

```bash
dig +trace example.com
```

依次展示根 → 顶级域 → 权威服务器的委派（`NS` 与 glue 记录），用来定位「卡在哪一层、委派是否写错、是否被劫持」。需要放通到外部根 DNS 的 UDP/53；`+trace` 会自动关闭递归并打开 `+dnssec`。

### 7. 协议与权威一致性排障

```bash
dig +tcp example.com TXT              # 强制 TCP：验证 53/TCP 是否放通、大响应/TC 截断场景
dig example.com +nssearch             # 列出该区所有权威 NS 各自返回的 SOA，检查序列号是否一致
```

默认情况下，dig 在 UDP 响应带 `TC=1`（截断）时会自动改用 TCP 重试；加 `+tcp` 可强制验证 TCP 通道本身。`+nssearch` 常用于主从 DNS 同步异常排查。

---

**常见状态速记**：`NOERROR` 正常（但 `ANSWER` 为空说明无对应记录）｜`NXDOMAIN` 域名不存在｜`SERVFAIL` 递归服务器解析失败（上游超时、DNSSEC 校验失败等）｜`REFUSED` 服务器拒绝查询（ACL / 未授权）。
