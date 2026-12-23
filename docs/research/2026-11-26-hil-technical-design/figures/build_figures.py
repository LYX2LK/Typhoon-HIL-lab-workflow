"""Render the technical diagrams as editable SVG and high-resolution PNG."""

from dataclasses import dataclass
from functools import lru_cache
from html import escape
from math import atan2, cos, hypot, sin
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


OUT = Path(__file__).resolve().parent
FONT_DIR = Path("C:/Windows/Fonts")
SCALE = 2
WIDTH = 1520
INK = "#152D43"
MUTED = "#455E72"
PALETTE = {
    "neutral": ("#F1F5F9", "#465F7A"),
    "knowledge": ("#F2EEF9", "#66438C"),
    "control": ("#FBF1E7", "#A25422"),
    "data": ("#E8F5F1", "#236A5E"),
    "method": ("#EAF2FB", "#255685"),
    "output": ("#E6EEF6", "#203E5D"),
}


@lru_cache
def font(size, bold=False):
    filename = "msyhbd.ttc" if bold else "msyh.ttc"
    return ImageFont.truetype(str(FONT_DIR / filename), size * SCALE)


@dataclass(frozen=True)
class Node:
    x: int
    y: int
    w: int
    h: int
    title: str
    body: tuple[str, ...]
    kind: str
    body_size: int = 25

    @property
    def bounds(self):
        return self.x, self.y, self.x + self.w, self.y + self.h


class Figure:
    def __init__(self, number, name, title, subtitle, height=1000):
        self.number = number
        self.name = f"{number:02d}-{name}"
        self.title = title
        self.subtitle = subtitle
        self.height = height
        self.nodes = []
        self.edges = []
        self.notes = []
        self.img = Image.new("RGB", (WIDTH * SCALE, height * SCALE), "#FFFFFF")
        self.draw = ImageDraw.Draw(self.img)
        self.svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img">',
            f"<title>{escape(title)}</title>",
            f"<desc>{escape(subtitle)}</desc>",
            '<rect width="100%" height="100%" fill="#FFFFFF"/>',
        ]

    def box(self, x, y, w, h, title, *body, kind="neutral", size=25):
        self.nodes.append(Node(x, y, w, h, title, body, kind, size))

    def link(self, *points, kind="neutral", dashed=False):
        assert len(points) >= 2 and all(a != b for a, b in zip(points, points[1:]))
        self.edges.append((points, kind, dashed))

    def note(self, x, y, label, kind="neutral", size=23):
        self.notes.append((x, y, label, PALETTE[kind][1], size))

    def _rect(self, bounds, fill, stroke=None, radius=0):
        scaled = tuple(round(v * SCALE) for v in bounds)
        self.draw.rounded_rectangle(scaled, radius=radius * SCALE, fill=fill, outline=stroke, width=2 * SCALE)
        x, y, right, bottom = bounds
        style = f' stroke="{stroke}" stroke-width="2"' if stroke else ""
        self.svg.append(f'<rect x="{x}" y="{y}" width="{right-x}" height="{bottom-y}" rx="{radius}" fill="{fill}"{style}/>')

    def _width(self, label, size, bold=False):
        return self.draw.textlength(label, font=font(size, bold)) / SCALE

    def _text(self, x, y, label, size, color=INK, bold=False, align="center", backing=False):
        width = self._width(label, size, bold)
        if align == "center":
            left, right = x - width / 2, x + width / 2
        else:
            left, right = x, x + width
        assert 0 < left < right < WIDTH and size / 2 < y < self.height - size / 2, (self.name, label, left, right, y)
        if backing:
            self._rect((left - 7, y - size * .62, right + 7, y + size * .62), "#FFFFFF", radius=3)
        self.draw.text((x * SCALE, y * SCALE), label, fill=color, font=font(size, bold),
                       anchor="mm" if align == "center" else "lm")
        anchor = "middle" if align == "center" else "start"
        weight = "700" if bold else "400"
        self.svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" dominant-baseline="central" '
                        f'font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" font-size="{size}" '
                        f'font-weight="{weight}" fill="{color}">{escape(label)}</text>')

    def _draw_edge(self, points, kind, dashed):
        color = PALETTE[kind][1]
        pixels = [(x * SCALE, y * SCALE) for x, y in points]
        if dashed:
            for (x1, y1), (x2, y2) in zip(pixels, pixels[1:]):
                length = hypot(x2 - x1, y2 - y1)
                for start in range(0, round(length), 20 * SCALE):
                    end = min(start + 12 * SCALE, length)
                    self.draw.line([(x1+(x2-x1)*t/length, y1+(y2-y1)*t/length) for t in (start, end)],
                                   fill=color, width=3 * SCALE)
        else:
            self.draw.line(pixels, fill=color, width=3 * SCALE, joint="curve")
        x, y = points[-1]
        px, py = points[-2]
        angle = atan2(y-py, x-px)
        tip = [(x, y), *( (x-14*cos(angle)+sign*6*sin(angle), y-14*sin(angle)-sign*6*cos(angle)) for sign in (-1, 1))]
        self.draw.polygon([(a*SCALE, b*SCALE) for a, b in tip], fill=color)
        dash = ' stroke-dasharray="12 8"' if dashed else ""
        route = " ".join(f"{a},{b}" for a,b in points)
        poly = " ".join(f"{a:.2f},{b:.2f}" for a,b in tip)
        self.svg.append(f'<polyline points="{route}" fill="none" stroke="{color}" stroke-width="3" stroke-linejoin="round"{dash}/>')
        self.svg.append(f'<polygon points="{poly}" fill="{color}"/>')

    def _check_geometry(self):
        for index, n in enumerate(self.nodes):
            l, t, r, b = n.bounds
            assert 20 <= l < r <= WIDTH - 20 and 130 <= t < b <= self.height - 50, (self.name, n)
            for other in self.nodes[:index]:
                x, y, a, c = other.bounds
                assert r <= x or a <= l or b <= y or c <= t, (self.name, n.title, other.title)
            for points, _, _ in self.edges:
                for (x1, y1), (x2, y2) in zip(points, points[1:]):
                    assert x1 == x2 or y1 == y2, (self.name, points)
                    vertical = x1 == x2 and l + 1 < x1 < r - 1 and min(y1,y2) < b - 1 and max(y1,y2) > t + 1
                    horizontal = y1 == y2 and t + 1 < y1 < b - 1 and min(x1,x2) < r - 1 and max(x1,x2) > l + 1
                    assert not (vertical or horizontal), (self.name, n.title, points)
        for x, y, label, _, size in self.notes:
            half_width = self._width(label, size) / 2 + 7
            pad = size * .62
            for n in self.nodes:
                a, b, c, d = n.bounds
                assert x+half_width <= a or x-half_width >= c or y+pad <= b or y-pad >= d, (self.name,label,n.title)

    def save(self, footer):
        self._check_geometry()
        self._rect((68, 34, 160, 82), "#183651", radius=8)
        self._text(114, 58, f"图 {self.number:02d}", 23, "#FFFFFF", True)
        self._text(183, 58, self.title, 42, bold=True, align="left")
        self._text(70, 110, self.subtitle, 25, MUTED, align="left")
        for points, kind, dashed in self.edges:
            self._draw_edge(points, kind, dashed)
        for n in self.nodes:
            fill, stroke = PALETTE[n.kind]
            self._rect(n.bounds, fill, stroke, radius=12)
            title_size = 30
            assert self._width(n.title, title_size, True) <= n.w - 24, (self.name, n.title)
            spacing = n.body_size + 9
            height = 39 + len(n.body) * spacing
            assert height <= n.h - 10, (self.name, n.title, height)
            y = n.y + (n.h-height)/2 + 19
            self._text(n.x+n.w/2, y, n.title, title_size, stroke, True)
            for i, line in enumerate(n.body):
                assert self._width(line, n.body_size) <= n.w-22, (self.name, n.title, line)
                self._text(n.x+n.w/2, y+38+i*spacing, line, n.body_size)
        for x, y, label, color, size in self.notes:
            self._text(x, y, label, size, color, backing=True)
        self._rect((70, self.height-48, 1450, self.height-46), "#CDD9E5")
        self._text(70, self.height-23, footer, 21, MUTED, align="left")
        self.img.save(OUT / f"{self.name}.png", dpi=(480, 480), optimize=True)
        (OUT / f"{self.name}.svg").write_text("\n".join([*self.svg, "</svg>"])+"\n", encoding="utf-8")


def overview():
    f = Figure(1, "system-architecture", "总体技术架构", "两项任务共享工程知识、模型服务和试验记录，各自维护决策与验证状态。", 1048)
    f.box(75, 161, 600, 114, "工程知识库", "审核的条款、接口、反馈链与关联案例", kind="knowledge")
    f.box(845, 161, 600, 114, "LLM 服务", "按任务配置模型、提示和工具协议", kind="method")
    f.box(468, 334, 584, 108, "决策编排", "按对象组装上下文并保存提案和依据", kind="control")
    f.box(75, 511, 600, 117, "任务一　测试生成与失效搜索", "用例和覆盖 → 选择新工况 → 复验反例", kind="method")
    f.box(845, 511, 600, 117, "任务二　数据分析与故障诊断", "动态规律、异常区间、类别和原因证据", kind="method")
    f.box(75, 742, 600, 122, "Typhoon 执行与性能监测", "先行 Virtual HIL，实体按板级接口迁移", "调度、捕获实际事件和波形、复算余量", kind="data")
    f.box(845, 742, 600, 122, "离线分析及受限查询工具", "数据对齐、特征、可查测点与证据更新", kind="data")
    f.box(75, 908, 600, 76, "已执行用例、覆盖与失效记录", kind="output")
    f.box(845, 908, 600, 76, "历史采集或公开台架数据", kind="data")
    f.link((373,275),(373,303),(610,303),(610,334),kind="knowledge")
    f.link((1145,275),(1145,303),(959,303),(959,334),kind="control")
    f.link((888,334),(888,275),kind="control")
    f.note(480,301,"适用条目",kind="knowledge")
    f.note(1052,303,"候选动作",kind="control")
    f.note(888,303,"模型请求",kind="control")
    f.link((610,442),(610,474),(373,474),(373,511),kind="control")
    f.link((912,442),(912,474),(1145,474),(1145,511),kind="control")
    f.link((272,628),(272,742),kind="control")
    f.link((515,742),(515,628),kind="data")
    f.link((1046,628),(1046,742),kind="control")
    f.link((1286,742),(1286,628),kind="data")
    f.note(272,685,"经校验工况",kind="control")
    f.note(515,685,"余量与响应",kind="data")
    f.note(1046,685,"分析请求",kind="control")
    f.note(1286,685,"数值证据",kind="data")
    f.link((675,802),(845,802),kind="data")
    f.note(760,778,"运行记录",kind="data")
    f.link((845,571),(675,571),kind="control",dashed=True)
    f.note(760,548,"确认后补测",kind="control")
    f.link((373,864),(373,908),kind="data")
    f.link((1145,908),(1145,864),kind="data")
    f.save("紫色为知识，棕色为决策或操作，绿色为观测和反馈。虚线为负责人确认后安排的复验。")


def task_one():
    f = Figure(3, "test-campaign", "任务一总体技术路线", "先生成与条款对应的用例，再依据实际响应选点，发现要求违反后复验。", 1010)
    x = [70, 424, 778, 1132]
    for left, title, lines, kind in [
        (x[0],"需求与对象能力",("条款、边界与允许事件",),"knowledge"),
        (x[1],"生成可执行用例",("规约、模板与参数校验",),"method"),
        (x[2],"组织初始覆盖",("必测点、组合与分区",),"method"),
        (x[3],"选择待测工况",("初始队列或反馈选点",),"control"),
    ]:
        f.box(left,160,318,114,title,*lines,kind=kind)
    for a,b in zip(x,x[1:]):
        f.link((a+318,217),(b,217))
    f.box(x[3],369,318,122,"调度与记录状态","核对版本、预算","与可执行配置",kind="control")
    f.box(x[2],369,318,122,"Typhoon 执行","确认事件施加","获取多通道采样",kind="data")
    f.box(x[1],369,318,122,"性能判定与见证","余量、状态、触发点","及动态响应摘要",kind="data")
    f.box(x[0],369,318,122,"登记覆盖和反馈","有效执行覆盖入账","错误与缺证单列",kind="data")
    f.link((1291,274),(1291,369),kind="control")
    for a,b in zip(x[1:],x):
        f.link((a,430),(b+318,430),kind="data")
    f.link((229,369),(229,315),(1114,315),(1114,251),(1132,251),kind="control")
    f.note(765,315,"继续时返回见证、余量与覆盖空缺",kind="control")
    f.box(x[0],587,318,128,"按目标与预算分支","有效违反、无违反","或结果待确认",kind="control")
    f.box(x[1],587,318,128,"反例复验","原配置复跑","记录实际事件和波形",kind="method")
    f.box(x[2],587,318,128,"局部对照","控制其他变量","寻找相邻满足与违反点",kind="method",size=23)
    f.box(x[3],587,318,128,"失效分析成果","复验与响应见证","局部区间及适用条件",kind="output")
    f.link((229,491),(229,587),kind="data")
    f.note(229,536,"本轮状态",kind="data")
    for a,b in zip(x,x[1:]):
        f.link((a+318,651),(b,651))
    f.box(70,811,672,112,"覆盖与最小余量","报告有效覆盖、未覆盖项、观测余量和成本",kind="output")
    f.box(778,811,672,112,"可供复核与分析的试验资产","用例、运行、波形、实际事件和判定依据",kind="output")
    f.link((229,715),(229,811),kind="data")
    f.note(229,760,"预算结束时汇报",kind="data")
    f.link((1291,715),(1291,811),kind="data")
    f.link((742,867),(778,867),kind="data")
    f.save("覆盖由实际有效执行确认。失败复验和局部对照针对已观察到的需求违反。")


def task_two():
    f = Figure(6, "analysis-and-diagnosis", "任务二总体技术路线", "数据从仿真或已有采集进入，经数值分析和异常检测后开展分类及原因诊断。", 1080)
    f.box(70,155,420,119,"任务一的运行记录","实际事件、波形与配置",kind="data")
    f.box(550,155,420,119,"历史或公开台架数据","原件、通道说明与来源域",kind="data")
    f.box(1030,155,420,119,"工程知识与健康资料","反馈链、测点、工况和参照",kind="knowledge")
    f.box(320,338,880,111,"观测包质量核对与时标对齐","区分指令、独立测量及控制器所见，登记采样、同步和缺测",kind="data")
    f.link((280,274),(280,306),(500,306),(500,338),kind="data")
    f.link((760,274),(760,338),kind="data")
    f.link((1240,274),(1240,306),(1020,306),(1020,338),kind="knowledge")
    f.box(70,533,420,126,"数值与动态行为分析","动态特征、健康偏差、残差","比较幅值、次序与运行阶段",kind="method")
    f.box(550,533,420,126,"定位异常事件","分工况阈值和持续性判定","输出起止时标、分数及通道",kind="method")
    f.box(1030,533,420,126,"异常事件包","初始特征、参照及数据质量","关联原始证据与可查测点",kind="data")
    f.link((510,449),(510,494),(280,494),(280,533),kind="data")
    f.link((490,596),(550,596),kind="data")
    f.link((970,596),(1030,596),kind="data")
    f.box(70,755,420,124,"规律与适用区间","独立工况复核效应","报告对照、离散度及限制",kind="output")
    f.box(550,755,420,124,"故障类别对照","同事件窗与同特征","专用分类器、LLM 各作判断",kind="method")
    f.box(1030,755,420,124,"候选原因及选证","机理预测、查询和更新","给出原因或未决及建议",kind="method")
    f.link((280,659),(280,755),kind="data")
    f.note(280,710,"分组对照",kind="data")
    f.link((1110,659),(1110,706),(760,706),(760,755),kind="data")
    f.link((1270,659),(1270,755),kind="data")
    f.box(70,930,1380,85,"成果　动态行为与规律 · 异常时间区间 · 类别结果 · 原因与证据",kind="output")
    for mid in (280,760,1240):
        f.link((mid,879),(mid,930),kind="data")
    f.save("以可复算的数值时序为主输入。分类对照与原因查询共享事件包，各自产出结果。")


def knowledge():
    f = Figure(2, "engineering-knowledge", "工程知识增强技术路线", "先审核发布，再在决策点检索。经复核的案例补充对象、工况和用途关联。", 1000)
    x = [70,424,778,1132]
    top = [
        ("工程资料与经验", "需求、接口和控制机理", "历史案例和专家意见"),
        ("拆解为知识条目", "事实、规则、机理与案例", "来源、版本、前提和单位"),
        ("工程审核", "核对范围、角色和出处", "用边界样例复核规则"),
        ("发布版本与索引", "需求/信号编号、别名", "机理关系和案例键"),
    ]
    for left, (title,*lines) in zip(x,top):
        f.box(left,159,318,126,title,*lines,kind="knowledge",size=23)
    for a,b in zip(x,x[1:]):
        f.link((a+318,222),(b,222),kind="knowledge")
    middle = [
        ("形成检索条件","任务、对象、版本与阶段","条款或症状、可用测点"),
        ("适用性过滤","排除错版本和不适用条目","必需条款按编号匹配"),
        ("补充机理与案例","关键词、别名及关系查询","按需试用语义重排"),
        ("返回知识与缺口","条目、前提与原出处","必需依据缺失时标记"),
    ]
    for left, (title,*lines) in zip(x,middle):
        f.box(left,382,318,126,title,*lines,kind="knowledge",size=23)
    for a,b in zip(x,x[1:]):
        f.link((a+318,445),(b,445),kind="knowledge")
    f.link((1291,285),(1291,332),(583,332),(583,382),kind="knowledge")
    f.note(930,332,"当前批次固定的知识版",kind="knowledge")
    f.box(70,603,318,118,"缺项或冲突确认","交工程人员修订或补录",kind="control",size=23)
    f.box(508,603,392,118,"用于任务一","映射规约、场景及测点","检验提案能否执行",kind="method",size=23)
    f.box(1058,603,392,118,"用于任务二","匹配健康组、提出原因预期","选择有区分力的证据",kind="method",size=23)
    f.link((583,508),(583,553),(229,553),(229,603),kind="control",dashed=True)
    f.link((1291,508),(1291,562),(704,562),(704,603),kind="knowledge")
    f.link((1376,508),(1376,603),kind="knowledge")
    f.box(421,813,588,114,"复核结案并建立案例关联","运行证据、专家判断、条目与工况用途",kind="data")
    f.box(1068,813,382,114,"后续检索使用关联","同对象同工况先取案例",kind="knowledge",size=23)
    f.link((704,721),(704,813),kind="data")
    f.link((1242,721),(1242,762),(875,762),(875,813),kind="data")
    f.link((1009,870),(1068,870),kind="knowledge")
    f.link((1259,927),(1259,940),(42,940),(42,445),(70,445),kind="knowledge",dashed=True)
    f.save("案例关联经人工复核后进入后续索引。条款与机理的内容修改按审核发布流程执行。")


def test_generation():
    f = Figure(4, "test-generation", "知识增强的测试生成原理", "把自然语言要求绑定到可执行模板、事件网格及独立监测判据。", 1015)
    x = [70,550,1030]
    f.box(x[0],159,420,114,"测试需求原文","条款编号、条件、限值和例外",kind="knowledge")
    f.box(x[1],159,420,114,"适用的机理与场景","反馈链、扰动类型、历史响应",kind="knowledge")
    f.box(x[2],159,420,114,"适配器能力","单位、许可变量、时钟和可采信号",kind="knowledge",size=24)
    f.box(x[0],362,420,127,"提取并确认规约","适用谓词、监测信号与窗口","缺失限值交工程人员确认",kind="method")
    f.box(x[1],362,420,127,"选择场景模板","LLM 或规则给出事件组合","绑定条款并预测响应方向",kind="method")
    f.box(x[2],362,420,127,"实例化工况参数","工程必测点、分区或扫描","生成速度、负载、间隔和次序",kind="method")
    for left in x:
        f.link((left+210,273),(left+210,362),kind="knowledge")
    for a,b in zip(x,x[1:]):
        f.link((a+420,425),(b,425),kind="control")
    f.box(x[2],588,420,127,"确定性合法性校验","单位、范围、事件网格与权限","能否观测实际事件和判定窗口",kind="control")
    f.box(x[1],588,420,127,"编译执行配置","模型/配置版、实际信号映射","独立判据和工具参数",kind="method")
    f.box(x[0],588,420,127,"交给执行与覆盖登记","用例 ID、条款 ID、组合与分区","执行后按真实事件确认覆盖",kind="output",size=24)
    f.link((1240,489),(1240,588),kind="control")
    f.link((1030,651),(970,651),kind="control")
    f.link((550,651),(490,651),kind="control")
    f.box(1030,819,420,114,"记录拒绝及修订条件","字段错误、不可观测或超范围",kind="control")
    f.link((1240,715),(1240,819),kind="control")
    f.note(1240,765,"非法或缺证",kind="control")
    f.link((1450,876),(1485,876),(1485,425),(1450,425),kind="control",dashed=True)
    f.box(70,819,900,114,"例　减速加载恢复用例","性能要求为末事件后 100 ms 内回到目标 ±50 rpm","有效判定需有至少 20 ms 稳定尾段，参数范围由适配器复核",kind="output",size=23)
    f.link((280,715),(280,819),kind="data")
    f.save("虚线为有预算时的修订。性能越限由运行数据触发，保留为有效测试发现。")


def hybrid():
    f = Figure(5, "hybrid-search", "LLM 与数值优化融合搜索", "外层决定试哪种场景和区域，内层消耗本批预算细化实际数值。", 1030)
    x = [70,550,1030]
    f.box(x[0],177,420,125,"受约束搜索空间","离散事件模式 × 连续参数域","初始覆盖、知识与历史状态",kind="knowledge")
    f.box(x[1],177,420,125,"LLM 或规则选区域","用见证及覆盖空缺提出假设","指定事件模式及可行子域",kind="method")
    f.box(x[2],177,420,125,"确定本批搜索范围","相同子域规则、初点和配额","确认合法后交给内层优化",kind="control")
    f.link((490,239),(550,239),kind="knowledge")
    f.link((970,239),(1030,239),kind="control")
    f.box(x[2],402,420,125,"内层数值选点","Dual Annealing 等产生候选","按网格去重，资源计数设硬限",kind="method",size=24)
    f.box(x[1],402,420,125,"校验、仿真与捕获","加载执行配置和监测信号","保存实际事件及数据状态",kind="data")
    f.box(x[0],402,420,125,"余量与见证复算","有效量值、违反或未判定","截尾与运行错误独立处理",kind="data")
    f.link((1240,302),(1240,402),kind="control")
    f.link((1030,465),(970,465),kind="control")
    f.link((550,465),(490,465),kind="data")
    f.link((373,527),(373,577),(1240,577),(1240,527),kind="data")
    f.note(805,577,"内层依据同目标的可评分余量更新",kind="data")
    f.box(x[0],680,420,124,"累计本批证据","最小余量、响应摘要与见证","有效覆盖和各项成本",kind="data")
    f.box(x[1],680,420,124,"按目标检查停止","首个有效违反或预算用尽","固定覆盖预算可继续取点",kind="control")
    f.box(x[2],680,420,124,"提交搜索结果","有效反例交复验","无反例时报告覆盖与余量",kind="output")
    f.link((70,472),(40,472),(40,743),(70,743),kind="data")
    f.link((490,742),(550,742),kind="data")
    f.link((970,742),(1030,742),kind="control")
    f.link((760,804),(760,894),(1486,894),(1486,149),(760,149),(760,177),kind="control")
    f.note(1095,894,"外层在预算内结合本批结果切换或细化区域",kind="control")
    f.save("外层对照替换规则与 LLM，保持内层算法、初点法和配额一致。")


def diagnosis():
    f = Figure(7, "evidence-guided-diagnosis", "知识增强的故障诊断原理", "以速度跌落为例，先说明不同原因各会看到什么，再由工具验证可查证据。", 1080)
    x = [70,550,1030]
    f.box(x[0],155,420,121,"异常事件包","实际负载时标、跌落窗","跟踪误差与开放测点",kind="data")
    f.box(x[1],155,420,121,"适用机理与先验","正常加载与速度/电流反馈偏置","如两路转速差的健康范围",kind="knowledge",size=24)
    f.box(x[2],155,420,121,"建立相容候选集","检查对象、拓扑与测点条件","同一症状可能支持多个候选",kind="method",size=24)
    f.link((490,215),(550,215),kind="data")
    f.link((970,215),(1030,215),kind="knowledge")
    f.box(x[2],377,420,126,"选证并预先记录预测","LLM 或规则选择测点与窗口","如同窗两路速度差是否越带",kind="method")
    f.box(x[1],377,420,126,"校验后调用只读工具","事件、测点差、频谱或残差","返回值、误差区间及原始窗",kind="data")
    f.box(x[0],377,420,126,"更新候选和证据","有适用且冲突的证据时排除原因","缺测、冲突和相容证据入账",kind="method",size=24)
    f.link((1240,276),(1240,377),kind="control")
    f.note(1240,323,"候选、可用证据和预算",kind="control")
    f.link((1030,440),(970,440),kind="control")
    f.link((550,440),(490,440),kind="data")
    f.box(x[0],643,420,130,"编排器检查停止条件","是否有区分性直接证据","是否还有可查观测和预算",kind="control")
    f.link((280,503),(280,643),kind="data")
    f.note(280,571,"相容集与证据状态",kind="data")
    f.box(x[1],604,420,110,"证据充分时结案","原因、见证窗、适用边界",kind="output")
    f.box(x[2],604,420,116,"例　比较两路转速","正常加载时差值应在健康带内","偏置可造成超带的持续差值",kind="knowledge",size=22)
    f.box(x[1],803,420,110,"证据不足或机制未覆盖","留存相容原因及证据缺口",kind="output")
    f.box(x[2],803,420,110,"提出补测或对照建议","注明哪项观测能改变判断",kind="control")
    f.link((490,677),(516,677),(516,659),(550,659),kind="data")
    f.link((490,734),(516,734),(516,858),(550,858),kind="data")
    f.link((970,858),(1030,858),kind="control",dashed=True)
    f.link((1240,503),(1240,604),kind="knowledge",dashed=True)
    f.link((280,773),(280,985),(1486,985),(1486,441),(1450,441),kind="control")
    f.note(863,985,"证据可区分且预算充足时，依据当前相容集继续选证",kind="control")
    f.save("定案依赖区分竞争原因的直接证据。补测建议转入试验计划，由负责人确认。")


def adaptation():
    f = Figure(8, "training-and-inference", "模型训练与推理技术架构", "知识在推理时给出当前依据，开发证据经审核后才形成可训练的监督样本。", 1000)
    x = [70,424,778,1132]
    top = [
        ("开发记录与专家依据", "案例、适用规则和失败轨迹", "保留原始证据的引用"),
        ("构建监督样本", "按源运行与对象分组", "审查答案、证据和缺测"),
        ("按错误选择适配", "检索正负例或决策 QLoRA", "原模型作为同条件对照"),
        ("评价与版本发布", "冻结留出及成本测量", "发布达标模型/检索版本"),
    ]
    for left, (title,*lines) in zip(x,top):
        f.box(left,167,318,130,title,*lines,kind="knowledge",size=23)
    for a,b in zip(x,x[1:]):
        f.link((a+318,231),(b,231),kind="knowledge")
    online = [
        ("任务上下文", "检索当前对象条目与工具", "加入工况或异常摘要"),
        ("本地或 API 推理", "按任务固定模型与模板", "识别适用条件、提出动作"),
        ("结构化候选动作", "工况、假设或查询", "携带选择理由与依据"),
        ("确定性工具网关", "限制字段、权限与预算", "通过校验后执行"),
    ]
    for left, (title,*lines) in zip(x,online):
        f.box(left,429,318,130,title,*lines,kind="method" if left != x[3] else "control",size=23)
    for a,b in zip(x,x[1:]):
        f.link((a+318,493),(b,493),kind="control")
    f.box(70,331,318,62,"已发布的知识与索引",kind="knowledge")
    f.link((220,331),(220,297),kind="knowledge")
    f.link((220,393),(220,429),kind="knowledge")
    f.link((1291,297),(1291,361),(583,361),(583,429),kind="knowledge")
    f.link((583,361),(388,361),kind="knowledge")
    f.note(982,361,"装载已评价的模型或检索版本",kind="knowledge")
    f.box(70,721,318,122,"筛选开发轨迹","保留失败、证据及人工复核","按数据来源隔离留出",kind="knowledge",size=23)
    f.box(550,721,420,122,"反馈加入当前上下文","数值、单位、窗口与错误状态","管理已知证据与剩余预算",kind="data")
    f.box(1132,721,318,122,"平台与数值工具","Typhoon 执行或","已采集证据查询",kind="data",size=23)
    f.link((1291,559),(1291,721),kind="control")
    f.note(1291,641,"受控调用",kind="control")
    f.link((1132,781),(970,781),kind="data")
    f.note(1051,755,"返回证据",kind="data")
    f.link((660,721),(660,640),(583,640),(583,559),kind="data")
    f.link((550,781),(388,781),kind="knowledge",dashed=True)
    f.link((70,782),(35,782),(35,230),(70,230),kind="knowledge",dashed=True)
    f.save("上为离线适配与发布，下为运行时推理与工具回调。虚线表示经筛选的开发轨迹回流。")


def behavior():
    f = Figure(9, "behavior-and-anomaly", "跨工况动态分析与异常检测", "同一观测包产出可复核的工况规律及带时标的异常事件。", 1090)
    f.box(70,154,660,112,"原始时序与实际事件","给定、反馈、负载、转速、转矩及电流按实有通道记录",kind="data",size=24)
    f.box(790,154,660,112,"同域健康数据与校准","按照对象、速度、负载、事件阶段和量测条件匹配",kind="knowledge",size=24)
    f.box(505,325,510,100,"按实际事件及阶段对齐","保留时钟误差、无参照和缺测状态",kind="data",size=24)
    f.link((400,266),(400,290),(621,290),(621,325),kind="data")
    f.link((1120,266),(1120,290),(898,290),(898,325),kind="knowledge")
    f.box(70,493,420,126,"动态指标","峰值、恢复、误差积分","稳态误差和有效振荡特征",kind="method")
    f.box(550,493,420,126,"相对健康的偏差","同类事件窗比较指标分布","保存健康带和参考来源",kind="method")
    f.box(1030,493,420,126,"物理残差及测点差","有参数时复算力矩平衡","同窗核对独立速度与反馈",kind="method")
    f.link((620,425),(620,458),(280,458),(280,493),kind="data")
    f.link((760,425),(760,493),kind="data")
    f.link((900,425),(900,458),(1240,458),(1240,493),kind="data")
    f.box(70,716,420,122,"跨工况比较","固定其余条件比较幅值、次序","用独立运行复核效应",kind="method",size=24)
    f.box(550,716,420,122,"构造检测输入","按工况标准化偏差和残差","携带原指标、状态与质量",kind="data")
    f.box(1030,716,420,122,"连续窗口判定","冻结阈值及最短持续时间","记录开始、确认和退出时刻",kind="method",size=24)
    f.link((235,619),(235,716),kind="data")
    f.link((430,619),(430,660),(625,660),(625,716),kind="data")
    f.link((760,619),(760,716),kind="data")
    f.link((1240,619),(1240,660),(895,660),(895,716),kind="data")
    f.link((970,777),(1030,777),kind="data")
    f.box(70,912,420,112,"规律及适用范围","对照工况、效应、波动与限制",kind="output",size=24)
    f.box(1030,912,420,112,"可追溯的异常事件","异常区间、通道、分数与证据窗",kind="output",size=24)
    f.link((280,838),(280,912),kind="data")
    f.link((1240,838),(1240,912),kind="data")
    f.save("跨工况规律经开发组复核后，可用于下一批健康参照建模和试验设计。")


if __name__ == "__main__":
    for figure in (overview, task_one, task_two, knowledge, test_generation, hybrid, diagnosis, adaptation, behavior):
        figure()
