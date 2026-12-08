# ohMyToy · 影之刃零受击反馈实验

用录制或合成的玩家生命值样本回放受击反馈。程序只向终端输出 `visual-hit` JSON 记录，不访问游戏进程、网络或硬件。

```powershell
python -B pbz_replay.py examples/combat.jsonl
python -B -m unittest -v
```

每行一个样本。采样器需要提供全程递增的 `seq`、用于标识当前角色生命周期的 `life`、整数 `hp` 和 `max_hp`，以及表示采样有效且游戏未暂停的 `active`。首次采样、序列断档、生命周期变化、暂停和最大生命变化时重新建立基线。治疗和重复样本不会触发。只比较相邻的有效样本，避免从过期或缺失的数据推断受击。

[PBZMoHUD](https://openmods.nexus/mods/moirstral/pbzmohud) 展示了社区 Mod 可读取玩家 HP。生命值下降也可能来自持续伤害或地形，同一个采样间隔内的多次命中也可能合在一起。

实验性游戏端采样器在 `mods/PBZHealthTrace`。它要求已有与游戏版本匹配的 UE4SS，并提供 [游戏线程定时器 API](https://docs.ue4ss.com/lua-api/global-functions/delayedactions.html)。在已配置的测试环境启用该 Lua Mod 后，F9 开始或停止录制，日志会显示写入 `%TEMP%` 的路径。每次录制最多十分钟，采样器只读取本地玩家生命和暂停状态。关闭游戏后，把生成的 JSONL 传给回放程序即可。

示例文件为合成输入。游戏侧采样器尚需在真实游戏进程中确认接口兼容性。
