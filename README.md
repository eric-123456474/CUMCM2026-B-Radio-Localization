# Fast Automatic Localization and Clearance of Radio Interference Sources

> 2026 China Undergraduate Mathematical Contest in Modeling (CUMCM) · Problem B
>
> *Localization and Clearance of Radio Interference Sources Based on Intersection Positioning and Directional Coverage*

[![Python](https://img.shields.io/badge/Python-3.8%2B-blue)](https://www.python.org/)
[![MATLAB](https://img.shields.io/badge/MATLAB-R2016b%2B-orange)](https://www.mathworks.com/products/matlab.html)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Dependencies](https://img.shields.io/badge/deps-numpy%20%7C%20matplotlib-orange)](requirements.txt)

---

## English

### Overview

The task is set in a circular monitoring area of radius 1800 m. Using **bearing measurements** taken at a small number of detection sites, an unknown number of radio interference sources must be found, localized, approached, and cleared.

Because each bearing carries a ±1° measurement error, a single detection site only determines a wedge of 2° aperture. The intersection of the wedges from several sites forms the **localization region**, a convex polygon. All four problems are built on this geometric structure.

| Problem | Task | Core Methods |
|---------|------|--------------|
| 1 | Is the localization region bounded? Does the circle whose diameter equals the region's diameter cover the region? | Half-plane intersection, rotating calipers, coverage test |
| 2 | Where should the second detection site be placed to minimize the localization region? | Min-Max robust optimization, closed-form area law |
| 3 | Online search, localization, and clearance of 10–16 omnidirectional sources of unknown count | 7-station patrol, intersection localization, halving approach, certified clearance, open TSP routing |
| 4 | Online search and clearance of mixed omnidirectional and directional sources with unknown counts and orientations | 27-point directional coverage set, negative-observation tightening, blind-clearance fallback, request memoization |

### Core Algorithms

#### Problem 1: Boundedness and Coverage of the Localization Region

- **Boundedness criterion.** The ±1° error at each site produces a 2° wedge, so 2n boundary rays correspond to 2n half-planes. Direction intervals are normalized modulo 360° and intersected; the region is bounded **if and only if** the intersection is empty. This avoids any numerical boundedness test on the half-plane intersection itself.
- **Localization region.** Candidate vertices are obtained by intersecting half-plane boundaries pairwise, filtered against all half-plane constraints, and reduced to a convex hull.
- **Diameter.** Rotating calipers compute the diameter of the convex polygon and its antipodal vertex pair in O(n).
- **Coverage test.** The circle takes the diameter as its own diameter, with center at the midpoint of that pair. The region is covered if and only if every vertex lies within the radius, equivalently if every antipodal angle is at least 90°.

**Conclusion.** The circle whose diameter equals the localization region's diameter does **not** generally cover that region. An equilateral triangle is a theoretical counterexample: its diameter is 100 m, yet all three vertices fall outside the diameter circle.

#### Problem 2: Optimal Placement of the Second Detection Site

- First-order linearization of the error quadrilateral yields the closed-form **localization area law**

  ```
  A = 4 · r1 · r2 · δ² / sin γ
  ```

  where r1 and r2 are the distances from the two sites to the source, γ is the intersection angle, and δ = 1° in radians. The area is minimized at γ = 90°, where A = 4δ²; at γ = 30° the amplification factor is exactly 2.00.
- Since r1 is unknown, a **Min-Max robust optimization** is used. The inner layer enumerates a grid of source distances r1 together with the four ±1° error combinations and takes the worst-case localization diameter. The outer layer searches a polar (L, α) grid with a coarse pass followed by two rounds of local refinement.

#### Problem 3: Online Search and Clearance of Omnidirectional Sources

```
7-station patrol (origin + vertices of a regular hexagon of radius 1200 m)
      ↓ guarantees 100% detection of omnidirectional sources
ascending channel scan (skipping cleared or sufficiently localized channels)
      ↓
intersection localization: angular sector + positive range + negative probe
constraints combined through half-plane intersection
      ↓
second-site selection (a site inside the Problem 2 optimal band, balanced
against coverage of the remaining uncertainty region)
      ↓
halving approach (contraction factor κ = √(1.25 − cos 1°) ≈ 0.5002, at most 12 steps)
      ↓
certified clearance: clear only when the 19.95 m disc at the current position
covers the entire localization polygon
      ↓
weighted open TSP routing over monitoring stations and pending sources,
followed by a completeness check
```

**Certified clearance** is the key design of this problem: it turns "will the clearance succeed" into a decidable geometric condition, driving the clearance failure rate to zero.

#### Problem 4: Online Search and Clearance of Mixed Sources

- **27-point directional coverage set**: 7 monitoring stations, an inner ring of 7 points at r = 1000 m, and an outer ring of 13 points at r = 1900 m. The maximum azimuth gap over the whole domain is 168.7° < 180°, so a directional source of any orientation is captured by at least two sites in a non-collinear configuration.
- **Negative-observation tightening**: the feasible arc of the directional orientation is reconstructed from the absence of a signal, and the localization polygon is conservatively cut down.
- **Blind-clearance fallback**: once the minimum enclosing circle radius drops to 55 m or below, a 34 m hexagonal grid is swept point by point.
- **Request memoization**: measurements at the same channel and coordinate are reused, adding zero requests.
- **Routing**: weighted open TSP, solved exactly for n ≤ 11, otherwise nearest neighbor plus 2-opt / Or-opt.

### Repository Structure

```
CUMCM2026B-Radio-Localization/
├── src/
│   ├── p1_localization_region.py     Problem 1: boundedness, half-plane intersection, rotating calipers, coverage test
│   ├── p2_optimal_second_site.py     Problem 2: area law, Min-Max robust optimization, candidate region
│   ├── p3_omni_source_online.py      Problem 3: online search, localization, and clearance of omnidirectional sources
│   ├── p4_mixed_sources_online.py    Problem 4: online search and clearance of mixed omnidirectional and directional sources
│   ├── ProbB_Q3_Online.m             MATLAB online client, Problem 3: 7-station cooperative search + certified clearance
│   └── ProbB_Q4_Online.m             MATLAB online client, Problem 4: mixed omnidirectional and directional sources
├── docs/
│   └── 程序使用说明.txt               Original usage documentation from the contest support material
├── logs/
│   ├── p3/                           Official test logs for Problem 3 (3 games)
│   └── p4/                           Official test logs for Problem 4 (3 games)
├── requirements.txt
├── LICENSE
└── README.md
```

> The source code is identical to the appendix of the paper and to the support material submitted to the contest. Files were only renamed and reorganized for readability. The MATLAB online clients share the same strategy layer as the Python versions, with the communication layer implemented against the contest API spec; the team ID is entered at runtime and is not hardcoded in the source.

### Getting Started

```bash
pip install -r requirements.txt
```

- Problems 1 and 2 depend on the **Python standard library only**; no third-party package is required.
- Problems 3 and 4 depend on `numpy` and `matplotlib`, and communicate with the simulator or contest platform over HTTP (standard library `urllib`), by default at `http://127.0.0.1:2026`.

**Problem 1** (7 tests including the equilateral-triangle counterexample):

```bash
python src/p1_localization_region.py
```

**Problem 2** (robust optimization plus cross-validation):

```bash
python src/p2_optimal_second_site.py
```

**Problem 3** (online):

```bash
python src/p3_omni_source_online.py --robot-id <team-id>
```

> Enter a Problem 3 game in the simulator or contest platform first and open the endpoint. The `--offline` branch depends on a companion `mocksim.py` that was not part of the submitted support material, so it cannot run from this repository.

**Problem 4** (online or offline):

```bash
# online
python src/p4_mixed_sources_online.py --robot-id <team-id>

# offline: 20 games with a 50% directional-source ratio
python src/p4_mixed_sources_online.py --offline --seeds 20 --dir-ratio 0.5
```

**MATLAB online clients** (Problems 3 and 4; strategy layer identical to the Python versions, MATLAB R2016b or later, no toolbox required):

```matlab
% prompts for the team ID at startup
ProbB_Q3_Online
ProbB_Q4_Online

% or pass the team ID as the first argument
ProbB_Q3_Online('2026XXXXXXXX', 'http://127.0.0.1:2026')
ProbB_Q4_Online('2026XXXXXXXX', 'http://127.0.0.1:2026')
```

### Results

**Problem 1**

| Test | Scenario | Bounded | Diameter | Covered |
|------|----------|---------|----------|---------|
| 1 | Two detection sites | Yes | 34.92 m | Yes |
| 2 | Overlapping direction intervals | No | — | — |
| 3 | Endpoint tangency | No | — | — |
| 4 | Three detection sites | Yes | 27.93 m | Yes |
| 5 | Three sites, endpoint tangency | No | — | — |
| 6 | Symmetric layout | Yes | 28.22 m | **No** |
| 7 | Equilateral triangle (theoretical counterexample) | Yes | 100.00 m | **No** |

**Problem 2**

- Grid optimum: `(L*, α*) = (1040 m, 34°)`, `S2* = (862.2, 581.6) m`, worst-case localization diameter `D* = 126.1 m`.
- **Cross-validation**: rotating calipers 126.131282 m versus exhaustive vertex enumeration 126.131282 m, difference 0.00e+00 m.
- **Analytic check**: at γ = 90° the ratio of the exact diameter to the analytic diameter is 1.00–1.03 across the four ±1° error combinations, consistent with `A = 4δ²`.

**Problem 3 (official tests)**

| Game | Sources | Cleared | Failures | Mean time |
|------|---------|---------|----------|-----------|
| 1 | 11 | 11 | 0 | 256.4 s/source |
| 2 | 15 | 15 | 0 | 244.1 s/source |
| 3 | 13 | 13 | 0 | 266.3 s/source |

All 39 sources across the three games were detected and cleared with **zero failures**, averaging 255.6 s per source with a 22.2 s spread. Raw logs are in `logs/p3/`.

**Problem 4 (offline sample)**

```
seed 2000: true=13(dir 4) clr=13 miss= 0 vt= 6560.8 mileage= 23775 meas=293 req=320 cert_dir= 4
seed 2001: true=14(dir 8) clr=14 miss= 0 vt= 7211.4 mileage= 27485 meas=320 req=352 cert_dir= 5

=== Q4 solver (offline 2 games, dir ratio 50%) ===
  mean vt 6886.1 s  mean per src 509.9 s  mean mileage 25630 m  mean req 336.0
  total unfinished 0, unfinished games 0/2, complete 2/2
```

### Notes and Limitations

- The online mode of Problems 3 and 4 requires the official simulator or contest platform; no simulator is bundled here.
- The `--offline` branch of Problem 3 depends on a local `mocksim.py` that is not part of the contest support material and is therefore not included. Problem 4 ships with its own `MockLink` simulator and can be run in batch offline.
- The official test logs (`.jlog`) are raw exports from the contest platform and have not been modified.

### License

[MIT](LICENSE)

---

## 中文

### 一、项目简介

本题要求在一个半径 1800 m 的圆形监测区域内，利用若干检测点的**示向度（bearing）测量**，对未知数量的无线电干扰源完成"发现 — 定位 — 逼近 — 清除"的全流程。

由于示向度存在 ±1° 的测量误差，单个检测点只能确定一条 2° 张角的楔形区域；多个检测点射线的交叠区域即为**定位区域**（凸多边形）。全部四个问题都建立在这一几何结构之上：

| 问题 | 任务 | 核心方法 |
|------|------|---------|
| 问题 1 | 定位区域是否有界？以"区域直径为直径的圆"能否覆盖该区域？ | 半平面交 + 旋转卡壳 + 覆盖判定 |
| 问题 2 | 第二个检测点应放在哪里，使定位区域最小？ | Min-Max 鲁棒优化 + 面积公式解析解 |
| 问题 3 | 全向源（10~16 个，数量未知）的在线搜索、定位与清除 | 七站巡逻 + 交会定位 + 减半逼近 + 认证清除 + 开放 TSP 调度 |
| 问题 4 | 全向 + 定向混合源（数量、朝向均未知）的在线搜索与清除 | 27 点定向覆盖集 + 负观测收紧 + 盲清兜底 + 请求记忆 |

### 二、核心算法

#### 问题 1：定位区域的有界性与覆盖性

- **有界性判据**：每个检测点的 ±1° 误差产生 2° 张角，2n 条边界射线对应 2n 个半平面。将方向区间按模 360° 归一化后求交——**交集为空 ⟺ 定位区域有界**，避免了对半平面交做有界性数值判断。
- **定位区域求解**：半平面两两求交得到候选顶点，保留满足全部半平面约束的点，再求凸包。
- **直径计算**：旋转卡壳（rotating calipers）在 O(n) 时间内求凸多边形直径及对应对顶点。
- **覆盖判定**：以直径为直径的圆，其圆心为直径中点；判定所有顶点到圆心距离是否 ≤ 半径（等价于对径角 ≥ 90°）。

**结论**：以定位区域直径为直径的圆**不一定**能覆盖该区域。等边三角形即为理论反例（直径 100 m，但三个顶点均在直径圆外）。

#### 问题 2：第二检测点的最优布设

- 对误差四边形做一阶线性化，得到解析的**定位面积公式**

  ```
  A = 4·r1·r2·δ² / sin γ
  ```

  其中 r1、r2 为两检测点到源的距离，γ 为交会角，δ = 1° 取弧度。γ = 90° 时 A 取最小值 4δ²，γ = 30° 时面积放大因子为 2.00。
- r1 未知，因此采用 **Min-Max 鲁棒优化**：内层枚举源距 r1 网格与四种 ±1° 误差组合，取定位直径的最坏情形；外层在极坐标 (L, α) 网格上搜索，并用粗网格 + 两轮局部加密逐级细化。

#### 问题 3：全向源的在线搜索与清除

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

#### 问题 4：混合源的在线搜索与清除

- **27 点定向覆盖集**：7 个监测站 + 内环 7 点（r = 1000 m）+ 外环 13 点（r = 1900 m），全域最大方位隙角 168.7° < 180°，保证任意朝向的定向源必被至少两个测点以非共线构型捕获。
- **负观测收紧**：反解定向方向可行弧，用"此处未测到信号"这一负信息保守切割定位多边形，缩小搜索范围。
- **盲清兜底**：当最小外接圆半径 ≤ 55 m 时，以 34 m 六边形网格逐点尝试清除。
- **请求记忆**：同一频道、同一坐标的测量结果复用，零额外请求。
- **路由**：加权开放 TSP，n ≤ 11 时精确求解，否则最近邻 + 2-opt / Or-opt。

### 三、目录结构

```
CUMCM2026B-Radio-Localization/
├── src/
│   ├── p1_localization_region.py     问题一：有界性判据 + 半平面交 + 旋转卡壳 + 覆盖判定
│   ├── p2_optimal_second_site.py     问题二：面积公式 + Min-Max 鲁棒优化 + 候选区域
│   ├── p3_omni_source_online.py      问题三：全向源在线搜索定位与清除
│   ├── p4_mixed_sources_online.py    问题四：混合源在线搜索定位与清除
│   ├── ProbB_Q3_Online.m             问题三 MATLAB 在线对战客户端：七站协同搜索 + 认证清除
│   └── ProbB_Q4_Online.m             问题四 MATLAB 在线对战客户端：全向 + 定向混合源
├── docs/
│   └── 程序使用说明.txt               原支撑材料说明文档
├── logs/
│   ├── p3/                           问题三正式测试原始日志（3 局）
│   └── p4/                           问题四正式测试原始日志（3 局）
├── requirements.txt
├── LICENSE
└── README.md
```

> 源码内容与论文附录、竞赛提交的支撑材料完全一致，仅重命名文件以便阅读。MATLAB 在线对战客户端与 Python 版策略层逐函数一致，队号在运行时输入，源码中不含队号等身份信息。

### 四、运行方法

**环境**

```bash
pip install -r requirements.txt
```

- 问题 1、问题 2：**仅依赖 Python 标准库**，无需安装任何第三方包。
- 问题 3、问题 4：依赖 `numpy`、`matplotlib`，并通过 HTTP（标准库 `urllib`）与模拟器 / 竞赛平台通信，默认地址 `http://127.0.0.1:2026`。

**问题 1**（7 组测试，含等边三角形理论反例）

```bash
python src/p1_localization_region.py
```

**问题 2**（鲁棒优化 + 交叉验证）

```bash
python src/p2_optimal_second_site.py
```

**问题 3**（在线对战）

```bash
python src/p3_omni_source_online.py --robot-id <队号>
```

> 需先在模拟器 / 竞赛平台进入问题 3 对局并开放接口。`--offline` 离线自测模式依赖配套的 `mocksim.py`（未随竞赛支撑材料提交，故本仓库中不可直接运行）。

**问题 4**（在线对战 / 离线自测）

```bash
# 在线
python src/p4_mixed_sources_online.py --robot-id <队号>

# 离线自测：20 局，定向源占比 50%
python src/p4_mixed_sources_online.py --offline --seeds 20 --dir-ratio 0.5
```

**MATLAB 在线对战客户端**（问题 3 / 问题 4；策略层与 Python 版一致，MATLAB R2016b 及以上，无需工具箱）：

```matlab
% 启动时提示输入队号
ProbB_Q3_Online
ProbB_Q4_Online

% 或以第一个参数传入队号
ProbB_Q3_Online('2026XXXXXXXX', 'http://127.0.0.1:2026')
ProbB_Q4_Online('2026XXXXXXXX', 'http://127.0.0.1:2026')
```

### 五、实测结果

**问题 1**

| 测试 | 场景 | 有界 | 直径 | 能否覆盖 |
|------|------|------|------|---------|
| 1 | 两检测点 | 是 | 34.92 m | 能 |
| 2 | 方向区间重叠 | 否 | — | — |
| 3 | 端点相切 | 否 | — | — |
| 4 | 三检测点 | 是 | 27.93 m | 能 |
| 5 | 三检测点端点相切 | 否 | — | — |
| 6 | 对称布局 | 是 | 28.22 m | **不能** |
| 7 | 等边三角形（理论反例） | 是 | 100.00 m | **不能** |

**问题 2**

- 网格最优：`(L*, α*) = (1040 m, 34°)`，`S2* = (862.2, 581.6) m`，最坏情形定位直径 `D* = 126.1 m`。
- **交叉验证**：旋转卡壳 126.131282 m vs 顶点全枚举 126.131282 m，误差 0.00e+00 m。
- **解析校验**：γ = 90° 时四种 ±1° 误差组合的精确直径与解析直径之比为 1.00 ~ 1.03，与 `A = 4δ²` 理论一致。

**问题 3（正式测试）**

| 局 | 干扰源数 | 清除数 | 失败 | 平均用时 |
|----|---------|-------|------|---------|
| 1 | 11 | 11 | 0 | 256.4 s/源 |
| 2 | 15 | 15 | 0 | 244.1 s/源 |
| 3 | 13 | 13 | 0 | 266.3 s/源 |

三局共 39 个干扰源**全部发现并认证清除，失败 0 次**，总体平均 255.6 s/源，三局极差 22.2 s/源。原始日志见 `logs/p3/`。

**问题 4（离线自测示例）**

```
seed 2000: true=13(dir 4) clr=13 miss= 0 vt= 6560.8 mileage= 23775 meas=293 req=320 cert_dir= 4
seed 2001: true=14(dir 8) clr=14 miss= 0 vt= 7211.4 mileage= 27485 meas=320 req=352 cert_dir= 5

=== Q4 solver (offline 2 games, dir ratio 50%) ===
  mean vt 6886.1 s  mean per src 509.9 s  mean mileage 25630 m  mean req 336.0
  total unfinished 0, unfinished games 0/2, complete 2/2
```

### 六、说明与限制

- 问题 3、问题 4 的在线模式必须配合官方模拟器或竞赛平台使用，仓库内不含模拟器。
- 问题 3 的 `--offline` 分支依赖作者本地 `mocksim.py`，该文件不在竞赛支撑材料中，因此未收录；问题 4 的离线模式自带 `MockLink` 仿真器，可直接批量运行。
- 正式测试日志（`.jlog`）为竞赛平台导出的原始记录，未做任何修改。

### 七、许可证

[MIT](LICENSE)
