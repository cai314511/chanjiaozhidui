import {clientId,state,e,fmt,money,shortTime,api,post,put,on,button,dialog,closeDialog,field,select,check,heading,empty,navigate,values,splitList,num,toast,refresh,getJob,paintBars,badge} from './core.js';
import {scoreHtml} from './views.js';
import {dictateInto} from './voice.js';
import {bindPersistentAllocation} from './recruiting-workflow.js';

const stageLabels={hard_lab:'① 硬技能实操',soft_collab:'② 职场群聊协作',voice_probe:'③ 语音追问'};
function reqRow(r={skill:'',mandatory:false,category:'专业能力'}){return `<tr class="requirement-row"><td><input class="skill-input" name="skill" value="${e(r.skill)}" aria-label="能力名称" required maxlength="60"></td><td><select name="category" aria-label="能力类别">${['专业能力','数字能力','业务能力','综合能力','职业规范','语言技能'].map(c=>`<option ${c===r.category?'selected':''}>${c}</option>`).join('')}</select></td><td><input name="target" type="number" min="1" max="5" step="0.5" value="${r.target??3}" aria-label="目标熟练度" required></td><td><input name="weight" type="number" min="0" max="100" value="${r.weight??1}" aria-label="能力权重" required></td><td><input name="mandatory" type="checkbox" ${r.mandatory?'checked':''} aria-label="必要能力条件"></td><td>${button('移除','remove-row','','small')}</td></tr>`;}
function questionRow(q={id:clientId().slice(0,8),title:'',kind:'scenario',skill:'',rubric:'',sandbox:null}){
 const sbxTag=q.sandbox?.stage?`<span class="tag blue">${stageLabels[q.sandbox.stage]||'沙盘任务'}</span>`:'';
 const sbxNote=q.sandbox?.stage==='hard_lab'?(q.sandbox.lab_mode==='sql'?'内置 SQL 只读内存数据表沙箱与 3 条客观断言':'支持结构化方案工作台与规则自检'):q.sandbox?.stage==='soft_collab'?`双智能体冲突剧本：${(q.sandbox.roles||[]).map(r=>r.name).join(' vs ')}`:q.sandbox?.stage==='voice_probe'?'支持语音录制留存原声 + 靶向追问':'';
 return `<div class="question-row" data-qid="${e(q.id)}"><div class="inline tight-row">${sbxTag}<small class="hint tight-hint">${e(sbxNote)}</small></div><div class="grid3">${field('题目标识（复核时引用）','qid',q.id,'text','readonly')}<div class="field"><label>测评形式<select name="kind">${Object.entries({scenario:'工作场景模拟',text:'文字考题',voice:'语音对话'}).map(([key,label])=>`<option value="${key}" ${q.kind===key?'selected':''}>${label}</option>`).join('')}</select></label></div>${field('对应能力名称','qskill',q.skill,'text','required')}</div>${field('考题 / 工作场景','qtitle',q.title,'textarea','required maxlength="4000"')}${field('1–5级评分标准与观察要点','rubric',q.rubric,'textarea','required maxlength="4000"')}<textarea name="qsandbox" hidden>${e(q.sandbox?JSON.stringify(q.sandbox):'')}</textarea><div class="inline">${button('移除题目','remove-question','','small')}</div></div>`;
}
export function jobEditor(draft=null){
 const j=draft||{title:'',industry:state.industry||'',city:'',work_mode:'现场',salary_min:'',salary_max:'',capacity:1,description:'',training_cost:0,mentor_hours:0,requirements:[{skill:'',target:3,weight:20,mandatory:false,category:'专业能力'}],questions:[],hard:{majors:[],schools:[],languages:[]}};
 dialog('发布岗位与测评',`<form id="job-form"><div class="input-hub">${button('从JD整理岗位','job-assistant','','gold-btn')}${button('上传JD与案例','upload')}</div><section class="panel"><h3>01 · 岗位核心信息</h3><div class="grid2">${field('岗位名称','title',j.title,'text','required maxlength="120"')}${field('所属赛道，可选择或输入','industry',j.industry,'text','required maxlength="100" list="job-track-options"')}<datalist id="job-track-options"></datalist>${field('工作城市','city',j.city,'text','required maxlength="40"')}${select('工作方式','work_mode',['现场','混合','远程'],j.work_mode)}${field('月薪下限（元）','salary_min',j.salary_min,'number','required min="0"')}${field('月薪上限（元）','salary_max',j.salary_max,'number','required min="0"')}${field('招聘名额','capacity',j.capacity,'number','required min="1" max="10000"')}${field('每位学生培训预算（元）','training_cost',j.training_cost,'number','required min="0"')}${field('每位学生导师投入（课时）','mentor_hours',j.mentor_hours,'number','required min="0" step="0.5"')}</div>${field('岗位JD、工作内容与培养目标','description',j.description,'textarea','required maxlength="30000"')}</section><section class="panel"><h3>02 · 岗位能力要求（区分硬技能与软技能）</h3><p class="hint">目标熟练度：1了解概念、2需指导完成、3独立完成、4处理复杂任务、5指导他人与改进方法；可保留半级。权重0–100，合计须大于零。必要能力发布前必须配置对应题目与评分标准，草稿允许待补。</p><div class="table-wrap"><table><thead><tr><th>能力名称</th><th>类别</th><th>目标等级</th><th>权重</th><th>必要</th><th>操作</th></tr></thead><tbody id="requirements">${j.requirements.map(reqRow).join('')}</tbody></table></div>${button('＋ 添加能力','add-requirement')}</section><section class="panel"><h3>03 · 三阶综合能力量化与面试设置</h3><p class="hint">告别单调纯文字简答题：企业可点击一键装配「① 硬技能实操沙箱 + ② 多智能体职场群聊 + ③ 语音追问面试」，或在下方自由定制每一道考题与评分标准。</p><div class="inline mb-md">${button('✦ Agent 一键生成三阶考核包','generate-sandbox','','primary')}<select id="sandbox-template-pick" class="control template-select" aria-label="选用标准沙盘模板"><option value="">选用行业标准沙盘模板…</option></select>${button('＋ 添加测评题','add-question','','small')}${button('补齐待测评能力','fill-missing-questions','','small')}</div><div id="questions">${j.questions.map(questionRow).join('')}</div></section><section class="panel"><h3>04 · 毕业与学历资格及背景条件（选填，留空表示不限）</h3><div class="grid2 mt-sm">${field('目标毕业起始年月','graduation_from',j.graduation_from||'','month')}${field('目标毕业截止年月','graduation_to',j.graduation_to||'','month')}${field('目标学历，逗号分隔（专科、本科、硕士、博士）','degrees',(j.degrees||[]).join('，'))}${field('学业状态，逗号分隔（在读、已毕业、休学、结业）','academic_statuses',(j.academic_statuses||[]).join('，'))}</div><div class="grid3">${field('允许的专业，逗号分隔','majors',j.hard.majors.join('，'))}${field('允许的院校，逗号分隔','schools',j.hard.schools.join('，'))}${field('要求的语言资格，逗号分隔','languages',j.hard.languages.join('，'))}</div><p class="hint">学生经高校教务背书或企业核验后，将自动通过学籍资格门禁，减少反复人工核验摩擦。</p></section>${!j.id?`<div class="panel">${select('发布方式','status',['published','draft'],'published')}</div>`:''}<p class="error-text" id="job-error"></p><div class="form-actions">${button('取消','close-modal')}<button type="submit" class="btn primary">确认并发布岗位</button></div></form>`);
 const modalEl=document.querySelector('#modal');modalEl.classList.add('wide-modal');
 const jobForm=document.querySelector('#job-form');
 if(!j.id){const status=jobForm.elements.status;status.options[0].textContent='立即发布招聘';status.options[1].textContent='保存为草稿';}
 const epoch=state.sessionEpoch;
 Promise.all([api('/market/tracks'),api('/company/profile'),api('/recruiting/sandbox/templates').catch(()=>[])]).then(([tracks,company,templates])=>{
  if(!jobForm.isConnected||epoch!==state.sessionEpoch)return;
  jobForm.querySelector('#job-track-options').innerHTML=[...new Set([...company.tracks,...tracks.map(t=>t.name)])].map(t=>`<option value="${e(t)}"></option>`).join('');
  if(!jobForm.industry.value&&company.tracks.length)jobForm.industry.value=company.tracks[0];
  const tplPick=jobForm.querySelector('#sandbox-template-pick');
  if(tplPick&&templates.length){
   tplPick.innerHTML='<option value="">选用行业标准沙盘模板…</option>'+templates.map(t=>`<option value="${e(t.id)}">${e(t.name)}</option>`).join('');
   tplPick.onchange=()=>{
    const picked=templates.find(t=>t.id===tplPick.value);if(!picked)return;
    jobForm.querySelector('#questions').innerHTML=picked.questions.map(questionRow).join('');
    toast('已套用「'+picked.name+'」三阶考核包，可继续微调题干或评分标准');
   };
  }
 }).catch(error=>{if(jobForm.isConnected)document.querySelector('#job-error').textContent='参考建议暂未载入，可直接填写：'+error.message;});
 if(j.id){document.querySelector('.dialog-head h2').textContent='编辑岗位与测评';document.querySelector('#job-form [type=submit]').textContent='保存岗位新版本';document.querySelector('#job-error').insertAdjacentHTML('beforebegin','<p class="notice">修改岗位内容后，原测评需要重新核实，双方需要重新选择。</p>');}
 document.querySelector('#job-form').addEventListener('submit',async event=>{
  event.preventDefault();const form=event.currentTarget,data=values(form);
  const requirements=[...form.querySelectorAll('.requirement-row')].map(row=>({skill:row.querySelector('[name=skill]').value.trim(),category:row.querySelector('[name=category]').value,target:num(row.querySelector('[name=target]').value),weight:num(row.querySelector('[name=weight]').value),mandatory:row.querySelector('[name=mandatory]').checked}));
  const questions=[...form.querySelectorAll('.question-row')].map(row=>{
   let sandbox=null;const rawSbx=row.querySelector('[name=qsandbox]')?.value;
   if(rawSbx){try{sandbox=JSON.parse(rawSbx);}catch{sandbox=null;}}
   return {id:row.querySelector('[name=qid]').value,title:row.querySelector('[name=qtitle]').value,kind:row.querySelector('[name=kind]').value,skill:row.querySelector('[name=qskill]').value.trim(),rubric:row.querySelector('[name=rubric]').value,...(sandbox?{sandbox}:{})};
  });
  const payload={title:data.title,industry:data.industry,city:data.city,work_mode:data.work_mode,description:data.description,requirements,questions,hard:{majors:splitList(data.majors),schools:splitList(data.schools),languages:splitList(data.languages)}};
  Object.assign(payload,{graduation_from:data.graduation_from||'',graduation_to:data.graduation_to||'',degrees:splitList(data.degrees),academic_statuses:splitList(data.academic_statuses),status:data.status||'published'});
  for(const k of ['salary_min','salary_max','capacity','training_cost','mentor_hours'])payload[k]=num(data[k]);
  const btn=form.querySelector('[type=submit]');btn.disabled=true;
  try{if(j.id)await put('/jobs/'+j.id+'?version='+j.version,payload);else await post('/jobs',payload);form.dispatchEvent(new Event('job-saved'));await refresh();closeDialog();navigate('jobs');toast(j.id?'岗位新版本已保存':'岗位已发布');}catch(err){document.querySelector('#job-error').textContent=err.message;}finally{btn.disabled=false;}
 });
}
on('generate-sandbox',async el=>{
 const form=el.closest('form');if(!form)return;
 const d=values(form);
 const requirements=[...form.querySelectorAll('.requirement-row')].map(row=>({skill:row.querySelector('[name=skill]').value.trim(),category:row.querySelector('[name=category]').value,target:num(row.querySelector('[name=target]').value),weight:num(row.querySelector('[name=weight]').value),mandatory:row.querySelector('[name=mandatory]').checked})).filter(r=>r.skill);
 const orig=el.textContent;el.disabled=true;el.textContent='正在装配三阶沙盘…';
 try{
  const res=await post('/recruiting/sandbox/generate',{title:d.title||'',industry:d.industry||'',description:d.description||'',requirements,use_ai:false});
  form.querySelector('#questions').innerHTML=res.questions.map(questionRow).join('');
  toast('已按「'+res.template_name+'」生成三阶量化考核包，可直接调整任何题目');
 }catch(err){toast(err.message);}
 finally{if(el.isConnected){el.disabled=false;el.textContent=orig;}}
});
on('edit-job',async el=>jobEditor(await api('/recruiting/jobs/'+el.dataset.id+'/spec')));
export function bindJobActions(){
 document.querySelectorAll('.job-card [data-action="weight-job"]').forEach(el=>{if(!el.closest('.job-card').querySelector('[data-action="edit-job"]'))el.insertAdjacentHTML('beforebegin',button('编辑岗位与测评','edit-job',el.dataset.id));});
 document.querySelectorAll('.job-card [data-action="application-detail"]').forEach(el=>el.insertAdjacentHTML('afterend',button('测评版本记录','assessment-history',el.dataset.id)));
}
on('assessment-history',async el=>{
 const records=await api('/applications/'+el.dataset.id+'/history');
 dialog('测评版本记录',records.length?records.map(row=>`<section class="panel"><h3>岗位版本 ${row.job_version}</h3><small>${e(shortTime(row.saved_at))}</small>${Object.entries(row.answers).map(([qid,answer])=>`<div class="source-block"><span>${e(qid)}</span><p>${e(answer)}</p></div>`).join('')}${row.review?Object.entries(row.review.abilities).map(([skill,obs])=>`<p class="pre">${e(skill)} · ${obs.level}级\n${e(obs.evidence)}</p>`).join(''):'<p class="hint">此版本尚未复核</p>'}</section>`).join(''):empty('尚无历史测评','修改回答或复核时，原始证据将保留为版本记录。'));
});
on('new-job',()=>jobEditor());on('add-requirement',()=>document.querySelector('#requirements').insertAdjacentHTML('beforeend',reqRow()));on('remove-row',el=>el.closest('tr').remove());on('add-question',()=>document.querySelector('#questions').insertAdjacentHTML('beforeend',questionRow()));on('remove-question',el=>el.closest('.question-row').remove());
on('fill-missing-questions',el=>{
 const form=el.closest('form');
 const covered=new Set([...form.querySelectorAll('[name=qskill]')].map(field=>field.value.trim()));
 const needed=[...form.querySelectorAll('.requirement-row')].flatMap(row=>{
  const skill=row.querySelector('[name=skill]').value.trim();
  return skill&&(row.querySelector('[name=mandatory]').checked||Number(row.querySelector('[name=weight]').value)>0)?[skill]:[];
 });
 const missing=[...new Set(needed)].filter(skill=>!covered.has(skill));
 if(!missing.length){toast(needed.length?'岗位能力已有对应题目':'先填写需要测评的岗位能力');return;}
 const host=form.querySelector('#questions');
 const slots=30-host.querySelectorAll('.question-row').length;
 if(missing.length>slots){toast('最多可设置 30 道题，请先整理已有题目');return;}
 host.insertAdjacentHTML('beforeend',missing.map(skill=>questionRow({
  id:clientId().slice(0,8),skill,kind:'scenario',
  title:`请结合一个使用「${skill}」解决问题的例子，说明你的步骤、判断依据和验证结果。`,
  rubric:'1级：能解释基础概念；2级：在指导下完成；3级：独立完成常规任务；4级：能处理复杂情况并验证结果；5级：能总结和改进方法。'
 })).join(''));
 toast('已补齐 '+missing.length+' 道草稿，请核对题目与评分标准后保存。');
});
on('job-detail',el=>{const j=getJob(el.dataset.id);dialog(j.title,`<div class="chips"><span class="tag">${e(j.industry)}</span><span class="tag">${e(j.city)}</span><span class="tag">${e(j.work_mode)}</span></div><p class="salary">${money(j.salary_min)}–${money(j.salary_max)} / 月</p><p class="pre">${e(j.description)}</p><h3>岗位需要的能力</h3>${j.requirements.map(r=>`<div class="rank-item"><div><strong class="subtle">${e(r.skill)}</strong><p class="hint">${e(r.category)}</p></div>${r.mandatory?'<span class="tag blue">必要条件</span>':''}</div>`).join('')}<h3 class="small-title">背景条件</h3>${Object.entries(j.hard).map(([k,v])=>`<p class="hint">${{majors:'专业',schools:'院校',languages:'语言'}[k]}：${e(v.join('、')||'不限')}</p>`).join('')}<h3 class="small-title">三阶微实训与测评任务</h3>${j.questions.length?j.questions.map(q=>`<div class="question"><div class="inline">${q.sandbox?.stage?`<span class="tag blue">${stageLabels[q.sandbox.stage]||''}</span>`:''}<small>${e(q.skill)}</small></div><h4>${e(q.title)}</h4><p class="hint">${e(q.rubric)}</p></div>`).join(''):'<p class="hint">企业尚未发布测评题。</p>'}`);});

function abilityRow(skill='',obs={level:0,evidence:''}){return `<tr class="ability-row"><td><input name="ability" class="skill-input" value="${e(skill)}" placeholder="如：产品设计" aria-label="能力名称" required></td><td><input name="level" type="number" min="0" max="5" step="0.5" value="${obs.level}" aria-label="自述等级" required></td><td><input name="evidence" value="${e(obs.evidence)}" placeholder="经历、项目或文档位置" aria-label="能力依据"></td><td>${button('移除','remove-row','','small')}</td></tr>`;}
export async function profilePage(draft=null){
 const p=draft||await api('/profile');state.profile=p;
 return heading('我的能力与职业规划','用真实材料呈现自己，并明确什么样的岗位适合你。')+`<form id="profile-form"><div class="panel"><h3>教育与经历</h3><div class="grid2">${field('专业','major',p.major)}${field('院校名称','school_name',p.school_name)}${field('语言资格','language',p.language)}${field('高校入校码（可选）','school_code',p.school_code||'')}</div><p class="hint">填写入校码后，匿名能力汇总可用于本校培养诊断。成绩单、培养方案等原文保留在个人资料库。</p>${field('职业规划','career',p.career,'textarea')}${field('工作、实习与项目经历','experience',p.experience,'textarea')}</div><div class="panel"><h3>能力自述</h3><p class="hint">0表示尚未掌握，1了解概念，2指导下操作，3独立完成常规任务，4解决复杂问题，5设计与创新。自述等级用于暂定匹配，企业测评复核后才计入核实分。</p><div class="table-wrap"><table><thead><tr><th>能力名称</th><th>自述等级</th><th>材料或经历依据</th><th>操作</th></tr></thead><tbody id="abilities">${Object.entries(p.abilities||{}).map(([k,v])=>abilityRow(k,v)).join('')}</tbody></table></div>${button('＋ 添加能力','add-ability')}</div><div class="panel"><h3>我的岗位偏好</h3><div class="grid2">${field('期望月薪（元，0表示无要求）','salary_target',p.preferences.salary_target,'number','min="0"')}${field('目标城市，逗号分隔','cities',p.preferences.cities.join('，'))}${field('目标行业，逗号分隔','industries',p.preferences.industries.join('，'))}${field('工作方式，逗号分隔','work_modes',p.preferences.work_modes.join('，'))}</div>${field('希望发展的能力，逗号分隔','goals',p.preferences.goals.join('，'))}${check('将期望月薪作为必要条件','salary_hard',p.preferences.salary_hard)}${check('将目标城市作为必要条件','city_hard',p.preferences.city_hard)}<h4 class="small-title">各项偏好的重要性</h4><div class="grid3">${Object.entries({salary:'薪资',city:'城市',industry:'行业',work_mode:'工作方式',development:'能力成长'}).map(([k,label])=>field(label,'pref_'+k,p.preferences.weights[k]??0,'number','min="0" max="100"')).join('')}</div></div><div class="form-actions"><button type="submit" class="btn primary">保存画像与偏好</button></div></form>`;
}
export function bindProfile(){
 const form=document.querySelector('#profile-form');if(!form)return;
 const resources=state.profile?.resources||{budget:0,study_hours:0,months:0};
 form.querySelector('.form-actions').insertAdjacentHTML('beforebegin',`<section class="panel"><h3>我的学习资源</h3><p class="hint">用于学习方案优化的实际资源上限。填写可承担的费用、可投入时间与完成期限。</p><div class="grid3">${field('学习预算（元）','resource-budget',resources.budget,'number','min="0" required')}${field('可投入学习课时','resource-study_hours',resources.study_hours,'number','min="0" required')}${field('完成期限（月）','resource-months',resources.months,'number','min="0" max="120" required')}</div></section>`);
 form.addEventListener('submit',async event=>{
  event.preventDefault();const d=values(form),abilities={};
  try{
   for(const row of form.querySelectorAll('.ability-row')){const skill=row.querySelector('[name=ability]').value.trim();if(skill in abilities)throw new Error('能力名称不能重复');abilities[skill]={level:num(row.querySelector('[name=level]').value),evidence:row.querySelector('[name=evidence]').value};}
   const preferences={salary_target:num(d.salary_target),cities:splitList(d.cities),industries:splitList(d.industries),work_modes:splitList(d.work_modes),goals:splitList(d.goals),salary_hard:form.salary_hard.checked,city_hard:form.city_hard.checked,weights:Object.fromEntries(['salary','city','industry','work_mode','development'].map(k=>[k,num(d['pref_'+k])]))};
   const resources=Object.fromEntries(['budget','study_hours','months'].map(k=>[k,num(d['resource-'+k])]));
   await put('/profile',{major:d.major,school_name:d.school_name,school_code:d.school_code,language:d.language,career:d.career,experience:d.experience,abilities,preferences,resources});toast('画像已保存；既有测评需要重新核实');
  }catch(err){toast(err.message);}
 });
}
on('add-ability',()=>document.querySelector('#abilities').insertAdjacentHTML('beforeend',abilityRow()));
on('student-match',async el=>{const j=getJob(el.dataset.id),epoch=state.sessionEpoch;dialog('正在评估匹配', '<div class="loading">正在结合岗位与经历计算</div>');const result=await api('/jobs/'+j.id+'/match');if(epoch!==state.sessionEpoch||!document.querySelector('#modal').open)return;dialog('双向匹配 · '+j.title,scoreHtml(result)+`<div class="form-actions">${button('授权并投递','apply-dialog',j.id,'primary')}</div>`);});
on('apply-dialog',async el=>{
 const j=getJob(el.dataset.id),portfolio=await api('/portfolio');
 dialog('投递 · '+j.title,`<form id="apply-form"><p class="hint">投递后，${e(j.company)}可以查看你的当前画像、该岗位的测评回答，以及下方选中的资料。你可以随时撤回投递。</p><h3>选择本次授权的资料</h3>${state.documents.map(d=>check(d.name,'doc_'+d.id)).join('')||'<p class="hint">尚未上传文档，可以先投递后参加测评。</p>'}${portfolio.length?'<h3>授权作品与视频</h3>'+portfolio.map(d=>check(d.name,'portfolio_'+d.id)).join(''):''}${check('我同意向该岗位企业开放上述画像、测评和所选资料','consent')}<p class="error-text" id="apply-error"></p><button type="submit" class="btn primary">确认授权并投递</button></form>`);
 document.querySelector('#apply-form').addEventListener('submit',async event=>{event.preventDefault();const form=event.currentTarget;try{await post('/applications',{job_id:j.id,consent:form.consent.checked,document_ids:state.documents.filter(d=>form.elements['doc_'+d.id]?.checked).map(d=>d.id),portfolio_ids:portfolio.filter(d=>form.elements['portfolio_'+d.id]?.checked).map(d=>d.id)});await refresh();closeDialog();navigate('applications');toast('投递已提交');}catch(err){document.querySelector('#apply-error').textContent=err.message;}});
});
on('application-detail',async el=>{
 const a=await api('/applications/'+el.dataset.id),portfolio=await Promise.all((a.portfolio_ids||[]).map(id=>api('/portfolio/'+id)));
 const qMap=Object.fromEntries((a.job.questions||[]).map(q=>[q.id,q]));
 const docNames=Object.fromEntries(state.documents.map(d=>[d.id,d.name]));
 dialog('匹配与资料',`<h3>${e(a.job.title)}</h3>${scoreHtml(a.match)}${state.user.role==='employer'?`<details><summary>查看已授权学生介绍${a.profile.school_verified?' · <span class="tag green">高校教务已认证</span>':''}</summary><p class="pre">专业：${e(a.profile.major)}\n院校：${e(a.profile.school_name)}\n语言：${e(a.profile.language)}\n职业规划：${e(a.profile.career)}\n经历：${e(a.profile.experience)}</p></details>`:''}<h4 class="small-title">已授权资料</h4>${a.document_ids.map(id=>button(docNames[id]||'简历/证明材料','document',id,'small')).join(' ')||'<p class="hint">未选择文档</p>'}${portfolio.length?'<h4 class="small-title">作品与视频</h4>'+portfolio.map(item=>`<section class="panel"><h4>${e(item.name)}</h4>${item.mime.startsWith('video/')?`<video controls preload="metadata" class="portfolio-video" src="/api/portfolio/${item.id}/file"></video>`:item.mime.startsWith('audio/')?`<audio controls src="/api/portfolio/${item.id}/file"></audio>`:item.mime.startsWith('image/')?`<img class="portfolio-image" src="/api/portfolio/${item.id}/file" alt="${e(item.name)}">`:`<a class="btn small" href="/api/portfolio/${item.id}/file" target="_blank" rel="noopener">查看作品</a>`}</section>`).join(''):''}<details><summary>测评回答与复核记录</summary>${Object.entries(a.answers||{}).map(([qid,answer])=>`<div class="source-block"><span>${e(qMap[qid]?.title||qid)}</span><p>${e(answer)}</p></div>`).join('')}${(a.audio_ids||[]).map(id=>`<audio controls src="/api/audio/${e(id)}"></audio>`).join('')}${a.review?`<p class="hint">企业已复核；变更回答后需要重新核实。</p>${Object.entries(a.review.abilities).map(([skill,obs])=>`<p class="pre">${e(skill)} · ${obs.level}级\n${e(obs.evidence)}</p>`).join('')}`:'<p class="hint">尚未完成企业复核</p>'}</details>`);
 if(state.user.role==='employer'&&!a.withdrawn){
  document.querySelector('#modal-content > h3').insertAdjacentHTML('afterend',`<div class="inline"><p class="hint">
  ${a.student_chosen?'学生已表达意向':'等待学生表达意向'} · ${a.employer_chosen?'企业已表达意向':'等待企业表达意向'}</p>
  ${button(a.employer_chosen?'取消企业意向':'确认企业意向','choice',a.id,'small primary')}${button('面试回放与分析','application-replay',a.id,'small')}${button('测评复核','review',a.id,'small')}</div>`);
 }
});
on('choice',async el=>{const a=state.applications.find(a=>a.id===el.dataset.id);if(!a)throw new Error('该投递已更新，请返回候选人列表');const next=state.route==='allocation'?'allocation':'applications';const chosen=state.user.role==='employer'?a.employer_chosen:a.student_chosen;await post('/applications/'+a.id+'/choice',{chosen:!chosen});await refresh();closeDialog();navigate(next);toast(chosen?'已取消意向':'已记录意向');});
on('withdraw',el=>dialog('撤回投递',`<p>撤回后，该企业将立即失去当前投递资料与测评的访问权限。</p><div class="form-actions">${button('取消','close-modal')}${button('确认撤回','confirm-withdraw',el.dataset.id,'danger')}</div>`));
on('confirm-withdraw',async el=>{await post('/applications/'+el.dataset.id+'/withdraw',{});await refresh();closeDialog();navigate('applications');toast('投递已撤回');});

let weightJobId='',weightTimer,weightSequence=0;
export async function loadWeights(id){
 const j=getJob(id);if(!j)return;weightJobId=id;
 document.querySelector('#weight-workspace').innerHTML=`<div class="split"><section class="panel"><h3>${e(j.title)}</h3><p class="hint">滑动调整权重，右侧显示预览结果。点击保存后创建新版本，候选人的分数将按新权重重新计算。</p><div id="weight-inputs">${j.requirements.map(r=>`<div class="weight-row"><label for="w-${e(r.skill)}">${e(r.skill)}${r.mandatory?' · 必要':''}</label><input id="w-${e(r.skill)}" type="range" min="0" max="100" step="1" value="${r.weight}" data-skill="${e(r.skill)}" aria-label="${e(r.skill)}权重"><output>${r.weight}</output></div>`).join('')}</div><p class="notice" id="weight-notice">当前保存版本 v${j.version}</p><div class="form-actions">${button('查看历史版本','weight-history',j.id)}${button('保存并重新计算','save-weights',j.id,'primary')}</div></section><section class="panel"><h3>候选人预览排序</h3><p class="hint">按双向暂定分探索排序。必要条件未满足者单独标识，核验完成前不能进入正式分配。</p><div id="rank-preview"></div></section></div>`;
 document.querySelectorAll('#weight-inputs input').forEach(input=>input.addEventListener('input',()=>{input.nextElementSibling.value=input.value;clearTimeout(weightTimer);const seq=++weightSequence;weightTimer=setTimeout(()=>previewWeights(seq).catch(err=>toast(err.message)),250);}));
 await previewWeights(++weightSequence);
}
function weightsPayload(){const j=getJob(weightJobId);return {version:j.version,weights:Object.fromEntries([...document.querySelectorAll('#weight-inputs input')].map(el=>[el.dataset.skill,num(el.value)]))};}
async function previewWeights(sequence){const result=await post('/jobs/'+weightJobId+'/preview',weightsPayload());if(sequence!==weightSequence)return;const target=document.querySelector('#rank-preview');if(!target)return;target.innerHTML=result.rankings.length?result.rankings.map((r,i)=>`<div class="rank-item"><small>${String(i+1).padStart(2,'0')}</small><div><p class="hint">候选人 ${e(r.student_id.slice(0,8))} ${badge(r.match.status)}</p><div class="bar"><span data-bar="${r.match.provisional}"></span></div><p class="hint">核实覆盖率 ${fmt(r.match.employer.coverage)}% · 评分范围 ${fmt(r.match.lower)}–${fmt(r.match.upper)}</p></div><strong>${fmt(r.match.provisional)}</strong></div>`).join(''):empty('等待学生投递','有授权候选人后，这里将实时显示权重变化带来的分数与排序变化。');paintBars(target);}
on('weight-job',async el=>{state.selectedWeight=el.dataset.id;navigate('weights');});
on('save-weights',async()=>{const result=await put('/jobs/'+weightJobId+'/weights',weightsPayload());await refresh();await loadWeights(weightJobId);toast('已保存权重版本 v'+result.version);});
on('weight-history',async el=>{const versions=await api('/jobs/'+el.dataset.id+'/versions');dialog('权重历史版本',versions.map(v=>`<section class="panel"><h3>版本 ${v.version}</h3><small>${e(shortTime(v.created))}</small>${v.data.requirements.map(r=>`<p class="hint">${e(r.skill)}：${r.weight}</p>`).join('')}</section>`).join(''));});

on('upload',()=>{dialog('上传资料',`<form id="upload-form"><div class="field"><label>选择文件<input name="file" type="file" accept=".txt,.md,.csv,.docx,.pdf,.xlsx" required></label></div><p class="hint">文件与提取正文保存到本地私有目录。当前操作不会向模型发送正文。</p><p id="upload-error" class="error-text"></p><button type="submit" class="btn primary">上传并提取正文</button></form>`);document.querySelector('#upload-form').addEventListener('submit',async event=>{event.preventDefault();const form=event.currentTarget,btn=form.querySelector('button[type=submit]');btn.disabled=true;try{const result=await api('/documents',{method:'POST',body:new FormData(form)});await refresh();closeDialog();navigate('documents');toast('已提取 '+fmt(result.characters)+' 个字符');}catch(err){document.querySelector('#upload-error').textContent=err.message;}finally{btn.disabled=false;}});});
on('document',async el=>{const d=await api('/documents/'+el.dataset.id);dialog(d.name,`<p class="hint">上传时间：${e(shortTime(d.uploaded_at||d.created))} · ${fmt(d.characters)} 字符</p><p class="hash">SHA-256：${e(d.sha256)}</p><a class="btn small" href="/api/documents/${d.id}/download">下载原文件</a>${d.blocks.map(b=>`<div class="source-block"><span>${e(b.location)}</span><p>${e(b.text)}</p></div>`).join('')}`);});
on('archive',async el=>{const name=el.dataset.id;const data=await api('/data/archive?name='+encodeURIComponent(name));dialog('选择产业资料导入',`<p class="hint">共 ${data.total} 个支持的文件，展示前 ${data.shown} 个。导入后资料保存在当前账号的证据库，不自动发送给模型。</p>${data.members.map(m=>`<div class="document"><div><h4>${e(m.name)}</h4><small>${fmt(m.bytes/1024)} KB</small></div>${m.importable?`<button class="btn small" data-action="import-member" data-archive="${e(name)}" data-member="${e(m.name)}">导入</button>`:'<span class="tag">请本地拆分</span>'}</div>`).join('')}`);});
on('import-member',async el=>{await post('/data/import',{archive:el.dataset.archive,member:el.dataset.member});await refresh();el.textContent='已导入';el.dataset.action='';toast('资料已导入当前账号证据库');});

let audioIds=[],recorder=null,recorderStream=null;
on('answer',async el=>{
 const a=await api('/applications/'+el.dataset.id);audioIds=[...(a.audio_ids||[])];
 const prevTel=a.sandbox_telemetry||{};
 const telemetry={paste_chars:prevTel.paste_chars||0,snapshots:prevTel.snapshots||[],hard_run:prevTel.hard_run||null,collab_messages:prevTel.collab_messages||[],question_audio:{...(prevTel.question_audio||{})}};
 const qs=a.job.questions||[];
 const hasSandbox=qs.some(q=>q.sandbox?.stage);
 const hardQ=qs.find(q=>q.sandbox?.stage==='hard_lab');
 const softQ=qs.find(q=>q.sandbox?.stage==='soft_collab');
 const httpTip=!window.isSecureContext?'<p class="notice my-sm">公网 HTTP 环境下已自动启用文字 + 上传音频双模回答，题目播报与提交畅通无阻。</p>':'';

 if(!hasSandbox){
  dialog('岗位场景测评',`<form id="answer-form"><h3>${e(a.job.title)}</h3><p class="hint">结合真实经历回答问题。语音会在本机转写，请核对后提交。</p>${httpTip}${qs.length?qs.map((q,i)=>`<div class="question"><h4>${i+1}. ${e(q.title)}</h4><small>${e(q.skill)} · ${q.kind==='voice'?'语音对话':q.kind==='scenario'?'工作场景':'文字考题'}</small><div class="field"><label>你的回答<textarea name="${e(q.id)}" id="answer-${e(q.id)}" required maxlength="15000">${e(a.answers[q.id]||'')}</textarea></label></div>${q.kind==='voice'?`<div class="inline">${button('录制原始音频','record',q.id,'small')}<label class="btn small">上传音频<input type="file" accept="audio/*" data-qid="${e(q.id)}" class="hidden audio-upload"></label></div><p class="hint">原始音频仅保存到本地，随本次投递授权企业复核。</p>`:''}</div>`).join(''):empty('企业尚未发布测评题','请等待企业设置面试问题。')}<div id="audio-list">${audioIds.map(id=>`<audio controls src="/api/audio/${e(id)}"></audio>`).join('')}</div><p id="answer-error" class="error-text"></p>${qs.length?'<button type="submit" class="btn primary">提交回答并授权企业复核</button>':''}</form>`);
 }else{
  const stepPills=`<div class="sandbox-step-bar"><button type="button" class="step-pill active" data-step="0">① 硬技能实操工作台</button><button type="button" class="step-pill" data-step="1">② 多智能体职场群聊</button><button type="button" class="step-pill" data-step="2">③ 语音追问与提交</button></div>`;
  const step0Html=hardQ?(()=>{
   const sbx=hardQ.sandbox||{};
   const isSql=sbx.lab_mode==='sql';
   const preview=(sbx.preview_rows||[]).map(r=>`<tr><td>${e(r['表名']||'')}</td><td>${e(r['示例列']||'')}</td></tr>`).join('');
   return `<div class="sandbox-stage-card"><h4>${e(hardQ.title)}</h4><p class="hint">${e(sbx.prompt||hardQ.rubric)}</p>${preview?`<div class="table-wrap"><table><thead><tr><th>数据表</th><th>核心样本提示</th></tr></thead><tbody>${preview}</tbody></table></div>`:''}${isSql&&!a.answers[hardQ.id]?`<div class="inline tight-row"><button type="button" class="btn small" id="load-starter-sql">填入参考框架 SQL</button></div>`:''}<div class="field"><label>${isSql?'编写 SQL 查询并在安全内存库运行校验':'编写实操修复方案与量化指标'}<textarea name="${e(hardQ.id)}" id="answer-${e(hardQ.id)}" class="${isSql?'code-editor':''}" rows="6" required maxlength="15000">${e(a.answers[hardQ.id]||'')}</textarea></label></div><div class="inline"><button type="button" class="btn primary small" id="run-hard-lab">▶ 运行沙箱自检</button><small class="hint tight-hint">系统自动留存实操快照用于知行一致评估</small></div><div id="hard-lab-output"></div></div>`;
  })():'<p class="hint">本岗位硬技能已合并在下方作答。</p>';

  const initCollab=telemetry.collab_messages?.length?telemetry.collab_messages:(softQ?.sandbox?.opening||[]);
  telemetry.collab_messages=initCollab;
  const step1Html=softQ?`<div class="sandbox-stage-card"><h4>${e(softQ.title)}</h4><p class="hint">${e(softQ.sandbox?.scenario||softQ.rubric)}</p><div class="collab-stream" id="collab-stream"></div><div class="inline"><input class="control flex-fill" id="collab-input" placeholder="输入你的协调回复（建议先对齐约束口径，再提分期MVP方案）" maxlength="1500"><button type="button" class="btn primary small" id="collab-send">发送给同事</button></div><div id="collab-eval-bar" class="sandbox-badge-row"></div><div class="field mt-sm"><label>协作结果摘要（自动同步群聊方案，也可微调）<textarea name="${e(softQ.id)}" id="answer-${e(softQ.id)}" rows="3" required maxlength="15000">${e(a.answers[softQ.id]||'')}</textarea></label></div></div>`:'<p class="hint">本岗位暂未设置群聊场景。</p>';

  const restQs=qs.filter(q=>q!==hardQ&&q!==softQ);
  const step2Html=`<div class="sandbox-stage-card"><h4>语音追问与补充能力作答</h4>${httpTip}${restQs.map((q,idx)=>`<div class="question"><h4>${idx+1}. ${e(q.title)}</h4><small>${e(q.skill)} · ${q.kind==='voice'?'语音追问':'工作场景'}</small><div class="field"><label>你的回答<textarea name="${e(q.id)}" id="answer-${e(q.id)}" rows="3" required maxlength="15000">${e(a.answers[q.id]||'')}</textarea></label></div><div class="inline">${button('录制本问原声','record',q.id,'small')}<label class="btn small">上传音频文件<input type="file" accept="audio/*" data-qid="${e(q.id)}" class="hidden audio-upload"></label></div></div>`).join('')}<div id="audio-list">${audioIds.map(id=>`<audio controls src="/api/audio/${e(id)}"></audio>`).join('')}</div></div>`;

  dialog('三阶能力量化闯关 · '+a.job.title,`<form id="answer-form">${stepPills}<div class="sandbox-step-pane" data-pane="0">${step0Html}<div class="inline"><button type="button" class="btn primary step-next" data-next="1">下一步：职场群聊协作 →</button></div></div><div class="sandbox-step-pane" data-pane="1" hidden>${step1Html}<div class="inline"><button type="button" class="btn step-next" data-next="0">← 上一步</button><button type="button" class="btn primary step-next" data-next="2">下一步：语音追问与提交 →</button></div></div><div class="sandbox-step-pane" data-pane="2" hidden>${step2Html}<p id="answer-error" class="error-text"></p><div class="form-actions"><button type="button" class="btn step-next" data-next="1">← 上一步</button><button type="submit" class="btn primary">提交三阶沙盘并授权复核</button></div></div></form>`);
  document.querySelector('#modal').classList.add('wide-modal');

  const pills=[...document.querySelectorAll('.sandbox-step-bar .step-pill')];
  const panes=[...document.querySelectorAll('.sandbox-step-pane')];
  const goStep=n=>{
   pills.forEach(p=>p.classList.toggle('active',Number(p.dataset.step)===n));
   panes.forEach(p=>p.hidden=Number(p.dataset.pane)!==n);
  };
  pills.forEach(p=>p.onclick=()=>goStep(Number(p.dataset.step)));
  document.querySelectorAll('.step-next').forEach(b=>b.onclick=()=>goStep(Number(b.dataset.next)));

  if(hardQ){
   const hardInput=document.querySelector('#answer-'+CSS.escape(hardQ.id));
   hardInput?.addEventListener('paste',ev=>{
    const pasted=(ev.clipboardData?.getData('text')||'').length;
    telemetry.paste_chars=(telemetry.paste_chars||0)+pasted;
    if(pasted>100)telemetry.snapshots.push({at:new Date().toISOString(),summary:`检测到粘贴约 ${pasted} 字符`,length:hardInput.value.length+pasted});
   });
   document.querySelector('#load-starter-sql')?.addEventListener('click',()=>{
    if(hardInput)hardInput.value=hardQ.sandbox?.starter_sql||'';
   });
   document.querySelector('#run-hard-lab')?.addEventListener('click',async btnEv=>{
    const btn=btnEv.currentTarget;btn.disabled=true;btn.textContent='沙箱核验中…';
    try{
     const res=await post('/applications/'+a.id+'/lab/run',{question_id:hardQ.id,content:hardInput?.value||''});
     telemetry.hard_run=res;
     telemetry.snapshots.push({at:new Date().toISOString(),summary:`运行沙箱自检 · 得分 ${res.score}`,length:(hardInput?.value||'').length});
     const table=res.rows?.length?`<div class="table-wrap"><table><thead><tr>${res.columns.map(c=>`<th>${e(c)}</th>`).join('')}</tr></thead><tbody>${res.rows.map(r=>`<tr>${res.columns.map(c=>`<td>${e(r[c])}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:'';
     document.querySelector('#hard-lab-output').innerHTML=`<div class="check-list"><div class="inline"><span class="tag ${res.score>=80?'green':'blue'}">客观自检分：${res.score} 分（约 ${res.suggested_level} 级）</span>${res.error?`<span class="tag red">${e(res.error)}</span>`:''}</div>${(res.checks||[]).map(c=>`<div class="check-item ${c.passed?'pass':'fail'}"><span>${c.passed?'✓':'✕'}</span><div><strong>${e(c.label)}</strong><div class="hint tight-hint">${e(c.detail)}</div></div></div>`).join('')}${table}</div>`;
    }catch(err){toast(err.message);}
    finally{btn.disabled=false;btn.textContent='▶ 运行沙箱自检';}
   });
  }

  if(softQ){
   const paintCollab=()=>{
    const box=document.querySelector('#collab-stream');if(!box)return;
    box.innerHTML=telemetry.collab_messages.map(m=>`<div class="collab-msg ${e(m.role||'agent')}"><small>${e(m.sender||'同事')}${m.role_tag?' · '+e(m.role_tag):''}</small>${e(m.text)}</div>`).join('');
    box.scrollTop=box.scrollHeight;
   };
   paintCollab();
   const collabAns=document.querySelector('#answer-'+CSS.escape(softQ.id));
   document.querySelector('#collab-send')?.addEventListener('click',async ev=>{
    const inp=document.querySelector('#collab-input'),btn=ev.currentTarget;
    const text=(inp?.value||'').trim();if(!text){toast('请输入你的协作回复');return;}
    btn.disabled=true;btn.textContent='同事回应中…';
    try{
     const res=await post('/applications/'+a.id+'/collab/turn',{question_id:softQ.id,text,history:telemetry.collab_messages});
     telemetry.collab_messages=res.messages;
     inp.value='';
     paintCollab();
     const evBar=document.querySelector('#collab-eval-bar');
     if(evBar&&res.evaluation){
      evBar.innerHTML=`<span class="tag green">实时软技能：${res.evaluation.soft_score} 分</span>`+res.evaluation.dimensions.map(d=>`<span class="tag">${e(d.label)} ${d.score}级</span>`).join('');
     }
     if(collabAns){
      const ownTurns=res.messages.filter(m=>m.role==='candidate').map(m=>m.text).join('；');
      collabAns.value=ownTurns;
     }
    }catch(err){toast(err.message);}
    finally{btn.disabled=false;btn.textContent='发送给同事';}
   });
  }
 }

 document.querySelectorAll('.audio-upload').forEach(input=>input.addEventListener('change',async()=>{if(input.files[0]){try{await uploadAudio(input.files[0],input.dataset.qid,telemetry);}catch(err){toast(err.message);}}}));
 document.querySelector('#answer-form').addEventListener('submit',async event=>{
  event.preventDefault();
  if(recorder?.state==='recording'){toast('请先停止录音并等待上传完成');return;}
  const form=event.currentTarget;
  // 若多步视图隐藏了必填框，先校验并自动跳转到首个空填阶段
  for(const q of qs){
   const elField=form.elements.namedItem(q.id);
   if(elField&&!elField.value.trim()){
    const pane=elField.closest('.sandbox-step-pane');
    if(pane){
     document.querySelectorAll('.sandbox-step-pane').forEach(p=>p.hidden=p!==pane);
     document.querySelectorAll('.sandbox-step-bar .step-pill').forEach(p=>p.classList.toggle('active',p.dataset.step===pane.dataset.pane));
    }
    elField.focus();
    document.querySelector('#answer-error').textContent=`请先完成「${q.skill}」对应作答再提交`;
    return;
   }
  }
  try{
   await post('/applications/'+a.id+'/answers',{job_version:a.job.version,answers:Object.fromEntries(qs.map(q=>[q.id,form.elements.namedItem(q.id).value])),audio_ids:audioIds,sandbox_telemetry:telemetry});
   await refresh();closeDialog();navigate('applications');toast('测评回答已提交，企业端已可查看量化结果');
  }catch(err){document.querySelector('#answer-error').textContent=err.message;}
 });
});
async function uploadAudio(file,qid=null,telemetry=null){
 const data=new FormData();data.append('file',file);
 const result=await api('/audio',{method:'POST',body:data});
 audioIds.push(result.id);
 if(qid&&telemetry?.question_audio)telemetry.question_audio[qid]=result.id;
 document.querySelector('#audio-list')?.insertAdjacentHTML('beforeend',`<audio controls src="/api/audio/${e(result.id)}"></audio>`);
 toast('音频已保存并关联至本道考题');
}
on('speech',el=>dictateInto(document.getElementById('answer-'+el.dataset.id),el));
on('record',async el=>{
 if(recorder?.state==='recording'){recorder.stop();el.textContent='录制本问原声';el.classList.remove('recording');return;}
 if(!window.isSecureContext){toast('公网 HTTP 环境下浏览器不启用实时麦克风，可直接文字作答或上传音频');return;}
 if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){toast('浏览器不支持录音，请上传已有音频或文字作答');return;}
 recorderStream=await navigator.mediaDevices.getUserMedia({audio:true});recorder=new MediaRecorder(recorderStream);
 const chunks=[];recorder.ondataavailable=event=>chunks.push(event.data);
 recorder.onstop=async()=>{recorderStream.getTracks().forEach(t=>t.stop());try{await uploadAudio(new File(chunks,'回答.webm',{type:recorder.mimeType}),el.dataset.id);}catch(err){toast(err.message);}};
 recorder.start();el.textContent='停止并保存音频';el.classList.add('recording');
});
document.querySelector('#modal').addEventListener('close',()=>{if(recorder?.state==='recording')recorder.stop();recorderStream?.getTracks().forEach(t=>t.stop());document.querySelector('#modal').classList.remove('wide-modal');});

async function openReplayAndReview(appId,defaultTab='replay'){
 const next=state.route==='allocation'?'allocation':'applications';
 const [a,replay]=await Promise.all([api('/applications/'+appId),api('/recruiting/applications/'+appId+'/replay')]);
 const proofs=await Promise.all(a.document_ids.map(id=>api('/documents/'+id)));
 const qMetaMap=Object.fromEntries((a.job.questions||[]).map(q=>[q.id,q]));

 const summaryBanner=`<div class="diag-banner replay-banner">
 <article class="diag-kpi"><span>综合结论与标签</span><strong class="verdict-text">${e(replay.verdict)}</strong><small>综合沙盘战力 ${fmt(replay.composite_score)} 分</small></article>
 <article class="diag-kpi"><span>硬技能实操分</span><strong>${fmt(replay.hard_score)} 分</strong><small>${replay.school_verified?'学籍已获高校背书':'学籍待核验'}</small></article>
 <article class="diag-kpi"><span>软技能群聊协作</span><strong>${fmt(replay.soft_score)} 分</strong><small>${e((replay.collab_eval?.tags||[]).map(t=>t.label).join(' · ')||'待补充群聊')}</small></article>
 <article class="diag-kpi"><span>知行一致可信度</span><strong>${Number(replay.credibility||0).toFixed(2)}</strong><small>${e(replay.learning_velocity)}</small></article>
 </div>${(replay.credibility_notes||[]).length?`<div class="chips tight-row">${replay.credibility_notes.map(n=>`<span class="tag ${n.includes('显著高于')||n.includes('粘贴')?'red':'blue'}">${e(n)}</span>`).join('')}</div>`:''}`;

 const tabBar=`<div class="replay-tabs"><button type="button" class="${defaultTab==='review'?'active':''}" data-rtab="review">综合复核与定级提交</button><button type="button" class="${defaultTab==='replay'?'active':''}" data-rtab="hard">① 硬技能实操过程回放</button><button type="button" data-rtab="soft">② 职场群聊与行为标签</button><button type="button" data-rtab="voice">③ 语音原声回放与终面追问</button></div>`;

 const questionsHtml=a.job.questions.map(q=>`<div class="question"><h4>${e(q.title)}</h4><small>${e(q.id)} · ${e(q.skill)}</small><p class="hint">标准：${e(q.rubric)}</p><p class="pre">${e(a.answers[q.id]||'尚未回答')}</p></div>`).join('');
 const rows=a.job.requirements.map((r,i)=>`<tr data-skill="${e(r.skill)}" class="review-row"><td><input type="checkbox" name="review_${i}" ${a.review?.abilities[r.skill]?'checked':''} aria-label="核实${e(r.skill)}"></td><td>${e(r.skill)}</td><td><input name="level_${i}" type="number" min="0" max="5" step="0.5" value="${a.review?.abilities[r.skill]?.level??0}" aria-label="${e(r.skill)}复核等级"></td><td><input name="evidence_${i}" value="${e(a.review?.abilities[r.skill]?.evidence||'')}" placeholder="如：${e(a.job.questions[0]?.id||'q1')}，回答体现了…" aria-label="${e(r.skill)}复核依据"></td></tr>`).join('');
 const proofHtml=proofs.map(d=>`<details><summary>${e(d.name)}</summary>${d.blocks.map(b=>`<div class="source-block"><span>${e(b.location)}</span><p>${e(b.text)}</p></div>`).join('')}</details>`).join('');
 const backgroundHtml=Object.entries(a.job.hard).filter(([,v])=>v.length).map(([key,v])=>check('已核实'+{majors:'专业',schools:'院校',languages:'语言资格'}[key]+'证明：'+v.join('、'),'bg_'+key,!!a.review?.background[key])).join('')+Object.entries({graduation_month:'毕业年月',degree:'学历',academic_status:'学业状态'}).filter(([key])=>key==='graduation_month'?(a.job.graduation_from||a.job.graduation_to):key==='degree'?a.job.degrees?.length:a.job.academic_statuses?.length).map(([key,label])=>check('已依据授权证明核实'+label+'：'+(a.profile[key]||'未填写'),'bg_'+key,!!a.review?.background[key])).join('');

 const paneReview=`<div class="replay-pane" data-rpane="review" ${defaultTab==='review'?'':'hidden'}>${questionsHtml}<div class="inline my-md"><button type="button" class="btn gold-btn small" id="fill-ai-review">✦ 一键填入 AI 量化复核草稿</button>${button('AI深度分析回答','agent-assessment',a.id,'small')}</div><div class="table-wrap"><table><thead><tr><th>核实</th><th>能力</th><th>等级</th><th>题目标识与行为依据</th></tr></thead><tbody>${rows}</tbody></table></div><h4 class="small-title">背景证明核验 ${replay.school_verified?'<span class="tag green">高校教务已认证，可免重复查验</span>':''}</h4>${proofHtml}${backgroundHtml}<p id="review-error" class="error-text"></p><div class="form-actions"><button type="submit" class="btn primary">确认复核并重新计算</button></div></div>`;

 const hardTable=replay.hard_run?.rows?.length?`<div class="table-wrap"><table><thead><tr>${replay.hard_run.columns.map(c=>`<th>${e(c)}</th>`).join('')}</tr></thead><tbody>${replay.hard_run.rows.map(r=>`<tr>${replay.hard_run.columns.map(c=>`<td>${e(r[c])}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:'';
 const paneHard=`<div class="replay-pane" data-rpane="hard" ${defaultTab==='replay'?'':'hidden'}><h4>候选人实操提交物</h4><pre class="code-editor">${e(replay.hard_submission||'候选人尚未提交实操内容')}</pre><h4>客观检查与断言结果</h4><div class="check-list">${(replay.hard_checks||[]).map(c=>`<div class="check-item ${c.passed?'pass':'fail'}"><span>${c.passed?'✓':'✕'}</span><div><strong>${e(c.label)}</strong><div class="hint tight-hint">${e(c.detail)}</div></div></div>`).join('')||'<p class="hint">暂无结构化断言明细</p>'}</div>${hardTable}<h4>作答过程快照与防作弊留痕 ${replay.paste_chars>120?`<span class="tag red">监测到大段外部粘贴 ${replay.paste_chars} 字符</span>`:'<span class="tag green">自然输入轨迹 · 无异常大段粘贴</span>'}</h4>${(replay.snapshots||[]).map(s=>`<div class="source-block"><span>${e(shortTime(s.at))}</span><p>${e(s.summary)}（长度 ${s.length} 字符）</p></div>`).join('')||'<p class="hint">暂无过程快照</p>'}</div>`;

 const paneSoft=`<div class="replay-pane" data-rpane="soft" hidden><h4>多智能体职场群聊完整回放</h4><div class="collab-stream">${(replay.collab_messages||[]).map(m=>`<div class="collab-msg ${e(m.role||'agent')}"><small>${e(m.sender||'同事')}${m.role_tag?' · '+e(m.role_tag):''}</small>${e(m.text)}</div>`).join('')||'<p class="hint">候选人尚未开展多智能体群聊演练</p>'}</div><h4>行为锚定量表拆解</h4><div class="check-list">${(replay.collab_eval?.dimensions||[]).map(d=>`<div class="check-item ${d.score>=3.5?'pass':'fail'}"><strong>${e(d.label)}</strong><span>${fmt(d.score)} / 5.0 级 ${e((d.tags||[]).join(' '))}</span></div>`).join('')}</div></div>`;

 const paneVoice=`<div class="replay-pane" data-rpane="voice" hidden><h4>语音面试与追问逐轮回放</h4>${(replay.voice_records||[]).map((v,idx)=>`<article class="voice-probe-card"><div class="inline"><span class="tag blue">${e(v.source)}</span><strong>第 ${idx+1} 问 · ${e(v.skill)}</strong></div><p class="my-sm"><strong>问题：</strong>${e(v.question)}</p><p class="pre"><strong>候选人回答转写：</strong>${e(v.answer||'尚无文本')}</p>${v.audio_url?`<audio controls preload="none" src="${e(v.audio_url)}"></audio>`:'<p class="hint">本轮为文字模式回答，未附带音频文件</p>'}</article>`).join('')||'<p class="hint">尚未产生语音追问记录</p>'}<h4>Agent 建议真人终面深挖追问清单</h4><div class="check-list">${(replay.final_probes||[]).map((p,i)=>`<div class="check-item"><strong>Q${i+1}</strong><span>${e(p)}</span></div>`).join('')}</div></div>`;

 dialog((defaultTab==='replay'?'全链路音画回放与分析 · ':'测评复核 · ')+replay.student_name+' · '+a.job.title,`<form id="review-form">${summaryBanner}${tabBar}${paneReview}${paneHard}${paneSoft}${paneVoice}</form>`);
 document.querySelector('#modal').classList.add('wide-modal');

 const rTabs=[...document.querySelectorAll('.replay-tabs [data-rtab]')];
 const rPanes=[...document.querySelectorAll('.replay-pane')];
 rTabs.forEach(btn=>btn.onclick=()=>{
  rTabs.forEach(b=>b.classList.toggle('active',b===btn));
  rPanes.forEach(p=>p.hidden=p.dataset.rpane!==btn.dataset.rtab);
 });

 document.querySelector('#fill-ai-review')?.addEventListener('click',()=>{
  const form=document.querySelector('#review-form');
  form.querySelectorAll('.review-row').forEach((row,i)=>{
   const suggestion=replay.suggested_review?.[row.dataset.skill];
   if(suggestion){
    form.elements['review_'+i].checked=true;
    form.elements['level_'+i].value=suggestion.level;
    form.elements['evidence_'+i].value=suggestion.evidence;
   }
  });
  toast('已根据沙盘客观证据填入建议等级与依据，请核对后提交');
 });

 document.querySelector('#review-form').addEventListener('submit',async event=>{
  event.preventDefault();const form=event.currentTarget,abilities={},background={};
  form.querySelectorAll('.review-row').forEach((row,i)=>{if(form.elements['review_'+i].checked)abilities[row.dataset.skill]={level:num(form.elements['level_'+i].value),evidence:form.elements['evidence_'+i].value};});
  for(const key of ['majors','schools','languages','graduation_month','degree','academic_status'])if(form.elements['bg_'+key])background[key]=form.elements['bg_'+key].checked;
  const submit=form.querySelector('[type=submit]');submit.disabled=true;
  try{await post('/applications/'+a.id+'/review',{revision:a.revision,abilities,background});await refresh();closeDialog();navigate(next);toast('复核已保存，匹配分已重新计算');}catch(err){form.querySelector('#review-error').textContent=err.message;document.querySelector('.replay-tabs [data-rtab="review"]')?.click();}
  finally{submit.disabled=false;}
 });
}

on('review',el=>openReplayAndReview(el.dataset.id,'review'));
on('application-replay',el=>openReplayAndReview(el.dataset.id,'hard'));

export function bindAllocation(){bindPersistentAllocation();}
