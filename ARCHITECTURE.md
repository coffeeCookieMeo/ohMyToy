# ohMyToy 的模块边界

**每个游戏自己定义事件。框架提供组合、映射和分发能力。** 游戏事件可以是任意 Python 类，无需继承基类、实现统一字段或登记到全局枚举。每条绑定指定一个已注册的框架事件，只有匹配成功后才创建 `FrameworkEvent`。

## 从游戏事件到框架事件

1. 游戏负责定义“发生了什么”。[影之刃零适配器](adapters/pbz.py)复用[生命值采集](telemetry/health.py)，检测到净掉血时产生 `HealthDrop`，降到零时额外产生 `HealthDepleted`。归零不足以确认死亡。其他游戏可完全跳过生命值采集。
2. 游戏在 `Binding` 中选择输入类型、组合方式、窗口和目标，并用 `project` 把匹配结果转换成目标所需的数据。空绑定列表会保留游戏记录和统计，关闭联动。
3. [EventAdapter](ohmytoy/events.py)按每条绑定分别匹配。输出包含目标名称、游戏标识、来源、触发序号和映射后的数据。多个绑定可以独立触发多个目标。装配时检查目标是否注册。
4. 应用提供框架事件处理器。当前桌面端注册了 [feedback.preview](ohmytoy/feedback.py)，它只接受整数诊断字段，通过 [PreviewOutput](ohmytoy/ports.py) 的 `offer_preview` 方法提交预览。接口没有连接、扫描、配对或设备选择操作。

## 硬件边界

| 入口 | 数据流 | 运行依赖 |
| --- | --- | --- |
| [默认桌面](pbz_desktop.py) | 游戏适配器 → 组合规则 → 框架事件 → [MemoryPreview](ohmytoy/simulation.py) | Python 标准库和 Tk |
| [无界面模拟](test_simulation.py) | 同一套事件处理器 → 内存接收和断言 | Python 标准库 |
| [可选配对工具](pbz_pairing.py) | 用户选择 → [连接适配器](ohmytoy/devices/coyote.py) → 设备协议 | 独立的硬件依赖，未订阅游戏事件 |

模拟器同步接收通知，只保留累计次数和最新一条通知。暂停后直接拒收，恢复时没有待补发队列。游戏统计与接收计数分开，事件匹配成功不代表通知已接收。模拟器不启动线程、不监听端口、不枚举网卡或蓝牙。预览程序和配对工具各自运行，使用独立日志目录。

[pbz_link.py](pbz_link.py) 保留旧脚本的 `Link.hit` 和本机协议模拟能力，属于可选的设备兼容路径。默认应用和框架不导入该模块。[构建脚本](build_windows.py)显式排除设备适配器、通信驱动和配对依赖。

## 示例：音游的两个事件共同触发预览

下面的虚拟游戏自己定义漏按和连击结束。框架只需知道目标 `feedback.preview`。示例用列表接收消息，便于在无设备环境检查结果。

```python
from dataclasses import dataclass
from ohmytoy.events import Binding, EventAdapter
from ohmytoy.feedback import PREVIEW

@dataclass(frozen=True)
class Miss:
    lane: str

@dataclass(frozen=True)
class StreakEnded:
    notes: int

received = []
rule = Binding(PREVIEW, (Miss, StreakEnded), mode="all", within=2,
               project=lambda miss, streak: {"notes": streak.notes})
adapter = EventAdapter("rhythm", "demo", (rule,), {PREVIEW: received.append})
adapter.feed(10, Miss("left"))
assert not received
adapter.feed(12, StreakEnded(40))
assert len(received) == 1 and received[0].data == {"notes": 40}
```

## 组合语义

| 模式 | 触发条件 | 传给 `project` 的对象 |
| --- | --- | --- |
| `any` | 任一指定类型发生，每次发生独立触发 | 当前事件 |
| `all`（默认） | 指定类型全部发生，顺序不限 | 每种类型最新的一次，按声明顺序传入 |
| `sequence` | 按指定顺序连续匹配，允许重复类型，忽略不在规则中的类型 | 匹配的整段序列 |

- 每个游戏、录制和来源使用独立实例。调用 `feed(seq, *events)` 时将同一批事件按发生顺序一次提交。重复和倒序批次被忽略。匹配按 Python 类的精确身份判断，不按类名匹配。
- `within` 是首末事件序号差的上限，包含边界。默认值 0 表示必须在同一批。单位由游戏定义，影之刃零使用采样序号，不能把它当作毫秒。
- 命中后清空该规则已匹配的输入。切换录制或来源时新建实例，暂停、断档、生命期变化时由游戏调用 `reset()`。规则依赖的事件对象应保持不可变。
- 桌面版保留每次掉血预览一次的默认行为。可在 `PBZSession` 注入不同绑定和对应处理器。参见[掉血组合测试](test_session.py)与[音游组合测试](test_events.py)。

## 扩展时改哪里

| 需求 | 修改位置 | 验证重点 |
| --- | --- | --- |
| 新游戏或玩法 | 在游戏适配器定义事件、判定逻辑和绑定 | 不修改框架事件列表或设备驱动 |
| 新组合 | 改游戏的绑定，复用现有框架目标 | 验证顺序、窗口、重置和重复输入 |
| 新框架事件 | 应用注册目标名称与处理器，明确数据要求 | 处理器独立于游戏类型，未知目标拒绝启动 |
| 新 DG-LAB 型号 | 在 `ohmytoy/devices/` 增加对应适配器，按需复用底层传输 | 先验证设备识别、断线、选择失效和模拟回执 |

型号与连接协议分别处理。同一版本的 App Socket 可以列出不同型号，郊狼适配器只接受已支持的郊狼类型。新型号需单独定义可用能力。未来实机输出需要独立的授权、限制和停止机制，预览通知中的数值不能作为控制指令。

## 验证隔离

在仓库根目录执行以下命令。`-S` 禁用第三方包加载。默认套件覆盖导入边界、游戏事件组合、内存模拟和 Windows 桌面回放。桌面测试禁止创建网络套接字。

```powershell
py -3.13 -B -S -m unittest discover -v
```

可选的[协议测试](tests/test_pbz_link.py)单独保留在 `tests/`，需要硬件依赖包，使用本机回环和测试替身。可在独立环境运行 `python -B -m unittest discover -s tests -v`。日常开发无需运行该套件。连接模块及包含这些模块的构建产物仍遵循[原项目许可](manaka_devices/LICENSE.md)。
