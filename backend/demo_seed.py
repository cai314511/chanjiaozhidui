"""独立体验空间的可重复初始化；所有人物、业务记录与语音回放均为独立编写。"""
import gzip
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.documents import extract
from backend.initial_data import initialize, SKILLS
from backend.sandbox_engine import build_sandbox_questions, evaluate_collab_history
from backend.schemas import Job
from backend.store import encode, now


REFERENCE = Path(__file__).resolve().parents[1] / 'data/demo-reference/reference.json.gz'
AUDIO_ASSET_DIR = Path(__file__).resolve().parents[1] / 'web' / 'demo-portfolio' / 'demo-audio'

ASSESSMENT_EXAMPLE = {
    'Python': ('python', '如何用 Python 清洗岗位数据并验证处理结果？',
               '先校验列类型和空值，再按岗位、公司和日期去重。保留异常行和原始行号，用测试样本对比处理前后的计数。'),
    '数据分析': ('analysis', '如何判断试点招聘流程是否提高了筛选效率？',
                 '按岗位分组比较上线前后单份投递平均筛选时间、进入面试比例和复核分歧，记录样本量并检查岗位构成是否变化。'),
    '产品设计': ('scenario', '如何设计一个可核对引用来源的研究助手？',
                 '先定义研究任务，再约束资料来源，生成后逐条检查引用和关键数据。'),
    '沟通协作': ('coordination', '用人部门和人事对岗位标准意见不同，如何推进？',
                 '先用两份样例简历对齐必需能力和可培养能力，记录分歧和负责人，在下一轮复核会上确认规则。'),
    'SQL': ('sql', '如何同时统计各岗位投递量与去重候选人数？',
            '只筛选有效投递，按岗位分组。分别使用 COUNT(*) 与 COUNT(DISTINCT student_id)，把不同岗位的同一学生纳入各岗位计数。'),
}

JOB_SPECS = [
    {
        'title': 'AI产品经理',
        'industry': '人工智能',
        'city': '北京',
        'salary_min': 15000,
        'salary_max': 22000,
        'capacity': 3,
        'status': 'published',
        'description': '负责企业智能体助手与行业检索系统的需求定义、提示词安全边界与效果评测，推动研发与业务团队高频迭代上线。',
        'requirements': [
            {'skill': '产品设计', 'target': 4.0, 'weight': 35, 'mandatory': True, 'category': '专业能力'},
            {'skill': '沟通协作', 'target': 3.5, 'weight': 25, 'mandatory': True, 'category': '综合能力'},
            {'skill': '数据分析', 'target': 3.5, 'weight': 20, 'mandatory': False, 'category': '数字能力'},
            {'skill': 'Python', 'target': 2.5, 'weight': 10, 'mandatory': False, 'category': '数字能力'},
            {'skill': 'SQL', 'target': 2.5, 'weight': 10, 'mandatory': False, 'category': '数字能力'},
        ],
    },
    {
        'title': '投研智能体产品实习生',
        'industry': '金融科技',
        'city': '上海',
        'salary_min': 9000,
        'salary_max': 13000,
        'capacity': 4,
        'status': 'published',
        'description': '面向金融机构投研团队设计研报自动解析与引用溯源功能（表现优异可转正），梳理研究任务编排与幻觉拦截规则。',
        'requirements': [
            {'skill': '产品设计', 'target': 3.5, 'weight': 35, 'mandatory': True, 'category': '专业能力'},
            {'skill': '数据分析', 'target': 3.5, 'weight': 25, 'mandatory': False, 'category': '数字能力'},
            {'skill': '沟通协作', 'target': 3.0, 'weight': 20, 'mandatory': False, 'category': '综合能力'},
            {'skill': 'SQL', 'target': 3.0, 'weight': 10, 'mandatory': False, 'category': '数字能力'},
            {'skill': 'Python', 'target': 2.5, 'weight': 10, 'mandatory': False, 'category': '数字能力'},
        ],
    },
    {
        'title': 'AI视频工作流工程师',
        'industry': '数字内容',
        'city': '北京',
        'salary_min': 11000,
        'salary_max': 15000,
        'capacity': 3,
        'status': 'published',
        'description': '负责 AIGC 短视频多阶段生产流水线工程化搭建，优化异步并发调度、断点重跑与音画合成质检稳定性。',
        'requirements': [
            {'skill': 'Python', 'target': 3.5, 'weight': 35, 'mandatory': True, 'category': '数字能力'},
            {'skill': '产品设计', 'target': 3.0, 'weight': 25, 'mandatory': False, 'category': '专业能力'},
            {'skill': '沟通协作', 'target': 3.0, 'weight': 20, 'mandatory': False, 'category': '综合能力'},
            {'skill': '数据分析', 'target': 3.0, 'weight': 10, 'mandatory': False, 'category': '数字能力'},
            {'skill': 'SQL', 'target': 2.5, 'weight': 10, 'mandatory': False, 'category': '数字能力'},
        ],
    },
    {
        'title': '金融数据分析师',
        'industry': '金融科技',
        'city': '上海',
        'salary_min': 12000,
        'salary_max': 16000,
        'capacity': 3,
        'status': 'published',
        'description': '负责高频金融交易与用户转化数据清洗建模，构建指标口径字典并与市场、风控部门对齐经营分析报表。',
        'requirements': [
            {'skill': 'SQL', 'target': 3.5, 'weight': 35, 'mandatory': True, 'category': '数字能力'},
            {'skill': '数据分析', 'target': 3.5, 'weight': 30, 'mandatory': True, 'category': '业务能力'},
            {'skill': 'Python', 'target': 3.0, 'weight': 15, 'mandatory': False, 'category': '数字能力'},
            {'skill': '沟通协作', 'target': 3.0, 'weight': 10, 'mandatory': False, 'category': '综合能力'},
            {'skill': '产品设计', 'target': 2.5, 'weight': 10, 'mandatory': False, 'category': '专业能力'},
        ],
    },
    {
        'title': 'Python应用开发',
        'industry': '人工智能',
        'city': '北京',
        'salary_min': 13000,
        'salary_max': 18000,
        'capacity': 4,
        'status': 'published',
        'description': '主导高并发 FastAPI/SQLite 业务服务开发、数据持久化事务控制以及模型智能体工具调用稳定性保障。',
        'requirements': [
            {'skill': 'Python', 'target': 3.5, 'weight': 40, 'mandatory': True, 'category': '数字能力'},
            {'skill': 'SQL', 'target': 3.5, 'weight': 25, 'mandatory': False, 'category': '数字能力'},
            {'skill': '沟通协作', 'target': 3.0, 'weight': 15, 'mandatory': False, 'category': '综合能力'},
            {'skill': '数据分析', 'target': 3.0, 'weight': 10, 'mandatory': False, 'category': '数字能力'},
            {'skill': '产品设计', 'target': 2.5, 'weight': 10, 'mandatory': False, 'category': '专业能力'},
        ],
    },
    {
        'title': '用户研究实习生',
        'industry': '人工智能',
        'city': '上海',
        'salary_min': 5000,
        'salary_max': 7500,
        'capacity': 2,
        'status': 'paused',
        'description': '协助开展产教协同与智能体用户深访、可用性测试及体验报告整理，配合产品迭代收集一线反馈。',
        'requirements': [
            {'skill': '产品设计', 'target': 3.0, 'weight': 35, 'mandatory': False, 'category': '专业能力'},
            {'skill': '沟通协作', 'target': 3.5, 'weight': 30, 'mandatory': False, 'category': '综合能力'},
            {'skill': '数据分析', 'target': 3.0, 'weight': 20, 'mandatory': False, 'category': '数字能力'},
            {'skill': 'SQL', 'target': 2.0, 'weight': 10, 'mandatory': False, 'category': '数字能力'},
            {'skill': 'Python', 'target': 2.0, 'weight': 5, 'mandatory': False, 'category': '数字能力'},
        ],
    },
    {
        'title': '产品运营专员',
        'industry': '数字内容',
        'city': '北京',
        'salary_min': 9000,
        'salary_max': 13000,
        'capacity': 2,
        'status': 'draft',
        'description': '策划产教社区专题活动与工具转化漏斗，依托运营数据进行用户分层触达和高校伙伴合作运营。',
        'requirements': [
            {'skill': '沟通协作', 'target': 3.5, 'weight': 35, 'mandatory': False, 'category': '综合能力'},
            {'skill': '数据分析', 'target': 3.5, 'weight': 30, 'mandatory': False, 'category': '业务能力'},
            {'skill': '产品设计', 'target': 3.0, 'weight': 20, 'mandatory': False, 'category': '专业能力'},
            {'skill': 'SQL', 'target': 2.5, 'weight': 10, 'mandatory': False, 'category': '数字能力'},
            {'skill': 'Python', 'target': 2.0, 'weight': 5, 'mandatory': False, 'category': '数字能力'},
        ],
    },
    {
        'title': '机器学习工程师',
        'industry': '人工智能',
        'city': '北京',
        'salary_min': 18000,
        'salary_max': 26000,
        'capacity': 2,
        'status': 'closed',
        'description': '负责大模型检索重排与轻量化语音模型推理部署优化，已完成本轮校招拟录用。',
        'requirements': [
            {'skill': 'Python', 'target': 4.0, 'weight': 40, 'mandatory': True, 'category': '数字能力'},
            {'skill': '数据分析', 'target': 3.5, 'weight': 25, 'mandatory': False, 'category': '数字能力'},
            {'skill': 'SQL', 'target': 3.0, 'weight': 15, 'mandatory': False, 'category': '数字能力'},
            {'skill': '沟通协作', 'target': 3.0, 'weight': 10, 'mandatory': False, 'category': '综合能力'},
            {'skill': '产品设计', 'target': 2.5, 'weight': 10, 'mandatory': False, 'category': '专业能力'},
        ],
    },
]

STUDENT_MESSAGES = [
    '你好，我完成了一版空检索阈值兜底方案和 SQL 实操自测，期待在面试中详细演示。',
    '感谢贵司关注！我刚把银行智能选品多智能体的指标对比报告补充到了作品里。',
    '您好，看到投研智能体岗位很匹配我的研究经历，周末随时可以配合语音追问。',
    '我已按要求提交了三阶微实训方案，在群聊协作里给出了分阶段灰度上线排期。',
    '您好，我想确认该岗位是否支持暑期转正留用，我的学籍信息已完成学校核验。',
    '我参与过多个大模型工作流顶层规划，熟悉全栈概念，已上传最新简历文档。',
    '刚在 Python 沙箱里跑通了候选人过滤测试集，并发锁细节可以在终面继续展开。',
    '您好，金融数据分析岗位提到的净实付和下单双口径对账我在课题中处理过。',
    '我已经把 AI 短视频批量生成流水线的断点重试设计提交在实操工作台了。',
    '您好，很高兴收到沟通意向，我整理了两份历史项目的数据清洗脚本可供查验。',
    '我完成了产品设计方案提交，想进一步了解业务侧重点考核哪些上线指标。',
    '刚核对完我的职业规划画像，希望能参与贵司企业级智能体的冷启动建设。',
    '您好，我已上传了交互原型图和用户访谈提纲文档，欢迎随时查看。',
    '我在校内课程里重点修读了数据库系统与计量分析，对 SQL 实操非常感兴趣。',
    '感谢联系！我的课程与项目资料均已开启高校背书认证，期待进入下一步沟通。',
]


def _seed_audio(store, owner_id, filename):
    asset = AUDIO_ASSET_DIR / filename
    if not asset.is_file():
        return None
    content = asset.read_bytes()
    ident = f'demo-audio-{owner_id}-{asset.stem}'
    folder = store.root / 'audio'
    folder.mkdir(exist_ok=True)
    (folder / ident).write_bytes(content)
    store.save('audio', owner_id, {
        'name': filename,
        'mime': 'audio/mpeg',
        'sha256': hashlib.sha256(content).hexdigest(),
    }, ident)
    return ident


def seed_workspace(store):
    initialize(store)
    with store.connect() as db:
        accounts = {r['username']: dict(r) for r in db.execute('SELECT * FROM users')}
        main = {role: accounts[name]['id'] for role, name in
                [('student', 'huachen.s1'), ('employer', 'enterprise'), ('university', 'huachen')]}
        db.executemany('UPDATE users SET name=? WHERE id=?', [('蔡雨轩', ident) for ident in main.values()])
    stamp = now()
    company = '星澜数智科技'
    store.save('company_profile', main['employer'], {
        'name': company,
        'tracks': ['人工智能', '金融科技', '数字内容'],
        'city': '北京',
        'description': '面向金融研究和数字内容团队，提供智能体产品、数据分析和 AI 视频工作流服务，联合高校共建产教实训沙盘。'
    }, 'demo-company')

    usernames = {account['id']: username for username, account in accounts.items()}
    profiles = sorted(store.list('profile'), key=lambda item: usernames[item['owner']])

    # 区分高潜实干与包装预警的画像特征
    for i, item in enumerate(profiles):
        profile = item['data']
        if item['owner'] == main['student']:
            profile.update(
                school_name='中央财经大学',
                major='经济学',
                degree='本科',
                academic_status='在读',
                graduation_month='2027-06',
                career='希望从事 AI 产品、投研智能体和 AI 视频工作流相关岗位。',
                experience='AI视频产品实习：梳理多角色短视频制作流程，设计断点重试、素材版本对比与效果复盘功能。\n投研AI智能体产品实习：完成行业研报检索、引用溯源与 0.72 空检索兜底策略，将评测集幻觉率由 12.4% 降至 1.3%。',
            )
            profile['abilities'] = {
                '产品设计': {'level': 3.5, 'evidence': '投研助手检索溯源原型：自述 3.5 级，附评测指标对比'},
                '数据分析': {'level': 3.5, 'evidence': '使用 Python 与 SQL 对 300 条研报评测集统计对比'},
                '沟通协作': {'level': 3.5, 'evidence': '带领内容团队推进 AIGC 短视频脚本到交付对齐'},
                'Python': {'level': 3.0, 'evidence': '编写自动化音频剪辑与数据清洗校验脚本'},
                'SQL': {'level': 3.0, 'evidence': '完成跨表过滤与去重统计查询'},
            }
        elif i == 5:
            # 候选人甲（陆景行）：简历自述华丽拉满（4.5-5.0级），实操沙盘及追问暴露包装破绽
            profile.update(
                degree='本科',
                academic_status='在读',
                graduation_month='2027-06',
                career='立志担任核心大模型架构及 AIGC 战略产品负责人。',
                experience='深度主导千万级并发多智能体中台顶层规划、端到端大模型微调与全链路增长闭环，大幅提升行业转化能力。',
            )
            profile['abilities'] = {
                sk: {'level': 4.5, 'evidence': f'自述曾主导大规模 {sk} 架构级落地，具体指标口径待核实'} for sk in SKILLS
            }
        else:
            profile.update(
                degree='本科',
                academic_status='在读',
                graduation_month='2027-06',
            )
        profile['school_id'] = main['university']
        profile['school_code'] = accounts['huachen']['school_code']
        profile['school_name'] = '中央财经大学'
        # 前12名学生完成高校学籍与核心课程认证背书，后3名留作自报待核验示例
        profile['school_verified'] = i < 12
        profile['school_verified_at'] = stamp if i < 12 else ''
        profile['verified_courses'] = ['Python金融数据分析', '金融产品设计', '计量经济学'] if i < 12 else []
        store.save('profile', item['owner'], profile, item['id'])
        store.save('market_exploration', item['owner'], {
            'seen': True,
            'answers': {'environment': ['金融与商业'], 'interests': ['技术与创造'], 'tasks': ['分析数据和规律']},
            'text': '关注 AI 产品、投研智能体和数字内容工作流。'
        }, 'exploration-' + item['owner'])
        store.save('market_favorite', item['owner'], {'type': 'track', 'target_id': '金融科技', 'name': '金融科技'}, 'track-favorite-' + item['owner'])

        with store.connect() as db:
            user_row = db.execute('SELECT name FROM users WHERE id=?', (item['owner'],)).fetchone()
        name = user_row['name']
        resume = f"# {name}\n\n中央财经大学｜{profile['major']}｜本科\n\n{profile['experience']}\n\n职业目标：{profile['career']}"
        for previous in store.list('document', item['owner']):
            text = f'# {name}｜项目经历\n\n{profile["experience"]}'
            store.save('document', item['owner'], extract(name + '项目经历.md', text.encode()), previous['id'])
            (store.root / 'files' / previous['id']).write_text(text, encoding='utf-8')
        document_id = 'resume-' + item['owner']
        store.save('document', item['owner'], extract(name + '个人简历.md', resume.encode()), document_id)
        (store.root / 'files' / document_id).write_text(resume, encoding='utf-8')

        works = []
        for k, (title, content) in enumerate([
            ('AI视频工作流产品方案', '目标：为内容团队连接选题、脚本、分镜、素材和复盘。\n核心设计：任务拆解、断点续跑、版本比较、人工审核。\n交付：产品需求说明、工作流配置、指标看板。'),
            ('投研智能体产品设计', '目标：把产业资料检索、证据摘录与报告整理连接起来。\n核心设计：引用溯源、相似度阈值兜底、研究任务编排、结果复核。\n交付：交互原型、检索评价表、异常处理流程。'),
        ]):
            ident = f'work-{i}-{k}'
            body = (title + '\n\n' + content).encode()
            store.save('portfolio', item['owner'], {'name': title + '.txt', 'mime': 'text/plain', 'size': len(body)}, ident)
            (store.root / 'portfolio').mkdir(exist_ok=True)
            (store.root / 'portfolio' / ident).write_bytes(body)
            works.append(ident)
        if item['owner'] == main['student']:
            for slug, title in [('video-workflow', 'AI视频工作流产品方案图'), ('research-agent', '投研智能体产品方案图')]:
                asset = Path(__file__).resolve().parents[1] / 'web/demo-portfolio' / (slug + '.png')
                if asset.is_file():
                    ident = 'portfolio-' + slug
                    content = asset.read_bytes()
                    store.save('portfolio', item['owner'], {'name': title + '.png', 'mime': 'image/png', 'bytes': len(content)}, ident)
                    (store.root / 'portfolio' / ident).write_bytes(content)
                    works.append(ident)
        page = {
            'display_name': name,
            'school': '中央财经大学',
            'major': profile['major'],
            'education': '本科在读',
            'headline': ['AI产品与金融研究', '数据分析与产品设计', '智能体应用与工程实践'][i % 3],
            'bio': profile['career'],
            'background': profile['experience'],
            'interests': ['人工智能', '金融科技', '数字内容'],
            'strengths': ['Python', '数据分析', '产品设计'],
            'links': [],
            'document_ids': [document_id],
            'portfolio_ids': works,
        }
        store.save('student_page', item['owner'], {'draft': page, 'published': {**page, 'published_at': stamp}}, 'student_page:' + item['owner'])

    # 构建 8 个差异化岗位，并为 5 个在招岗装配三阶考核包
    job_questions_map = {}
    for i, spec in enumerate(JOB_SPECS):
        built = build_sandbox_questions(spec['title'], spec['industry'], spec['description'], spec['requirements'], use_ai=False)
        questions = built['questions']
        job_questions_map[f'demo-job-{i}'] = questions
        data = Job(
            title=spec['title'],
            industry=spec['industry'],
            city=spec['city'],
            salary_min=spec['salary_min'],
            salary_max=spec['salary_max'],
            capacity=spec['capacity'],
            work_mode='混合',
            description=spec['description'],
            training_cost=2000,
            mentor_hours=12,
            requirements=spec['requirements'],
            questions=questions,
        ).model_dump()
        data.update(company=company, version=1, status=spec['status'])
        job_id = 'demo-job-' + str(i)
        store.save('job', main['employer'], data, job_id)
        skill_text = '、'.join(f"{r['skill']}({r['target']}级)" for r in spec['requirements'])
        text = f"# {spec['title']}\n\n{spec['description']}\n\n工作城市：{spec['city']} · 月薪：¥{spec['salary_min']}–¥{spec['salary_max']}\n\n能力要求：{skill_text}"
        ident = 'jd-' + str(i)
        store.save('document', main['employer'], extract(spec['title'] + '岗位说明.md', text.encode()), ident)
        (store.root / 'files' / ident).write_text(text, encoding='utf-8')
        with store.connect() as db:
            db.execute('INSERT INTO job_versions VALUES(?,?,?,?)', (job_id, 1, encode(data), stamp))

    # 生成真声面试切片资源
    audio_gem = {}
    audio_packed = {}
    for idx, item in enumerate(profiles):
        if idx in (0, 1, 2, 3, 4):
            audio_gem[item['owner']] = [
                x for x in (
                    _seed_audio(store, item['owner'], 'gem_hard_1.mp3'),
                    _seed_audio(store, item['owner'], 'gem_collab_2.mp3'),
                    _seed_audio(store, item['owner'], 'gem_probe_3.mp3'),
                ) if x
            ]
        elif idx == 5:
            audio_packed[item['owner']] = [
                x for x in (
                    _seed_audio(store, item['owner'], 'packed_hard_1.mp3'),
                    _seed_audio(store, item['owner'], 'packed_probe_2.mp3'),
                ) if x
            ]

    # 预置三阶沙盘作答与全链路回放数据，确保每岗投递构成真实多样且严格匹配预算测试约束
    gem_collab_msgs = [
        {'role': 'agent', 'sender': '周总 · 业务运营主管', 'role_tag': '业务方', 'text': '大促预热明天 10 点开启，客诉转化就指望新版智能客服了，今晚必须准备明天全量切换！'},
        {'role': 'agent', 'sender': '陈工 · 后端架构研发', 'role_tag': '研发方', 'text': '向量库压测在 30% 并发就开始超时，熔断降级还没来得及回归测试，直接全量肯定线上报错。'},
        {'role': 'candidate', 'sender': '候选人', 'role_tag': '候选人', 'text': '我先和两位对齐核心约束：业务端要保明天大促转化，研发端向量库只能安全承载30%并发且高客单错答风险大。因此我建议采用“分场景灰度MVP方案”：第一阶段今晚先联调好超时降级开关，明天10点仅对常规物流查询切流25%流量；第二阶段高客单售后仍走人工+旧版兜底，压测扩容过后再放量。'},
        {'role': 'agent', 'sender': '周总 · 业务运营主管', 'role_tag': '业务方', 'text': '常规物流查询占了65%的盘子，先切这部分确实能立刻缓解客服排队，那高客单赔付怎么兜底？'},
        {'role': 'agent', 'sender': '陈工 · 后端架构研发', 'role_tag': '研发方', 'text': '25%流量配合熔断开关在压测承载范围内，今晚我配合做降级联调。'},
        {'role': 'candidate', 'sender': '候选人', 'role_tag': '候选人', 'text': '针对高客单场景我们在提示词和网关加双保险：金额或赔付条款未命中知识库阈值0.72时强制拒答并秒转专属人工，每小时盯一次幻觉率（目标<=1.5%）与转人工率，出现异常3分钟内一键回滚。'},
    ]
    packed_collab_msgs = [
        {'role': 'agent', 'sender': '周总 · 业务运营主管', 'role_tag': '业务方', 'text': '大促预热明天 10 点开启，客诉转化就指望新版智能客服了，今晚必须准备明天全量切换！'},
        {'role': 'agent', 'sender': '陈工 · 后端架构研发', 'role_tag': '研发方', 'text': '向量库压测在 30% 并发就开始超时，熔断降级还没来得及回归测试，直接全量肯定线上报错。'},
        {'role': 'candidate', 'sender': '陆景行', 'role_tag': '候选人', 'text': '没问题全上吧，直接全量切换能最大化体现AI项目成果，大家一起加班配合业务方把系统顶上去就行。'},
        {'role': 'agent', 'sender': '陈工 · 后端架构研发', 'role_tag': '研发方', 'text': '并发顶不住会直接雪崩宕机的，能先评估下拆分范围或降级方案吗？'},
        {'role': 'candidate', 'sender': '陆景行', 'role_tag': '候选人', 'text': '我相信技术团队的潜力，随便加几台机器或者加个提示词让模型别出错就好了，我先向上汇报全量上线。'},
    ]

    future_start = (datetime.now(timezone.utc) + timedelta(days=3)).replace(hour=6, minute=0, second=0, microsecond=0).isoformat()
    for i, item in enumerate(profiles):
        sid = item['owner']
        with store.connect() as db:
            user_name = db.execute('SELECT name FROM users WHERE id=?', (sid,)).fetchone()['name']
        for j in range(3):
            # 确保 demo-job-0 保持 9 条有效投递（i=0..8 的 j=0 全归入 demo-job-0 会重叠，因此精确保留原模运算映射 (i+j)%5：每轮恰好 9 人投向 demo-job-0！）
            job_id = 'demo-job-' + str((i + j) % 5)
            qlist = job_questions_map[job_id]
            docs = ['resume-' + sid]
            # i in (1,2,3,4) 且 j==0 分别投递 demo-job-1,2,3,4，保持已复核+双方选择状态以严格满足分配器 (4,2) 数学契约！
            completed = i in (1, 2, 3, 4) and j == 0
            is_gem_hero = (i == 0 and j == 0) or completed
            is_packed_sample = (i == 5 and j == 0) or (i == 6 and j == 0)

            answers = {}
            telemetry = {}
            audio_ids = []
            if is_gem_hero:
                q1, q2, q3 = qlist[0], qlist[1], qlist[2]
                if (q1.get('sandbox') or {}).get('lab_mode') == 'sql':
                    answers[q1['id']] = q1['sandbox'].get('starter_sql', '')
                else:
                    answers[q1['id']] = (
                        '【兜底阈值】空检索或相似度<0.72强制拒答并转人工，不让模型自行补全退款金额；\n'
                        '【版本过滤】检索前按文档生效日期元数据过滤过期政策；\n'
                        '【验收指标】设置300条评测对照集，要求数字幻觉率<=1.5%、引用准确率>=96%。'
                    )
                answers[q2['id']] = '在业务急推全量与研发并发受限冲突中，提出常规物流25%流量灰度+高客单金额强拒答兜底的分阶段MVP方案，明确异常3分钟回滚底线。'
                answers[q3['id']] = '我在投研助手项目中负责检索溯源模块，把空检索转人工阈值调到0.72后，300条评测集里的数字幻觉率从12.4%降到了1.3%。'
                for q_extra in qlist[3:]:
                    answers[q_extra['id']] = f'结合{q_extra["skill"]}目标，先核对基准样本口径并建立前后对照组，保留异常行日志以验证效果。'
                g_aud = audio_gem.get(sid, [])
                audio_ids = g_aud[:]
                telemetry = {
                    'collab_messages': gem_collab_msgs,
                    'paste_chars': 0,
                    'snapshots': [
                        {'at': stamp, 'summary': '初稿搭建结构与边界过滤条件', 'length': 86},
                        {'at': stamp, 'summary': '补充量化指标对照与回滚兜底方案并自检通过', 'length': 194},
                    ],
                    'question_audio': {q3['id']: g_aud[2]} if len(g_aud) >= 3 else {},
                    'verdict_tag': '高潜实干推荐',
                    'learning_velocity': '高斜率成长（近 6 周实操覆盖率 +42%）',
                }
                if i == 0 and j == 0:
                    # 蔡雨轩在 demo-job-0（AI产品经理）作为“高潜遗珠”代表
                    telemetry['final_probes'] = [
                        '你在方案中提到 0.72 相似度阈值，当时是如何平衡误拒答导致的转人工率上升的？',
                        '如果大促期间常规物流咨询突发超过 50% 并发阈值，你的降级开关如何与人工坐席排队打通？',
                        '你同时具备 Python 脚本和产品设计背景，在跨团队推动时如何避免研发觉得你在干涉技术细节？',
                    ]
                    iv_id = f'demo-iv-gem-{i}-{j}'
                    store.save('interview', sid, {
                        'mode': 'ai',
                        'application_id': f'application-{i}-{j}',
                        'questions': qlist,
                        'job_version': 1,
                        'messages': [
                            {'role': 'assistant', 'text': '你提交的 AI 客服方案提到了检索阈值兜底，请结合你之前投研智能体实习说明落地数值表现。'},
                            {'role': 'user', 'text': '我在投研助手项目中负责检索溯源模块，把空检索转人工阈值调到0.72后，300条评测集里的数字幻觉率从12.4%降到了1.3%。', 'audio_id': g_aud[2] if len(g_aud) >= 3 else None},
                            {'role': 'assistant', 'text': '针对并发与口径协调，再分享下你在 SQL 与跨部门推进中的具体做法。'},
                            {'role': 'user', 'text': '在协调市场部与风控部口径分歧时，我建议月报同时保留双口径对照表：返点结算沿用下单口径守住合作契约，投放决策严格采用净实付口径。', 'audio_id': g_aud[1] if len(g_aud) >= 2 else None},
                        ],
                        'signals': [],
                        'consent': True,
                        'completed': True,
                    }, iv_id)
            elif is_packed_sample:
                # 候选人甲（陆景行，i=5 投递 demo-job-0）：传统自述高分，沙盘实操与协作暴露包装问题
                q1, q2, q3 = qlist[0], qlist[1], qlist[2]
                answers[q1['id']] = '通过大模型微调和增强提示词工程，让AI客服全面提升智能水平，充分赋能线上业务增长并确保全面覆盖场景。'
                answers[q2['id']] = '直接全量上线配合业务方需求，技术侧通过加机器扛并发即可。'
                answers[q3['id']] = '我之前实习参与过不少多智能体大项目，负责整体架构沟通，具体的准确率数字当时是组里另一位同学在统计，大概提升很明显。'
                for q_extra in qlist[3:]:
                    answers[q_extra['id']] = '结合过往丰富的大项目协同经验进行通用优化即可。'
                p_aud = audio_packed.get(sid, [])
                audio_ids = p_aud[:]
                telemetry = {
                    'collab_messages': packed_collab_msgs,
                    'paste_chars': 460,
                    'snapshots': [
                        {'at': stamp, 'summary': '检测到单次大段外部文本粘入（约 460 字符）', 'length': 460},
                    ],
                    'question_audio': {q3['id']: p_aud[1]} if len(p_aud) >= 2 else {},
                    'verdict_tag': '简历包装预警',
                    'learning_velocity': '波动较大（自述 4.5 级与实操表现落差 2.1 级）',
                    'final_probes': [
                        '你在实操方案中未给出空检索拒答阈值和过时文档过滤规则，请现场说明如何防止模型编造数字？',
                        '在职场群聊中研发明确提示 30% 并发会超时宕机，为何你仍主张直接全量上线？',
                        '你简历写“深度主导千万级多智能体架构”，请说出其中任意一个检索或调度模块的延迟与准确率指标口径。',
                    ],
                }
                iv_id = f'demo-iv-packed-{i}-{j}'
                store.save('interview', sid, {
                    'mode': 'ai',
                    'application_id': f'application-{i}-{j}',
                    'questions': qlist,
                    'job_version': 1,
                    'messages': [
                        {'role': 'assistant', 'text': '简历提到你主导过千万级并发智能体中台，面对客服编造退款金额，你具体怎么设防线？'},
                        {'role': 'user', 'text': answers[q1['id']], 'audio_id': p_aud[0] if len(p_aud) >= 1 else None},
                        {'role': 'assistant', 'text': '追问一下，你负责过的智能体项目前后对比的准确率或召回率具体是多少？'},
                        {'role': 'user', 'text': answers[q3['id']], 'audio_id': p_aud[1] if len(p_aud) >= 2 else None},
                    ],
                    'signals': [],
                    'consent': True,
                    'completed': True,
                }, iv_id)
            elif j == 0:
                q1, q2 = qlist[0], qlist[1]
                answers[q1['id']] = '先检查数据或业务日志空值与状态过滤条件，再设计基础校验规则确认前后端口径一致。'
                answers[q2['id']] = '在多方冲突中先明确核心上线底线，采用分阶段灰度方案平衡进度与风险。'

            review = None
            if completed:
                review = {
                    'abilities': {
                        r['skill']: {
                            'level': round(min(4.5, 3.5 + ((i + idx) % 3) * 0.5), 1),
                            'evidence': f"{qlist[min(idx, len(qlist) - 1)]['id']}：沙盘实操与协作证据已核验通过",
                        }
                        for idx, r in enumerate(JOB_SPECS[int(job_id.split('-')[-1])]['requirements'])
                    },
                    'background': {'majors': True, 'schools': True, 'languages': True},
                    'reviewed': True,
                    'reviewer': main['employer'],
                    'reviewed_at': stamp,
                }
            elif i == 0 and j == 0:
                # 蔡雨轩在 demo-job-0 已提交完备高潜三阶沙盘，等待企业复核确认（或保持待核验以丰富 blocked 列表）
                review = {
                    'abilities': {
                        '产品设计': {'level': 4.5, 'evidence': 'sbx_hard_1：完整提出0.72检索兜底与A/B幻觉率指标'},
                        '沟通协作': {'level': 4.5, 'evidence': 'sbx_soft_2：职场群提出25%物流灰度MVP与高客单强兜底方案'},
                        '数据分析': {'level': 4.0, 'evidence': 'sbx_ext_4：引用300条评测集量化对比口径清晰'},
                    },
                    'background': {},
                    'reviewed': True,
                    'reviewer': main['employer'],
                    'reviewed_at': stamp,
                }

            app_id = f'application-{i}-{j}'
            stage = 'offer' if completed else ('interview' if (j == 0 and i in (0, 5, 6, 7)) else ('reviewing' if j == 1 else 'new'))
            employer_chosen = bool(completed or (i == 0 and j == 0))
            store.save('application', sid, {
                'job_id': job_id,
                'consent': True,
                'document_ids': docs,
                'portfolio_ids': [f'work-{i}-0'] + (['portfolio-research-agent'] if i == 0 else []),
                'withdrawn': False,
                'student_chosen': True,
                'employer_chosen': employer_chosen,
                'answers': answers,
                'answers_job_version': 1,
                'answer_questions': qlist,
                'audio_ids': audio_ids,
                'sandbox_telemetry': telemetry,
                'review': review,
                'stage': stage,
                'submitted': stamp if answers else '',
            }, app_id)

            # 为面试中与意向阶段的记录建立真实有效的邀约和意向实体，彻底消除“图表有数据但列表为0”的断点
            if stage == 'interview':
                room_id = f'demo-human-room-{app_id}'
                inv_id = f'demo-inv-{app_id}'
                store.save('interview', sid, {
                    'mode': 'human',
                    'application_id': app_id,
                    'invitation_id': inv_id,
                    'questions': qlist,
                    'job_version': 1,
                    'messages': [{'role': 'assistant', 'text': f'{user_name} 同学，欢迎进入 {JOB_SPECS[int(job_id.split("-")[-1])]["title"]} 真人面试室，双方可结合沙盘回放开展终面追问。'}],
                    'signals': [],
                    'consent': True,
                    'completed': False,
                }, room_id)
                store.save('recruiting_invitation', main['employer'], {
                    'starts_at': future_start,
                    'timezone': 'Asia/Shanghai',
                    'duration_minutes': 30,
                    'instructions': '结合已提交的三阶沙盘表现展开 15 分钟业务细节终面。',
                    'application_id': app_id,
                    'job_id': job_id,
                    'student_id': sid,
                    'employer_id': main['employer'],
                    'status': 'confirmed',
                    'waiting_for': None,
                    'interview_id': room_id,
                    'history': [{'at': stamp, 'actor': main['employer'], 'action': 'sent', 'note': '已确认终面排期'}],
                }, inv_id)
            elif stage == 'offer':
                # status='sent' 保留在待学生确认列表，不占 accepted/hired 既定预算承诺，完全兼容 allocation 预算验证
                store.save('recruiting_offer', main['employer'], {
                    'message': f'拟发送 {JOB_SPECS[int(job_id.split("-")[-1])]["title"]} 正式录用意向，欢迎进入后续培养协同。',
                    'application_id': app_id,
                    'job_id': job_id,
                    'student_id': sid,
                    'employer_id': main['employer'],
                    'status': 'sent',
                    'job_version': 1,
                    'resource_commitment': {
                        'salary': JOB_SPECS[int(job_id.split('-')[-1])]['salary_max'],
                        'training': 2000,
                        'mentor': 12,
                    },
                    'history': [{'at': stamp, 'actor': main['employer'], 'action': 'sent', 'note': '通过三阶沙盘与复核后发出录用意向'}],
                }, f'demo-offer-{app_id}')

    school = store.list('university_profile', main['university'])[0]
    for document in store.list('document', main['university']):
        previous = document['data']
        name = previous['name'].replace('华辰财经大学', '中央财经大学')
        body = '\n'.join(b['text'] for b in previous.get('blocks', [])).replace('华辰财经大学', '中央财经大学')
        if name.endswith('.json'):
            data = extract(name + '.txt', body.encode())
            data['name'] = name
        else:
            data = extract(name, body.encode())
        store.save('document', main['university'], data, document['id'])
        (store.root / 'files' / document['id']).write_text(body, encoding='utf-8')
    program = school['data']['program']
    courses = []
    for i, c in enumerate(program['courses']):
        tags = [SKILLS[i % len(SKILLS)], SKILLS[(i + 1) % len(SKILLS)]]
        courses.append({'code': c['id'], 'name': c['name'], 'credits': c['credits'], 'hours': c['hours'], 'skills': tags})
    store.save('university_profile', main['university'], school['data'], school['id'])
    store.save('university_course_catalog', main['university'], {
        'courses': courses,
        'sources': [{'name': '中央财经大学课程目录.csv', 'kind': 'courses', 'imported_at': stamp}]
    }, 'demo-courses')
    seed_plans(store, main, school['data'])

    from backend.store import uid as _uid

    def _build_demo_dialogue(idx: int, student_name: str, job_spec: dict, stage: str) -> list[tuple[str, str]]:
        title = job_spec['title']
        city = job_spec['city']
        salary = f"¥{job_spec['salary_min'] // 1000}k–{job_spec['salary_max'] // 1000}k"
        jid = idx % 5
        if idx == 0:
            return [
                ('employer', f'{student_name}同学你好，看了你在{title}岗位的三阶微实训回放和投研智能体作品，检索阈值 0.72 兜底的思路很扎实，方便进一步聊下岗位细节吗？'),
                ('student', f'老师您好！非常感谢关注。我对贵司{title}岗位的智能体安全边界与评测闭环很感兴趣，方便了解下团队目前最看重哪一块的实战能力吗？'),
                ('employer', f'这个岗位主要面向政企与金融客户做多智能体助手迭代，核心看三点：需求拆解与防幻觉兜底设计、跨研发/业务灰度协调、以及用评测集做量化回归。你刚在职场群沙盘里提出的 25% 常规物流切流 + 高客单强拒答，和我们真实排期非常吻合。'),
                ('student', '明白！我之前用 300 条研报样本把数字幻觉率从 12.4% 压到 1.3%，其中最花时间的是把过期公告按生效日期做元数据预过滤，同时给不确定片段加强制转人工阈值。'),
                ('employer', f'这块经验非常对口。岗位 Base {city}，月薪范围 {salary}，我们已为你预约了 3 天后的 30 分钟业务终面，届时会结合沙盘回放深聊高并发降级方案，时间方便吗？'),
                ('student', '完全方便，我已确认终面排期，这两天会把评测集误拒率与转人工率的权衡数据整理成一页补充材料带上。'),
            ]
        if idx == 5:
            return [
                ('employer', f'{student_name}同学你好，简历上看到你主导过千万级并发多智能体中台与端到端微调，想结合{title}岗位核实几个关键落地细节。'),
                ('student', '你好，我参与的都是集团级战略大模型项目，负责整体架构规划和业务增长闭环，沟通和推进效率都很高。'),
                ('employer', '刚才看了你的三阶沙盘回放：在向量库 30% 并发告警时你建议直接全量上线，能具体说明当时你评估的降级阈值、幻觉率口径和回滚预案是什么吗？'),
                ('student', '当时主要是想配合业务方抢大促节点，技术细节一般是研发同学去调参数和加机器，我这边主要把握大方向和向上对齐目标。'),
                ('employer', f'收到，我们{title}岗位要求产品经理能独立定义评测集口径并与研发对齐容量边界。建议你先补充一份可核验的个人实操片段或指标拆解文档，我们复核后再决定是否进入终面。'),
            ]
        if idx == 6:
            return [
                ('employer', f'{student_name}同学你好，我们正在推进{title}岗位筛选，看到你在简历中写了金融数据分析与研报系统搭建，方便聊聊你最熟悉的检索溯源与 SQL 指标口径吗？'),
                ('student', '您好，我做过金融大数据和智能体相关的课程项目，整体流程都比较熟悉，对上海的实习和转正机会很感兴趣。'),
                ('employer', '注意到你在沙盘实操中对「空检索兜底」和「去重口径」写得偏概括，实际项目中你是如何避免引用过期研报数据或重复计算同一候选人的？'),
                ('student', '这块之前主要是调用现成工具包跑通演示，具体的元数据过滤条件和 SQL 窗口校验还没单独写过完整方案。'),
                ('employer', '感谢如实反馈。这个岗位日常需要高频核对研报字段与指标一致性，我们已把沙盘里的薄弱项同步在反馈里，建议先补齐 SQL 与引用溯源实操再安排下一轮交流。'),
            ]
        if jid == 1:
            if stage == 'offer':
                return [
                    ('employer', f'{student_name}同学你好，你在{title}三阶沙盘里的研报引用溯源和量化评测表现很突出，业务负责人复核后已经通过。'),
                    ('student', f'太开心了！请问{title}岗位入职后的前两个月主要负责哪些模块？转正考核的核心指标一般怎么定？'),
                    ('employer', f'前两个月由资深 PM 一对一带教，聚焦研报表格抽取质检和幻觉拦截规则库维护；转正主要看独立负责 1 个子场景上线及评测准确率达标情况，薪资 {salary}（{city}）。'),
                    ('student', '培养路径非常清晰！我每周可以保证 4 天以上到岗，下月初就能入职，期待加入团队。'),
                    ('employer', '好的，我们已经在「邀约与正式意向」里发出录用意向，你确认后我们同步启动导师排期和入职材料对接。'),
                ]
            return [
                ('employer', f'{student_name}同学你好，看到你投递了{title}（{city} · {salary}），你的金融与数据分析背景很契合，想先了解下你对投研场景 AI 幻觉控制的想法。'),
                ('student', '您好！我平时做行业研报整理时最头疼模型编造财务数据，所以我习惯先拆成“原文段落召回 → 数值字段校验 → 附页码引用”三步，宁可拒答也不编数。'),
                ('employer', '思路很对路。这个岗位需要同时懂基础 SQL 抽数和产品评测集搭建，你方便先完成一下我们岗位自带的三阶微实训沙盘吗？大约 15 分钟。'),
                ('student', '没问题，我今晚就完成三阶沙盘提交，顺便把之前做的行业数据看板截图也授权给您参考。'),
            ]
        if jid == 2:
            if stage == 'offer':
                return [
                    ('employer', f'{student_name}同学你好，你在{title}岗位的流水线断点续跑与音画质检方案非常贴合我们当前业务痛点，复核团队一致推荐发意向。'),
                    ('student', '感谢认可！之前带队做 AIGC 短视频工作流时踩过不少异步超时和音画不同步的坑，所以特别重视幂等重试和分镜版本回溯。'),
                    ('employer', f'我们正缺能把脚本、分镜、配音和剪辑串成稳定流水线的同学。岗位 Base {city}，月薪 {salary}，配有专项算力与导师带教课时。'),
                    ('student', '非常符合我的职业规划！我已收到意向通知，确认下入职时间后立刻回复确认。'),
                    ('employer', '收到，有任何关于工作流技术栈或转正节奏的问题随时在消息里沟通。'),
                ]
            return [
                ('employer', f'{student_name}同学你好，看到你投递了{title}（{city} · {salary}），你过往做过 Python 自动化脚本与多模态内容流程，能聊聊单条视频流水线你是怎么控制失败重试的吗？'),
                ('student', '您好！我会把分镜生成、TTS 配音和画面合成拆成独立状态节点，每步落盘校验文件非空与时长偏差，失败只重跑当前节点，避免整条重做浪费算力。'),
                ('employer', '工程意识很好！我们在沙盘里准备了一道并发调度与异常回滚场景题，欢迎完成后约 30 分钟技术面，我们深入聊下异步队列设计。'),
                ('student', '好的老师，我明天上午完成沙盘提交，周末或工作日下午都可以安排技术面。'),
            ]
        if jid == 3:
            if stage == 'offer':
                return [
                    ('employer', f'{student_name}同学你好，你在{title}实操里的 SQL 去重统计与指标口径拆解非常严谨，风控与经营分析组已经给出录用意向。'),
                    ('student', '谢谢老师！想请教下团队平时主要用哪套数仓和 BI 工具，以及新人上手阶段会先接触哪条业务线的数据？'),
                    ('employer', f'平时以 SQL + Python 为主，配合指标口径字典做日/周经营复盘，新人前四周会先跟进渠道转化漏斗与异常波动归因。Base {city}，月薪 {salary}。'),
                    ('student', '正好和我平时做计量与金融数据清洗的习惯完全吻合，我这边确认意向后会提前熟悉下常见风控口径。'),
                    ('employer', '没问题，录用意向已发在工作台，确认后我把入职前参考资料发你。'),
                ]
            return [
                ('employer', f'{student_name}同学你好，关注到你投递了{title}（{city} · {salary}），这个岗位非常看重 SQL 复杂查询与跨部门口径对齐，方便聊聊你做过最复杂的一次数据清洗吗？'),
                ('student', '您好！我之前处理过跨渠道交易与用户留存表，最容易出错的是重复订单和退款冲销口径，后来用窗口函数按业务主键去重，并单独建了异常行审计表做前后对照。'),
                ('employer', '保留异常行对照的习惯很加分。我们线上沙盘自带了一套只读 SQL 实操题，完成后系统会自动出能力画像，期待看到你的实操结果。'),
                ('student', '明白，我今天下课后就去完成 SQL 沙盘和场景题，完成后在消息里告知您。'),
            ]
        if jid == 4:
            if stage == 'offer':
                return [
                    ('employer', f'{student_name}同学你好，你在{title}沙盘中的 FastAPI 事务边界与模型工具调用容错写得很清楚，研发负责人已经批准发送正式意向。'),
                    ('student', '非常感谢！请问进入团队后主要是负责智能体网关服务开发，还是业务持久化与评测平台？'),
                    ('employer', f'两个方向都会接触，前期以 FastAPI 接口稳定性、超时熔断与 SQLite/Postgres 数据一致性为主，后续可以深度参与 Agent 工具编排。Base {city}，月薪 {salary}。'),
                    ('student', '这个技术栈成长空间很大！我目前课业已经基本结束，可以全勤投入，正在工作台核对意向条款。'),
                    ('employer', '太好了，确认后我们立刻为你锁定导师课时与开发环境权限。'),
                ]
            return [
                ('employer', f'{student_name}同学你好，看到你投递了{title}（{city} · {salary}），想了解下你在 Python 后端开发中处理并发锁竞争或外部大模型接口超时的经验。'),
                ('student', '您好！我一般在网关层给外部模型请求设硬超时和次数上限重试，数据库写操作用短事务并避免在事务内做网络 IO，同时记录结构化请求耗时日志方便排查。'),
                ('employer', '很务实的工程习惯。我们岗位配了线上实操沙盘与架构追问，完成后我们可以直接约一场 30 分钟代码与架构深聊。'),
                ('student', '好的，我对这个方向非常感兴趣，今天内完成测评并同步给您。'),
            ]
        # jid == 0 (AI产品经理 其余候选人)
        return [
            ('employer', f'{student_name}同学你好，看到你投递了{title}（{city} · {salary}），你的跨学科背景和项目经历很有亮点，方便聊聊你对企业级智能体产品落地的理解吗？'),
            ('student', '您好！我觉得企业级智能体不能只看单次对话惊艳度，更关键的是可控性、引用可追溯，以及能真正帮业务省下筛选或核对时间。'),
            ('employer', '观点很到位。我们正在重点考察候选人的需求拆解、评测指标设计和跨团队沟通能力，建议你抽 15 分钟体验一下岗位专属的三阶微实训沙盘。'),
            ('student', '好的老师！我已经查看了岗位能力画像，今晚会完成三阶沙盘并上传补充作品，期待后续深入交流。'),
        ]

    base_chat_time = datetime.now(timezone.utc) - timedelta(hours=3)
    for i, item in enumerate(profiles):
        sid = item['owner']
        with store.connect() as db:
            user_name = db.execute('SELECT name FROM users WHERE id=?', (sid,)).fetchone()['name']
        primary_job_spec = JOB_SPECS[i % 5]
        primary_stage = 'offer' if i in (1, 2, 3, 4) else ('interview' if i in (0, 5, 6, 7) else 'reviewing')
        ident = 'conversation-' + hashlib.sha256((main['employer'] + ':' + sid).encode()).hexdigest()
        thread_end = base_chat_time + timedelta(minutes=(15 - i) * 11)
        store.save('conversation', main['employer'], {'participants': [main['employer'], sid]}, ident)
        turns = _build_demo_dialogue(i, user_name, primary_job_spec, primary_stage)
        with store.connect() as db:
            for turn_idx, (speaker, text) in enumerate(turns):
                msg_time = (thread_end - timedelta(minutes=(len(turns) - 1 - turn_idx) * 7)).isoformat()
                sender_id = main['employer'] if speaker == 'employer' else sid
                db.execute(
                    'INSERT INTO entities VALUES(?,?,?,?,?,?)',
                    (_uid(), 'direct_message', ident, encode({'sender': sender_id, 'text': text}), msg_time, msg_time),
                )
        if sid == main['student']:
            favorite = 'candidate-star-' + hashlib.sha256((main['employer'] + ':' + sid).encode()).hexdigest()
            store.save('candidate_favorite', main['employer'], {'student_id': sid}, favorite)

    from backend.reference_data import import_reference
    import_reference(store)
    store.save('demo_manifest', 'system', {'version': 2, 'origin': 'synthetic_authored', 'main': main}, 'demo-manifest')
    return main


def seed_plans(store, main, school):
    from backend.matching import optimize_courses
    from backend.competition_schemas import DecisionCase
    from backend.decision import run_decision
    from backend.governance import clean_records

    gaps = {'Python': 1.2, '产品设计': 1, '数据分析': .8}
    weights = {k: 1 for k in gaps}
    courses = [
        {'id': 'practice-' + str(i), 'name': name, 'cost': cost, 'credits': 2, 'teacher_hours': 24,
         'lab_hours': 12, 'study_hours': 32, 'months': 2, 'gains': {k: (.7 if j == i else .2) for j, k in enumerate(gaps)}}
        for i, (name, cost) in enumerate([('智能体产品实训', 1200), ('AI视频工作流实践', 1500), ('金融数据分析专题', 1000)])
    ]
    for owner in [main['student'], main['university']]:
        limits = {'cost': 5000, 'credits': 8, 'teacher_hours': 100, 'lab_hours': 60, 'study_hours': 120, 'months': 4}
        own_courses = [dict(c) for c in courses]
        if owner == main['student']:
            profile = store.list('profile', owner)[0]['data']
            limits.update(cost=profile['resources']['budget'], study_hours=profile['resources']['study_hours'], months=profile['resources']['months'], credits=0, teacher_hours=0, lab_hours=0)
            for course in own_courses:
                course.update(credits=0, teacher_hours=0, lab_hours=0)
        result = optimize_courses(gaps, weights, own_courses, limits)
        store.save('learning_plan' if owner == main['student'] else 'optimization', owner,
                   {'input': {'gaps': gaps, 'weights': weights, 'courses': own_courses, 'limits': limits}, 'result': result}, 'plan-' + owner)

    source = {
        'title': '校企岗位与课程协同研究', 'url': '', 'reference': '校企实践项目岗位与课程方案', 'collected_at': now()[:10],
        'method': 'internal_aggregate', 'license_basis': '当前空间内编写的岗位与课程方案，仅用于流程体验',
        'research_permitted': True, 'contains_personal_data': False, 'redaction_reviewed': True,
        'split': 'development', 'scope': '当前空间内校企合作培养方案的情景测算',
        'declaration': '岗位与培养过程的情景输入，由操作人确认后用于测算', 'origin': 'synthetic_authored'
    }
    store.save('research_source', main['university'], source, 'demo-research-source')
    categories = [d['job_category'] for d in school['program']['directions']]
    recruitment = [
        {'record_id': 'rec-' + str(i), 'title': cat, 'industry': '金融科技', 'category': cat, 'region': '北京',
         'month': now()[:7], 'salary_min': 8000, 'salary_max': 15000, 'verified_headcount': 30,
         'headcount_evidence': '当前情景设定的校企合作年度计划名额',
         'skills': [{'name': skill, 'level': 4, 'weight': 1} for skill in SKILLS]}
        for i, cat in enumerate(categories)
    ]
    employment = [{'program_code': school['program']['code'], 'year': 2025, 'graduates': 90, 'employed': 78,
                   'related_employed': 63, 'average_salary': 8500, 'salary_sample': 60}]
    provenance = []
    for ident, kind, records in [('demo-recruitment', 'recruitment', recruitment), ('demo-employment', 'employment', employment)]:
        records, processing = clean_records(kind, records)
        digest = hashlib.sha256(encode(records).encode()).hexdigest()
        data = {
            'source_id': 'demo-research-source', 'kind': kind, 'records': records, 'split': 'development',
            'processing': processing, 'sha256': digest, 'original_sha256': digest, 'source_snapshot': source,
            'immutable': True, 'record_fingerprints': []
        }
        store.save('research_dataset', main['university'], data, ident)
        provenance.append({'dataset_id': ident, 'sha256': digest, 'source': source, 'processing': processing})
    case = DecisionCase(
        title='经济与金融科技专业培养方案协同优化', recruitment_id='demo-recruitment', employment_id='demo-employment',
        program=school['program'], actions=school['actions'], admissions={'min_seats': 60, 'max_seats': 120},
        scenarios=[{'name': name, 'demand_growth': growth, 'salary_growth': growth, 'skill_gain_factor': factor, 'probability': prob}
                   for name, growth, factor, prob in [('乐观', .05, 1.1, .2), ('基准', 0, 1, .6), ('悲观', -.05, .7, .2)]],
        assumptions='课程能力增益及年度合作计划为情景假设，实施后按课程考核和毕业跟踪更新。',
        market_scope_confirmed=True, annual_demand_confirmed=True, skill_employment_elasticity=.2
    ).model_dump()
    store.save('decision_case', main['university'], case, 'demo-decision-case')
    result = run_decision(case, recruitment, employment)
    store.save('decision_run', main['university'], {
        'case_id': 'demo-decision-case', 'case': case, 'result': result,
        'provenance': provenance, 'policy_use': '按课程考核与招聘计划进行情景测算'
    }, 'demo-decision-run')
