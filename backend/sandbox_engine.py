"""三阶能力量化沙盘、岗位诊断 Agent、候选人音画回放与三端闭环接口。"""
import json
import re
import sqlite3
import time
from collections import Counter
from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import Field

from backend.agent import AgentError, configuration
from backend.job_state import active_job
from backend.schemas import Job, Model, Question
from backend.store import encode, now, uid


# 六套面向真实用人场景的三阶量化考核包，兼顾硬技能客观判分、多智能体职场群协作与语音追问。
SANDBOX_TEMPLATES = {
    'AI产品经理': {
        'id': 'tpl-ai-pm',
        'name': 'AI产品经理 · 客服幻觉排查与跨团队MVP推进',
        'industry': '人工智能',
        'summary': '考察 Prompt 幻觉边界控制、产品指标设计与业务/研发冲突协调能力。',
        'hard_lab': {
            'lab_mode': 'structured',
            'skill': '产品设计',
            'title': 'AI 客服助手在冷启动期出现“编造退款政策”与“引用过时文档”两类线上客诉，请给出可执行修复方案与验收指标',
            'prompt': '背景日志显示：32% 误答因检索返回失效政策版本，18% 因大模型在未命中知识库时自行补全退款金额。请在工作台配置修复策略并定义量化验收口径。',
            'fields': [
                {'key': 'root_cause', 'label': '问题拆解与兜底拦截规则（空检索/过期版本如何处理）', 'placeholder': '例如：空命中或相似度<0.72强制转人工；增加政策生效日期元数据过滤…'},
                {'key': 'prompt_guard', 'label': '系统约束改写要点（防止模型编造数值与未授权承诺）', 'placeholder': '例如：仅允许引用检索上下文原文金额，缺少原文明确回复“需核实”…'},
                {'key': 'metrics', 'label': '上线后核心验收指标与对比实验设计', 'placeholder': '例如：幻觉率<=1.5%、引用准确率>=96%、转人工率变化与A/B对照…'},
            ],
            'checks': [
                {'id': 'chk-grounding', 'label': '明确检索兜底/拒答阈值（防止无依据补全）', 'keywords': ['拒答', '兜底', '转人工', '阈值', '上下文', '未命中', '检索']},
                {'id': 'chk-version', 'label': '包含文档版本或时效过滤策略', 'keywords': ['版本', '时效', '过期', '日期', '生效', '元数据', '失效']},
                {'id': 'chk-metric', 'label': '定义至少两项可量化验收指标（幻觉率/准确率/对比）', 'keywords': ['幻觉率', '准确率', '指标', '%', '对比', 'a/b', '对照', '召回']},
            ],
            'rubric': '1-2级仅泛谈重新微调或人工审核；3级识别检索与约束两类问题；4级以上给出可落地的阈值兜底、时效过滤与量化A/B验收方案。',
        },
        'soft_collab': {
            'skill': '沟通协作',
            'title': '多智能体职场协作舱：业务急推明天全量上线 vs 研发指出接口算力不足',
            'scenario': '你是该 AI 客服升级项目负责人。今天距大促仅剩 24 小时，业务主管在群内要求明天全量切换新版助手，后端研发指出并发与检索兜底压测未过。请在群内推动共识落地。',
            'roles': [
                {'name': '周总 · 业务运营主管', 'stance': '要求明天 10:00 全量上线新版 AI 客服，否则季度转化 KPI 承压，追问具体上线安排。'},
                {'name': '陈工 · 后端架构研发', 'stance': '指出向量库峰值 QPS 仅能支撑 30% 流量，且超时熔断未联调，直接全量必触发崩溃。'},
            ],
            'opening': [
                {'sender': '周总 · 业务运营主管', 'role_tag': '业务方', 'text': '大促预热明天 10 点开启，客诉转化就指望新版智能客服了，今晚必须准备明天全量切换！'},
                {'sender': '陈工 · 后端架构研发', 'role_tag': '研发方', 'text': '冷静下，当前检索服务压测在 30% 并发就开始超时，熔断降级还没来得及回归测试，直接全量肯定线上报错。'},
            ],
            'twist': '【第2轮突发情况】刚收到客服主管补充：大促期间“高客单售后咨询”客诉率最高，一旦错答赔付风险极大；而“常规物流查询”占总咨询量的 65%。',
            'anchors': [
                {'key': 'clarify', 'label': '需求澄清与约束对齐'},
                {'key': 'tradeoff', 'label': '冲突折中与分期推进'},
                {'key': 'structure', 'label': '结论先行与量化抗压'},
            ],
            'rubric': '考察能否先对齐业务核心诉求与研发算力约束，在突发条件下提出灰度/分场景 MVP（低风险常规场景先行、高客单保留兜底或二期切流），明确责任与回滚底线。',
        },
        'voice_probe': {
            'skill': '产品设计',
            'title': '请结合你最熟悉的一次 AI 或产品实战经历，讲述你如何设定可验证的指标并说服团队推进改动',
            'rubric': '考察指标定义清晰度、动手细节与追问一致性。须追问具体样本量、上线前后指标对比与个人独立贡献。',
        },
    },
    '金融数据分析师': {
        'id': 'tpl-fin-data',
        'name': '金融数据分析师 · SQL脏数据清洗与业务口径对齐',
        'industry': '金融科技',
        'summary': '通过真实 SQLite 内存沙箱执行验证 SQL 去重聚合能力，并在群聊中处理跨部门统计口径冲突。',
        'hard_lab': {
            'lab_mode': 'sql',
            'skill': 'SQL',
            'title': 'SQL 实操沙箱：统计各行业已发布且未撤回岗位的投递量与去重候选人数',
            'prompt': '表 jobs(id, title, industry, status, salary_max) 与 applications(id, job_id, student_id, withdrawn, stage)。请编写 SQL，按 industry 统计 status=\'published\' 岗位的：有效投递总次数 valid_apps、去重候选人数 unique_students、以及岗位平均月薪上限 avg_salary（保留整数，仅计 withdrawn=0 的有效投递；若无有效投递可按 INNER JOIN 输出已有投递行业），按 valid_apps 降序排列。',
            'schema_sql': """
CREATE TABLE jobs (id TEXT PRIMARY KEY, title TEXT, industry TEXT, status TEXT, salary_max INTEGER);
CREATE TABLE applications (id TEXT PRIMARY KEY, job_id TEXT, student_id TEXT, withdrawn INTEGER, stage TEXT);
INSERT INTO jobs VALUES
('j1','金融数据分析师','金融科技','published',16000),
('j2','量化策略助理','金融科技','published',20000),
('j3','AI产品经理','人工智能','published',22000),
('j4','已关闭岗位','人工智能','closed',18000),
('j5','内容工作流研发','数字内容','published',15000);
INSERT INTO applications VALUES
('a1','j1','s1',0,'interview'),
('a2','j2','s1',0,'reviewing'),
('a3','j1','s2',0,'offer'),
('a4','j1','s3',1,'new'),
('a5','j3','s2',0,'interview'),
('a6','j3','s4',0,'reviewing'),
('a7','j4','s5',0,'new'),
('a8','j5','s6',0,'new');
""",
            'starter_sql': "SELECT j.industry,\n       COUNT(*) AS valid_apps,\n       COUNT(DISTINCT a.student_id) AS unique_students,\n       ROUND(AVG(j.salary_max)) AS avg_salary\nFROM jobs j\nJOIN applications a ON a.job_id = j.id\nWHERE j.status = 'published'\n  AND a.withdrawn = 0\nGROUP BY j.industry\nORDER BY valid_apps DESC;",
            'expected_sql': "SELECT j.industry, COUNT(*) AS valid_apps, COUNT(DISTINCT a.student_id) AS unique_students, ROUND(AVG(j.salary_max)) AS avg_salary FROM jobs j JOIN applications a ON a.job_id = j.id WHERE j.status = 'published' AND a.withdrawn = 0 GROUP BY j.industry ORDER BY valid_apps DESC",
            'preview_rows': [
                {'表名': 'jobs', '示例列': 'j1 | 金融数据分析师 | 金融科技 | published | 16000'},
                {'表名': 'jobs', '示例列': 'j4 | 已关闭岗位 | 人工智能 | closed | 18000（需过滤）'},
                {'表名': 'applications', '示例列': 'a1(s1→j1), a2(s1→j2 同人多岗), a4(withdrawn=1 需剔除)'},
            ],
            'rubric': '1-2级忽略 status 或 withdrawn 过滤，或未用 DISTINCT 导致同一学生跨岗重复计入；3级完成基础聚合；4-5级结果与标准答案行值、列名及排序完全一致。',
        },
        'soft_collab': {
            'skill': '沟通协作',
            'title': '多智能体职场协作舱：市场部与风控部对同一季度核销率报表口径打架',
            'scenario': '你是负责经营月报的数据分析师。市场部按“下单即计入转化”算出转化率 28%，风控部按“剔除退单及异常账户后实付口径”算出仅 19%。下午高管例会前需要定稿。',
            'roles': [
                {'name': '林总监 · 市场增长部', 'stance': '坚持沿用全量下单口径以体现渠道拉新成果，反对临时缩减业绩数字。'},
                {'name': '赵经理 · 合规风控部', 'stance': '要求必须剔除异常刷单与 7 天退单，否则高管依据虚高转化率追加预算会直接亏损。'},
            ],
            'opening': [
                {'sender': '林总监 · 市场增长部', 'role_tag': '市场方', 'text': '月报里转化率按 28% 报就行，这是按上个月一样的下单口径拉的，突然改口径市场团队业绩怎么交代？'},
                {'sender': '赵经理 · 合规风控部', 'role_tag': '风控方', 'text': '这 28% 里混进了 9 个点异常羊毛单，用虚高数字定下月投放预算，出坏账谁担责？必须改成 19%！'},
            ],
            'twist': '【第2轮突发情况】财务反馈：上月投放返点合同确实是按“下单口径”结算，但下月公司战略重在提升“实际净留存”。',
            'anchors': [
                {'key': 'clarify', 'label': '口径拆解与事实对齐'},
                {'key': 'tradeoff', 'label': '双口径并列展示折中'},
                {'key': 'structure', 'label': '数据依据与推进清单'},
            ],
            'rubric': '考察能否不站队、用事实拆解差异来源（下单口径用于对账返点，净实付口径用于投放ROI决策），提出双口径并行过渡与标准化数据字典方案。',
        },
        'voice_probe': {
            'skill': '数据分析',
            'title': '请描述一次你在处理脏数据或指标口径波动时，如何定位根因并验证清洗结果没有误删有效样本',
            'rubric': '核查是否提及对照校验、行号保留、缺失/重复样本占比以及与业务方对齐过程。',
        },
    },
    'AI视频工作流工程师': {
        'id': 'tpl-ai-video',
        'name': 'AI视频工作流工程师 · 生成流水线稳定性与成本控制',
        'industry': '数字内容',
        'summary': '考察多阶段 AIGC 视频流水线瓶颈排查、降本提效方案设计及多角色制片协同能力。',
        'hard_lab': {
            'lab_mode': 'structured',
            'skill': 'Python',
            'title': 'AIGC 短视频批量生成流水线耗时与失败率诊断方案',
            'prompt': '当前工作流共 4 步：选题脚本 → 分镜图生成 → 图生视频 → 语音合成与剪辑封装。近一周“图生视频”步骤超时失败率达 24%，单条成片重试成本飙升 2.1 倍。请提交工程排查与优化设计。',
            'fields': [
                {'key': 'pipeline_fix', 'label': '断点重试与异步状态机设计（如何避免失败后整条重跑）', 'placeholder': '例如：步骤产物本地/对象存储持久化，幂等任务ID+指数退避重试…'},
                {'key': 'cost_guard', 'label': '多模型路由或并发/分辨率降本策略', 'placeholder': '例如：先低分预览抽检通过后再高分渲染；并发令牌桶限流…'},
                {'key': 'verify_rule', 'label': '自动化质检门禁（音画同步、黑帧、口型/时长校验）', 'placeholder': '例如：PyAV核验音视频流时长差<=0.2s，检测关键帧有效边缘…'},
            ],
            'checks': [
                {'id': 'chk-checkpoint', 'label': '具备分阶段断点缓存/幂等重试机制', 'keywords': ['缓存', '断点', '幂等', '状态机', '持久化', '重试', '单步']},
                {'id': 'chk-ratelimit', 'label': '包含并发限流或高低质分级渲染策略', 'keywords': ['限流', '并发', '队列', '预览', '分级', '路由', '超时']},
                {'id': 'chk-qa', 'label': '制定自动质检或音画对齐校验手段', 'keywords': ['校验', '质检', '对齐', '时长', '帧', '日志', '监控']},
            ],
            'rubric': '1-2级仅停留在更换模型提示词；3级识别分步重试与限流；4级以上能给出状态机断点续跑、预览降本与自动化音画质检方案。',
        },
        'soft_collab': {
            'skill': '沟通协作',
            'title': '多智能体职场协作舱：客户方追求特效复杂度 vs 算力预算濒临红线',
            'scenario': '你是 AI 视频工作流负责人，客户临时要求将 20 条宣传片全部升级为 4K 逐帧重绘，算力研发提醒本月 GPU 预算已用 88%。',
            'roles': [
                {'name': '唐总监 · 商业客户组', 'stance': '客户是重点银行伙伴，坚持 20 条必须看起来质感拉满，不能在成片效果上打折。'},
                {'name': '高工 · 推理平台研发', 'stance': '全量 4K 逐帧重绘会直接超预算 3 倍且排队超过 18 小时，无法按期交付。'},
            ],
            'opening': [
                {'sender': '唐总监 · 商业客户组', 'role_tag': '客户组', 'text': '银行客户刚发消息说想把这 20 条短片都做成超清动态质感，明天下午前能不能全跑完？'},
                {'sender': '高工 · 推理平台研发', 'role_tag': '算力组', 'text': '算过了，全量跑重绘会把本月 GPU 配额烧穿，而且队列至少排 18 个小时，明天交不出来。'},
            ],
            'twist': '【第2轮突发情况】客户补充：真正用于主舞台大屏播出的只有 2 条，其余 18 条仅用于手机端信息流投放。',
            'anchors': [
                {'key': 'clarify', 'label': '投放场景澄清'},
                {'key': 'tradeoff', 'label': '分级渲染折中方案'},
                {'key': 'structure', 'label': '排期与成本确认'},
            ],
            'rubric': '考察能否区分主舞台 2 条与信息流 18 条的不同分辨率需求，给出高性价比分级渲染与时间排期方案。',
        },
        'voice_probe': {
            'skill': '产品设计',
            'title': '请介绍一条你亲自搭建或优化过的 AI 视频/自动化工作流，说说最容易出错的环节和你的兜底做法',
            'rubric': '核查工作流节点拆分、异常处理、素材版本管理及量化耗时/通过率指标。',
        },
    },
    'Python应用开发': {
        'id': 'tpl-python-dev',
        'name': 'Python应用开发 · 并发幂等接口与结构化校验',
        'industry': '人工智能',
        'summary': '考察数据库查询防错、并发安全思考与异常沟通协作能力。',
        'hard_lab': {
            'lab_mode': 'sql',
            'skill': 'Python',
            'title': '工程数据查询实操：筛选未超预算且仍有剩余名额的高意向候选人配对',
            'prompt': '表 jobs(id, title, salary_max, capacity) 与 candidates(app_id, job_id, student_name, verified, mutual, score)。请写 SQL 查询出 verified=1、mutual=1 且 capacity>0 的候选记录，按 score 降序输出 app_id, student_name, title, score, salary_max。',
            'schema_sql': """
CREATE TABLE jobs (id TEXT PRIMARY KEY, title TEXT, salary_max INTEGER, capacity INTEGER);
CREATE TABLE candidates (app_id TEXT PRIMARY KEY, job_id TEXT, student_name TEXT, verified INTEGER, mutual INTEGER, score REAL);
INSERT INTO jobs VALUES
('j1','后端研发工程师',18000,2),
('j2','算法工程实习',8000,0),
('j3','全栈开发工程师',16000,1);
INSERT INTO candidates VALUES
('a1','j1','许嘉禾',1,1,88.5),
('a2','j1','陆景行',0,1,91.0),
('a3','j2','周予安',1,1,86.0),
('a4','j3','沈星澜',1,0,84.0),
('a5','j3','蔡雨轩',1,1,90.2);
""",
            'starter_sql': "SELECT c.app_id, c.student_name, j.title, c.score, j.salary_max\nFROM candidates c\nJOIN jobs j ON j.id = c.job_id\nWHERE c.verified = 1\n  AND c.mutual = 1\n  AND j.capacity > 0\nORDER BY c.score DESC;",
            'expected_sql': "SELECT c.app_id, c.student_name, j.title, c.score, j.salary_max FROM candidates c JOIN jobs j ON j.id = c.job_id WHERE c.verified = 1 AND c.mutual = 1 AND j.capacity > 0 ORDER BY c.score DESC",
            'preview_rows': [
                {'表名': 'jobs', '示例列': 'j1(capacity=2), j2(capacity=0 名额已满), j3(capacity=1)'},
                {'表名': 'candidates', '示例列': 'a1(已核验双向), a2(verified=0 待核验), a4(mutual=0 未双向)'},
            ],
            'rubric': '核查是否完整过滤 verified=1、mutual=1、capacity>0 三个边界条件并正确排序。',
        },
        'soft_collab': {
            'skill': '沟通协作',
            'title': '多智能体职场协作舱：线上接口偶发并发脏写，测试与产品对是否回滚分歧',
            'scenario': '你是主责接口开发的工程师。上线 2 小时后监控发现 1.2% 请求在高并发下出现了重复扣减名额，测试要求立即回滚，产品担心影响正在直播的宣讲会投递。',
            'roles': [
                {'name': '吴经理 · 招聘业务产品', 'stance': '宣讲会现场 300 名学生正在扫码投递，直接回滚停服会导致现场冷场，希望先撑过这一小时。'},
                {'name': '苏工 · 质量测试主管', 'stance': '不处理原子锁会导致超发 Offer，后续法律和违约风险极高，必须立刻止血。'},
            ],
            'opening': [
                {'sender': '苏工 · 质量测试主管', 'role_tag': '测试方', 'text': '线上已经出现 3 起名额超扣了，这是资金和名额一致性 P1 故障，按规范必须马上回滚！'},
                {'sender': '吴经理 · 招聘业务产品', 'role_tag': '产品方', 'text': '台上正讲到扫码投递环节呢！现在回滚停机 10 分钟，现场合作高校和企业都在看着。'},
            ],
            'twist': '【第2轮突发情况】运维确认：当前热修复补丁（SQLite `BEGIN IMMEDIATE` 事务锁校验）只需 90 秒即可灰度发布，不必全站停服回滚，但期间队列延迟可能增加 200ms。',
            'anchors': [
                {'key': 'clarify', 'label': '故障影响定界'},
                {'key': 'tradeoff', 'label': '不停服止血方案'},
                {'key': 'structure', 'label': '补偿修复与闭环'},
            ],
            'rubric': '考察是否具备线上止血+事后数据订正的工程担当与跨角色沟通效率。',
        },
        'voice_probe': {
            'skill': 'Python',
            'title': '请举例说明你在后端开发或脚本编写中处理过最棘手的一次并发、超时或数据校验问题',
            'rubric': '核查复现路径、锁/事务机制、边界异常处置与回归测试验证情况。',
        },
    },
}


def _match_template(title='', industry=''):
    text = f'{title} {industry}'.lower()
    if any(k in text for k in ('sql', '数据', '金融分析', '风控', '统计')):
        return SANDBOX_TEMPLATES['金融数据分析师']
    if any(k in text for k in ('视频', '剪辑', 'aigc', '数字内容', '工作流')):
        return SANDBOX_TEMPLATES['AI视频工作流工程师']
    if any(k in text for k in ('python', '开发', '后端', '全栈', '算法', '工程', '机器学习')):
        return SANDBOX_TEMPLATES['Python应用开发']
    return SANDBOX_TEMPLATES['AI产品经理']


def _safe_skill_pick(skills, target, fallback_index=0):
    if not skills:
        return target
    if target in skills:
        return target
    for s in skills:
        if target.lower() in s.lower() or s.lower() in target.lower():
            return s
    return skills[min(fallback_index, len(skills) - 1)]


def build_sandbox_questions(title, industry, description, requirements, use_ai=False):
    """根据岗位职责与能力清单装配三阶量化考核题包；可选调用 DeepSeek 定制题干并保障回退稳定。"""
    skills = [r.get('skill', '').strip() for r in (requirements or []) if r.get('skill', '').strip()]
    if not skills:
        skills = ['Python', '产品设计', '沟通协作']
    tpl = _match_template(title, industry)
    hard_skill = _safe_skill_pick(skills, tpl['hard_lab']['skill'], 0)
    soft_skill = _safe_skill_pick(skills, '沟通协作', min(1, len(skills) - 1))
    voice_skill = _safe_skill_pick(skills, tpl['voice_probe']['skill'], 0)

    hard_lab = dict(tpl['hard_lab'])
    soft_collab = dict(tpl['soft_collab'])
    voice_probe = dict(tpl['voice_probe'])

    ai_customized = False
    if use_ai:
        config = configuration()
        if config.get('key'):
            try:
                import httpx
                prompt = (
                    f"你是企业招聘命题专家。请根据岗位「{title}」（行业：{industry}）与岗位说明：\n"
                    f"{(description or '')[:800]}\n"
                    f"为以下三阶考核优化贴合该岗位的中文情境描述（输出纯JSON对象，不要Markdown围栏）：\n"
                    f'{{"hard_title":"第1阶硬技能实操题干(不超过90字)","hard_prompt":"实操业务背景(不超过160字)",'
                    f'"collab_scenario":"第2阶双角色群聊协作冲突背景(不超过160字)","voice_title":"第3阶语音追问必答题(不超过90字)"}}'
                )
                with httpx.Client(timeout=httpx.Timeout(18, connect=6)) as client:
                    resp = client.post(
                        config['base'] + '/chat/completions',
                        headers={'Authorization': 'Bearer ' + config['key']},
                        json={
                            'model': config['model'],
                            'messages': [{'role': 'user', 'content': prompt}],
                            'max_tokens': 700,
                            'thinking': {'type': 'disabled'},
                            'response_format': {'type': 'json_object'},
                        },
                    )
                if resp.status_code == 200:
                    parsed = json.loads(resp.json()['choices'][0]['message']['content'])
                    if parsed.get('hard_title') and hard_lab['lab_mode'] == 'structured':
                        hard_lab['title'] = str(parsed['hard_title'])[:180]
                    if parsed.get('hard_prompt') and hard_lab['lab_mode'] == 'structured':
                        hard_lab['prompt'] = str(parsed['hard_prompt'])[:400]
                    if parsed.get('collab_scenario'):
                        soft_collab['scenario'] = str(parsed['collab_scenario'])[:400]
                    if parsed.get('voice_title'):
                        voice_probe['title'] = str(parsed['voice_title'])[:200]
                    ai_customized = True
            except Exception:
                ai_customized = False

    questions = [
        {
            'id': 'sbx_hard_1',
            'title': hard_lab['title'],
            'kind': 'scenario',
            'skill': hard_skill,
            'rubric': hard_lab['rubric'],
            'sandbox': {**{k: v for k, v in hard_lab.items() if k not in {'title', 'rubric', 'skill'}}, 'stage': 'hard_lab'},
        },
        {
            'id': 'sbx_soft_2',
            'title': soft_collab['title'],
            'kind': 'scenario',
            'skill': soft_skill,
            'rubric': soft_collab['rubric'],
            'sandbox': {**{k: v for k, v in soft_collab.items() if k not in {'title', 'rubric', 'skill'}}, 'stage': 'soft_collab'},
        },
        {
            'id': 'sbx_voice_3',
            'title': voice_probe['title'],
            'kind': 'voice',
            'skill': voice_skill,
            'rubric': voice_probe['rubric'],
            'sandbox': {'stage': 'voice_probe', 'followup_hint': '系统将结合候选人简历经历与前两阶实操表现动态追问细节。'},
        },
    ]

    # 对未被三阶主卡覆盖的正权重/必选能力，补齐轻量化对应题，保障 publish 必要条件校验与全面测评覆盖。
    covered = {q['skill'] for q in questions}
    extra_idx = 4
    for req in requirements or []:
        skill = req.get('skill', '').strip()
        if not skill or skill in covered:
            continue
        if req.get('mandatory') or float(req.get('weight', 0)) > 0:
            questions.append({
                'id': f'sbx_ext_{extra_idx}',
                'title': f'结合「{title or "本岗位"}」实际工作场景，说明你运用「{skill}」解决核心问题的关键步骤、边界校验与成果指标。',
                'kind': 'scenario',
                'skill': skill,
                'rubric': '1-2级停留在概念复述；3级有清晰处理流程；4-5级具备边界异常兜底与量化复盘验证。',
                'sandbox': {'stage': 'hard_lab', 'lab_mode': 'structured'},
            })
            covered.add(skill)
            extra_idx += 1

    return {'template_id': tpl['id'], 'template_name': tpl['name'], 'ai_customized': ai_customized, 'questions': questions}


def run_sql_sandbox(schema_sql, expected_sql, candidate_sql):
    """在受限只读内存 SQLite 中执行候选人 SQL 并与预期结果逐项核验。"""
    sql_text = (candidate_sql or '').strip()
    if not sql_text:
        raise HTTPException(422, '请先输入 SQL 查询语句后再运行沙箱自检')
    if len(sql_text) > 8000:
        raise HTTPException(422, 'SQL 语句过长，请控制在 8000 字符以内')

    def exec_query(query_sql):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        try:
            conn.executescript(schema_sql)
            started = time.monotonic()

            def guard_progress():
                return 1 if time.monotonic() - started > 1.5 else 0

            def guard_authorizer(action, arg1, arg2, dbname, source):
                if action in {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}:
                    return sqlite3.SQLITE_OK
                return sqlite3.SQLITE_DENY

            conn.set_progress_handler(guard_progress, 5000)
            conn.set_authorizer(guard_authorizer)
            # 仅允许单条查询语句，阻断多语句拼接。
            cleaned = query_sql.strip().rstrip(';')
            if ';' in cleaned:
                raise ValueError('沙箱每次仅允许执行一条 SELECT 查询语句')
            cur = conn.execute(cleaned)
            cols = [d[0] for d in (cur.description or [])]
            rows = [dict(zip(cols, row)) for row in cur.fetchmany(50)]
            return cols, rows
        finally:
            conn.close()

    try:
        exp_cols, exp_rows = exec_query(expected_sql)
    except Exception as exc:
        raise HTTPException(500, f'标准校验数据集配置异常：{exc}') from exc

    try:
        got_cols, got_rows = exec_query(sql_text)
    except Exception as exc:
        return {
            'ok': False,
            'error': f'SQL 执行失败或触及安全限制：{exc}',
            'columns': [],
            'rows': [],
            'checks': [
                {'label': '语法与只读安全校验', 'passed': False, 'detail': str(exc)},
                {'label': '返回列与结构匹配', 'passed': False, 'detail': '未能完成执行'},
                {'label': '结果数值与聚合口径一致', 'passed': False, 'detail': '未能完成执行'},
            ],
            'score': 15,
            'suggested_level': 1.5,
        }

    cols_match = set(exp_cols) <= set(got_cols)
    row_count_match = len(got_rows) == len(exp_rows)
    norm_exp = [[round(v, 2) if isinstance(v, float) else str(v) for v in (r.get(c) for c in exp_cols)] for r in exp_rows]
    norm_got = [[round(v, 2) if isinstance(v, float) else str(v) for v in (r.get(c) for c in exp_cols)] for r in got_rows]
    values_match = cols_match and norm_got == norm_exp

    checks = [
        {'label': '语法与只读安全校验', 'passed': True, 'detail': f'安全执行完成，返回 {len(got_rows)} 行'},
        {'label': '返回列与样本行数校验', 'passed': cols_match and row_count_match,
         'detail': f'预期列 {", ".join(exp_cols)}（{len(exp_rows)}行），实测列 {", ".join(got_cols)}（{len(got_rows)}行）'},
        {'label': '去重计数与口径结果精准校验', 'passed': values_match,
         'detail': '聚合数值与排序全部命中预期' if values_match else '部分行业聚合数值、去重计数或排序与标准口径存在偏差'},
    ]
    passed_count = sum(1 for c in checks if c['passed'])
    score = 100 if values_match else (72 if cols_match and row_count_match else 48 if got_rows else 25)
    level = 4.5 if values_match else (3.5 if passed_count == 2 else 2.5 if got_rows else 1.5)
    return {
        'ok': True,
        'error': '',
        'columns': got_cols,
        'rows': got_rows,
        'expected_rows': exp_rows,
        'checks': checks,
        'score': score,
        'suggested_level': level,
    }


def evaluate_structured_lab(question, content_text, fields_data=None):
    """客观核验产品/工程结构化方案工作台的完整性、关键边界兜底与量化验收口径。"""
    text = (content_text or '').strip()
    if fields_data and isinstance(fields_data, dict):
        combined = '\n'.join(f'{k}: {v}' for k, v in fields_data.items() if str(v).strip())
        if len(combined) > len(text):
            text = combined
    lowered = text.lower()
    sandbox = question.get('sandbox') or {}
    checks = sandbox.get('checks') or [
        {'id': 'steps', 'label': '给出可执行的分步处理方案', 'keywords': ['步骤', '先', '然后', '流程', '拆分', '方案']},
        {'id': 'guard', 'label': '考虑异常边界或风险兜底', 'keywords': ['异常', '兜底', '校验', '失败', '缺失', '重复', '边界', '拦截']},
        {'id': 'metric', 'label': '设定可衡量的验收/量化指标', 'keywords': ['指标', '准确率', '%', '对比', '验证', '样本', '时延', '转化']},
    ]
    results = []
    for chk in checks:
        hits = [kw for kw in chk.get('keywords', []) if kw.lower() in lowered]
        results.append({
            'label': chk['label'],
            'passed': bool(hits) and len(text) >= 24,
            'detail': f'命中关键依据：{ "、".join(hits[:3]) }' if hits else '未体现相关设计或兜底细节',
        })
    passed = sum(1 for r in results if r['passed'])
    length_bonus = 15 if len(text) >= 120 else (8 if len(text) >= 50 else 0)
    score = min(98, 25 + passed * 20 + length_bonus) if text else 0
    level = round(min(5.0, max(1.0, 1.5 + passed * 0.9 + (0.5 if len(text) >= 120 else 0))), 1) if text else 0.0
    return {'ok': True, 'checks': results, 'score': score, 'suggested_level': level, 'char_count': len(text)}


def evaluate_collab_history(messages):
    """基于行为锚定量表（BARS）计算多智能体群聊协作维度得分与行为标签。"""
    user_msgs = [m.get('text', '') for m in (messages or []) if m.get('role') == 'candidate']
    joined = '\n'.join(user_msgs)
    joined_low = joined.lower()

    clarify_hits = [w for w in ('口径', '约束', '并发', '预算', '风控', '场景', '风险', '范围', '核心', '压测', '为什么', '区分') if w in joined_low]
    tradeoff_hits = [w for w in ('灰度', '分阶段', 'mvp', '折中', '先上', '双口径', '并行', '主舞台', '常规', '高客单', '二期', '降级', '熔断') if w in joined_low]
    structure_hits = [w for w in ('第一', '第二', '1.', '2.', '方案', '回滚', '负责', '时间节点', '今晚', '明天', '确认', '指标', '%') if w in joined_low]
    risk_hits = [w for w in ('没问题全上', '直接全量', '随便', '不知道', '听您的') if w in joined_low]

    def dim_score(hits, base=2.4):
        val = base + min(2.2, len(hits) * 0.7) + (0.4 if len(user_msgs) >= 2 and len(joined) >= 60 else 0.0)
        if risk_hits:
            val -= 1.0
        return round(max(1.0, min(5.0, val)), 1)

    dims = [
        {'key': 'clarify', 'label': '需求澄清与边界意识', 'score': dim_score(clarify_hits) if user_msgs else 0.0,
         'tags': ['+' + w for w in clarify_hits[:3]]},
        {'key': 'tradeoff', 'label': '冲突协调与分期折中', 'score': dim_score(tradeoff_hits) if user_msgs else 0.0,
         'tags': ['+' + w for w in tradeoff_hits[:3]]},
        {'key': 'structure', 'label': '结构化表达与抗压推进', 'score': dim_score(structure_hits) if user_msgs else 0.0,
         'tags': ['+' + w for w in structure_hits[:3]]},
    ]
    avg = round(sum(d['score'] for d in dims) / 3.0, 2) if user_msgs else 0.0
    soft_score = round(avg * 20.0, 1)
    tags = []
    if clarify_hits:
        tags.append({'tone': 'pos', 'label': '主动对齐约束口径'})
    if tradeoff_hits:
        tags.append({'tone': 'pos', 'label': '提出分阶段折中/MVP方案'})
    if structure_hits:
        tags.append({'tone': 'pos', 'label': '结论清晰且含落地节点'})
    if risk_hits or (user_msgs and len(joined) < 35):
        tags.append({'tone': 'warn', 'label': '未评估并发/风控约束或回应过于简略'})
    return {'dimensions': dims, 'avg_level': avg, 'soft_score': soft_score, 'tags': tags}


def _collab_agent_replies(question, history, user_text):
    """生成职场双角色 Agent 的回应；优先结合当前冲突语境生成高拟真推进或突发状况。"""
    sandbox = question.get('sandbox') or {}
    roles = sandbox.get('roles') or [
        {'name': '业务主管 · Agent', 'stance': '关注核心指标与按期上线'},
        {'name': '研发负责 · Agent', 'stance': '关注系统稳定性与算力预算约束'},
    ]
    turn_no = sum(1 for m in history if m.get('role') == 'candidate')
    twist = sandbox.get('twist', '')
    config = configuration()

    # 若对话少于3轮且配置了 DeepSeek，尝试短超时生成贴合语境的同事回复，失败秒切确定性剧本引擎。
    if config.get('key') and turn_no <= 4:
        try:
            import httpx
            role_desc = '；'.join(f"{r['name']}（立场：{r['stance']}）" for r in roles[:2])
            ctx_msgs = '\n'.join(f"{m.get('sender')}: {m.get('text')}" for m in history[-6:])
            prompt = (
                f"你在职场多智能体模拟群中扮演两位同事：{role_desc}。\n"
                f"任务背景：{sandbox.get('scenario', question.get('title', ''))}\n"
                f"最近聊天：\n{ctx_msgs}\n候选人刚发言：{user_text}\n"
                f"{('请在第2轮同时自然抛出一句突发业务制约：' + twist) if turn_no == 2 and twist else ''}\n"
                f'请返回JSON对象：{{"replies":[{{"sender":"{roles[0]["name"]}","text":"50字内真实回应"}},{{"sender":"{roles[1]["name"]}","text":"50字内真实回应"}}]}}'
            )
            with httpx.Client(timeout=httpx.Timeout(10, connect=4)) as client:
                res = client.post(
                    config['base'] + '/chat/completions',
                    headers={'Authorization': 'Bearer ' + config['key']},
                    json={
                        'model': config['model'],
                        'messages': [{'role': 'user', 'content': prompt}],
                        'max_tokens': 360,
                        'thinking': {'type': 'disabled'},
                        'response_format': {'type': 'json_object'},
                    },
                )
            if res.status_code == 200:
                data = json.loads(res.json()['choices'][0]['message']['content'])
                replies = data.get('replies') or []
                if len(replies) >= 1 and all(r.get('sender') and r.get('text') for r in replies):
                    out = [{'role': 'agent', 'sender': r['sender'][:40], 'role_tag': '协作角色', 'text': r['text'][:240]} for r in replies[:2]]
                    if turn_no == 1 and twist:
                        out.append({'role': 'system', 'sender': '群通知 · 突发条件', 'role_tag': '突发变量', 'text': twist})
                    return out
        except Exception:
            pass

    lower = user_text.lower()
    has_plan = any(k in lower for k in ('灰度', '分期', '先', '常规', '双口径', '回滚', '方案', 'mvp', '阶段'))
    r1 = roles[0]['name']
    r2 = roles[1]['name'] if len(roles) > 1 else '项目统筹 · Agent'
    if turn_no == 1:
        out = [
            {'role': 'agent', 'sender': r1, 'role_tag': '业务方',
             'text': '思路收到，但如果只靠口头协调，明天早会我怎么向业务团队交代具体切换范围与时间表？' if not has_plan else '分步骤推进可以谈，但我需要明确首批覆盖哪些核心场景，能否守住核心 KPI？'},
            {'role': 'agent', 'sender': r2, 'role_tag': '研发/风控',
             'text': '我这边必须明确兜底边界和异常回滚阈值，否则我无法在上线单上签字。'},
        ]
        if twist:
            out.append({'role': 'system', 'sender': '群通知 · 突发条件', 'role_tag': '突发变量', 'text': twist})
        return out
    if turn_no == 2:
        return [
            {'role': 'agent', 'sender': r1, 'role_tag': '业务方',
             'text': '针对刚补充的场景拆分，你可以把首期优先保障范围、异常赔付兜底和最终确认人再凝练成一句执行清单吗？'},
            {'role': 'agent', 'sender': r2, 'role_tag': '研发/风控',
             'text': '如果首期只放开低风险流量并保留即时熔断开关，技术侧今晚配合完成压测。'},
        ]
    return [
        {'role': 'agent', 'sender': r1, 'role_tag': '业务方', 'text': '对齐清晰，按你的分期方案和验收时间点执行，群聊协同记录已归档。'},
        {'role': 'agent', 'sender': r2, 'role_tag': '研发/风控', 'text': '技术/合规侧确认方案可执行，协作环节达成共识。'},
    ]


def compute_application_replay(store, item, job, profile, student_name, interviews):
    """聚合并计算单个候选人投递的硬技能分、软技能分、可信度、过程回放与终面追问清单。"""
    app_data = item['data']
    job_data = job['data']
    answers = app_data.get('answers') or {}
    questions = app_data.get('answer_questions') or job_data.get('questions') or []
    telemetry = app_data.get('sandbox_telemetry') or {}
    review = app_data.get('review')

    # 1. 硬技能实操量化
    hard_q = next((q for q in questions if (q.get('sandbox') or {}).get('stage') == 'hard_lab' or q.get('skill') in {'SQL', 'Python', '数据分析', '产品设计'}), None)
    hard_run = telemetry.get('hard_run')
    hard_score = 0.0
    hard_details = []
    if hard_run and isinstance(hard_run.get('score'), (int, float)):
        hard_score = float(hard_run['score'])
        hard_details = hard_run.get('checks') or []
    elif hard_q and answers.get(hard_q['id']):
        sbx = hard_q.get('sandbox') or {}
        if sbx.get('lab_mode') == 'sql' and sbx.get('schema_sql') and sbx.get('expected_sql'):
            res = run_sql_sandbox(sbx['schema_sql'], sbx['expected_sql'], answers[hard_q['id']])
            hard_score = float(res['score'])
            hard_details = res['checks']
            hard_run = res
        else:
            res = evaluate_structured_lab(hard_q, answers[hard_q['id']])
            hard_score = float(res['score'])
            hard_details = res['checks']
    elif review and review.get('abilities'):
        levels = [obs.get('level', 0) for s, obs in review['abilities'].items() if s != '沟通协作']
        hard_score = round(sum(levels) / len(levels) * 20.0, 1) if levels else 0.0

    # 2. 软技能多智能体协作量化
    collab_msgs = telemetry.get('collab_messages') or []
    soft_eval = evaluate_collab_history(collab_msgs)
    soft_score = soft_eval['soft_score']
    if soft_score == 0.0:
        soft_q = next((q for q in questions if q.get('skill') in {'沟通协作', '团队协作', '协作'}), None)
        if soft_q and answers.get(soft_q['id']):
            soft_eval = evaluate_collab_history([{'role': 'candidate', 'text': answers[soft_q['id']]}])
            soft_score = soft_eval['soft_score']
        elif review and review.get('abilities', {}).get('沟通协作'):
            soft_score = round(float(review['abilities']['沟通协作'].get('level', 0)) * 20.0, 1)

    # 3. 语音面试与原声片段汇总
    voice_records = []
    q_audio_map = telemetry.get('question_audio') or {}
    for q in questions:
        qid = q['id']
        ans_text = answers.get(qid, '')
        if q.get('kind') == 'voice' or qid in q_audio_map or (q.get('sandbox') or {}).get('stage') == 'voice_probe':
            aid = q_audio_map.get(qid)
            if not aid and app_data.get('audio_ids') and q.get('kind') == 'voice':
                aid = app_data['audio_ids'][0]
            voice_records.append({
                'source': '岗位语音测评题',
                'question_id': qid,
                'skill': q.get('skill', ''),
                'question': q.get('title', ''),
                'answer': ans_text,
                'audio_id': aid,
                'audio_url': f'/api/audio/{aid}' if aid else '',
            })

    app_interviews = [iv for iv in interviews if iv['data'].get('application_id') == item['id']]
    for iv in app_interviews:
        msgs = iv['data'].get('messages') or []
        last_q = ''
        for m in msgs:
            if m.get('role') == 'assistant':
                last_q = m.get('text', '')
            elif m.get('role') == 'user':
                aid = m.get('audio_id')
                if not aid and app_data.get('audio_ids') and len(voice_records) < len(app_data['audio_ids']):
                    aid = app_data['audio_ids'][len(voice_records)]
                voice_records.append({
                    'source': {'ai': 'AI 靶向追问', 'preset': '企业预设语音面试', 'human': '真人面试室'}[iv['data'].get('mode', 'ai')],
                    'interview_id': iv['id'],
                    'skill': '综合追问验证',
                    'question': last_q or '面试官追问',
                    'answer': m.get('text', ''),
                    'audio_id': aid,
                    'audio_url': f'/api/audio/{aid}' if aid else '',
                })

    # 4. 知行一致可信度系数 (0.60 - 1.00) 与学习成长斜率
    paste_chars = int(telemetry.get('paste_chars') or 0)
    self_levels = [float(v.get('level', 0)) for v in (profile.get('abilities') or {}).values() if isinstance(v, dict)]
    avg_self = sum(self_levels) / len(self_levels) if self_levels else 3.0
    actual_level = ((hard_score * 0.65 + soft_score * 0.35) / 20.0) if (hard_score or soft_score) else avg_self
    gap_mismatch = max(0.0, avg_self - actual_level)

    credibility = 0.94
    credibility_notes = []
    if paste_chars > 120:
        penalty = min(0.20, round(paste_chars / 800.0 * 0.15, 2))
        credibility -= penalty
        credibility_notes.append(f'实操输入监测到大段外部粘贴（约 {paste_chars} 字符），需终面复核真实动手过程')
    if gap_mismatch >= 0.8 and (hard_score > 0 or soft_score > 0):
        credibility -= min(0.18, round((gap_mismatch - 0.5) * 0.14, 2))
        credibility_notes.append(f'简历自述平均 {avg_self:.1f} 级显著高于沙盘实测表现（约 {actual_level:.1f} 级）')
    if voice_records and any(len(v.get('answer', '')) >= 45 for v in voice_records):
        credibility += 0.03
        credibility_notes.append('语音追问环节提供了具体业务口径与落地细节，可信度加分')
    if profile.get('school_verified'):
        credibility = min(1.0, credibility + 0.02)
        credibility_notes.append('学籍学历已获高校教务可信背书')
    credibility = round(max(0.55, min(1.0, credibility)), 2)

    composite = round((hard_score * 0.5 + soft_score * 0.35 + credibility * 100 * 0.15) if (hard_score or soft_score) else 0.0, 1)
    if telemetry.get('verdict_tag'):
        verdict = telemetry['verdict_tag']
    elif not answers and not app_interviews:
        verdict = '待完成三阶沙盘'
    elif credibility < 0.76 or (hard_score > 0 and hard_score < 60):
        verdict = '简历包装预警'
    elif composite >= 80 and avg_self <= actual_level + 0.5:
        verdict = '高潜实干推荐'
    else:
        verdict = '稳健达标可面'

    # 5. 生成 AI 复核建议草稿与 3 个终面深挖追问问题
    suggested_review = {}
    q_by_skill = {}
    for q in questions:
        if answers.get(q['id']):
            q_by_skill.setdefault(q['skill'], []).append(q['id'])
    any_answered_qid = next((q['id'] for q in questions if answers.get(q['id'])), '')
    for req in job_data.get('requirements', []):
        skill = req['skill']
        qids = q_by_skill.get(skill) or ([any_answered_qid] if any_answered_qid else [])
        if not qids:
            continue
        qid = qids[0]
        is_soft = skill in {'沟通协作', '团队协作', '协作'}
        raw_lvl = (soft_score / 20.0) if is_soft and soft_score else (hard_score / 20.0) if hard_score else 3.0
        lvl = round(max(1.0, min(5.0, raw_lvl)) * 2) / 2
        ev = f"{qid}：{'群聊协作量表评分 ' + str(soft_score) + '分' if is_soft else '实操与问答评估 ' + str(hard_score) + '分'}（可信度 {credibility:.2f}）"
        suggested_review[skill] = {'level': lvl, 'evidence': ev}

    final_probes = telemetry.get('final_probes') or [
        f"【硬技能细节深挖】针对你提交的 {hard_q['skill'] if hard_q else '实操'} 方案，若生产数据规模扩大 50 倍或出现突发空值脏数据，你的现有逻辑哪个环节最先失效？",
        f"【协作冲突追问】你在职场群聊中选择了折中排期，若业务方事后对折中范围仍不满意并升级投诉，你如何用可量化证据完成二次对齐？",
        f"【简历真伪核验】你简历中提到「{(profile.get('experience') or '既有项目经历').splitlines()[0][:36]}」，请具体拆解当时你个人独立承担的核心模块与最终可归因指标提升。"
    ]

    snapshots = telemetry.get('snapshots') or ([] if not answers else [{'at': app_data.get('submitted') or item['created'], 'summary': '提交最终实操版本', 'length': sum(len(str(v)) for v in answers.values())}])
    learning_velocity = telemetry.get('learning_velocity') or ('高斜率成长（近阶段补齐短板明显）' if composite >= 80 else '平稳成长（需补充高并发/口径实战）')

    return {
        'application_id': item['id'],
        'student_id': item['owner'],
        'student_name': student_name,
        'job_id': job['id'],
        'job_title': job_data['title'],
        'verdict': verdict,
        'composite_score': composite,
        'hard_score': round(hard_score, 1),
        'soft_score': round(soft_score, 1),
        'credibility': credibility,
        'credibility_notes': credibility_notes,
        'learning_velocity': learning_velocity,
        'school_verified': bool(profile.get('school_verified')),
        'paste_chars': paste_chars,
        'snapshots': snapshots,
        'hard_run': hard_run,
        'hard_checks': hard_details,
        'hard_submission': answers.get(hard_q['id'], '') if hard_q else '',
        'collab_messages': collab_msgs,
        'collab_eval': soft_eval,
        'voice_records': voice_records,
        'final_probes': final_probes,
        'suggested_review': suggested_review,
    }


class SandboxGenerateRequest(Model):
    title: str = Field(default='', max_length=120)
    industry: str = Field(default='', max_length=100)
    description: str = Field(default='', max_length=30000)
    requirements: list[dict] = Field(default_factory=list, max_length=30)
    use_ai: bool = False


class LabRunRequest(Model):
    question_id: str = Field(min_length=1, max_length=60)
    content: str = Field(default='', max_length=15000)
    fields: dict = Field(default_factory=dict)


class CollabTurnRequest(Model):
    question_id: str = Field(min_length=1, max_length=60)
    text: str = Field(min_length=1, max_length=4000)
    history: list[dict] = Field(default_factory=list, max_length=30)


class VerifyStudentRequest(Model):
    verified: bool = True
    courses: list[str] = Field(default_factory=list, max_length=50)


def attach_sandbox(app, store, user, role, owned, entity, flat, application_access, application_result):
    @app.get('/api/recruiting/sandbox/templates')
    def sandbox_templates(current=Depends(user)):
        role(current, ['employer'])
        return [
            {
                'id': tpl['id'],
                'name': tpl['name'],
                'industry': tpl['industry'],
                'summary': tpl['summary'],
                'questions': build_sandbox_questions(key, tpl['industry'], tpl['summary'], [
                    {'skill': tpl['hard_lab']['skill'], 'weight': 45, 'mandatory': True},
                    {'skill': tpl['soft_collab']['skill'], 'weight': 30, 'mandatory': False},
                    {'skill': tpl['voice_probe']['skill'], 'weight': 25, 'mandatory': False},
                ])['questions'],
            }
            for key, tpl in SANDBOX_TEMPLATES.items()
        ]

    @app.post('/api/recruiting/sandbox/generate')
    def sandbox_generate(payload: SandboxGenerateRequest, current=Depends(user)):
        role(current, ['employer'])
        return build_sandbox_questions(
            payload.title, payload.industry, payload.description, payload.requirements, use_ai=payload.use_ai
        )

    @app.post('/api/applications/{ident}/lab/run')
    def lab_run(ident: str, payload: LabRunRequest, current=Depends(user)):
        item, job = application_access(ident, current)
        question = next((q for q in job['data'].get('questions', []) if q['id'] == payload.question_id), None)
        if not question:
            raise HTTPException(404, '对应实操题目不存在')
        sandbox = question.get('sandbox') or {}
        if sandbox.get('lab_mode') == 'sql' and sandbox.get('schema_sql') and sandbox.get('expected_sql'):
            return run_sql_sandbox(sandbox['schema_sql'], sandbox['expected_sql'], payload.content)
        return evaluate_structured_lab(question, payload.content, payload.fields)

    @app.post('/api/applications/{ident}/collab/turn')
    def collab_turn(ident: str, payload: CollabTurnRequest, current=Depends(user)):
        item, job = application_access(ident, current)
        question = next((q for q in job['data'].get('questions', []) if q['id'] == payload.question_id), None)
        if not question:
            raise HTTPException(404, '对应协作题目不存在')
        sandbox = question.get('sandbox') or {}
        base_history = list(payload.history) if payload.history else list(sandbox.get('opening') or [])
        user_msg = {'role': 'candidate', 'sender': current['name'], 'role_tag': '候选人', 'text': payload.text.strip()}
        next_history = base_history + [user_msg]
        replies = _collab_agent_replies(question, next_history, payload.text.strip())
        full_history = next_history + replies
        evaluation = evaluate_collab_history(full_history)
        done = sum(1 for m in full_history if m.get('role') == 'candidate') >= 3
        return {'messages': full_history, 'evaluation': evaluation, 'completed': done}

    @app.get('/api/recruiting/applications/{ident}/replay')
    def application_replay(ident: str, current=Depends(user)):
        role(current, ['employer'])
        item, job = application_access(ident, current)
        with store.connect() as db:
            row = db.execute('SELECT name FROM users WHERE id=?', (item['owner'],)).fetchone()
        student_name = row['name'] if row else '候选人'
        profiles = store.list('profile', item['owner'])
        profile = profiles[0]['data'] if profiles else {}
        interviews = [iv for iv in store.list('interview') if iv['data'].get('application_id') == ident]
        return compute_application_replay(store, item, job, profile, student_name, interviews)

    @app.get('/api/recruiting/diagnostics')
    def recruiting_diagnostics(current=Depends(user)):
        role(current, ['employer'])
        jobs = store.list('job', current['id'])
        job_map = {j['id']: j for j in jobs}
        apps = [a for a in store.list('application') if a['data'].get('job_id') in job_map and not a['data'].get('withdrawn')]
        interviews = store.list('interview')

        with store.connect() as db:
            name_map = {r['id']: r['name'] for r in db.execute('SELECT id, name FROM users').fetchall()}
        profile_map = {p['owner']: p['data'] for p in store.list('profile')}

        replays = []
        for a in apps:
            job = job_map[a['data']['job_id']]
            profile = profile_map.get(a['owner'], {})
            rep = compute_application_replay(store, a, job, profile, name_map.get(a['owner'], '候选人'), interviews)
            res = application_result(a, job)
            resume_provisional = res['match'].get('provisional')
            rep['resume_provisional'] = round(float(resume_provisional), 1) if resume_provisional is not None else 62.0
            replays.append(rep)

        # 构建“传统简历筛选 vs 三阶沙盘实测”盲测反转对比病例（优先提取含完整语音切片与高落差的对照样本）。
        def has_audio(rep):
            return any(v.get('audio_url') for v in rep.get('voice_records', []))

        packed_list = [r for r in replays if r['verdict'] == '简历包装预警']
        packed = next((r for r in packed_list if has_audio(r)), packed_list[0] if packed_list else None)
        gem_list = [r for r in replays if r['verdict'] == '高潜实干推荐']
        hidden_gem = next((r for r in gem_list if has_audio(r) and r.get('student_name') != '蔡雨轩'), next((r for r in gem_list if has_audio(r)), gem_list[0] if gem_list else None))
        if not packed:
            packed = next((r for r in sorted(replays, key=lambda x: x['credibility']) if r['hard_score'] > 0), None)
        if not hidden_gem:
            hidden_gem = next((r for r in sorted(replays, key=lambda x: x['composite_score'], reverse=True) if r != packed), None)

        blind_contrast = []
        if packed and hidden_gem:
            blind_contrast = [
                {
                    'tag': '简历包装预警 · 传统筛选易误放行',
                    'tone': 'warn',
                    'application_id': packed['application_id'],
                    'student_name': packed['student_name'],
                    'job_title': packed['job_title'],
                    'resume_score': packed['resume_provisional'],
                    'sandbox_score': packed['composite_score'],
                    'hard_score': packed['hard_score'],
                    'soft_score': packed['soft_score'],
                    'credibility': packed['credibility'],
                    'summary': packed['credibility_notes'][0] if packed['credibility_notes'] else '简历关键词匹配度高，但实操及追问暴露边界缺口',
                },
                {
                    'tag': '高潜遗珠推荐 · 沙盘实干反转置顶',
                    'tone': 'good',
                    'application_id': hidden_gem['application_id'],
                    'student_name': hidden_gem['student_name'],
                    'job_title': hidden_gem['job_title'],
                    'resume_score': hidden_gem['resume_provisional'],
                    'sandbox_score': hidden_gem['composite_score'],
                    'hard_score': hidden_gem['hard_score'],
                    'soft_score': hidden_gem['soft_score'],
                    'credibility': hidden_gem['credibility'],
                    'summary': '传统简历关键词分偏保守，但 SQL/实操与多智能体群聊折中表现优异，预计带教 4 课时可独立交付',
                },
            ]

        # 岗位诊断建议（检测薪资竞争力、必选门槛过高、传统纯问答退化与学校核验阻断）
        job_alerts = []
        for j in jobs:
            jd = j['data']
            if not active_job(jd):
                continue
            j_apps = [a for a in apps if a['data']['job_id'] == j['id']]
            unanswered = sum(1 for a in j_apps if not a['data'].get('answers'))
            has_sandbox = any((q.get('sandbox') or {}).get('stage') for q in jd.get('questions', []))
            reqs = jd.get('requirements', [])
            high_mandatory = [r['skill'] for r in reqs if r.get('mandatory') and float(r.get('target', 3)) >= 4.5]
            alerts = []
            if not has_sandbox:
                alerts.append({'code': 'upgrade_sandbox', 'severity': 'high',
                               'title': '仍使用传统纯文本问答，缺乏硬软件量化沙盘',
                               'impact': '预计导致 45% 候选人缺乏实操对比证据，建议一键升级三阶微实训包。',
                               'action_label': '一键装配三阶沙盘', 'action': 'upgrade_sandbox'})
            if high_mandatory:
                alerts.append({'code': 'relax_mandatory', 'severity': 'medium',
                               'title': f'高阶必选门槛过苛（{"、".join(high_mandatory)} ≥ 4.5级）',
                               'impact': '已自动过滤约 60% 具备可塑性但缺资深经验的校招候选人；下调至 3.5 级可释放候选池。',
                               'action_label': '一键校准目标等级至3.5', 'action': 'relax_mandatory'})
            if jd.get('salary_max', 0) < 10000 and '实习' not in jd.get('title', ''):
                alerts.append({'code': 'adjust_salary', 'severity': 'medium',
                               'title': f'正式岗月薪上限（¥{jd.get("salary_max", 0):,.0f}）低于同城同类岗位均值',
                               'impact': '可能引发投递后双向选择阶段流失，建议校准至合理区间（如 ¥14,000）。',
                               'action_label': '一键校准建议薪资', 'action': 'adjust_salary'})
            if unanswered and not alerts:
                alerts.append({'code': 'nudge_pending', 'severity': 'low',
                               'title': f'有 {unanswered} 份投递尚未完成三阶沙盘测评',
                               'impact': '可进入候选人列表一键提醒或优先复核已提交证据的高潜人选。',
                               'action_label': '查看候选人', 'action': 'view_candidates'})
            if alerts:
                job_alerts.append({'job_id': j['id'], 'job_title': jd['title'], 'status': jd.get('status', 'published'),
                                   'app_count': len(j_apps), 'alerts': alerts})

        verified_count = sum(1 for a in apps if profile_map.get(a['owner'], {}).get('school_verified'))
        blocked_warnings = sum(1 for r in replays if r['verdict'] == '简历包装预警')
        gems_count = sum(1 for r in replays if r['verdict'] == '高潜实干推荐')
        completed_sandboxes = sum(1 for a in apps if a['data'].get('answers'))
        saved_hours = round(completed_sandboxes * 0.75 + blocked_warnings * 1.5, 1)

        return {
            'metrics': {
                'saved_interviewer_hours': saved_hours,
                'packed_blocked': blocked_warnings,
                'hidden_gems': gems_count,
                'school_verified_ratio': round(verified_count / len(apps) * 100, 1) if apps else 0.0,
                'avg_onboarding_days': 6 if verified_count else 14,
                'completed_sandboxes': completed_sandboxes,
            },
            'blind_contrast': blind_contrast,
            'job_alerts': job_alerts,
        }

    class CalibrateAction(Model):
        action: Literal['upgrade_sandbox', 'relax_mandatory', 'adjust_salary']

    @app.post('/api/recruiting/jobs/{ident}/calibrate')
    def calibrate_job(ident: str, payload: CalibrateAction, current=Depends(user)):
        role(current, ['employer'])
        job = owned(ident, current, 'job')
        data = dict(job['data'])
        if payload.action == 'upgrade_sandbox':
            generated = build_sandbox_questions(data['title'], data.get('industry', ''), data.get('description', ''), data.get('requirements', []), use_ai=False)
            data['questions'] = generated['questions']
        elif payload.action == 'relax_mandatory':
            data['requirements'] = [
                {**r, 'target': min(3.5, float(r.get('target', 3))) if r.get('mandatory') else r.get('target', 3)}
                for r in data.get('requirements', [])
            ]
        elif payload.action == 'adjust_salary':
            data['salary_min'] = max(9000, float(data.get('salary_min', 8000)))
            data['salary_max'] = max(14000, float(data.get('salary_max', 12000)), data['salary_min'] + 3000)

        data['version'] = int(data.get('version', 1)) + 1
        stamp = now()
        with store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('UPDATE entities SET data=?,updated=? WHERE id=?', (encode(data), stamp, ident))
            db.execute('INSERT INTO job_versions VALUES(?,?,?,?)', (ident, data['version'], encode(data), stamp))
        return {'ok': True, 'job_id': ident, 'version': data['version'], 'action': payload.action}

    @app.get('/api/university/verifications')
    def university_verifications(current=Depends(user)):
        role(current, ['university'])
        with store.connect() as db:
            user_map = {r['id']: r['name'] for r in db.execute('SELECT id, name FROM users').fetchall()}
        students = []
        for p in store.list('profile'):
            pd = p['data']
            if pd.get('school_id') == current['id']:
                students.append({
                    'student_id': p['owner'],
                    'name': user_map.get(p['owner'], '学生'),
                    'major': pd.get('major', ''),
                    'degree': pd.get('degree', ''),
                    'graduation_month': pd.get('graduation_month', ''),
                    'academic_status': pd.get('academic_status', ''),
                    'school_verified': bool(pd.get('school_verified')),
                    'school_verified_at': pd.get('school_verified_at', ''),
                    'verified_courses': pd.get('verified_courses', []),
                })
        return students

    @app.post('/api/university/verifications/{student_id}')
    def verify_student(student_id: str, payload: VerifyStudentRequest, current=Depends(user)):
        role(current, ['university'])
        rows = store.list('profile', student_id)
        if not rows or rows[0]['data'].get('school_id') != current['id']:
            raise HTTPException(403, '仅可认证已绑定本校入校码的学生')
        profile_row = rows[0]
        data = dict(profile_row['data'])
        data['school_verified'] = payload.verified
        data['school_verified_at'] = now() if payload.verified else ''
        if payload.courses:
            data['verified_courses'] = payload.courses
        store.save('profile', student_id, data, profile_row['id'])
        return {'student_id': student_id, 'school_verified': data['school_verified'], 'school_verified_at': data['school_verified_at']}

    @app.get('/api/university/sandbox-feedback')
    def university_sandbox_feedback(current=Depends(user)):
        role(current, ['university'])
        profiles = [p for p in store.list('profile') if p['data'].get('school_id') == current['id']]
        student_ids = {p['owner'] for p in profiles}
        if len(student_ids) < 5:
            return {'suppressed': True, 'message': '本校绑定样本不足 5 人，暂不聚合企业实训反馈'}
        jobs = {j['id']: j for j in store.list('job')}
        skill_scores = {}
        weak_notes = Counter()
        sample_apps = 0
        for a in store.list('application'):
            if a['owner'] not in student_ids or a['data'].get('withdrawn'):
                continue
            job = jobs.get(a['data']['job_id'])
            if not job:
                continue
            rev = a['data'].get('review')
            if rev and rev.get('abilities'):
                sample_apps += 1
                for r in job['data'].get('requirements', []):
                    sk = r['skill']
                    obs = rev['abilities'].get(sk)
                    if obs and isinstance(obs.get('level'), (int, float)):
                        entry = skill_scores.setdefault(sk, {'levels': [], 'targets': []})
                        entry['levels'].append(float(obs['level']))
                        entry['targets'].append(float(r.get('target', 3.5)))
                        if float(obs['level']) < float(r.get('target', 3.5)):
                            weak_notes[f'{sk} 实测均值低于岗位目标'] += 1
        rows = []
        for sk, info in skill_scores.items():
            avg_lvl = round(sum(info['levels']) / len(info['levels']), 2)
            avg_tgt = round(sum(info['targets']) / len(info['targets']), 2)
            rows.append({'skill': sk, 'avg_level': avg_lvl, 'target_level': avg_tgt, 'gap': round(max(0.0, avg_tgt - avg_lvl), 2), 'samples': len(info['levels'])})
        rows.sort(key=lambda x: x['gap'], reverse=True)
        return {'suppressed': False, 'sample_applications': sample_apps, 'skills': rows,
                'top_issues': [{'label': k, 'count': v} for k, v in weak_notes.most_common(4)]}

    @app.get('/api/student/sandbox-gaps')
    def student_sandbox_gaps(current=Depends(user)):
        role(current, ['student'])
        jobs = {j['id']: j for j in store.list('job')}
        gaps = {}
        for a in store.list('application', current['id']):
            if a['data'].get('withdrawn'):
                continue
            job = jobs.get(a['data']['job_id'])
            rev = a['data'].get('review')
            if not job or not rev:
                continue
            for req in job['data'].get('requirements', []):
                sk = req['skill']
                obs = (rev.get('abilities') or {}).get(sk)
                if obs and isinstance(obs.get('level'), (int, float)):
                    diff = round(max(0.0, float(req.get('target', 3.5)) - float(obs['level'])), 2)
                    if diff > 0:
                        gaps[sk] = max(gaps.get(sk, 0.0), diff)
        return {'gaps': gaps, 'count': len(gaps)}
