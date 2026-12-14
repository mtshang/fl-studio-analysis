# 混音器与插件状态

先沿着通道的混音器分配查找。`0` 表示主轨。文件中的插槽从 0 起，界面显示时加 1。播放列表轨号、通道机架 ID、混音器轨号、效果器插槽号分别解释。

```python
ch = p.channels[11]
i = ch.get("insert")
print(i, p.inserts.get(i, {}).get("name"))
for slot, fx in p.inserts.get(i, {}).get("slots", {}).items():
    print(slot+1, fx["plugin"], fx.get("enabled_raw"), fx.get("mix_pct_est"), fx.get("params"))
```

## FL 25.1.6 样本布局

- 通道块 104 的有符号小端值和实际混音器分配相符。旧格式见 22。对其他版本要核实。204 是后面一轨的可选名称，236 启动轨块，依次从主轨计起。本样本 236 的偏移 4 处为状态字，掩码 4、8 分别提示轨道效果总开关和轨道开关。
- 201 是插件类型。212 开头的两个 uint32 给出插入轨和槽地址，用来交叉检查。213 保存插件状态，随后 98 给槽号。空槽也可能有 98。不要把上一个插件沿用到下一个空槽。
- 225 是 12 字节参数记录序列。每条第 4 字节为参数号，偏移 6 的 uint16 是地址，偏移 8 的 int32 是值。当前脚本只处理样本中形如 `0x7xxx` 的地址，用 `(地址 >> 6) & 63` 取轨号，`地址 & 63` 取槽号。对其他地址区域、64 轨以上的映射和旧版分别验证。参数号 0、1 分别为槽开关和混合量，192、193 为轨音量和声像原值。以样本满量程 12800 估算混合百分比。旧版 PyFLP 的索引掩码不能直接照搬。
- 235 是发送路由的线索，需结合版本和发送量验证。当前模块没有展开多级发送、侧链和自动化。`p.inserts[0]` 展示主轨效果，但要确认信号确实送达主轨才能断言经过它。槽启用、整轨效果开关、静音、槽混合量和插件内部干湿比分开看。

## Fruity Blood Overdrive

按插件名和状态长度选择解码器。36 字节版本先跳过 4 字节标记，32 字节版本从头读。其余均为 8 个小端 uint32。表内偏移对应核实过的 36 字节布局。32 字节布局的偏移统一减 4。

| 偏移 | 参数 | 换算 | 例值 |
|---:|---|---|---:|
| 4 | Pre Band | raw / 10000 | 0 |
| 8 | Color | raw / 10000 | 0.4881 |
| 12 | Pre Amp | raw / 10000 | 0.7952 |
| 16 | ×100 | 0 关、1 开 | 关 |
| 20 | Post Filter | raw / 10000 | 1 |
| 24 | Post Gain | (raw − 10000) / 10000 | −0.1531 |
| 28、32 | 未确认 | 保留 | — |

通道 11 在样本中分配至混音器 2「失真」，界面插槽 1，启用值 1，槽混合量 7670，估计 59.92%。Pre Amp 提高过载程度，Pre Band 和 Color 作用于过载前，Post Filter 和 Post Gain 位于过载后。数值是参数刻度，不能直接标为 dB、Hz 或听感占比。主轨第 10 槽发现 Fruity Limiter，仅确认类型和状态块。参数尚未逐项对照界面。

## 其他插件和调查方法

Fruity Fast Dist 已知的 20 字节布局为 5 个 uint32，依次是 Pre、Threshold、Kind、Mix、Post。Kind 0/1 对应 A/B。这里只列原始值，未用当前工程实测。3x Osc、Magical 8bit Plug 2、Fruity Limiter 等尚无已核对的完整解码器。未知插件 `params=None` 不代表默认值或无处理。

可用 `raw=fx["state"].data` 或 `raw=ch["state"].data`，先看 `len(raw)` 和 `raw[:32].hex(" ",4)`。核对插件、版本、长度和是否存在头标记。若有用户提供的两个单参数差异工程，按轨、槽和插件身份对齐，比较局部字节并用几个不同的已知值核对缩放。记录验证范围，保留原始数据。不要把二进制里的任意字符串当作当前预设或执行内容。

来源可查 [PyFLP 插件字段](https://pyflp.readthedocs.io/en/latest/_modules/pyflp/plugin.html)、[混音器结构](https://pyflp.readthedocs.io/en/latest/_modules/pyflp/mixer.html)、[Image-Line 过载效果器](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/plugins/Fruity%20Blood%20Overdrive.htm)和[效果器插槽](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/mixer_plugin.htm)。
