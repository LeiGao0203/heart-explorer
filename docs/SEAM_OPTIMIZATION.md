# 1.25 接缝优化与验证

2026-11-20，基于 1.24 教学图谱。Blender、网页版和离线版使用同一套 1.25 几何。

| 部位 | 改动与验证 |
| --- | --- |
| 二尖瓣和三尖瓣 | 调整瓣叶交界与自由缘，保留各形变目标中的瓣环附着点。读回导出的 GLB 后，在 405 个周期位置均未检出长度超过 0.01 mm 的横向瓣叶相交。二尖瓣关闭时自由缘距离的最大 P95 从约 0.554 mm 变为 0.563 mm。 |
| 腱索 | 127 根腱索保留支撑端，瓣叶端按原附着位置转移局部位移；其中七根另有不超过 1 mm 的中段修形。在 85 个周期位置，远离瓣叶端的相交三角对累计数从 8,051 降至 3,279（二尖瓣装置）、从 1,871 降至 855（三尖瓣装置）。仍有腱索与瓣叶相交。 |
| 左回旋支 | 剩余两个源分支接入回旋支主干，五个分支现在属于同一连通网格。保留一个近端口和六个远端口。五个分叉的局部探测路径均通过，405 个周期位置未检出三角形翻转。 |
| 心房与静脉 | 核验四条肺静脉和两条腔静脉的出口共享边界，静态坐标和各形变通道位移一致。导出使用协调后的法线，网页对连续心房壁和所接静脉使用同一表面处理。 |

相交统计是有限采样下的几何指标。相交三角对计数会随三角剖分和采样而变化，瓣叶自由缘距离也不用于判断密闭或反流。左主干与左回旋支的交界、冠状窦与右房的交界，以及来源不明的游离静脉分支仍待确认和配准。

[检查记录](../qa/seam-optimization.json)包含源与导出文件指纹、采样结果和端口检查。1.24 的编辑源与图谱位于 `archive/seam-optimization-baseline/`。在 Blender 后台运行下列命令可从该基线生成并检查另一个候选目录。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python pipeline/optimize_seams.py -- archive/seam-optimization-baseline \
  archive/connection-refinement-baseline/heart.blend /tmp/heart-seam-candidate
python3 pipeline/verify_connection_package.py archive/seam-optimization-baseline /tmp/heart-seam-candidate
blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python pipeline/audit_seam_export.py -- archive/seam-optimization-baseline /tmp/heart-seam-candidate
```
