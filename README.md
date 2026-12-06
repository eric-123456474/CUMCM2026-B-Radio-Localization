# 无线电干扰源快速自动定位与清除模型

> 2026 高教社杯全国大学生数学建模竞赛 B 题 · 完整求解代码与正式测试日志
>
> 《基于交会定位与定向覆盖的无线电干扰源快速自动定位与清除模型》

[![Python](https://img.shields.io/badge/Python-3.8%2B-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Dependencies](https://img.shields.io/badge/deps-numpy%20%7C%20matplotlib-orange)](requirements.txt)

---

## 一、项目简介

本题要求在一个半径 1800 m 的圆形监测区域内，利用若干检测点的**示向度（bearing）测量**，对未知数量的无线电干扰源完成"发现 — 定位 — 逼近 — 清除"的全流程。

由于示向度存在 ±1° 的测量误差，单个检测点只能确定一条 2° 张角的楔形区域；多个检测点射线的交叠区域即为**定位区域**（凸多边形）。全部四个问题都建立在这一几何结构之上：

| 问题 | 任务 | 核心方法 |
|------|------|---------|
| 问题 1 | 定位区域是否有界？以"区域直径为直径的圆"能否覆盖该区域？ | 半平面交 + 旋转卡壳 + 覆盖判定 |
| 问题 2 | 第二个检测点应放在哪里，使定位区域最小？ | Min-Max 鲁棒优化 + 面积公式解析解 |
| 问题 3 | 全向源（10~16 个，数量未知）的在线搜索、定位与清除 | 七站巡逻 + 交会定位 + 减半逼近 + 认证清除 + 开放 TSP 调度 |
| 问题 4 | 全向 + 定向混合源（数量、朝向均未知）的在线搜索与清除 | 27 点定向覆盖集 + 负观测收紧 + 盲清兜底 + 请求记忆 |

---

## 二、核心算法

### 问题 1：定位区域的有界性与覆盖性

- **有界性判据**：每个检测点的 ±1° 误差产生 2° 张角，2n 条边界射线对应 2n 个半平面。将方向区间按模 360° 归一化后求交——**交集为空 ⟺ 定位区域有界**，避免了对半平面交做有界性数值判断。
- **定位区域求解**：半平面两两求交得到候选顶点，保留满足全部半平面约束的点，再求凸包。
- **直径计算**：旋转卡壳（rotating calipers）在 O(n) 时间内求凸多边形直径及对应对顶点。
- **覆盖判定**：以直径为直径的圆，其圆心为直径中点；判定所有顶点到圆心距离是否 ≤ 半径（等价于对径角 ≥ 90°）。

**结论**：以定位区域直径为直径的圆**不一定**能覆盖该区域。等边三角形即为理论反例（直径 100 m，但三个顶点均在直径圆外）。

### 问题 2：第二检测点的最优布设

- 对误差四边形做一阶线性化，得到解析的**定位面积公式**

  ```
  A = 4·r1·r2·δ² / sin γ
  ```

  其中 r1、r2 为两检测点到源的距离，γ 为交会角，δ = 1° 取弧度。γ = 90° 时 A 取最小值 4δ²，γ = 30° 时面积放大因子为 2.00。
- r1 未知，因此采用 **Min-Max 鲁棒优化**：内层枚举源距 r1 网格与四种 ±1° 误差组合，取定位直径的最坏情形；外层在极坐标 (L, α) 网格上搜索，并用粗网格 + 两轮局部加密逐级细化。

### 问题 3：全向源的在线搜索与清除

策略流程：

```
七站巡逻（原点 + 半径 1200 m 正六边形顶点）
      ↓ 保证全向源 100% 被发现
频道升序扫描（跳过已清除 / 已充分定位频道）
      ↓
交会定位：角扇区 + 正测距 + 负测序三类约束做半平面交
      ↓
第二测点选择（问题 2 最优带内选点，兼顾覆盖不确定区域）
      ↓
减半步进逼源（收缩系数 κ = √(1.25 − cos 1°) ≈ 0.5002，步数上限 12）
      ↓
认证清除：仅当当前点 19.95 m 圆覆盖完整定位多边形时发起清除
      ↓
加权开放 TSP 路径调度（监测站与待清源联合）+ 完成性核验
```

**认证清除**是本问的关键设计：把"能否清除成功"转化为一个可判定的几何条件，从而把清除失败率压到 0。

### 问题 4：混合源的在线搜索与清除

- **27 点定向覆盖集**：7 个监测站 + 内环 7 点（r = 1000 m）+ 外环 13 点（r = 1900 m），全域最大方位隙角 168.7° < 180°，保证任意朝向的定向源必被至少两个测点以非共线构型捕获。
- **负观测收紧**：反解定向方向可行弧，用"此处未测到信号"这一负信息保守切割定位多边形，缩小搜索范围。
- **盲清兜底**：当最小外接圆半径 ≤ 55 m 时，以 34 m 六边形网格逐点尝试清除。
- **请求记忆**：同一频道、同一坐标的测量结果复用，零额外请求。
- **路由**：加权开放 TSP，n ≤ 11 时精确求解，否则最近邻 + 2-opt / Or-opt。

---

## 三、目录结构

```
CUMCM2026B-Radio-Localization/
├── src/
│   ├── p1_localization_region.py     问题一：有界性判据 + 半平面交 + 旋转卡壳 + 覆盖判定
│   ├── p2_optimal_second_site.py     问题二：面积公式 + Min-Max 鲁棒优化 + 候选区域
│   ├── p3_omni_source_online.py      问题三：全向源在线搜索定位与清除
│   └── p4_mixed_sources_online.py    问题四：混合源在线搜索定位与清除
├── docs/
│   └── 程序使用说明.txt               原支撑材料说明文档
├── logs/
│   ├── p3/                           问题三正式测试原始日志（3 局）
│   └── p4/                           问题四正式测试原始日志（3 局）
├── requirements.txt
├── LICENSE
└── README.md
```

> 源码内容与论文附录、竞赛提交的支撑材料完全一致，仅重命名文件以便阅读。

---

## 四、运行方法

### 环境

```bash
pip install -r requirements.txt
```

- 问题 1、问题 2：**仅依赖 Python 标准库**，无需安装任何第三方包。
- 问题 3、问题 4：依赖 `numpy`、`matplotlib`，并通过 HTTP（标准库 `urllib`）与模拟器 / 竞赛平台通信，默认地址 `http://127.0.0.1:2026`。

### 问题 1（7 组测试，含等边三角形理论反例）

```bash
python src/p1_localization_region.py
```

### 问题 2（鲁棒优化 + 交叉验证）

```bash
python src/p2_optimal_second_site.py
```

### 问题 3（在线对战）

```bash
python src/p3_omni_source_online.py --robot-id <队号>
```

> 需先在模拟器 / 竞赛平台进入问题 3 对局并开放接口。`--offline` 离线自测模式依赖配套的 `mocksim.py`（未随竞赛支撑材料提交，故本仓库中不可直接运行）。

### 问题 4（在线对战 / 离线自测）

```bash
# 在线
python src/p4_mixed_sources_online.py --robot-id <队号>

# 离线自测：20 局，定向源占比 50%
python src/p4_mixed_sources_online.py --offline --seeds 20 --dir-ratio 0.5
```

---

## 五、实测结果

### 问题 1

| 测试 | 场景 | 有界 | 直径 | 能否覆盖 |
|------|------|------|------|---------|
| 1 | 两检测点 | 是 | 34.92 m | 能 |
| 2 | 方向区间重叠 | 否 | — | — |
| 3 | 端点相切 | 否 | — | — |
| 4 | 三检测点 | 是 | 27.93 m | 能 |
| 5 | 三检测点端点相切 | 否 | — | — |
| 6 | 对称布局 | 是 | 28.22 m | **不能** |
| 7 | 等边三角形（理论反例） | 是 | 100.00 m | **不能** |

### 问题 2

- 网格最优：`(L*, α*) = (1040 m, 34°)`，`S2* = (862.2, 581.6) m`，最坏情形定位直径 `D* = 126.1 m`。
- **交叉验证**：旋转卡壳 126.131282 m vs 顶点全枚举 126.131282 m，误差 0.00e+00 m。
- **解析校验**：γ = 90° 时四种 ±1° 误差组合的精确直径与解析直径之比为 1.00 ~ 1.03，与 `A = 4δ²` 理论一致。

### 问题 3（正式测试）

| 局 | 干扰源数 | 清除数 | 失败 | 平均用时 |
|----|---------|-------|------|---------|
| 1 | 11 | 11 | 0 | 256.4 s/源 |
| 2 | 15 | 15 | 0 | 244.1 s/源 |
| 3 | 13 | 13 | 0 | 266.3 s/源 |

三局共 39 个干扰源**全部发现并认证清除，失败 0 次**，总体平均 255.6 s/源，三局极差 22.2 s/源。原始日志见 `logs/p3/`。

### 问题 4（离线自测示例）

```
seed 2000: true=13(dir 4) clr=13 miss= 0 vt= 6560.8 mileage= 23775 meas=293 req=320 cert_dir= 4
seed 2001: true=14(dir 8) clr=14 miss= 0 vt= 7211.4 mileage= 27485 meas=320 req=352 cert_dir= 5

=== Q4 solver (offline 2 games, dir ratio 50%) ===
  mean vt 6886.1 s  mean per src 509.9 s  mean mileage 25630 m  mean req 336.0
  total unfinished 0, unfinished games 0/2, complete 2/2
```

---

## 六、说明与限制

- 问题 3、问题 4 的在线模式必须配合官方模拟器或竞赛平台使用，仓库内不含模拟器。
- 问题 3 的 `--offline` 分支依赖作者本地 `mocksim.py`，该文件不在竞赛支撑材料中，因此未收录；问题 4 的离线模式自带 `MockLink` 仿真器，可直接批量运行。
- 正式测试日志（`.jlog`）为竞赛平台导出的原始记录，未做任何修改。

---

## English Summary

This repository contains the complete solution code and official test logs for **Problem B of the 2026 China Undergraduate Mathematical Contest in Modeling (CUMCM)** — *Fast Automatic Localization and Clearance of Radio Interference Sources Based on Intersection Positioning and Directional Coverage*.

**Problem 1** determines whether the localization region (intersection of ±1° bearing wedges) is bounded, and whether the circle with the region's diameter as its diameter covers the region. Boundedness is decided exactly by testing whether all modular direction intervals share a common angle; the region is computed via half-plane intersection, its diameter via rotating calipers. A counterexample (equilateral triangle) proves the covering property does **not** hold in general.

**Problem 2** places the second detection point optimally. Linearizing the error quadrilateral yields the closed-form area law `A = 4·r1·r2·δ²/sin γ`, minimized at γ = 90°. Since r1 is unknown, a Min-Max robust optimization over a polar grid with two refinement rounds is used.

**Problem 3** solves the online search-and-clear task for an unknown number of omnidirectional sources: 7-station patrol, ascending channel scan, wedge-based intersection localization, halving approach (κ ≈ 0.5002), certified clearance (clear only when the 19.95 m disc covers the whole localization polygon), and weighted open-TSP routing. In official tests all 39 sources across 3 games were found and cleared with **zero failures**.

**Problem 4** extends to mixed omnidirectional + directional sources: a 27-point coverage set guarantees capture of any orientation (max azimuth gap 168.7° < 180°), negative observations tighten the localization polygon, blind clearance provides a fallback, and request memoization eliminates redundant probing.

---

## License

[MIT](LICENSE)
