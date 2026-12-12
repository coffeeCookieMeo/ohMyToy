# ohMyToy · 影之刃零受击反馈实验

PBZHealthTrace 在游戏里只读采样本地玩家的生命值和暂停状态。Python 程序从本地文件读取样本，在终端输出 `visual-hit` JSON 作为模拟反馈。全程不连接控制器或网络。

## 回放一次实战掉血

```powershell
python -B pbz_replay.py examples/pbz-hit.jsonl
```

在 Steam Build 26936481 和 UE4SS 4.0.0 上，实战录制的第 109 到 110 次采样期间，生命值从 3039 降到 2889。上面的示例保留了原始记录最后 4 行，预期只输出一条记录。另一个示例 `examples/combat.jsonl` 是合成数据。

```json
{"type": "visual-hit", "seq": 110, "damage": 150, "hp": 2889}
```

## 在游戏里录制和预览

1. 在游戏关闭时，把 `mods/PBZHealthTrace` 复制到已配置的 `ue4ss/Mods/` 中，在 `Mods/mods.txt` 里启用 `PBZHealthTrace : 1`。本次测试的加载器位于游戏目录下的 `platform/steam/ue4ss`。需要支持[游戏线程定时器](https://docs.ue4ss.com/lua-api/global-functions/delayedactions.html)的 UE4SS。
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
python -B -m unittest -v
npx --yes --package=fengari-node-cli fengari tests/health_trace.lua
```
