# 给另一款 UE 游戏添加生命值适配器

本页介绍可选的 UE 生命值采集方式。游戏事件由各游戏自行定义，组合和映射方式见[框架适配层](../ARCHITECTURE.md)。[影之刃零的 Python 适配器](pbz.py)演示如何将采集结果转成游戏事件。

生命值采集需要游戏提供一个 Lua 函数。框架在游戏线程调用它，按游戏标识区分日志，并在 Python 端比较相邻样本。整个流程不需要读取屏幕。

| 文件 | 负责的工作 |
| --- | --- |
| [pbz.lua](pbz.lua) | 选取《影之刃零》角色，指定血量属性 |
| [ue.lua](../telemetry/ue.lua) | 查找本地玩家、读取暂停状态、解包反射属性、遍历 GAS 属性集 |
| [recorder.lua](../telemetry/recorder.lua) | F9 开关、采样、异常隔离、角色生命周期、JSONL 输出 |
| [health.py](../telemetry/health.py) | 校验样本、追踪文件增量、识别掉血 |

## 编写适配器

在 `adapters/` 新建 `mygame.lua`。游戏标识以小写英文字母开头，后面可使用小写字母、数字和下划线，总长最多 32 个字符。下面是一个假设普通角色属性为 `CurrentHP` 和 `MaxHP` 的例子。

```lua
return function(ue)
    local pawn, active = ue.localPawn()
    if not pawn then return nil, active end
    return pawn:GetAddress(), pawn.CurrentHP, pawn.MaxHP, active
end
```

- 成功时依次返回角色标识、当前生命、最大生命和布尔值 `active`。暂停时返回 `false`。角色标识应在同一生命期内稳定，可用非零数字或非空字符串。公共层只将它用于比较，日志里只写 `mygame-1` 等序号。
- 读档、对象失效或尚未准备好时，返回 `nil, "waiting for player"` 等简短状态。读取失败会消耗一次采样序号并清除基线。恢复后从第一条有效样本重新计算。
- 当前生命必须处于零和上限之间，上限为正且小于十亿。录制器会取最接近的整数，每次录制最多尝试 6,000 次。
- 使用 Gameplay Ability System 的项目可参考 [PBZ 适配器](pbz.lua) 调用 `ue.gasHealth`。组件挂在其他对象上，或角色使用自定义生命系统时，可以单独实现查找。不要在两次采样间保留原生对象引用。
- [离线虚拟适配器](../tests/fixtures/training.lua) 演示了自定义角色的查找方式。它仅用于测试，没有对应的实机游戏。

## 构建和验证

从仓库根目录运行以下命令，将 `mygame` 换成自己的文件名，不含扩展名。

```powershell
python -B build_mod.py mygame
python -B build_mod.py mygame --check
python -B pbz_replay.py --live --game mygame
```

构建会写入仓库内的 `mods/MYGAMEHealthTrace/Scripts/main.lua`。该文件包含公共 Lua 代码和指定游戏的适配器，可独立部署。修改源文件后重新生成，不要直接改生成物。构建命令不会写入游戏安装目录。实际游戏还需要自行匹配 UE4SS 加载器和配置。

启用对应 Mod 后，在游戏内按 F9 开始或结束录制。实时命令只跟踪启动后新建的 `%TEMP%/mygame-health-*.jsonl`。也可使用 `python -B pbz_replay.py <文件路径>` 回放已有记录。默认命令及现有桌面端仍使用 `pbz`。其他 Python 程序可用 `TraceMonitor(directory, "mygame")`，从 `telemetry.health` 导入，调用 `poll()` 获得新增的 `(sample, event)` 列表。

新适配器至少验证静止、掉血、治疗、暂停、重生和读档。采样读取的是净血量变化，无法凭它单独区分敌人攻击与环境伤害。
