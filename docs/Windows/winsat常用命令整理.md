# 关于 winsat 命令

在帮助客户处理Windows服务器备份性能相关问题的时候，总是需要了解一下目标机器的数据吞吐性能，尤其是磁盘读取性能。但生产环境并往往不是很方便随意安装或使用第三方软件。于是我找到了 winsat 来帮忙。

官网相关文档：https://learn.microsoft.com/zh-cn/previous-versions/windows/it-pro/windows-server-2012-r2-and-2012/cc770542(v=ws.11)

`winsat <评估项> [参数]`，评估项有 `disk / cpu / mem / graphics / dwm / d3d / mfmedia / features / formal`。
- **结果去向**：默认写入 `C:\Windows\Performance\WinSAT\DataStore\*.xml`；加 `-v` 实时打到屏幕，加 `-xml <文件>` 另存一份。

---

## 1. 全套体检 + 查分数：`winsat formal`

一条命令跑完全套预定义评估（CPU / 内存 / 显卡 / 磁盘），结果写进 DataStore 目录

```cmd
winsat formal -restart clean
```

- `-restart clean`：清空旧评估结果并强制重测
- 加 `-v` 可看进度；跑的时候不要开其他负载，笔记本要插电，全程测试大约几分钟。

查历史分数不用再跑一遍，直接读缓存：

```powershell
Get-CimInstance Win32_WinSAT | Select-Object WinSPRLevel, CPUScore, MemoryScore, DiskScore, GraphicsScore, D3DScore, WinSATAssessmentState
```

- `WinSPRLevel` = 总分（取各项最低分），`WinSATAssessmentState` 为 `1` 才有效。
- 若 `Win32_WinSAT` 查不到，直接看 `%WINDIR%\Performance\WinSAT\DataStore` 下最新的 `*Formal.Assessment*.xml`，搜 `WinSPR` 节点。

---

## 2. 磁盘性能：`winsat disk`（最常用）

 简写命令为`winsat disk -drive d` **官方要求显式写出「顺序/随机 + 读/写」组合**；不写时也能跑出默认综合结果，但想要可复现、可对比，建议逐项跑：

```cmd
winsat disk -seq -read  -drive d -v
winsat disk -ran -read  -drive d -v
winsat disk -seq -write -drive d -v
winsat disk -ran -write -drive d -v
```

- `-drive d` **不要加冒号**（`-drive d:` 无效）；

- 常用可选参数：
  - `-count <1-50>` 迭代次数，默认 1（想稳一点用 `-count 3`）
  - `-iocount <256-5000>` IO 次数，默认 256
  - `-seqsize <65536-1048576>` 顺序 IO 块大小（字节），默认 64K
  - `-ransize <16384-1048576>` 随机 IO 块大小（字节），默认 16K
  - `-xml D:\perf\disk-d.xml` 存一份结果用于前后对比
- 示例（更接近真实负载的稳定测法）：

```cmd
winsat disk -ran -read -drive d -ransize 16384 -iocount 1000 -count 3 -v -xml D:\perf\disk-d-ranread.xml
```

⚠️ **注意**
- 写测试（`-write` / 不带方向时）会往目标盘写临时文件，**不要随手跑**（跑前要征得相关负责人同样），自己管理时在维护窗口内用。
- 默认只跑 1 轮 256 次 IO，测的是短时爆发值，SSD 还受缓存/TRIM/剩余空间影响，波动大；看趋势别只看小数位。

---

## 3. 硬件信息快照：`winsat features`

不改任何配置，一次性把系统信息（CPU 特性、内存、显卡、磁盘等）枚举出来写进 XML，适合做资产盘点、工单附件、换硬件前留基线：

```cmd
winsat features -eef -idiskinfo -xml D:\perf\features.xml
```

- `-eef` 枚举额外系统信息；`-idiskinfo` 附带物理卷/逻辑磁盘信息；`-icn` 写入计算机名；`-note "换盘前基线"` 给结果打备注。

---

## 通用参数速查

| 参数           | 作用               |
| ------------ | ---------------- |
| `-v`         | 把状态/进度/错误打到屏幕    |
| `-xml <文件>`  | 结果另存为 XML（同名覆盖）  |
| `-idiskinfo` | XML 中附物理卷与逻辑磁盘信息 |
| `-eef`       | 额外枚举系统信息         |
| `-icn`       | XML 中写入本机计算机名    |
| `-iguid`     | 生成 GUID          |
| `-note "文字"` | 给结果加备注           |

结果目录查看：

```powershell
Get-ChildItem "$env:SystemRoot\Performance\WinSAT\DataStore" | Sort-Object LastWriteTime -Descending | Select-Object -First 10 Name, LastWriteTime
```