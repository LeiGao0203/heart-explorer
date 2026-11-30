# 1.29 房室瓣腱索修形与复测

从 1.28 版出发，修改右室 17、61、62 号腱索的 valve_open 形变。17 号和 61 号沿腱索向瓣叶端逐渐调整，62 号只移动第 12、13 圈（共 15 圈，从 0 起算）。三根腱索的最大局部位移均约 2.00 mm。两端各一整圈顶点在所有形变中保持原坐标。闭合姿态的位移差为 0。

| 腱索与瓣叶 | 原 85 个时相（前 → 后） | 加密 392 个时相（前 → 后） |
| --- | ---: | ---: |
| 右室 17 号与三尖瓣前叶 | 20 → 0 | 1,042 → 0 |
| 右室 61 号与三尖瓣下叶 | 17 → 0 | 484 → 0 |
| 右室 62 号与三尖瓣下叶 | 19 → 0 | 1,094 → 0 |
| 全部 127 根腱索与同侧瓣叶 | 56 → 0 | 2,620 → 0 |

每个数值是指定采样网格内累计的横向相交三角对。沿用原判据，只计交线长度超过 0.01 mm 且交线中点距该腱索瓣叶端环中心超过 1 mm 的相交，共面接触和共享顶点除外。两列各自做同一组时相的前后比较。

## 独立检查

- **Blender 编辑源。** 保留原 85 个采样位置，加入全周期间隔 0.5% 的采样。房室瓣关闭过渡段（11.5%–13%）和开放过渡段（55%–57.5%）加密到每 0.025% 取样，合并为 392 个位置。修形后重新打开保存的文件，对左右室全部 127 根腱索和同侧五片瓣叶复测。[修形前](../qa/chord-dense-1.28.json) · [修形后](../qa/chord-dense-1.29.json)
- **网页导出模型。** 从新旧 GLB 读取位置、三角形和形变目标，用网页实际心动周期函数计算权重。旧模型复现原 85 个位置的逐根计数。新模型在 392 个位置之间各加一个未参与选曲线的中点，共 783 个位置，全部腱索的检出数为 0。[导出模型复测](../qa/chord-web-1.29.json)
- **修形影响。** 除右室腱索对象外，另外 66 个网格的顶点、三角形和位置形变目标均与基线一致。392 个位置上，三根腱索与其他同侧腱索逐对比较，相交计数均未增加，未检出目标网格的三角形退化或相对原姿态的法线翻转。已有的腱索间接触及相交仍存在。783 个位置上，三根腱索各自的中心线长度相对于修形前的最大变化分别为 1.58、0.90 和 1.47 mm。这些数值用于描述改动幅度。[逐时相几何检查](../qa/chord-opening-1.29.json)

## 本轮停止依据

原始及加密采样下，教学动画中可定位的远端腱索穿过瓣叶问题已达到上述几何判据。进一步校准瓣叶对合位置、真实腱索走向和长度，需要有尺度、分时相且经独立标注的影像或标本。现有三维超声对照来自另一位个体，含一帧初步二尖瓣标注，不能提供这三根右室腱索的解剖真值。

1.28 基线保存在 archive/chord-opening-baseline-1.28。以下命令从项目根目录运行，输出到新的候选目录。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python pipeline/refine_open_chordae.py -- archive/chord-opening-baseline-1.28 /tmp/heart-chord-candidate
python3 pipeline/verify_connection_package.py archive/chord-opening-baseline-1.28 /tmp/heart-chord-candidate
blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python pipeline/locate_chord_crossings.py -- /tmp/heart-chord-candidate/heart.blend /tmp/chord-dense.json --dense
python3 pipeline/audit_chord_web.py archive/chord-opening-baseline-1.28/heart.glb \
  /tmp/heart-chord-candidate/heart.glb qa/chord-dense-1.28.json /tmp/chord-web.json
```
