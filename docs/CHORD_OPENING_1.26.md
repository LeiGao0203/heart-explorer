# 1.26 腱索开放姿态修形

以 1.25 版为基线，仅改变左室 57、56 号和右室 18 号腱索的 valve_open 形变。沿每根腱索的 15 圈顶点施加平滑位移，每圈 8 个顶点同量平移。两端各一整圈保持原坐标。编号从 0 起算，与 Blender 编辑源和原定位清单一致。

| 腱索 | 瓣叶 | 开放时最大局部位移 | 相交三角对（前 → 后） | 命中时相（前 → 后） |
| --- | --- | ---: | ---: | ---: |
| 左室 57 号 | 二尖瓣后叶 | 2.10 mm | 1,908 → 0 | 47 → 0 |
| 左室 56 号 | 二尖瓣后叶 | 0.40 mm | 904 → 0 | 46 → 0 |
| 右室 18 号 | 三尖瓣前叶 | 0.90 mm | 799 → 0 | 46 → 0 |

沿用 85 个原采样位置，以交线长度超过 0.01 mm 且交线中点距瓣叶端环中心超过 1 mm 的横向相交三角对计数。重新打开保存的 Blender 文件检查全部 127 根腱索。另从新旧 GLB 读出三角形和位移，按网页心动周期权重独立复算三根目标腱索，逐时相计数一致。

全部腱索合计从 4,134 对降至 523 对，减少 87.35%。其余 124 根的逐时相命中记录一致。余量分布于左室 28、59 号（分别 381、86 对）以及右室 17、61、62 号（分别 20、17、19 对）。计数覆盖离散采样和上述端点排除范围，不能换算为组织穿透深度。

逐时相核验三根腱索与同侧其他腱索的横向相交，每个腱索组合的计数均未增加。相对于同一时相的原网格，未检出目标腱索三角形退化或法线翻转。通过 GLB 顶点核对确认位移仅出现在目标腱索开放形变的内圈顶点，闭合姿态与两端附着位置一致。

[85 时相对照与形变检查](../qa/chord-opening-1.26.json) · [1.26 逐根明细](../qa/chord-crossings-1.26.json) · [1.25 逐根明细](../qa/chord-crossings-1.25.json)

1.25 原始编辑文件和图谱保存在 archive/chord-opening-baseline。可从项目根目录复建候选并独立复测。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python pipeline/refine_open_chordae.py -- archive/chord-opening-baseline /tmp/chord-opening-candidate
python3 pipeline/verify_connection_package.py archive/chord-opening-baseline /tmp/chord-opening-candidate
blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python pipeline/locate_chord_crossings.py -- /tmp/chord-opening-candidate/heart.blend /tmp/chord-opening-candidate/crossings.json
```
