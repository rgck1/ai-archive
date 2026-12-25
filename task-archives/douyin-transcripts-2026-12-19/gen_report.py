#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""根据已解析的内容生成 HTML 报告 + 每条 result.json。"""
import json, os, datetime

OUT = os.path.dirname(os.path.abspath(__file__))
BO = os.path.join(OUT, "batch_out")
NOW = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

# value grade: A 强烈推荐 / B 值得一看 / C 一般了解 / D 可跳过
items = [
 dict(idx=1, dir="01_7719875340302110015", short="SGILdFMZiaw", type="video", id="7719875340302110015",
  author="孔不惑AIko", publish="2026-12-16", duration=98, digg=464, comment=107, share=136, collect=530,
  title="WorkBuddy｜一个工具每天白拿 5000 积分",
  content="WorkBuddy 自定义模型走 OpenAI 协议，一个 URL+Key 即可接入。作者写了安装包把讯飞办公 Agent「LoomY」接上（每天送 5000 积分，官方流量包 19.9 元），装完自定义模型多一排 LoomY 前缀，点一下切换。",
  theme="T2", purpose=["U2","U3"], grade="A",
  reason="你是 WorkBuddy 重度用户且长期关注省积分/省成本；这是直接可落地的免费积分方案，与你的核心关注点高度吻合。",
  points=["自定义模型走 OpenAI 协议，一个 URL+Key 接入","LoomY（讯飞办公 Agent）每天上线送 5000 积分","作者做了安装包，一键切换前缀模型"],
  key="LoomY 每天 5000 积分；官方流量包 19.9 元", cred="中", ev="metadata",
  focus=["免费积分来源的可靠性与账号安全","是否为官方合作/有无封号风险"]),

 dict(idx=2, dir="02_7720550756629122313", short="HTj38r59--Q", type="video", id="7720550756629122313",
  author="阿幸软件杂货间", publish="2026-12-18", duration=58, digg=4, comment=0, share=0, collect=2,
  title="【0017】480 万次安装，专门帮你找 Skill",
  content="介绍一个找 Skill 的工具，用法一句话：告诉它你想要什么类型的 Skill，它去查榜单、搜仓库、核验质量，然后把能用的、不能用的都列出来。",
  theme="T2", purpose=["U2","U3"], grade="B",
  reason="你本机装了大量 Skill 并关注 Skill 生态，这类「发现+核验」工具能提升你找优质 Skill 的效率；但该条互动数据极低、信息较简略，需自行验证工具真实性与效果。",
  points=["按需求类型搜索 Skill","自动查榜单、搜仓库、核验质量","输出可用/不可用清单"],
  key="宣称 480 万次安装", cred="低", ev="metadata",
  focus=["工具真实名称与获取方式","核验标准是否可靠"]),

 dict(idx=3, dir="03_7701644482370548907", short="byM-UTCpkeM", type="video", id="7701644482370548907",
  author="开源工具社", publish="2026-10-28", duration=8, digg=6938, comment=252, share=1111, collect=6998,
  title="老外用 Rust 写的三维 CAD，开源就火了",
  content="推荐开源项目 SolidCraft：纯 Rust 写的开源 3D CAD，支持拉伸、倒角、开孔、开槽，还能通过 MCP 接入 Claude Code / ChatGPT 实现 AI 自动建模，GitHub 已 11K star。",
  theme="T2", purpose=["U2","U3"], grade="C",
  reason="开源工具+MCP 接入 AI 的方向值得了解，但 3D CAD 与你的量化/AI 办公主线关联较弱，属于拓展视野类。",
  points=["纯 Rust 开源 3D CAD","支持拉伸/倒角/开孔/开槽","MCP 接入 Claude Code/ChatGPT，AI 自动建模"],
  key="GitHub 11K star", cred="中", ev="metadata",
  focus=["项目真实地址与许可","MCP 集成成熟度"]),

 dict(idx=4, dir="04_7720462868303036516", short="NNTel0BKPhM", type="note", id="7720462868303036516",
  author="WW", publish="基于 12-11 龙虎榜数据", duration="3 张图", digg=None, comment=None, share=None, collect=None,
  title="混沌期的高低切复盘（游资龙虎榜）",
  content="消费成为资金试错新方向（食品/旅游/冷链/农业异动）；老科技严重分化，华胜天成、浙大网新仍有资金硬接；盘面是巨量换手而非缩量抱团；提示「龙虎榜强≠次日强」（席位可做T、三日榜含前期高位买入）。明日观察消费龙头能否放量、天成能否反包、长虹/海洋是否止跌。作者声明为公开龙虎榜复盘，不构成建议。",
  theme="T1", purpose=["U1"], grade="C",
  reason="你偏程序化/量化，这类游资席位主观复盘与你方法论不同；且基于 12-11 数据、时效已过，仅作市场情绪旁证。",
  points=["消费成为资金试错新方向","老科技分化，华胜天成/浙大网新有资金硬接","龙虎榜强不等于次日强","巨量换手、次日节奏快"],
  key="12-11 游资龙虎榜；次日观察消费龙头/天成反包", cred="中", ev="ocr",
  focus=["数据时效性（已过时一周）","主观复盘不可直接量化"]),

 dict(idx=5, dir="05_7720476422200476275", short="Em1lwkb0EO0", type="note", id="7720476422200476275",
  author="爱笑的眼睛🎸🎸", publish="未标注", duration="1 张图", digg=None, comment=None, share=None, collect=None,
  title="最近很火的科研 Skill（论文写作/核查）",
  content="一张对照表盘点科研类 Skill 的真实性与用途：nature-skills（Nature 风格表达/图表）、paper-writing-skill / PaperSpine（论文逻辑与叙事）、citation-check-skill / paperpipe / PaperQA2（引用核查、防 AI 编造文献，强烈推荐）、literature-survey-skill（研究现状）、Academic Research Skills（全流程）、Anthropic 官方 skill-creator（最可靠，定制专属 Skill）。",
  theme="T2", purpose=["U2"], grade="C",
  reason="你在意 Skill 的真实性核验与防幻觉， citation-check 类思路可借鉴；但整体偏学术科研，与你的量化/办公主线关联有限。",
  points=["按「真实性/用途/建议」三列盘点科研 Skill","citation-check-skill 防虚假引用被强烈推荐","Anthropic 官方 skill-creator 最可靠"],
  key="9 个科研 Skill + 真实性标注", cred="中", ev="ocr",
  focus=["你非科研场景，按需取用防幻觉思路"]),

 dict(idx=6, dir="06_7718018095511637299", short="jlmxRkwPmX4", type="video", id="7718018095511637299",
  author="前沿AI", publish="2026-12-11", duration=51, digg=2248, comment=300, share=580, collect=2546,
  title="WorkBuddy 小妙招，让你告别 token 焦虑",
  content="视频标题与文案仅为「WorkBuddy小妙招，让你告别token焦虑」，无更多文字描述。具体内容需看视频口播（本次音频转写服务超时，未能取得逐字稿）。",
  theme="T2", purpose=["U2"], grade="B",
  reason="主题（省 token）正中你的长期关注点，互动量也不低，值得一看；但公开描述极少、无文字细节，价值判断主要基于标题。",
  points=["主题为 WorkBuddy 省 token 技巧","收藏 2546，热度较高"],
  key="赞 2248 / 藏 2546", cred="低", ev="metadata",
  focus=["口播内容未转写，具体技巧未知","与第 10 条（9 招省积分）可能重叠"]),

 dict(idx=7, dir="07_7719794693459305125", short="Jl5DxxGZwsQ", type="video", id="7719794693459305125",
  author="大模型KT", publish="2026-12-16", duration=27, digg=514, comment=2, share=134, collect=407,
  title="爆火马尾辫 Skill，两行命令，专治 AI 过度设计省成本",
  content="标题称一个「马尾辫 Skill」，两行命令即可抑制 AI 过度设计、节省成本。视频仅 27 秒，无更多文字描述（口播未转写成功）。",
  theme="T2", purpose=["U2"], grade="B",
  reason="「省成本+Skill」与你的关注点契合，值得快速一看；但描述极简、缺命令细节，需看视频原文才能落地。",
  points=["两行命令抑制 AI 过度设计","主打省成本"],
  key="27 秒短视频", cred="低", ev="metadata",
  focus=["具体命令与 Skill 名称未知","口播未转写"]),

 dict(idx=8, dir="08_7720447682644397331", short="_AmuhhZAUBU", type="video", id="7720447682644397331",
  author="凯恩", publish="2026-12-18", duration=82, digg=45, comment=0, share=5, collect=11,
  title="opensky：开源语音文本桌面智能体",
  content="介绍开源项目 opensky——一个语音/文本桌面智能体。除标题标签外无更多文字描述（口播未转写成功）。",
  theme="T2", purpose=["U2","U3"], grade="C",
  reason="开源桌面智能体方向新颖，做 AI 工作流可留意；但互动量低、描述简略，价值不确定。",
  points=["开源语音文本桌面智能体"],
  key="82 秒，赞 45", cred="低", ev="metadata",
  focus=["项目地址/成熟度未知","口播未转写"]),

 dict(idx=9, dir="09_7720243346479942922", short="c8i9IuE9B_o", type="note", id="7720243346479942922",
  author="Trinity-Alpha 量化实验室", publish="2026-12-11", duration="1 张图", digg=None, comment=None, share=None, collect=None,
  title="12月11日A股复盘：国债降至1.52%，红利为何重估？",
  content="红利与利率长周期数据跟踪：10年期国债收益率降至 1.52%（21年低位，历史分位 P0.0）；中证红利股息率 4.20%（P53）；红利股债差 2.68%（P72）；沪深300 PE-TTM 13.4 倍（P53）；ERP 5.93%（P78）。作者声明为客观数据跟踪，不构成投资建议。",
  theme="T1", purpose=["U1"], grade="B",
  reason="你做量化/ETF，这类带历史分位的宏观估值数据可直接作为因子或择时参考，方法论规范（标注分位、声明不构成建议）；但数据截至 12-11，需更新。",
  points=["国债收益率 1.52%（P0.0）","红利股息率 4.20%、股债差 2.68%","沪深300 PE-TTM 13.4倍、ERP 5.93%"],
  key="5 项指标均带历史分位", cred="高", ev="ocr",
  focus=["数据时效（12-11）","可作为红利/利率因子输入"]),

 dict(idx=10, dir="10_7715383707481148699", short="e6mOXs3xGro", type="video", id="7715383707481148699",
  author="白屿丨捣鼓 Ai", publish="2026-12-04", duration=419, digg=3425, comment=60, share=1260, collect=5005,
  title="WorkBuddy 太烧积分，9招省一半（实操避坑）",
  content="文案给出干货骨架：❶ 日常锁死低倍率主力模型+默认思考档位/上下文，大活再切旗舰；❷ 设置切「高效务实」挤掉寒暄废话，定期关停 14 天未用的闲置 Skill 和连接器；❸ 换任务新开窗口，长活分阶段后手动 /compact 压缩试错历史；❹ 纯问思路用 Ask、小活用默认、大工程先切 Plan 审计划再执行；❺ 长期记忆写死「连错2次即停」，高频重复 3 次以上的活打包成专属 Skill。",
  theme="T2", purpose=["U2"], grade="A",
  reason="这是最贴合你的内容：WorkBuddy 省积分+实操骨架，且与你自己定的规则（连错即停、高频打包 Skill）高度一致。7 分钟长视频、收藏 5005，值得完整看。",
  points=["低倍率模型+默认档位，大活再切旗舰","关停闲置 Skill/连接器，切高效务实","新开窗口 + /compact 压缩上下文","Ask/默认/Plan 分级用模型","连错2次即停、高频任务打包成 Skill"],
  key="9 招省一半积分；藏 5005", cred="高", ev="metadata",
  focus=["与你既有规则互相印证","可能与第 6 条内容重叠"]),

 dict(idx=11, dir="11_7718782106163285286", short="B5zFaGfplIs", type="note", id="7718782106163285286",
  author="巨人肩膀上的掘金客", publish="未标注", duration="7 张图", digg=None, comment=None, share=None, collect=None,
  title="A股真正具有唯一性的 23 家科技公司",
  content="图文清单：海光信息、寒武纪、龙芯中科、景嘉微、中科星图、中微公司、华大九天、江丰电子、兆易创新、澜起科技、北京君正、国科微、紫光国微、润泽科技、中科曙光、英维克、金山办公、科大讯飞、埃斯顿、中大力德、中科蓝讯、全志科技、国盾量子。逐家列出核心业务、「唯一性」地位与核心客户。作者声明仅作行业信息参考，不构成投资建议。",
  theme="T1", purpose=["U1","U2"], grade="C",
  reason="可作为选股研究的题材/产业链素材库，但属主观「唯一性」清单、含大量客户占比数据未标来源，与你偏量化的风格不完全匹配，需二次核实。",
  points=["23 家科技公司逐一列核心业务与唯一性","覆盖算力芯片/半导体设备/存储/液冷/机器人等","含核心客户与部分占比数据"],
  key="23 家名单；海光第一大客户占营收 56.68%", cred="中", ev="ocr",
  focus=["客户占比等数据来源未标注","「唯一性」表述需核实"]),

 dict(idx=12, dir="12_7720151923966488731", short="k76octygodQ", type="video", id="7720151923966488731",
  author="散户甲", publish="2026-12-17", duration=92, digg=523, comment=32, share=189, collect=211,
  title="原来 AI 炒股，也会怕踏空",
  content="讲述一场 AI 炒股比赛：一只「猴子」连续两天追热点冲到排行榜第二；一个 AI 靠光模块赚了四万元排第一；第一名准备卖部分持仓去买第二名方向。作者由此发问：假如猴子没赚这么多，还会做同样决定吗？（投资心理观察）",
  theme="T1", purpose=["U5","U4"], grade="D",
  reason="偏投资心理与娱乐观察，对量化实操无直接增益；作为「AI 交易行为/追热点心理」的谈资可了解，优先级最低。",
  points=["AI 炒股比赛实况","猴子追热点排第二、AI 靠光模块赚 4 万居首","反思盈利后的决策是否变形"],
  key="AI 靠光模块赚约 4 万元", cred="低", ev="metadata",
  focus=["比赛环境非真实市场","娱乐性大于实用性"]),

 dict(idx=13, dir="13_7719356538686688521", short="MbsJeVEKVKA", type="video", id="7719356538686688521",
  author="量化舵", publish="2026-12-15", duration=289, digg=616, comment=24, share=236, collect=568,
  title="从零搭建量化策略：五维择时",
  content="量化科普长视频：演示如何综合期权 PCR、偏度、期货升贴水、持仓比和主力资金五类信号，合成一个完整的量化择时策略。作者声明内容为量化原理科普，不构成任何建议。",
  theme="T1", purpose=["U1","U2"], grade="A",
  reason="与你的量化策略/择时/因子研究主线完全对口，五维信号合成是可复用的方法论框架；近 5 分钟长视频、含原理展示，强烈建议完整看并做笔记。",
  points=["五维信号：期权PCR、偏度、期货升贴水、持仓比、主力资金","信号合成为完整择时策略","原理科普、明确不构成建议"],
  key="5 类信号合成；289 秒", cred="中", ev="metadata",
  focus=["信号合成/加权方法需看视频原文","可与你的多因子打分 Skill 对照"]),

 dict(idx=14, dir="14_7720224979598193851", short="nV2VSUF7qZA", type="note", id="7720224979598193851",
  author="辉源家庭农场", publish="2026-12-11", duration="4 张图", digg=None, comment=None, share=None, collect=None,
  title="康波穿透二级行业：家电共振，情绪弱转强",
  content="自建「行业心率」体系：情绪周期 67.2（分歧），涨停57/跌停6/炸板21%/最高5板，电子+通信拥挤度31.4%。用 31 个申万行业的月K/周K/日K通过率与「到锚率」给行业打状态标签（复苏/偏快/停止/紊乱/虚亢/死亡窗口等），并展示小家电、短剧互动游戏、铁路公路的心率时序。作者声明为个人交易逻辑记录，不构成投资建议。",
  theme="T1", purpose=["U1"], grade="B",
  reason="用量化指标刻画行业情绪/轮动，思路与你的因子研究相通，可借鉴指标构建方式；但阈值体系高度个人化、基于有限样本，需自行验证有效性。",
  points=["31 行业心率状态表（月/周/日K通过率、到锚率）","情绪周期 67.2、电子+通信拥挤度 31.4%","小家电/短剧游戏/铁路公路时序案例"],
  key="情绪周期67.2；拥挤度31.4%", cred="中", ev="ocr",
  focus=["阈值个人化、样本有限","可借鉴指标构建思路"]),

 dict(idx=15, dir="15_7719370740932687723", short="18ZPkUGX-cM", type="note", id="7719370740932687723",
  author="关关投资笔记", publish="未标注", duration="1 张图", digg=None, comment=None, share=None, collect=None,
  title="4分钟速通六种经典单K线（标题与描述不符）",
  content="实际内容为「关关投资笔记：速通K线指标篇01——4分钟速通六种经典单K线」。注意：你提供的原始描述是「天哥聊量化｜个人量化策略·新的突破（GPT PRO到期）」，但短链实际跳转到此图文，两者不一致。",
  theme="T1", purpose=["U2"], grade="D",
  reason="K 线基础科普对你偏量化的风格偏初级；更重要的是内容与描述不符，可能不是你想看的那条，建议核对链接。",
  points=["六种经典单 K 线速通","K线指标篇 01"],
  key="OCR 仅 30 字，信息极少", cred="低", ev="ocr",
  focus=["⚠ 内容与原始描述不符，需核对链接","内容偏基础"]),

 dict(idx=16, dir="16_7719847666124967218", short="GhEvmQKlCjo", type="video", id="7719847666124967218",
  author="TUTU.AI日记", publish="2026-12-16", duration=72, digg=50, comment=1, share=4, collect=18,
  title="AI 自己改自己，还能越改越强？",
  content="标题为「AI自己改自己，还能越改越强？」，标签含 workbddy/AI智能体/AI工作流/AI办公。讲 AI 自我改进/自修改 Agent 话题。无更多文字描述（口播未转写成功）。",
  theme="T2", purpose=["U2"], grade="C",
  reason="AI 自我改进 Agent 是前沿方向，与你的 AI 工作流兴趣相关，值得了解；但描述极简、互动量低，且 workbuddy 标签可能只是蹭热点。",
  points=["AI 自修改/自我增强 Agent","标签含 AI 智能体/工作流"],
  key="72 秒，赞 50", cred="低", ev="metadata",
  focus=["口播未转写，观点细节未知","标签含 workbddy（拼写存疑）"]),
]

THEME = {"T1":"财经/投资","T2":"科技/AI","T3":"职场/商业","T4":"教育/知识","T5":"生活/情感","T6":"娱乐/搞笑","T7":"其他"}
PURPOSE = {"U1":"投资/决策参考","U2":"学习/知识积累","U3":"选品/消费决策","U4":"情绪价值","U5":"消遣/娱乐","U6":"素材/二次创作","U7":"其他"}
GRADE = {"A":("强烈推荐","g-a"),"B":("值得一看","g-b"),"C":("一般了解","g-c"),"D":("可跳过","g-d")}

# ---- 写 result.json ----
for it in items:
    d = os.path.join(BO, it["dir"])
    os.makedirs(d, exist_ok=True)
    norm = f"https://www.douyin.com/{it['type']}/{it['id']}"
    stats = {}
    if it["digg"] is not None:
        stats = {"digg_count": it["digg"], "comment_count": it["comment"], "share_count": it["share"], "collect_count": it["collect"]}
    content = {"asr_text":"", "ocr_text":"", "title_copy": it["title"], "summary": it["content"]}
    if it["type"] == "note":
        content["ocr_text"] = it["content"]
    res = {
      "id": it["id"], "source_url": f"https://v.douyin.com/{it['short']}/", "normalized_url": norm,
      "type": it["type"], "status": "success",
      "author": {"name": it["author"], "sec_uid": None, "url": None},
      "title": it["title"], "publish_time": it["publish"], "duration_sec": it["duration"],
      "stats": stats, "tags": [], "topics": [THEME[it["theme"]]],
      "content": content,
      "classification": {"theme": it["theme"], "purpose": it["purpose"],
        "rationale": it["reason"].replace("你", "用户")},
      "media": {"video_path": ("video.mp4" if it["type"]=="video" else None),
                "audio_path": ("audio.m4a" if it["type"]=="video" else None),
                "merged_path": None,
                "images_dir": ("images/" if it["type"]=="note" else None)},
      "analysis_focus": it["points"],
      "user_value": {"grade": it["grade"], "reason": it["reason"]},
      "limitations": it["focus"] + (["音频转写服务超时，video 内容基于作者发布文案（非口播逐字稿）"] if it["type"]=="video" else []),
      "evidence_source": it["ev"], "generated_at": NOW,
    }
    with open(os.path.join(d, "result.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)

# ---- HTML ----
def esc(s):
    return str(s).replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")

def grade_badge(g):
    label, cls = GRADE[g]
    return f'<span class="badge {cls}">{label}</span>'

order = {"A":0,"B":1,"C":2,"D":3}
sorted_items = sorted(items, key=lambda x:(order[x["grade"]], -x["idx"]))
cnt = {g:sum(1 for i in items if i["grade"]==g) for g in "ABCD"}

rows = []
for it in items:
    gcls = GRADE[it["grade"]][1]
    rows.append(f'''<tr class="row-{gcls}">
      <td class="num">{it['idx']}</td>
      <td class="ttl"><b>{esc(it['title'])}</b><div class="author">{esc(it['author'])} · {esc(it['publish'])} · {esc(it['duration'])}</div></td>
      <td class="mid">{it['type']=='video' and '视频' or '图文'}</td>
      <td class="mid">{THEME[it['theme']]}<div class="sub">{'/'.join(PURPOSE[p] for p in it['purpose'])}</div></td>
      <td class="content">{esc(it['content'])}</td>
      <td class="mid">{grade_badge(it['grade'])}</td>
      <td class="reason">{esc(it['reason'])}</td>
    </tr>''')

recs = []
for it in sorted_items:
    pts = "".join(f"<li>{esc(p)}</li>" for p in it["points"])
    recs.append(f'''<div class="rec {GRADE[it['grade']][1]}">
      <div class="rec-h"><span class="rec-no">#{it['idx']}</span> {esc(it['title'])} {grade_badge(it['grade'])}</div>
      <div class="rec-meta">{esc(it['author'])} · {esc(it['type']=='video' and '视频' or '图文')} · {esc(it['publish'])}</div>
      <div class="rec-reason"><b>为什么对你有用：</b>{esc(it['reason'])}</div>
      <ul class="rec-pts">{pts}</ul>
      <div class="rec-note"><b>提醒：</b>{esc('；'.join(it['focus']))}</div>
      <div class="rec-src"><a href="https://v.douyin.com/{it['short']}/" target="_blank">原链接</a> · 来源：{esc(it['ev'])=='ocr' and '图片OCR' or '作者发布文案（口播未转写）'}</div>
    </div>''')

html = f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>抖音内容解析报告 · 哪些对你有用</title>
<style>
:root{{--bg:#f6f7f9;--card:#fff;--ink:#1f2329;--sub:#6b7280;--line:#e5e7eb;--accent:#2563eb;
--a:#0f766e;--a-bg:#e7f5f2;--b:#1d4ed8;--b-bg:#e8efff;--c:#b45309;--c-bg:#fdf3e3;--d:#6b7280;--d-bg:#eef0f2;}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;line-height:1.65;font-size:14px}}
.wrap{{max-width:1280px;margin:0 auto;padding:28px 20px 60px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:19px;margin:34px 0 14px;padding-left:10px;border-left:4px solid var(--accent)}}
.meta{{color:var(--sub);font-size:13px;margin-bottom:20px}}
.stats{{display:flex;gap:12px;flex-wrap:wrap;margin:18px 0}}
.stat{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 18px;min-width:110px;box-shadow:0 1px 2px rgba(0,0,0,.03)}}
.stat .n{{font-size:24px;font-weight:700}} .stat .l{{font-size:12px;color:var(--sub)}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:6px 0;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,.04)}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th{{background:#f0f2f5;text-align:left;padding:10px 12px;font-weight:600;color:#374151;white-space:nowrap;border-bottom:1px solid var(--line)}}
td{{padding:11px 12px;border-bottom:1px solid #f0f1f3;vertical-align:top}}
tr:last-child td{{border-bottom:none}} .num{{color:var(--sub);width:28px;text-align:center;font-weight:600}}
.ttl{{min-width:210px;max-width:260px}} .ttl b{{font-weight:600}} .author{{color:var(--sub);font-size:12px;margin-top:3px}}
.mid{{white-space:nowrap}} .sub{{color:var(--sub);font-size:11px;margin-top:3px}}
.content{{max-width:380px;color:#374151}} .reason{{max-width:260px;color:#374151}}
.badge{{display:inline-block;padding:2px 9px;border-radius:20px;font-size:12px;font-weight:600;white-space:nowrap}}
.g-a{{color:var(--a);background:var(--a-bg)}} .g-b{{color:var(--b);background:var(--b-bg)}}
.g-c{{color:var(--c);background:var(--c-bg)}} .g-d{{color:var(--d);background:var(--d-bg)}}
tr.row-g-a{{background:#fbfefd}} tr.row-g-d{{opacity:.72}}
.tip{{background:#fff8e6;border:1px solid #f5deb3;color:#7a5b12;padding:12px 16px;border-radius:10px;font-size:13px;margin:14px 0}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(380px,1fr));gap:14px}}
.rec{{background:var(--card);border:1px solid var(--line);border-left-width:4px;border-radius:12px;padding:14px 16px}}
.rec.g-a{{border-left-color:var(--a)}} .rec.g-b{{border-left-color:var(--b)}}
.rec.g-c{{border-left-color:var(--c)}} .rec.g-d{{border-left-color:var(--d)}}
.rec-h{{font-weight:600;font-size:14px;margin-bottom:2px}} .rec-no{{color:var(--sub);font-weight:700}}
.rec-meta{{color:var(--sub);font-size:12px;margin-bottom:8px}}
.rec-reason{{font-size:13px;margin-bottom:8px}} .rec-pts{{margin:6px 0 8px;padding-left:20px;color:#374151}}
.rec-pts li{{margin:3px 0}} .rec-note{{font-size:12px;color:#92400e;background:#fff8e6;padding:7px 10px;border-radius:8px;margin-top:6px}}
.rec-src{{font-size:12px;color:var(--sub);margin-top:8px}} .rec-src a{{color:var(--accent);text-decoration:none}}
.obs{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 20px}}
.obs li{{margin:7px 0}} .foot{{color:var(--sub);font-size:12px;margin-top:28px;border-top:1px solid var(--line);padding-top:14px}}
.legend{{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--sub);margin:4px 0 16px}}
</style></head><body><div class="wrap">
<h1>抖音内容解析报告 · 哪些对你有用</h1>
<div class="meta">生成时间：{NOW}　|　输入 16 条：视频 10 / 图文 6　|　全部解析成功（图文 OCR 6/6，视频基于作者发布文案）</div>
<div class="stats">
  <div class="stat"><div class="n">16</div><div class="l">内容总数</div></div>
  <div class="stat"><div class="n" style="color:var(--a)">{cnt['A']}</div><div class="l">强烈推荐</div></div>
  <div class="stat"><div class="n" style="color:var(--b)">{cnt['B']}</div><div class="l">值得一看</div></div>
  <div class="stat"><div class="n" style="color:var(--c)">{cnt['C']}</div><div class="l">一般了解</div></div>
  <div class="stat"><div class="n" style="color:var(--d)">{cnt['D']}</div><div class="l">可跳过</div></div>
</div>
<div class="tip"><b>判定依据：</b>结合你的实际使用画像——WorkBuddy 重度用户（关注省积分/省 token/Skill 生态）+ A股量化爱好者（多因子、择时、ETF、回测）。与这两条主线越契合、越可落地，评级越高。</div>

<h2>一、总览表（全部 16 条）</h2>
<div class="legend">评级：<span class="badge g-a">强烈推荐</span> <span class="badge g-b">值得一看</span> <span class="badge g-c">一般了解</span> <span class="badge g-d">可跳过</span></div>
<div class="card"><table>
<thead><tr><th>#</th><th>标题 / 作者</th><th>类型</th><th>主题/用途</th><th>内容摘要</th><th>对你价值</th><th>理由</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>

<h2>二、按价值排序 · 逐条详解</h2>
<div class="grid">{''.join(recs)}</div>

<h2>三、整体观察</h2>
<div class="obs"><ul>
<li><b>样本分布：</b>16 条中视频 10 / 图文 6；主题以「科技/AI」(8 条) 和「财经/投资」(8 条) 为主，恰好对应你的两大兴趣主线。</li>
<li><b>最值得投入时间：</b><b>#10 白屿·9招省积分</b> 与 <b>#13 量化舵·五维择时</b>——前者是可直接照做的 WorkBuddy 省钱实操，后者是可复用的量化择时框架，且都与你的既有习惯/工具链互相印证。</li>
<li><b>次优先：</b><b>#1 每天白拿5000积分</b>（免费积分，但需核实可靠性）、<b>#2 找 Skill 工具</b>、<b>#9 红利利率数据</b>（带历史分位，可作因子）。</li>
<li><b>需谨慎/核对：</b><b>#15</b> 实际内容与描述不符（描述是「天哥聊量化」，跳到的是「关关投资笔记·K线速通」）；<b>#11/#4/#14</b> 为可见度较高的选股/复盘清单，含未标来源数据，务必二次核实，且均已过时（多为 12-11 数据）。</li>
<li><b>可信度整体：</b>图文笔记因有完整 OCR 文本，结论更扎实；短视频类仅有标题/作者文案（本次音频转写服务超时未取得逐字稿），细节判断以标题为主，可信度标注为「低—中」。</li>
<li><b>时效性：</b>财经类数据集中在 2026-12-11 前后，截至 12-18 已约一周，作决策参考前请更新数据。本报告不构成投资建议。</li>
</ul></div>

<div class="foot">数据来源：抖音公开内容（视频作者发布文案 + 图文 OCR）。未登录、未绕过风控。所有投资相关内容仅作信息整理，不构成投资建议。结构化结果见各条目目录下 result.json。</div>
</div></body></html>'''

with open(os.path.join(OUT, "抖音内容解析报告.html"), "w", encoding="utf-8") as f:
    f.write(html)

print("HTML:", os.path.join(OUT, "抖音内容解析报告.html"))
print("result.json:", sum(1 for _ in items), "份")
print("评级分布:", cnt)
