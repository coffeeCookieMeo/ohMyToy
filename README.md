# ohMyToy · 游戏与 DG-LAB 设备联动

项目面向 DG-LAB 系列设备。默认桌面版提供《影之刃零》的掉血预览，所有联动都在进程内模拟。开发和回放无需硬件、手机 App、蓝牙或网络服务。新增游戏、规则或设备前请先看[架构与接入边界](ARCHITECTURE.md)。

## 游戏采集

UE4SS 适配器在游戏线程只读采样本地玩家的生命值和暂停状态，写入按游戏区分的 JSONL 文件。Python 回放工具从本地文件读取样本，在终端输出 `visual-hit` JSON。采样与离线回放都不依赖画面识别、网络或设备。

目前提供《影之刃零》适配器。新增游戏请参考[适配器开发说明](adapters/README.md)。这里只通用了采样和掉血判定，游戏的对象路径、属性名和 UE4SS 版本兼容性仍需逐个验证。

## Windows 桌面版

从源码运行桌面版需要带 Tk 的 Windows x64 Python 3.13。在仓库根目录执行以下命令。

```powershell
py -3.13 -B pbz_desktop.py
```

也可按文末步骤生成单文件 `PBZ-Link.exe`，运行打包版无需安装 Python。点击“回放示例”可检查一次 150 点掉血和一次内存接收。实时预览需要本机已安装并启用下文的 UE4SS 和采样 Mod，桌面版不会修改游戏文件。

点击“启动游戏”通过 Steam 打开游戏，或直接切回正在运行的游戏。进入存档后按 **F9** 开始采样，再按一次停止。采样期间优先显示游戏数据。连续两秒没有新数据时，窗口保留最后的血量和计数，下一份录制会自动重置。关闭窗口只退出预览。

“暂停模拟”期间仍显示掉血和统计，恢复时不会补发暂停期间的通知。“查看日志”可查看 `%LOCALAPPDATA%\ohMyToy\PBZ\events.log`。其中 `mock.ack` 携带 `mode=memory` 时表示内存模拟器已接收，不能据此判断设备状态。

郊狼配对已移到独立的 [pbz_pairing.py](pbz_pairing.py)，依赖单列在 [requirements-hardware.txt](requirements-hardware.txt)。此工具只用于可选的连接诊断，不接收游戏事件，也不随默认桌面版打包。原有配对过程可能执行归零操作。

## 回放一次实战掉血

```powershell
python -B pbz_replay.py examples/pbz-hit.jsonl
```

在 Steam Build 26936481 和 UE4SS 4.0.0 上，实战录制的第 109 到 110 次采样期间，生命值从 3039 降到 2889。上面的示例保留了原始记录最后 4 行，预期只输出一条记录。另一个示例 `examples/combat.jsonl` 是合成数据。

```json
{"type": "visual-hit", "seq": 110, "damage": 150, "hp": 2889}
```

## 在游戏里录制和预览

1. 在游戏关闭时，把仓库已生成的 `mods/PBZHealthTrace` 复制到已配置的 `ue4ss/Mods/` 中，在 `Mods/mods.txt` 里启用 `PBZHealthTrace : 1`。本次测试的加载器位于游戏目录下的 `platform/steam/ue4ss`。需要支持[游戏线程定时器](https://docs.ue4ss.com/lua-api/global-functions/delayedactions.html)的 UE4SS。
2. 在仓库根目录执行 `python -B pbz_replay.py --live`。看到等待提示后，进入游戏按 **F9** 开始。预览仅跟踪启动后新建的录制文件，已有文件请用回放命令读取。
3. 再按 **F9** 停止录制。预览进程会继续等待下一次录制，按 **Ctrl+C** 退出预览。录制与预览独立运行。
4. 在 `UE4SS.log` 中搜索 `[PBZHealthTrace]` 查看文件路径和采样状态。文件名使用 UTC 时间。每次录制以 100 毫秒为目标间隔，最多尝试采样 6000 次，实际时长随游戏帧率而变化。

回放最近一份录制可在停止录制后运行

```powershell
$trace = Get-ChildItem -Path $env:TEMP -Filter 'pbz-health-*.jsonl' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
python -B pbz_replay.py $trace.FullName
```

## 判定规则与限制

每行一个样本。采样器需要提供全程递增的 `seq`、用于标识当前角色生命周期的 `life`、整数 `hp` 和 `max_hp`，以及表示采样有效且游戏未暂停的 `active`。首次采样、序列断档、生命周期变化、暂停和最大生命变化时重新建立基线。治疗和重复样本不会触发。只比较相邻的有效样本，避免从过期或缺失的数据推断受击。

玩家属性的查找方式参考了 [PBZMoHUD 的 Stats.lua](https://github.com/moirstral/PBZMoHUD/blob/main/Scripts/Stats.lua)。生命值下降也可能来自持续伤害或地形，同一个采样间隔内的多次命中也可能合在一起。没有扣血的格挡不会触发反馈。

## 本地测试

```powershell
py -3.13 -B build_mod.py pbz --check
py -3.13 -B -S -m unittest discover -v
npx --yes --package=fengari-node-cli fengari tests/health_trace.lua
npx --yes --package=fengari-node-cli fengari tests/adapter.lua
```

## 打包 Windows 桌面版

生成文件位于 `dist/PBZ-Link.exe`。打包仅需要构建依赖。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -B build_windows.py
```

## 第三方代码

`manaka_devices/` 的连接模块改编自 [Manaka × DG-LAB Control Center](https://github.com/coffeeCookieMeo/manaka-dglab-control-center/tree/b3cebff62fd64b7a6ba497d317dccf3e248e05ff/python/manaka_devices)，版权归 1zhiguo 所有。相关代码和包含这些模块的构建产物须遵守[原项目非商业许可](manaka_devices/LICENSE.md)。仓库不包含游戏本体或 UE4SS 加载器。
