
排查Windows平台上故障时，总免不了要查Windows日志。有时候临场查看日志可能情急之下忽略一些重要信息。将手工将日志导出也是有些麻烦，有命令能一次性导出能省不少时间。

Windows 事件日志（EVTX）一个文件只能对应一个日志通道，原生命令无法把多个通道合并成单个 `.evtx`。标准做法是：**只筛选有事件的日志 → 逐个导出为 `.evtx` → 用一个 ZIP 打包成日志包**。

以管理员身份打开 PowerShell，粘贴下面一行即可。中间文件留在 `%TEMP%`，最终 ZIP 输出到当前用户桌面。

```powershell
$d=Join-Path $env:TEMP "evtx_$(Get-Date -f yyyyMMdd_HHmmss)";New-Item $d -ItemType Directory -Force|Out-Null;Get-WinEvent -ListLog * -EA SilentlyContinue|? RecordCount -gt 0|%{$n=$_.LogName;$f=Join-Path $d (($n -replace '[\\/:*?"<>|]','_').Trim()+'.evtx');wevtutil epl $n $f /ow:true 2>$null};$z=Join-Path ([Environment]::GetFolderPath('Desktop')) ((Split-Path $d -Leaf)+'.zip');Compress-Archive "$d\*.evtx" $z -Force;"completed: $z"
```

运行结束后打印 `completed: C:\Users\<用户名>\Desktop\evtx_20261220_101025.zip` 这样的完整路径。

## 逐块解释

### 1. 准备临时目录

```powershell
$d=Join-Path $env:TEMP "evtx_$(Get-Date -f yyyyMMdd_HHmmss)"
```

- `$env:TEMP`：临时目录，本机为 `C:\Users\frank\AppData\Local\Temp`。
- `Get-Date -f yyyyMMdd_HHmmss`：生成时间戳（`-f` 是 `-Format` 的简写），例如 `20261220_101025`。
- `Join-Path`：拼接成完整路径并赋给 `$d`，作为导出文件的暂存目录。

### 2. 创建目录

```powershell
New-Item $d -ItemType Directory -Force|Out-Null
```

创建 `$d` 文件夹；`-Force` 表示已存在也不报错；`|Out-Null` 隐藏目录列表输出。

### 3. 筛选有事件的日志并逐个导出

```powershell
Get-WinEvent -ListLog * -EA SilentlyContinue|? RecordCount -gt 0|%{...}
```

- `Get-WinEvent -ListLog *`：枚举全部事件日志通道（含“应用程序和服务日志”下的 Analytic / Debug 等）。本机共 1129 个通道，多数为空。
- `-EA SilentlyContinue`：跳过无权访问的通道。
- `?` 是 `Where-Object`，`RecordCount -gt 0` 只保留至少有 1 条事件的日志。
- `%` 是 `ForEach-Object`，对每个日志执行三步：

```powershell
$n=$_.LogName
```
取出当前日志通道名。

```powershell
$f=Join-Path $d (($n -replace '[\\/:*?"<>|]','_').Trim()+'.evtx')
```
把日志名中的 `/ \ : * ? " < > |` 等非法文件名字符替换成 `_`，去掉首尾空格，追加 `.evtx`，拼到 `$d` 下。例如 `Microsoft-Windows-.../Operational` → `Microsoft-Windows-..._Operational.evtx`。

```powershell
wevtutil epl $n $f /ow:true 2>$null
```
调用系统自带 `wevtutil epl` 导出该通道；`/ow:true` 表示目标文件已存在时直接覆盖；`2>$null` 静默错误输出。

### 4. 指定 ZIP 输出路径（桌面）

```powershell
$z=Join-Path ([Environment]::GetFolderPath('Desktop')) ((Split-Path $d -Leaf)+'.zip')
```

- `[Environment]::GetFolderPath('Desktop')`：取真实桌面路径（本机为 `C:\Users\frank\Desktop`），即使桌面被 OneDrive 重定向也能正确解析。
- `Split-Path $d -Leaf`：取出第 1 步的时间戳目录名，加上 `.zip` 作为压缩包文件名。
- 这一步是相对初版唯一需要改动的地方：初版为 `$z="$d.zip"`，所以 ZIP 会跟着暂存在 `%TEMP%` 下。

### 5. 打包并打印路径

```powershell
Compress-Archive "$d\*.evtx" $z -Force;"completed: $z"
```

把暂存目录下所有 `.evtx` 压缩为一个 ZIP；`-Force` 覆盖同名压缩包；最后打印结果路径。
