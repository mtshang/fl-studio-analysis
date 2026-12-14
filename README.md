# FL Studio Analysis

给 Codex 使用的只读 Skill。直接从 FL Studio 保存的 `.flp` 工程中提取与问题有关的片段，保留样式、通道、音色和混音器之间的联系。讨论几小节旋律时，通常无需先导出 MIDI。

例如，想知道两条贝司为什么听起来不同，可以先比较它们的起音、时长和力度，再核对 SoundFont 预设和效果器。工具按需读取，只有讨论到的音符才需要转成文本。

## 安装

需要 Python 3.10 或更新版本。解析模块只用 Python 标准库，无需启动 FL Studio。使用 Git 安装时，在 Windows PowerShell 中运行以下命令。

```powershell
$skills = if ($env:CODEX_HOME) { Join-Path $env:CODEX_HOME 'skills' } else { Join-Path $HOME '.codex\skills' }
New-Item -ItemType Directory -Path $skills -Force | Out-Null
git clone https://github.com/mtshang/fl-studio-analysis.git (Join-Path $skills 'fl-studio-analysis')
```

也可以将解压后的整个项目放到个人技能目录，使 `fl-studio-analysis/SKILL.md` 位于技能目录下。若该目录已有本地版本，先核对自己的改动。安装后在新对话中用 `$fl-studio-analysis` 调用。保存在其他位置的开发副本与安装副本需分别维护。

## 在对话中使用

先保存工程，然后提供本机路径、样式名称和希望解决的问题。下面是几个例子。

> 使用 $fl-studio-analysis 读取 D:\Music\demo.flp，比较「开头」里两条贝司的前 8 格。哪些差别来自音符，哪些可能来自混音？只列有差别的地方。

> 看一下「副歌」中高音钢琴和锯齿波的关系。找出最容易互相遮盖的位置，再给我一个只改一个变量的试听办法。

> 对比这两版工程，找出音高不变但节奏、音色或效果器有变化的段落。

为了判断最终听感，可以另外提供同版本的音频。实际使用中只需提供相关的本地文件路径，不用把作品上传到这个仓库。

## 不通过 Codex 使用

在项目根目录运行以下示例，替换工程路径。默认打印小型摘要，并取第一个有音符的样式中的一个通道，最多展示 8 个音符。

```powershell
$OutputEncoding = [Text.UTF8Encoding]::new($false)
@'
from scripts.flp_reader import Project, excerpt

p = Project(r"D:\Music\demo.flp")
print(p.summary())
pid = next((i for i, pattern in p.patterns.items() if pattern["notes"]), None)
if pid is not None:
    cid = p.notes(pid)[0].channel
    notes = p.notes(pid, cid)[:8]
    print(pid, cid, p.channels.get(cid, {}).get("name"))
    if p.ppq % 4 == 0:
        print(*excerpt(notes, p.ppq), sep="\n")
    else:
        print([(n.tick, n.length, n.pitch, n.velocity) for n in notes])
'@ | python -B -X utf8 -
```

`p.notes(pid, cid, start=0, end=384)` 按样式内的起音 tick 范围筛选，包含左端，排除右端。跨过右端的音仍保留完整时长。样式和通道均使用文件里的 ID。先看 `p.summary()`，不要按界面行号猜测。

### 如何读摘录

```text
2E5[0]  1+6G5[2]  0C6[4]*
96 82 105
```

每个音符写成 `时长音高[起点]`，第二行是逐音对应的力度。FL 的 C5 对应 MIDI 60。一格等于一个十六分音符。PPQ 为 96 时每格有 24 tick，`1+6` 表示 30 tick。星号表示 FLP 中的零长度步进触发，不能据此判断实际发声时长。此处为讨论用的摘录，不能直接当作完整 MIDI 交换谱导入。

## 能力与边界

| 需要了解的内容 | 入口与限制 |
|---|---|
| 工程版本、初始 BPM、PPQ、样式与音符数 | `p.summary()` 和 `p.warnings` |
| 旋律、力度、微调、声像和原始标记 | `p.notes()`、`p.patterns`。记录数量不代表最终可听音符数量 |
| 采样路径、FLEX 线索、SoundFont 预设 | `p.channels` 和 `scripts/sf2_reader.py`。确定预设名称需要核对对应版本的本地 SF2 |
| 混音器分配、效果器名称与槽位 | `p.inserts`。已核对 Fruity Blood Overdrive 的一种数据布局。未知插件保留原始状态 |
| 新版本与未支持的字段 | `p.events` 或 `read_events(path)`，可据此编写临时分析代码 |

主要依据 FL Studio 25.1.6.4997 的本地工程验证。不同版本和插件可能改变存储方式。播放列表片段展开、完整自动化、复杂发送和第三方插件参数仍需逐项验证。模块只分析已保存的数据，不播放音频、不编辑工程、不自动打开工程引用的外部音色库。

## 参考资料

- [SKILL.md](SKILL.md) 给出技能入口和按需查询方法。
- [工程与音符](references/flp-format.md) 记录事件结构、时间标记和音符布局。
- [音源与预设](references/instruments.md) 说明 SF2 索引、银行与预设编号的对应关系。
- [混音器与插件](references/mixer.md) 记录效果器状态和数值换算。
- [记谱和比较](references/notation.md) 说明步进音、版本差异和 MIDI Text Bridge 的边界。

本项目为独立开发的分析工具。仓库不含 FL Studio、第三方插件、SoundFont 或用户工程。
