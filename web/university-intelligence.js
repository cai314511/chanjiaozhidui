import {state,api,post,e,fmt,heading,button,empty,on,dialog,toast} from './core.js';

const palette=['#247b69','#bd9c49','#71af9d','#d4c48f','#436d79','#a6c8ba'];
let selected={track:'',city:''},prepared=null,active=null,pageSequence=0,libraryPromise=null;

function dispose(){
 if(!active)return;
 const previous=active;active=null;previous.sequence++;
 clearTimeout(previous.timer);previous.resize?.disconnect();previous.mutations?.disconnect();
 previous.charts.forEach(chart=>chart.dispose());previous.charts=[];
}
window.addEventListener('navigate',dispose);
window.addEventListener('identity-reset',()=>{dispose();prepared=null;selected={track:'',city:''};pageSequence++;});
document.addEventListener('visibilitychange',()=>{
 if(!active)return;
 clearTimeout(active.timer);
 if(!document.hidden)refresh(active);
});

function library(){
 if(window.echarts)return Promise.resolve(window.echarts);
 if(libraryPromise)return libraryPromise;
 libraryPromise=new Promise((resolve,reject)=>{
  const script=document.createElement('script');script.src='/assets/vendor/echarts/echarts.min.js';script.async=true;
  const fail=()=>{clearTimeout(timer);script.remove();libraryPromise=null;reject(new Error('图表加载未完成，请刷新重试'));};
  const timer=setTimeout(fail,12000);
  script.onload=()=>{if(!window.echarts){fail();return;}clearTimeout(timer);resolve(window.echarts);};
  script.onerror=fail;
  document.head.append(script);
 });return libraryPromise;
}
export function universityChartLibrary(){return library();}
function optionList(values,value,label){const list=[...new Set([...(values||[]),...(value?[value]:[])])];return `<option value="">${label}</option>`+list.map(item=>`<option value="${e(item)}" ${value===item?'selected':''}>${e(item)}</option>`).join('');}
function valueLabel(value){return value===null||value===undefined?'样本不足':fmt(value);}
function chartPanel(id,title,subtitle,wide=false){return `<section class="intel-panel ${wide?'intel-wide':''}"><div class="intel-chart-heading"><span class="intel-kicker">${e(id.toUpperCase())}</span><h3>${title}</h3><p>${subtitle}</p></div><div class="intel-chart" data-intel-chart="${id}" role="img" aria-label="${title}"></div></section>`;}
function content(data){
 const s=data.summary||{},meta=data.source_meta||{};
 return `<header class="intel-hero"><div><span class="intel-kicker">INDUSTRY × EDUCATION · 高校产业与人才观察</span><h2>从企业需求，看见培养的下一步</h2><p>结合历史招聘样本、平台真实岗位与本校能力证据，观察需求结构和人才供给。</p></div><span class="intel-signal"><i></i>每60秒更新平台数据</span></header>
 <form id="university-intel-filter" class="intel-filter"><label>产业赛道<select name="track">${optionList(data.filters?.tracks,selected.track,'全部赛道')}</select></label><label>工作城市<select name="city">${optionList(data.filters?.cities,selected.city,'全部城市')}</select></label><button type="submit" class="btn primary">联动分析</button>${button('刷新数据','university-intel-refresh','','small')}<span id="university-intel-status" aria-live="polite">统计更新于 ${e(formatTime(data.generated_at))}</span></form>
 <div class="intel-metrics">${[['历史招聘公告',s.historical_postings,'按观察期统计'],[state.demo?'演示空间岗位':'站内招聘岗位',s.live_postings,'当前开放投递'],['相关企业',s.companies,'所选范围内企业'],[state.demo?'演示学生样本':'本校学生样本',s.student_count,data.student_suppressed?'小样本已隐藏':'已纳入本次分析']].map(([label,value,note])=>`<article><span>${label}</span><strong>${valueLabel(value)}</strong><small>${note}</small></article>`).join('')}</div>
 <div class="intel-basis"><span>历史观察期：${e(data.history_period||'尚无可用历史样本')}</span><span>已读取 ${fmt(meta.scanned_rows||0)} 条原始记录</span><span>当前筛选：${e(selected.track||'全部赛道')} · ${e(selected.city||'全部城市')}</span></div>
 <div class="intel-grid">${chartPanel('trend','需求沿时间的变化','按原始发布日期的月份汇总；点击图例或拖动缩放查看观察期。',true)}${chartPanel('sectors','产业需求的结构','赛道关联公告条数；点击柱形可联动筛选全页。')}${chartPanel('skills','企业正在寻找什么能力','历史公告与平台岗位分别计数，比较技能提及频次。')}${chartPanel('radar','能力目标与本校证据','使用0—5级的真实岗位目标与本校学生能力均值；仅展示达到样本要求的维度。')}${chartPanel('coverage','从技能需求连接课程','课程中已明确映射到该技能的课程数量；缺少映射不计为零。')}${chartPanel('network','产业与技能的需求网络','连线表示历史公告中的赛道—技能同现次数，可拖动节点及滚轮缩放。',true)}${chartPanel('goals','本校学生正在走向哪里','仅显示达到最小样本要求的职业目标分组。',true)}</div>
 <section class="intel-panel intel-next"><div><span class="intel-kicker">从观察到培养与三端联动</span><h3>学籍可信背书 · 沙盘反馈 · 培养方案优化</h3><p>一键为本校绑定学生提供学籍与课程认证（打通企业免重复核验），并查看企业三阶沙盘反馈的真实能力短板。</p></div><div class="inline">${button('本校学籍可信认证','university-verify-students','','gold-btn')}${button('企业沙盘丢分反馈','university-sandbox-feedback-view')}${button('导入本校课程','university-import','courses','primary')}${button('本校课程库','university-course-library')}${button('培养方案优化','route','curriculum')}${button('专业调整决策','route','decision')}</div></section>
 <details class="intel-method"><summary>数据来源</summary>${(meta.sources||[]).map(source=>`<p>${e(source.name)} · ${fmt(source.scanned_rows||0)} 条原始记录</p>`).join('')}</details>`;
}
function formatTime(value){if(!value)return '尚未生成';const date=new Date(value);return Number.isNaN(date.getTime())?String(value):date.toLocaleString('zh-CN',{hour12:false});}

export async function universityIntelligencePage(){
 const sequence=++pageSequence,epoch=state.sessionEpoch;
 const data=await api('/university/intelligence?'+new URLSearchParams({...selected}));
 if(sequence!==pageSequence||epoch!==state.sessionEpoch)return '';
 prepared={data,epoch};
 return `<div id="university-intelligence" class="university-intelligence">${content(data)}</div>`;
}
function stillCurrent(controller){return active===controller&&controller.epoch===state.sessionEpoch&&controller.root.isConnected;}
function schedule(controller){clearTimeout(controller.timer);if(stillCurrent(controller)&&!document.hidden)controller.timer=setTimeout(()=>refresh(controller),60000);}
async function refresh(controller){
 if(!stillCurrent(controller))return;
 clearTimeout(controller.timer);const sequence=++controller.sequence;
 const status=controller.root.querySelector('#university-intel-status');status.textContent='正在更新统计…';controller.root.setAttribute('aria-busy','true');
 try{
  const data=await api('/university/intelligence?'+new URLSearchParams({...selected}));
  if(!stillCurrent(controller)||sequence!==controller.sequence)return;
  controller.charts.forEach(chart=>chart.dispose());controller.charts=[];
  controller.root.innerHTML=content(data);await paint(controller,data);
 }catch(error){if(stillCurrent(controller)&&sequence===controller.sequence)controller.root.querySelector('#university-intel-status').textContent='本次更新未完成：'+error.message;}
 finally{if(stillCurrent(controller)&&sequence===controller.sequence){controller.root.removeAttribute('aria-busy');schedule(controller);}}
}
function base(){return {color:palette,backgroundColor:'transparent',animation:!matchMedia('(prefers-reduced-motion: reduce)').matches,animationDuration:850,animationDurationUpdate:650,textStyle:{fontFamily:'Microsoft YaHei, sans-serif',color:'#365c50'},tooltip:{trigger:'axis',renderMode:'richText',backgroundColor:'#fffdf4',borderColor:'#c3af73',textStyle:{color:'#244e40'}},grid:{left:24,right:26,top:36,bottom:32,containLabel:true}};}
function axis(type='category'){return {type,axisLine:{lineStyle:{color:'#aac6b7'}},axisTick:{show:false},axisLabel:{color:'#557568',fontSize:11,hideOverlap:true},splitLine:{show:type==='value',lineStyle:{color:'rgba(66,116,95,.1)',type:'dashed'}}};}
function noData(host,title,detail){host.innerHTML=empty(title,detail);host.classList.add('intel-no-data');}
function chart(controller,echarts,id,option,click){
 const host=controller.root.querySelector(`[data-intel-chart="${id}"]`);host.classList.remove('intel-no-data');
 const instance=echarts.init(host,null,{renderer:'canvas',devicePixelRatio:Math.min(window.devicePixelRatio||1,2)});
 instance.setOption({...base(),...option});if(click)instance.on('click',click);controller.charts.push(instance);
}
async function paint(controller,data){
 const sequence=controller.sequence,echarts=await library();if(!stillCurrent(controller)||sequence!==controller.sequence)return;
 const host=id=>controller.root.querySelector(`[data-intel-chart="${id}"]`);
 const trend=data.trend||[];
 if(trend.length)chart(controller,echarts,'trend',{grid:{left:24,right:26,top:45,bottom:62,containLabel:true},legend:{top:4,textStyle:{color:'#557568'}},xAxis:{...axis(),data:trend.map(row=>row.month),boundaryGap:false},yAxis:{...axis('value'),name:'公告条数',minInterval:1},dataZoom:[{type:'inside',start:0,end:100},{type:'slider',height:17,bottom:5,borderColor:'transparent',fillerColor:'rgba(55,137,110,.13)',handleStyle:{color:'#bd9c49'}}],series:[{name:'历史岗位公告',type:'line',smooth:.3,symbol:'circle',symbolSize:7,lineStyle:{width:3},itemStyle:{borderWidth:2,borderColor:'#fffdf4'},areaStyle:{color:new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:'rgba(36,123,105,.27)'},{offset:1,color:'rgba(36,123,105,.015)'}])},data:trend.map(row=>row.postings)}]});
 else noData(host('trend'),'当前范围没有历史趋势','调整赛道或城市，或等待接入历史招聘资料。');
 const sectors=(data.sectors||[]).slice(0,10).reverse();
 if(sectors.length)chart(controller,echarts,'sectors',{xAxis:{...axis('value'),minInterval:1},yAxis:{...axis(),data:sectors.map(row=>row.name),axisLabel:{...axis().axisLabel,width:90,overflow:'truncate'}},series:[{name:'关联公告',type:'bar',barMaxWidth:20,showBackground:true,backgroundStyle:{color:'rgba(36,123,105,.045)',borderRadius:6},itemStyle:{borderRadius:[0,6,6,0]},data:sectors.map((row,i)=>({value:row.postings,itemStyle:{color:palette[i%palette.length]}}))}]},params=>{
  if(!(data.filters?.tracks||[]).includes(params.name))return;selected.track=params.name;refresh(controller);
 });else noData(host('sectors'),'暂无产业结构统计','当前筛选没有可用公告。');
 const skills=(data.skills||[]).slice(0,10).reverse();
 if(skills.length)chart(controller,echarts,'skills',{legend:{top:0,textStyle:{color:'#557568'},data:['历史公告提及','平台岗位提及']},xAxis:{...axis('value'),minInterval:1},yAxis:{...axis(),data:skills.map(row=>row.name),axisLabel:{...axis().axisLabel,width:85,overflow:'truncate'}},series:[{name:'历史公告提及',type:'bar',barMaxWidth:12,itemStyle:{borderRadius:4},data:skills.map(row=>row.postings)},{name:'平台岗位提及',type:'bar',barMaxWidth:12,itemStyle:{borderRadius:4},data:skills.map(row=>row.live_postings)}]});
 else noData(host('skills'),'暂无技能需求证据','公告或平台岗位还没有可统计的技能。');
 const levels=(data.skills||[]).filter(row=>Number.isFinite(row.student_level)&&Number.isFinite(row.target_level)).slice(0,7);
 if(levels.length>=3)chart(controller,echarts,'radar',{tooltip:{trigger:'item',renderMode:'richText'},legend:{bottom:0,textStyle:{color:'#557568'}},radar:{radius:'62%',center:['50%','47%'],indicator:levels.map(row=>({name:row.name,max:5})),axisName:{color:'#426b59',fontSize:11},splitArea:{areaStyle:{color:['rgba(36,123,105,.02)','rgba(36,123,105,.055)']}}},series:[{type:'radar',symbolSize:5,data:[{name:'岗位能力目标',value:levels.map(row=>row.target_level),areaStyle:{opacity:.1}},{name:'本校能力均值',value:levels.map(row=>row.student_level),areaStyle:{opacity:.17}}]}]});
 else noData(host('radar'),'本校能力证据尚未形成可比维度','需要至少3个同时具备真实岗位能力目标和足够本校学生样本的技能维度。缺失等级不绘制为零。');
 const coverage=(data.coverage||[]).filter(row=>Number.isFinite(row.course_count)).slice(0,12).reverse();
 const coverageHeading=host('coverage').parentElement.querySelector('.intel-chart-heading p');
 if(data.coverage_summary?.partial)coverageHeading.textContent=`已确认映射 ${data.coverage_summary.mapped_courses} 门；还有 ${data.coverage_summary.pending_courses} 门待映射。柱形表示已确认至少覆盖的课程数。`;
 if(coverage.length)chart(controller,echarts,'coverage',{xAxis:{...axis('value'),minInterval:1,name:'课程数'},yAxis:{...axis(),data:coverage.map(row=>row.skill),axisLabel:{...axis().axisLabel,width:85,overflow:'truncate'}},series:[{name:'映射课程',type:'bar',barMaxWidth:22,itemStyle:{color:'#71af9d',borderRadius:5},data:coverage.map(row=>row.course_count)}]});
 else noData(host('coverage'),'尚未接入课程与技能映射','导入本校课程并核对技能映射后，这里展示已有课程覆盖。');
 const links=(data.links||[]).filter(link=>link.value>0).slice(0,65),nodes=[...new Set(links.flatMap(link=>[link.source,link.target]))];
 if(links.length)chart(controller,echarts,'network',{tooltip:{trigger:'item',renderMode:'richText'},legend:{top:0,data:['产业赛道','岗位技能'],textStyle:{color:'#557568'}},series:[{type:'graph',layout:'force',roam:true,draggable:true,force:{repulsion:190,edgeLength:[75,150],gravity:.08},label:{show:true,fontSize:11,color:'#345c4c'},edgeLabel:{show:false},lineStyle:{color:'source',curveness:.15,opacity:.25},emphasis:{focus:'adjacency',lineStyle:{opacity:.8,width:4}},categories:[{name:'产业赛道'},{name:'岗位技能'}],data:nodes.map(name=>({name,category:name.startsWith('赛道：')?0:1,symbolSize:name.startsWith('赛道：')?39:25,label:{formatter:name.replace(/^(赛道|技能)：/,'')}})),links:links.map(link=>({...link,lineStyle:{width:Math.min(6,1+Math.log10(link.value+1))}}))}]});
 else noData(host('network'),'暂无产业与技能的共现关系','关系图只使用原始历史公告中的实际关联。');
 const goals=(data.student_goals||[]).slice(0,10);
 if(goals.length)chart(controller,echarts,'goals',{xAxis:{...axis(),data:goals.map(row=>row.name),axisLabel:{...axis().axisLabel,width:95,overflow:'truncate'}},yAxis:{...axis('value'),minInterval:1,name:'学生人数'},series:[{name:'本校学生职业目标',type:'bar',barMaxWidth:42,itemStyle:{borderRadius:[6,6,0,0],color:'#bd9c49'},data:goals.map(row=>row.count)}]});
 else noData(host('goals'),'暂未形成可展示的本校目标分组','达到最小样本量的分组才会展示，保护个人职业意向。');
}

export async function bindUniversityIntelligence(){
 const root=document.querySelector('#university-intelligence');if(!root||active?.root===root||!prepared)return;
 dispose();const controller={root,epoch:state.sessionEpoch,sequence:0,charts:[],timer:null,resize:null,mutations:null};active=controller;
 root.addEventListener('submit',event=>{if(event.target.id!=='university-intel-filter')return;event.preventDefault();selected={track:event.target.elements.track.value,city:event.target.elements.city.value};refresh(controller);});
 root.addEventListener('change',event=>{if(!event.target.closest('#university-intel-filter'))return;const form=event.target.form;selected={track:form.elements.track.value,city:form.elements.city.value};refresh(controller);});
 controller.resize=new ResizeObserver(()=>{if(stillCurrent(controller))controller.charts.forEach(instance=>instance.resize());});controller.resize.observe(root);
 controller.mutations=new MutationObserver(()=>{if(!root.isConnected&&active===controller)dispose();});controller.mutations.observe(root.parentElement,{childList:true});
 try{await paint(controller,prepared.data);}catch(error){if(stillCurrent(controller))root.querySelector('#university-intel-status').textContent=error.message;}
 schedule(controller);
}
on('university-intel-refresh',()=>active&&refresh(active));
on('university-verify-students',async()=>{
 const list=await api('/university/verifications');
 const body=list.length?list.map(st=>`<div class="document"><div><h4>${e(st.name)} · ${e(st.major||'专业待补充')}</h4><small>${e(st.degree||'学历待补')} · 毕业 ${e(st.graduation_month||'待定')} · ${e(st.academic_status||'状态待定')}</small></div>${st.school_verified?`<span class="tag green">教务已认证</span><button class="btn small" data-action="toggle-school-verify" data-id="${e(st.student_id)}" data-next="0">撤销</button>`:`<button class="btn small primary" data-action="toggle-school-verify" data-id="${e(st.student_id)}" data-next="1">一键背书认证</button>`}</div>`).join(''):empty('暂无绑定本校入校码的学生','学生在画像填写本校入校码后即可在此核验认证。');
 dialog('本校学生学籍与课程可信认证',`<p class="hint">高校认证通过后，企业端将自动免除重复的人工学籍核验，直接采信学生学历、专业与毕业年份条件。</p><div id="univ-verify-list">${body}</div>`);
});
on('toggle-school-verify',async el=>{
 await post('/university/verifications/'+encodeURIComponent(el.dataset.id),{verified:el.dataset.next==='1'});
 toast(el.dataset.next==='1'?'已完成本校可信认证，企业端同步免检放行':'已撤回认证状态');
 document.querySelector('[data-action=university-verify-students]')?.click();
});
on('university-sandbox-feedback-view',async()=>{
 const fb=await api('/university/sandbox-feedback');
 if(fb.suppressed){dialog('企业三阶沙盘反馈',empty('样本保护中',fb.message));return;}
 dialog('企业三阶沙盘聚合丢分反馈',`<p class="hint">统计本校学生在企业沙盘实训中的已复核得分均值与岗位目标差值（覆盖 ${fmt(fb.sample_applications)} 份实训投递）：</p><div class="table-wrap"><table><thead><tr><th>能力维度</th><th>实测均值</th><th>岗位目标</th><th>差值缺口</th><th>样本量</th></tr></thead><tbody>${(fb.skills||[]).map(s=>`<tr><td>${e(s.skill)}</td><td>${fmt(s.avg_level)}</td><td>${fmt(s.target_level)}</td><td><span class="tag ${s.gap>0?'red':'green'}">${fmt(s.gap)}</span></td><td>${fmt(s.samples)}</td></tr>`).join('')}</tbody></table></div>${(fb.top_issues||[]).length?`<h4>高频薄弱点</h4><ul>${fb.top_issues.map(x=>`<li>${e(x.label)}（${fmt(x.count)} 人次）</li>`).join('')}</ul>`:''}<div class="form-actions">${button('前往培养方案优化导入短板','route','curriculum','primary')}</div>`);
});
