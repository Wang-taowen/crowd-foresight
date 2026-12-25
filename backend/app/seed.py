import json
import random
from . import db

QUESTIONS = [
    {
        "qkey": "Q1",
        "title": "中国机构能否在2026年1月1日前造出可用于规模量产的深紫外光刻机",
        "detail": "深紫外光刻机包含氟化氩浸没式路线，规模量产要求晶圆处理量不低于每小时140片。"
                  "共同假设为美国维持2024年末的出口管制措施。预测截止日为2024年11月30日，"
                  "事件期限为2026年1月1日。原型机不算达标，必须能够支撑芯片规模量产。",
        "event_deadline": "2026-01-01",
        "expert_prob": 0.25,
    },
    {
        "qkey": "Q2",
        "title": "中国机构能否在2030年1月1日前造出可用于规模量产的极紫外光刻机",
        "detail": "极紫外光刻机使用13.5纳米波长光源，规模量产要求晶圆处理量不低于每小时90片。"
                  "共同假设为美国维持2024年末的出口管制措施。预测截止日为2024年11月30日，"
                  "事件期限为2030年1月1日。仅有可运行的原型机不足以判定达标。",
        "event_deadline": "2030-01-01",
        "expert_prob": 0.10,
    },
]

EVIDENCE = [
    ("2018-11", "公开报道", "美国政府与荷兰使馆沟通极紫外设备对华出口许可，美国商务部开始研究用外国直接产品规则限制极紫外设备销售。", "Q1,Q2", 0.0),
    ("2019-06", "公开报道", "荷兰政府未向阿斯麦发放对华出口最先进极紫外光刻机的许可证，阿斯麦极紫外设备无法交付中国客户。", "Q2", 0.0),
    ("2022-10", "美国商务部", "美国产业与安全局出台规定，限制中国企业获取先进计算芯片与半导体制造设备，后续多轮加码。", "Q1,Q2", 0.0),
    ("2023-07", "日本政府", "日本对制造先进芯片所需的23项技术与材料实施出口限制，覆盖光刻配套环节。", "Q1,Q2", 0.05),
    ("2023-06", "荷兰政府", "荷兰实施先进半导体设备出口限制，阿斯麦浸没式深紫外光刻机对华出口需要申请许可。", "Q1", 0.05),
    ("2024-12", "美国商务部", "2024年12月美国扩大半导体制造设备出口管制，140家中国实体被列入清单，本题假设该套措施持续有效。", "Q1,Q2", 0.05),
    ("2024-09", "行业资料", "深紫外氟化氩浸没式光刻使用193纳米光源，属于成熟技术，多家供应商可以提供配套激光器，中国持有管制前购入的阿斯麦深紫外设备。", "Q1", 0.0),
    ("2024-09", "行业资料", "上海微电子装备已将600系列光刻机商业化，国产深紫外整机具备一定工程基础，但公开报道的最先进国产系统在分辨率与套刻精度上落后成熟厂商。", "Q1", 0.1),
    ("2024-10", "公开报道", "上海微电子SSA/800-10W等深紫外型号被报道取得进展，193纳米激光器与稳态微聚束方向也有研究投入。", "Q1,Q2", 0.2),
    ("2024-09", "行业资料", "阿斯麦与尼康历史上研发可比深紫外系统用时五至十年，阿斯麦极紫外系统研发耗时超过17年、投入约60亿欧元。", "Q1,Q2", 0.1),
    ("2024-09", "行业资料", "极紫外光源波长13.5纳米，系统集成复杂度远超深紫外，需要专用光学元件、光源、真空与控制系统的整体协同。", "Q2", 0.0),
    ("2024-09", "行业资料", "卡尔蔡司专用光学元件等极紫外关键部件受到严格管控，光刻胶等材料获取同样受限，日本企业曾尝试极紫外路线未获成功。", "Q2", 0.15),
    ("2024-10", "公开报道", "中国通过各项产业举措安排的半导体资金超过1500亿美元，半导体自主保障被列为国家优先事项。", "Q1,Q2", 0.1),
    ("2024-11", "公开报道", "中国出台约10万亿元人民币的经济刺激方案，宏观资源调动能力被部分预测者视为技术攻关的支撑条件。", "Q1,Q2", 0.45),
    ("2024-10", "公开报道", "中国在全球招募半导体专家，曾在阿斯麦等企业工作的华人工程师回流，海外招聘同时受到美国人员技术转移限制的约束。", "Q1,Q2", 0.25),
    ("2024-10", "科研机构公开信息", "中国科学院长春光机所、上海光机所具备光学研究基础，清华大学稳态微聚束项目持续推进，极紫外相关论文数量增长。", "Q2", 0.3),
    ("2024-10", "公开报道", "中国在5G、量子计算、电动汽车等战略领域实现过快速突破，部分预测者据此推断集中投入可以压缩光刻研发周期。", "Q1,Q2", 0.55),
    ("2024-11", "行业分析", "达到每小时140片或90片的量产处理量需要整机稳定性、良率与供应链协同，单点技术突破与规模量产之间存在工程鸿沟。", "Q1,Q2", 0.7),
]

REGIONS = [("美国", 34), ("加拿大及英澳新", 8), ("欧洲其他地区", 15), ("拉丁美洲及加勒比", 25), ("亚洲", 18)]
AGES = [("18-24岁", 28), ("25-36岁", 39), ("37-48岁", 14), ("49-60岁", 11), ("61岁以上", 8)]
EDUS = [("研究生经历", 38), ("大学经历", 57), ("其他", 5)]

SURNAMES = list("林沈顾陆叶苏程韩方白秦淮江夏周全吴郑王陈褚卫蒋韩杨朱秦尤许何吕施张孔曹严华金魏陶姜")
GIVEN = ["望舒", "澄江", "砚秋", "叙白", "既明", "疏桐", "知远", "静渊", "云舟", "照临",
         "汀兰", "沐阳", "其琛", "亦安", "书衡", "青岑", "南絮", "北渚", "西洲", "东篱",
         "听澜", "观棋", "拾光", "问渠", "嘉树", "明川", "清晏", "修竹", "远岫", "疏影"]

def weighted_pick(rng, table):
    total = sum(w for _, w in table)
    x = rng.uniform(0, total)
    acc = 0
    for name, w in table:
        acc += w
        if x <= acc:
            return name
    return table[-1][0]

def make_alias(rng, used):
    while True:
        alias = rng.choice(SURNAMES) + rng.choice(GIVEN)
        if alias not in used:
            used.add(alias)
            return alias

def seed_run(run_id, mode, seed=42):
    rng = random.Random(seed)
    n = 80 if mode == "full" else 12
    total_days = 35 if mode == "full" else 7
    n_pro = 50 if mode == "full" else 4
    used = set()
    rows = []
    for i in range(n):
        is_pro = 1 if i < n_pro else 0
        base_q1 = min(85, max(5, int(rng.gauss(32, 18))))
        base_q2 = min(90, max(5, int(rng.gauss(38, 20))))
        if is_pro:
            activity = rng.uniform(0.45, 0.8)
            comment_prop = rng.uniform(0.25, 0.5)
            update_threshold = rng.uniform(6, 12)
        else:
            activity = rng.uniform(0.12, 0.4)
            comment_prop = rng.uniform(0.05, 0.2)
            update_threshold = rng.uniform(10, 22)
        r = rng.random()
        if r < 0.65:
            join_frac = rng.uniform(0, 0.15)
        elif r < 0.88:
            join_frac = rng.uniform(0.15, 0.8)
        else:
            join_frac = rng.uniform(0.85, 0.97)
        join_day = max(1, min(total_days, int(join_frac * total_days) + 1))
        persona = {
            "base_q1": base_q1, "base_q2": base_q2,
            "activity": round(activity, 3),
            "comment_prop": round(comment_prop, 3),
            "update_threshold": round(update_threshold, 1),
            "external_view": round(rng.uniform(0.2, 0.9) if is_pro else rng.uniform(0, 0.5), 2),
        }
        rows.append((run_id, make_alias(rng, used), is_pro,
                     weighted_pick(rng, REGIONS), weighted_pick(rng, AGES), weighted_pick(rng, EDUS),
                     json.dumps(persona, ensure_ascii=False), join_day))
    rng.shuffle(rows)
    db.executemany(
        "INSERT INTO members(run_id,alias,is_pro,region,age_band,edu,persona,join_day) VALUES(?,?,?,?,?,?,?,?)",
        rows)
    for q in QUESTIONS:
        db.execute("INSERT INTO questions(run_id,qkey,title,detail,event_deadline,expert_prob) VALUES(?,?,?,?,?,?)",
                   (run_id, q["qkey"], q["title"], q["detail"], q["event_deadline"], q["expert_prob"]))
    db.execute("UPDATE runs SET member_count=? WHERE id=?", (n, run_id))

def seed_evidence():
    if db.query("SELECT id FROM evidence LIMIT 1"):
        return
    db.executemany(
        "INSERT INTO evidence(pub_date,source,summary,qkeys,unlock_frac) VALUES(?,?,?,?,?)",
        EVIDENCE)
