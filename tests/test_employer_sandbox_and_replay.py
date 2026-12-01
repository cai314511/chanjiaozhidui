"""企业端三阶能力量化沙盘、诊断校准、音画回放与三端学籍认证闭环测试。"""
from fastapi.testclient import TestClient

from tests.test_api import account, job_data, system


def test_sandbox_sql_execution_collab_voice_replay_and_school_verification(system):
    employer = account(system, 'employer', 'sbx-emp')
    student = account(system, 'student', 'sbx-stu')
    stranger = account(system, 'employer', 'sbx-other-emp')
    university = account(system, 'university', 'sbx-univ')

    # 1. 企业读取模板并生成三阶考核包，发布岗位
    tpl_res = employer.get('/api/recruiting/sandbox/templates')
    assert tpl_res.status_code == 200 and len(tpl_res.json()) >= 4

    gen = employer.post('/api/recruiting/sandbox/generate', json={
        'title': '金融数据分析师',
        'industry': '金融科技',
        'description': '负责高频金融交易数据清洗与 SQL 口径对齐',
        'requirements': [
            {'skill': 'SQL', 'target': 4, 'weight': 50, 'mandatory': True, 'category': '数字能力'},
            {'skill': '沟通协作', 'target': 3.5, 'weight': 30, 'mandatory': True, 'category': '综合能力'},
            {'skill': '数据分析', 'target': 3.5, 'weight': 20, 'mandatory': False, 'category': '业务能力'},
        ],
        'use_ai': False,
    })
    assert gen.status_code == 200, gen.text
    questions = gen.json()['questions']
    assert len(questions) >= 3
    assert any((q.get('sandbox') or {}).get('lab_mode') == 'sql' for q in questions)

    spec = job_data()
    spec.update({
        'title': '金融数据分析师',
        'industry': '金融科技',
        'graduation_from': '2026-01',
        'graduation_to': '2028-06',
        'degrees': ['本科'],
        'academic_statuses': ['在读'],
        'requirements': [
            {'skill': 'SQL', 'target': 4, 'weight': 50, 'mandatory': True, 'category': '数字能力'},
            {'skill': '沟通协作', 'target': 3.5, 'weight': 30, 'mandatory': True, 'category': '综合能力'},
            {'skill': '数据分析', 'target': 3.5, 'weight': 20, 'mandatory': False, 'category': '业务能力'},
        ],
        'questions': questions,
    })
    job = employer.post('/api/jobs', json=spec).json()

    # 2. 学生加入高校入校码；高校认证前仍为待核验，认证后自动放行
    univ_me = university.get('/api/auth/me').json()
    student.put('/api/profile', json={
        'school_name': univ_me['name'],
        'school_code': univ_me['school_code'],
        'major': '经济学',
        'degree': '本科',
        'academic_status': '在读',
        'graduation_month': '2027-06',
        'abilities': {'SQL': {'level': 3.5, 'evidence': '课程项目'}},
    })
    qual_before = student.get('/api/recruiting/job-qualifications').json()[job['id']]
    assert qual_before['status'] == 'pending'

    stu_me = student.get('/api/auth/me').json()
    verify_res = university.post(f"/api/university/verifications/{stu_me['id']}", json={'verified': True, 'courses': ['数据库系统']})
    assert verify_res.status_code == 200 and verify_res.json()['school_verified'] is True
    qual_after = student.get('/api/recruiting/job-qualifications').json()[job['id']]
    assert qual_after['status'] == 'eligible'

    # 3. 学生投递并运行 SQL 安全沙箱（正确执行 / 安全阻断）、多智能体群聊与逐轮录音上传
    app_res = student.post('/api/applications', json={'job_id': job['id'], 'consent': True}).json()
    aid = app_res['id']
    hard_q = next(q for q in questions if (q.get('sandbox') or {}).get('stage') == 'hard_lab')
    soft_q = next(q for q in questions if (q.get('sandbox') or {}).get('stage') == 'soft_collab')
    voice_q = next(q for q in questions if (q.get('sandbox') or {}).get('stage') == 'voice_probe')

    # 注入写操作与多语句必须被拦截
    bad_sql = student.post(f'/api/applications/{aid}/lab/run', json={
        'question_id': hard_q['id'],
        'content': 'DROP TABLE jobs; SELECT 1;',
    }).json()
    assert bad_sql['ok'] is False

    # 正确查询获得满分
    good_sql = hard_q['sandbox']['expected_sql']
    ok_sql = student.post(f'/api/applications/{aid}/lab/run', json={
        'question_id': hard_q['id'],
        'content': good_sql,
    }).json()
    assert ok_sql['ok'] is True and ok_sql['score'] == 100

    # 多智能体群聊协商
    collab = student.post(f'/api/applications/{aid}/collab/turn', json={
        'question_id': soft_q['id'],
        'text': '我建议第一阶段采用双口径对照，返点沿用下单口径，风控决策用净实付并增加7天退单灰度监控。',
        'history': soft_q['sandbox']['opening'],
    }).json()
    assert collab['evaluation']['soft_score'] >= 65
    assert any(m.get('role') == 'system' for m in collab['messages'])

    # 上传音频绑定语音问答及 AI 追问轮次
    audio_up = student.post('/api/audio', files={'file': ('probe.mp3', b'ID3demo-audio-bytes', 'audio/mpeg')}).json()
    answers_map = {q['id']: f'{q["skill"]} 实操回答' for q in questions}
    answers_map[hard_q['id']] = good_sql
    answers_map[soft_q['id']] = '已协调市场与风控采取双口径对照方案'
    submit_ans = student.post(f'/api/applications/{aid}/answers', json={
        'job_version': job['version'],
        'answers': answers_map,
        'audio_ids': [audio_up['id']],
        'sandbox_telemetry': {
            'hard_run': ok_sql,
            'collab_messages': collab['messages'],
            'paste_chars': 0,
            'question_audio': {voice_q['id']: audio_up['id']},
        },
    })
    assert submit_ans.status_code == 200

    # 4. 企业端获取回放与诊断，非本岗位企业访问受阻
    assert stranger.get(f'/api/recruiting/applications/{aid}/replay').status_code == 403
    assert stranger.get(f"/api/audio/{audio_up['id']}").status_code == 403

    replay = employer.get(f'/api/recruiting/applications/{aid}/replay')
    assert replay.status_code == 200, replay.text
    rdata = replay.json()
    assert rdata['hard_score'] == 100.0
    assert rdata['soft_score'] >= 65.0
    assert rdata['school_verified'] is True
    assert len(rdata['final_probes']) == 3
    assert any(v['audio_id'] == audio_up['id'] for v in rdata['voice_records'])
    assert 'SQL' in rdata['suggested_review']
    assert employer.get(f"/api/audio/{audio_up['id']}").status_code == 200

    diag = employer.get('/api/recruiting/diagnostics')
    assert diag.status_code == 200 and 'metrics' in diag.json()

    cal = employer.post(f"/api/recruiting/jobs/{job['id']}/calibrate", json={'action': 'relax_mandatory'})
    assert cal.status_code == 200 and cal.json()['version'] == job['version'] + 1


def test_demo_workspace_includes_audio_and_diagnostics(tmp_path):
    from backend.app import create_app
    with TestClient(create_app(tmp_path / 'formal')) as client:
        assert client.post('/api/demo/enter').is_success
        assert client.post('/api/demo/switch', json={'role': 'employer'}).is_success
        diag = client.get('/api/recruiting/diagnostics').json()
        assert len(diag['blind_contrast']) == 2
        assert diag['metrics']['school_verified_ratio'] > 0
        # 校验盲测对比双方均可打开音画回放且存在可听音频流
        for item in diag['blind_contrast']:
            rep = client.get(f"/api/recruiting/applications/{item['application_id']}/replay")
            assert rep.status_code == 200
            voice_urls = [v['audio_url'] for v in rep.json()['voice_records'] if v.get('audio_url')]
            assert voice_urls, f'预期预置演示样本存在真实音频: {item}'
            audio_resp = client.get(voice_urls[0])
            assert audio_resp.status_code == 200 and len(audio_resp.content) > 1000
