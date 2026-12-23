"""Generate README.md and docs/design_note.md from results/*.json only.

    python -m hwcalc.report

Every number printed here is read from a results file and printed with fmt();
inline code spans are reserved for identifiers (standards, clauses, files, commands).
"""
import json

from . import RESULTS, ROOT


def load_results():
    return {p.stem: json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(RESULTS.glob("*.json"))}


def fmt(v):
    if isinstance(v, bool):
        return "满足" if v else "不满足"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def check_table(checks):
    rows = ["| 验算项 | 计算值 | 要求 | 结论 | 依据 |", "|---|---|---|---|---|"]
    for c in checks:
        rel = "≥" if c["relation"] == ">=" else "≤"
        rows.append(f"| {c['name']} | {fmt(c['value'])} | {rel} {fmt(c['limit'])} "
                    f"| {fmt(c['ok'])} | {c['basis']} |")
    return "\n".join(rows)


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(fmt(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


DISCLAIMER = ("**声明：本仓库是在虚构地形上做的个人学习项目，不是真实工程项目，"
              "不是经签章的设计文件，也不构成任何工程建议。**")


def alignment_verdict(a):
    text = f"规范限值验算 {fmt(a['checks_total'])} 项，满足 {fmt(a['checks_met'])} 项"
    for c in a["checks"]:
        if not c["ok"]:
            text += (f"，不满足：{c['name'].replace(' (%)', '')} {fmt(c['value'])}%"
                     f"（要求 {'≥' if c['relation'] == '>=' else '≤'} {fmt(c['limit'])}%）")
    return text


def headline(r):
    a, e, p, w, c = (r["alignment"], r["earthwork"], r["pavement"], r["retaining_wall"],
                     r["culvert"])
    g_max = max(abs(g) for g in a["grades_pct"])
    return table(["部分", "主要结果", "结果文件"], [
        ["路线", f"设计速度 {fmt(a['design_speed_kmh'])} km/h，全长 {fmt(a['length_m'])} m，"
               f"平曲线半径 {fmt(a['curves'][0]['R'])} m 和 {fmt(a['curves'][1]['R'])} m，"
               f"最大纵坡 {fmt(g_max)}%；{alignment_verdict(a)}",
         "`results/alignment.json`"],
        ["土石方", f"填方 {fmt(e['fill_volume_m3'])} m³，挖方 {fmt(e['cut_volume_m3'])} m³，"
                f"终点累计{e['mass_final_kind']} {fmt(e['mass_final_m3'])} m³",
         "`results/earthwork.json`"],
        ["沥青路面", f"设计车道累计大型客车和货车 {fmt(p['cumulative_trucks_million'])} 百万辆"
                 f"（{p['load_class_zh']}交通），基层层底拉应力 {fmt(p['sigma_t_MPa'])} MPa，"
                 f"疲劳寿命与累计当量轴次之比 {fmt(p['fatigue_ratio'])}，"
                 f"沥青层永久变形 {fmt(p['rut_total_mm'])} mm（容许 {fmt(p['rut_allowable_mm'])} mm）",
         "`results/pavement.json`"],
        ["重力式挡土墙", f"主动土压力系数 {fmt(w['Ka'])}，抗滑 {fmt(w['checks'][0]['value'])}，"
                   f"抗倾覆 {fmt(w['checks'][1]['value'])}，"
                   f"基底最大压应力 {fmt(w['checks'][3]['value'])} kPa",
         "`results/retaining_wall.json`"],
        ["涵洞", f"设计流量 {fmt(c['Q_m3s'])} m³/s，箱涵 {fmt(c['box_width_m'])} m × "
               f"{fmt(c['box_height_m'])} m，涵前水深 {fmt(c['headwater_m'])} m，"
               f"洞内最大流速 {fmt(c['checks'][2]['value'])} m/s",
         "`results/culvert.json`"],
    ])


def mutation_text(r):
    m = r.get("mutation")
    if not m or "final" not in m:
        return "变异测试尚未运行（见 `tools/mutation.py`）。"
    f, l = m["first_run"], m["final"]
    return (f"变异测试（`tools/mutation.py`，运行时排除结果文件比对类测试）："
            f"首次运行植入 {fmt(f['total'])} 个错误，杀死 {fmt(f['killed'])} 个、"
            f"存活 {fmt(f['survived'])} 个；最终运行植入 {fmt(l['total'])} 个错误，"
            f"杀死 {fmt(l['killed'])} 个、存活 {fmt(l['survived'])} 个。"
            f"首次存活的错误里有一个（`L04`）是等价变异，最终运行前换成了另一处真实错误；"
            f"其余由后来补充的测试发现。"
            f"最终运行时参与的测试（不含结果文件比对类）共 {fmt(l['tests_collected'])} 个。"
            f"记录见 `results/mutation.json`。")


def readme(r):
    a = r["alignment"]
    return f"""{DISCLAIMER}

# highway-design-calcs

二级公路设计计算练习：在虚构地形上的一段约 {fmt(a['length_km'])} km 双车道二级公路，按公路行业标准的公开文本做路线、土石方、沥青路面、重力式挡土墙和涵洞的计算，并由结果文件自动生成初步设计计算摘要。

**English summary.** A personal learning project: worked design calculations for a hypothetical two-lane Class-II highway section of about {fmt(a['length_km'])} km on invented terrain. It covers horizontal and vertical alignment with code-limit checks, DXF export, earthwork by the average-end-area method with a mass-haul summary, asphalt pavement loading and structural verification, a gravity retaining wall and a box culvert. Limit values come only from the two officially published English editions listed in `docs/sources.md`; everything else is labelled as an assumption. {fmt(a['checks_met'])} of the {fmt(a['checks_total'])} alignment checks are met; the minimum resultant gradient is {fmt(a['min_resultant_gradient_pct'])}% at {a['min_resultant_station']} against the 0.5% of the geometric design standard, so drainage there still has to be designed. It is not a real project, not a stamped design and not engineering advice.

## 主要结果

{headline(r)}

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
- {mutation_text(r)}
- GitHub Actions 配置在 `.github/workflows/ci.yml`，只安装锁定版本的依赖并运行测试。

## 局限

- 地形、交通量、车型轴载、土性、汇水面积和暴雨强度全部是虚构或假定的。
- 最小合成坡度 {fmt(a['min_resultant_gradient_pct'])}% 出现在 {a['min_resultant_station']}：曲线 2 超高过渡段外侧车道横坡过零处紧靠凸形竖曲线的坡顶，小于 `JTG D20-2017` 第 8.5.3 条的 0.5%。该条的用词是最小合成坡度“不宜”小于这个值，小于时必须采取有效的排水措施；该处需要调整纵断面或做专门排水设计，本仓库没有做。
- 设计高程取在中线（`JTG D20-2017` 第 8.1.1 条规定新建二级公路宜用路基边缘高程），土石方断面按水平路基面计算，没有计入路拱、超高、边沟和路面结构层厚度。
- 超高值由假定的横向力系数反算，两条曲线取 {fmt(a['curves'][0]['superelevation_pct'])}% 和 {fmt(a['curves'][1]['superelevation_pct'])}%，低于 `JTG D20-2017` 条文说明 `Table 7.1` 给设计人员参考的 {fmt(a['curves'][0]['superelevation_reference_pct'])}% 和 {fmt(a['curves'][1]['superelevation_reference_pct'])}%。超高过渡按绕中线旋转计算，而第 7.5.5 条建议新建公路在超高大于路拱坡度时绕内侧边缘旋转。没有做视距包络、平纵组合和运行速度检验。
- 路面只做了该结构组合要求的两项验算（无机结合料稳定层疲劳开裂、沥青混合料层永久变形）；车辙试验变形量是假定值；没有做季节性冰冻地区的验算和路表弯沉验收值计算。
- 挡土墙没有做墙身截面强度、地震和浸水工况验算；涵洞没有做结构计算、出口消能和冲刷验算。

## 许可

MIT，见 `LICENSE`。
"""


def design_note(r):
    a, e, p, w, c = (r["alignment"], r["earthwork"], r["pavement"], r["retaining_wall"],
                     r["culvert"])
    curves = table(["曲线", "转向", "半径 (m)", "回旋线长 (m)", "转角 (°)", "切线长 (m)", "曲线长 (m)",
                    "外距 (m)", "直缓点", "缓圆点", "曲中点", "圆缓点", "缓直点"],
                   [[k["no"], k["direction"], k["R"], k["Ls"], k["deflection_deg"], k["T"], k["L"],
                     k["E"], k["ZH"], k["HY"], k["QZ"], k["YH"], k["HZ"]] for k in a["curves"]])
    se = table(["曲线", "超高 (%)", "S1 参考超高 (%)", "超高过渡所需长度 (m)", "采用长度 (m)", "渐变率分母", "加宽 (m)"],
               [[k["no"], k["superelevation_pct"], k["superelevation_reference_pct"], k["se_length_required_m"],
                 k["se_length_adopted_m"], k["se_rate_inverse"], k["widening_m"]]
                for k in a["curves"]])
    vc = table(["竖曲线", "变坡点桩号", "类型", "半径 (m)", "坡差 (%)", "曲线长 (m)", "切线长 (m)",
                "外距 (m)"],
               [[k["no"], k["station"], k["kind"], k["R"], k["omega_pct"], k["L"], k["T"], k["E"]]
                for k in a["vertical_curves"]])
    fleet = table(["车型", "比例 (%)", "当量设计轴载换算系数（沥青层验算用）"],
                  [[v["name"], v["share_pct"], v["ealf_b4"]] for v in p["fleet"]])
    layers = table(["结构层", "厚度 (mm)", "模量 (MPa)", "泊松比"],
                   [[l["name"], l["h_mm"], l["E_MPa"], l["nu"]] for l in p["layers"]])
    pts = p["sigma_t_by_point_MPa"]
    subs = table(["分层所在结构层", "分层厚度 (mm)", "深度参数 (mm)", "顶面竖向压应力 (MPa)",
                  "综合修正系数", "永久变形 (mm)"],
                 [[s["layer"], s["h_mm"], s["z_mm"], s["p_MPa"], s["kR"], s["rut_mm"]]
                  for s in p["sublayers"]])
    grades = "、".join(fmt(g) + "%" for g in a["grades_pct"])
    glens = "、".join(fmt(g) for g in a["grade_lengths_m"])
    balance = "、".join(e["balance_points"]) or "无"
    return f"""# 初步设计计算摘要（虚构项目）

{DISCLAIMER}

> 本文件由 `python -m hwcalc.report` 从 `results/` 生成，请勿手工修改。文中 S1 指 `JTG D20-2017`，S2 指 `JTG D50-2017`，出处见 `docs/sources.md`。

**English summary.** Calculation summary for a hypothetical Class-II highway section ({fmt(a['length_m'])} m, design speed {fmt(a['design_speed_kmh'])} km/h): alignment elements and limit checks, earthwork quantities, asphalt pavement verification, gravity retaining wall stability and culvert hydraulics. The check tables below show the result of every check for the adopted design; values labelled as assumptions are not taken from any standard.

## 一、设计标准与横断面

- 公路等级：二级公路（集散功能），设计速度 {fmt(a['design_speed_kmh'])} km/h，双向 {fmt(a['lanes'])} 车道。
- 路基宽度 {fmt(a['roadbed_width_m'])} m：行车道宽 {fmt(a['lane_width_m'])} m，硬路肩 {fmt(a['hard_shoulder_m'])} m，土路肩 {fmt(a['earth_shoulder_m'])} m。
- 路拱横坡 {fmt(a['crown_slope_pct'])}%（假定）；确定超高时采用的横向力系数 {fmt(a['side_friction'])}（假定）。

## 二、平面线形

路线全长 {fmt(a['length_m'])} m，终点桩号 {a['end_label']}。按曲线要素逐段推算到终点的坐标闭合差为 {fmt(a['closure_error_mm'])} mm。两曲线间直线长 {fmt(a['mid_tangents_m'][0])} m。

{curves}

超高与加宽（超高过渡绕中线旋转，线性渐变；加宽设在曲线内侧，在回旋线全长内线性过渡；参考超高取自 S1 条文说明 `Table 7.1`，只作对照）：

{se}

## 三、纵断面

各坡段纵坡依次为 {grades}，坡长（变坡点间距）依次为 {glens} m。最大合成坡度 {fmt(a['max_resultant_gradient_pct'])}%；最小合成坡度 {fmt(a['min_resultant_gradient_pct'])}%，在 {a['min_resultant_station']}（超高过渡段外侧车道），需要另做排水处理。

{vc}

## 四、路线指标验算

{check_table(a['checks'])}

## 五、土石方

- 断面间距 {fmt(e['station_interval_m'])} m，另加平曲线主点，共 {fmt(e['stations'])} 个断面；体积按平均断面法计算。
- 路基面宽 {fmt(e['formation_width_m'])} m（加宽段另计），填方边坡坡率 {fmt(e['fill_slope_m'])}，挖方边坡坡率 {fmt(e['cut_slope_m'])}（均为假定）。
- 填方 {fmt(e['fill_volume_m3'])} m³，挖方 {fmt(e['cut_volume_m3'])} m³，挖方减填方 {fmt(e['net_cut_minus_fill_m3'])} m³。
- 最大填高 {fmt(e['max_fill_height_m'])} m（{e['max_fill_station']}），最大挖深 {fmt(e['max_cut_depth_m'])} m（{e['max_cut_station']}）。
- 土方累计曲线（挖方减去填方乘以压实换算系数 {fmt(e['fill_factor'])}，系数为假定）：最大值 {fmt(e['mass_max_m3'])} m³（{e['mass_max_station']}），最小值 {fmt(e['mass_min_m3'])} m³（{e['mass_min_station']}），终点为{e['mass_final_kind']} {fmt(e['mass_final_m3'])} m³；累计曲线过零的平衡点：{balance}。

## 六、沥青路面

交通荷载：设计使用年限 {fmt(p['design_life_years'])} 年；通车首年双向大型客车和货车日均交通量 {fmt(p['aadtt'])} 辆（假定），方向系数 {fmt(p['ddf'])}，车道系数 {fmt(p['ldf'])}，年增长率 {fmt(p['growth_pct'])}%（假定）。设计使用年限内设计车道累计大型客车和货车 {fmt(p['cumulative_trucks_million'])} 百万辆，属{p['load_class_zh']}交通荷载等级。设计轴载为单轴双轮组 {fmt(p['design_axle_kN'])} kN。

虚构车队及其换算系数（按 S2 式 `A.3.1-3` 由假定轴重计算）：

{fleet}

| 验算内容 | 首年设计车道日均当量轴次 | 设计年限累计当量轴次（百万次） |
|---|---|---|
| 沥青混合料层 | {fmt(p['N1_asphalt'])} | {fmt(p['Ne_asphalt_million'])} |
| 无机结合料稳定层 | {fmt(p['N1_stabilized'])} | {fmt(p['Ne_stabilized_million'])} |
| 路基顶面 | {fmt(p['N1_subgrade'])} | {fmt(p['Ne_subgrade_million'])} |

初拟结构（总厚 {fmt(p['total_thickness_mm'])} mm；水泥稳定碎石模量在计算中乘以调整系数 {fmt(p['stabilized_modulus_factor'])}；路基顶面回弹模量 {fmt(p['subgrade_E_MPa'])} MPa，要求不小于 {fmt(p['subgrade_E_min_MPa'])} MPa，{fmt(p['subgrade_modulus_ok'])}）：

{layers}

无机结合料稳定层疲劳开裂验算（S2 式 `B.2.1-1`）：双圆荷载下基层层底沿行车方向拉应力在四个计算点分别为 A {fmt(pts['A'])}、B {fmt(pts['B'])}、D {fmt(pts['D'])}、C {fmt(pts['C'])} MPa，取最大值 {fmt(p['sigma_t_MPa'])} MPa；弯拉强度 {fmt(p['Rs_MPa'])} MPa；面层与基层当量模量比 {fmt(p['lam_E'])}、当量厚度比 {fmt(p['lam_h'])}；基准温度调整系数 {fmt(p['kT_ref'])}，换算后 {fmt(p['kT2'])}；现场综合修正系数 {fmt(p['kc'])}；目标可靠指标 {fmt(p['beta'])}。疲劳寿命 {fmt(p['Nf2_million'])} 百万次，与累计当量轴次之比 {fmt(p['fatigue_ratio'])}，{fmt(p['fatigue_ok'])}。

沥青混合料层永久变形验算（S2 式 `B.3.2-1`，等效温度 {fmt(p['T_pef'])} ℃）：

{subs}

永久变形合计 {fmt(p['rut_total_mm'])} mm，容许值 {fmt(p['rut_allowable_mm'])} mm，{fmt(p['rut_ok'])}。

说明：按 S2 `Table 6.2.1`，无机结合料稳定类基层加粒料类底基层的结构验算上述两项；力学响应由自写的弹性层状体系程序计算，未与规范配套软件比对。

## 七、重力式挡土墙

- 墙高 {fmt(w['height_m'])} m，顶宽 {fmt(w['top_width_m'])} m，底宽 {fmt(w['base_width_m'])} m，墙背竖直，墙后填土水平。
- 墙体重度 {fmt(w['gamma_wall'])} kN/m³，填土重度 {fmt(w['gamma_soil'])} kN/m³，内摩擦角 {fmt(w['phi_deg'])}°，墙背摩擦角 {fmt(w['delta_deg'])}°，路面附加荷载 {fmt(w['surcharge_kPa'])} kPa（折合土柱高 {fmt(w['h0_m'])} m），基底摩擦系数 {fmt(w['base_friction'])}（均为假定）。
- 库仑主动土压力系数 {fmt(w['Ka'])}；每延米土压力合力 {fmt(w['Ea_kN'])} kN，水平分力 {fmt(w['Ex_kN'])} kN，竖向分力 {fmt(w['Ey_kN'])} kN，作用点距基底 {fmt(w['arm_m'])} m。
- 墙身自重 {fmt(w['W_kN'])} kN，竖向力合计 {fmt(w['V_kN'])} kN；对墙趾的稳定力矩 {fmt(w['M_res_kNm'])} kN·m，倾覆力矩 {fmt(w['M_ovt_kNm'])} kN·m；基底最小压应力 {fmt(w['sigma_min_kPa'])} kPa。

{check_table(w['checks'])}

## 八、涵洞

- 位置 {c['station']}（中线虚构地面的低点）；设计洪水频率取 {fmt(c['return_period_years'])} 年一遇（S1 `Table 8.1.2` 对二级公路的规定）。
- 汇水面积 {fmt(c['catchment_km2'])} km²，主沟长 {fmt(c['flow_length_m'])} m，沟床平均坡度 {fmt(c['catchment_slope'])}，径流系数 {fmt(c['runoff_coefficient'])}（均为假定）。
- 汇流时间 {fmt(c['tc_min'])} min（Kirpich 公式），对应的假定暴雨强度 {fmt(c['intensity_mm_h'])} mm/h；推理公式得设计流量 {fmt(c['Q_m3s'])} m³/s。
- 钢筋混凝土箱涵净宽 {fmt(c['box_width_m'])} m、净高 {fmt(c['box_height_m'])} m，涵底纵坡 {fmt(c['barrel_slope_pct'])}%，糙率 {fmt(c['manning_n'])}（假定）。
- 临界水深 {fmt(c['hk_m'])} m（流速 {fmt(c['vk_ms'])} m/s），正常水深 {fmt(c['h0_m'])} m（流速 {fmt(c['v0_ms'])} m/s），属{c['slope_kind']}；按无压流、进口为控制断面计算，涵前水深 {fmt(c['headwater_m'])} m。
- 涵底高程 {fmt(c['invert_elev_m'])} m（取中线地面高程），该处路基设计高程 {fmt(c['road_elev_m'])} m；涵洞两侧各 {fmt(c['freeboard_reach_m'])} m 内路基边缘最低点 {fmt(c['lowest_edge_elev_m'])} m（{c['lowest_edge_station']}）。

{check_table(c['checks'])}

## 九、假定与未核实事项

依据栏写“假定值”的限值和所有土性、水文、交通参数都不是规范取值；未能核实的标准条文清单见 `docs/sources.md`。本摘要只说明计算过程，不能用于任何实际工程。
"""


def main():
    r = load_results()
    (ROOT / "README.md").write_text(readme(r), encoding="utf-8", newline="\n")
    (ROOT / "docs" / "design_note.md").write_text(design_note(r), encoding="utf-8", newline="\n")
    print("README.md and docs/design_note.md written")


if __name__ == "__main__":
    main()
