**声明：本仓库是在虚构地形上做的个人学习项目，不是真实工程项目，不是经签章的设计文件，也不构成任何工程建议。**

# highway-design-calcs

二级公路设计计算练习：在虚构地形上的一段约 3.02 km 双车道二级公路，按公路行业标准的公开文本做路线、土石方、沥青路面、重力式挡土墙和涵洞的计算，并由结果文件自动生成初步设计计算摘要。

**English summary.** A personal learning project: worked design calculations for a hypothetical two-lane Class-II highway section of about 3.02 km on invented terrain. It covers horizontal and vertical alignment with code-limit checks, DXF export, earthwork by the average-end-area method with a mass-haul summary, asphalt pavement loading and structural verification, a gravity retaining wall and a box culvert. Limit values come only from the two officially published English editions listed in `docs/sources.md`; everything else is labelled as an assumption. 28 of the 29 alignment checks are met; the minimum resultant gradient is 0.28% at K1+896.000 against the 0.5% of the geometric design standard, so drainage there still has to be designed. It is not a real project, not a stamped design and not engineering advice.

## 主要结果

| 部分 | 主要结果 | 结果文件 |
|---|---|---|
| 路线 | 设计速度 60 km/h，全长 3021.432 m，平曲线半径 500 m 和 250 m，最大纵坡 2.662%；规范限值验算 29 项，满足 28 项，不满足：最小合成坡度 0.28%（要求 ≥ 0.5%） | `results/alignment.json` |
| 土石方 | 填方 52463 m³，挖方 51367 m³，终点累计借方 (填缺) 6342 m³ | `results/earthwork.json` |
| 沥青路面 | 设计车道累计大型客车和货车 4.793 百万辆（中等交通），基层层底拉应力 0.6222 MPa，疲劳寿命与累计当量轴次之比 23.13，沥青层永久变形 6.71 mm（容许 20 mm） | `results/pavement.json` |
| 重力式挡土墙 | 主动土压力系数 0.2461，抗滑 1.319，抗倾覆 3.022，基底最大压应力 118.7 kPa | `results/retaining_wall.json` |
| 涵洞 | 设计流量 13.82 m³/s，箱涵 3 m × 2.5 m，涵前水深 2.263 m，洞内最大流速 4.7 m/s | `results/culvert.json` |

完整的计算摘要见 `docs/design_note.md`；逐桩表见 `results/chainage_table.csv` 和 `results/earthwork_table.csv`；路线平面图见 `results/alignment.dxf`（由 `ezdxf` 生成，测试中用 `ezdxf` 读回校验）。

## 依据与诚实边界

- 限值只取自交通运输部官网公开的两份英文版标准：`JTG D20-2017`（路线）和 `JTG D50-2017`（沥青路面）。逐条出处、网址和检索日期见 `docs/sources.md`。本仓库不转载标准条文和表格，只引用计算用到的单个数值。
- `JTG B01`、`JTG D30`、`JTG C30` 和涵洞设计规范没有找到可公开访问的权威全文：挡土墙稳定系数限值、涵洞净空和流速限值、边坡坡率、设计暴雨等都按假定值处理，并在结果的“依据”栏写明。未核实事项清单见 `docs/sources.md`。
- 路面结构力学响应由本仓库自写的弹性层状体系程序计算，只用均质半空间解析解、弹性力学基本方程和层间连续条件校核过，没有与规范配套软件比对。
- 每个输入值的依据（标准条款、假定或设计取值）都写在 `data/inputs.json` 里。

## 运行

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Linux/macOS: .venv/bin/python
.venv/Scripts/python -m hwcalc.run      # 计算并写入 results/
.venv/Scripts/python -m hwcalc.report   # 由 results/ 生成 README.md 和 docs/design_note.md
.venv/Scripts/python -m pytest -q
.venv/Scripts/python tools/mutation.py --label final
```

## 测试

- `tests/` 全部离线运行，核心公式都有手算对照（见各测试的注释）。
- `tests/test_docs.py` 重新生成本文件和设计摘要并逐字比对；正文中的每个数字都必须出现在 `results/` 的某个结果文件里，否则测试失败。
- 变异测试（`tools/mutation.py`，运行时排除结果文件比对类测试）：首次运行植入 60 个错误，杀死 55 个、存活 5 个；最终运行植入 62 个错误，杀死 62 个、存活 0 个。首次存活的错误里有一个（`L04`）是等价变异，最终运行前换成了另一处真实错误；其余由后来补充的测试发现。最终运行时参与的测试（不含结果文件比对类）共 84 个。记录见 `results/mutation.json`。
- GitHub Actions 配置在 `.github/workflows/ci.yml`，只安装锁定版本的依赖并运行测试。

## 局限

- 地形、交通量、车型轴载、土性、汇水面积和暴雨强度全部是虚构或假定的。
- 最小合成坡度 0.28% 出现在 K1+896.000：曲线 2 超高过渡段外侧车道横坡过零处紧靠凸形竖曲线的坡顶，小于 `JTG D20-2017` 第 8.5.3 条的 0.5%。该条的用词是最小合成坡度“不宜”小于这个值，小于时必须采取有效的排水措施；该处需要调整纵断面或做专门排水设计，本仓库没有做。
- 设计高程取在中线（`JTG D20-2017` 第 8.1.1 条规定新建二级公路宜用路基边缘高程），土石方断面按水平路基面计算，没有计入路拱、超高、边沟和路面结构层厚度。
- 超高值由假定的横向力系数反算，两条曲线取 2% 和 5.5%，低于 `JTG D20-2017` 条文说明 `Table 7.1` 给设计人员参考的 4% 和 6%。超高过渡按绕中线旋转计算，而第 7.5.5 条建议新建公路在超高大于路拱坡度时绕内侧边缘旋转。没有做视距包络、平纵组合和运行速度检验。
- 路面只做了该结构组合要求的两项验算（无机结合料稳定层疲劳开裂、沥青混合料层永久变形）；车辙试验变形量是假定值；没有做季节性冰冻地区的验算和路表弯沉验收值计算。
- 挡土墙没有做墙身截面强度、地震和浸水工况验算；涵洞没有做结构计算、出口消能和冲刷验算。

## 许可

MIT，见 `LICENSE`。
