'use strict';

const $ = (selector, root = document) => root.querySelector(selector);
const main = $('#main');
const dialog = $('#modal');
const modalContent = $('#modal-content');
const state = {user:null, meta:{categories:[],venues:[],organizations:[]}, event:null, admin:null,
  filters:{q:'', category_id:'', date:'', location_type:'', sort:'upcoming', page:1}, showFilters:false,
  mineTab:'registrations', adminTab:'analytics', initialized:false};
let revision = 0;
let noticeTimer;
let authSuccess;
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const safeLink = value => {
  try { const u = new URL(value); return ['http:', 'https:'].includes(u.protocol) ? escapeHTML(u.href) : ''; }
  catch { return ''; }
};
const words = {Draft:'草稿',Published:'已發布',Cancelled:'已取消',Removed:'已下架',Confirmed:'報名成功',
  Active:'啟用',Deactivated:'已停用',Approved:'已核准',Pending:'待審核',Rejected:'已退回',Suspended:'已停權',Member:'成員',Manager:'管理者',Internal:'站內報名',External:'外部報名'};
const text = value => escapeHTML(words[value] ?? value);
const iconPaths = {
  search:'<circle cx="10" cy="10" r="6.5"/><path d="m15 15 5 5"/>', clock:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
  pin:'<path d="M19.5 9.5c0 5.5-7.5 11-7.5 11S4.5 15 4.5 9.5a7.5 7.5 0 1 1 15 0Z"/><circle cx="12" cy="9" r="2.5"/>',
  bookmark:'<path d="M6 4h12v17l-6-4-6 4z"/>', tune:'<path d="M4 8h9m4 0h3M4 16h3m4 0h9"/><circle cx="15" cy="8" r="2"/><circle cx="9" cy="16" r="2"/>',
  person:'<circle cx="12" cy="8" r="3.8"/><path d="M4.5 21a7.5 7.5 0 0 1 15 0"/>', plus:'<path d="M12 4v16M4 12h16"/>'
};
const icon = key => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${iconPaths[key]}</svg>`;
const dateText = val => escapeHTML(String(val || '').replace('T',' ').slice(0,16));
const taipeiNow = () => new Date(Date.now() + 8*3600000).toISOString().slice(0,19);
const options = (rows, key, label, selected) => rows.map(row =>
  `<option value="${escapeHTML(row[key])}"${String(row[key])===String(selected)?' selected':''}>${escapeHTML(row[label])}</option>`).join('');
const numericId = value => Number.isSafeInteger(Number(value)) && Number(value)>0 ? Number(value) : 0;
const empty = message => `<p class="empty">${escapeHTML(message)}</p>`;
const btn = (action, label, attributes = '', cls = '') => `<button type="button" data-action="${action}" class="btn ${cls}" ${attributes}>${label}</button>`;
function notice(message) {
  $('#notice').textContent = message; clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { $('#notice').textContent = ''; }, 3500);
}
async function api(path, method='GET', data) {
  const init = {method, credentials:'same-origin',headers:{Accept:'application/json'}};
  if (data !== undefined) { init.headers['Content-Type']='application/json'; init.body=JSON.stringify(data); }
  const r = await fetch('/api'+path, init);
  const result = await r.json();
  if (!r.ok) {const error=new Error(result.error || '操作失敗，請再試一次。');error.status=r.status;throw error;}
  return result;
}
function route() { return (location.hash.slice(1)||'explore').split('/'); }
function authRequired(callback) { if (state.user) return true; openAuth('login',callback); return false; }
function nav() {
  const page=route()[0];
  const links=[['explore','活動探索'],['ranking','排行榜'],['mine','我的活動'],['organizations','組織申請']];
  if(state.user?.is_admin) links.push(['admin','管理後台']);
  $('#nav').innerHTML=links.map(([id,label])=>`<a href="#${id}" ${page===id?'class="active" aria-current="page"':''}>${label}</a>`).join('');
  $('#user-nav').innerHTML=state.user?btn('account', icon('person')+escapeHTML(state.user.user_name),'',''):
    btn('login', icon('person')+'登入','','primary');
}
function popup(html) {modalContent.innerHTML=html;if(!dialog.open)dialog.showModal();}
function formError(form, err) {
  let el=$('[role=alert]',form);
  if(!el){el=document.createElement('p');el.className='form-error';el.setAttribute('role','alert');form.prepend(el);}
  el.hidden=false;el.textContent=err.message||String(err);el.scrollIntoView({block:'nearest'});
}
function openAuth(mode='login',callback=null) {
  authSuccess=callback;
  const signing=mode==='signup';
  popup(`<span class="eyebrow">NTU EVENTS</span><h2 id="modal-title">${signing?'建立帳號':'登入校園活動平台'}</h2>
  <form id="auth-form" class="stack" data-mode="${mode}">
  ${signing?'<label>使用者名稱<input name="user_name" maxlength="50" required autocomplete="nickname"></label>':''}
  <label>電子郵件<input type="email" name="email" required maxlength="255" autocomplete="email"></label>
  <label>密碼<input type="password" name="password" required ${signing?'minlength="8" autocomplete="new-password"':'autocomplete="current-password"'}></label>
  <button class="btn primary" type="submit">${signing?'寄送驗證碼':'登入'}</button></form>
  <div class="form-actions">${btn(signing?'auth-login':'auth-signup',signing?'已有帳號？登入':'建立新帳號','','quiet-btn')}</div>`);
}
function openVerification({email, challenge_id}) {
  popup(`<h2 id="modal-title">驗證電子郵件</h2>
    <p>六位數驗證碼已寄到 ${escapeHTML(email)}，請在 10 分鐘內輸入。若未收到，可於 1 分鐘後重新寄送。</p>
    <form id="auth-form" class="stack" data-mode="signup/verify" data-challenge="${escapeHTML(challenge_id)}">
      <label>六位數驗證碼<input name="code" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" required autocomplete="one-time-code"></label>
      <button class="btn primary" type="submit">驗證並登入</button>
      <div class="form-actions">${btn('resend-code','重新寄送驗證碼')}${btn('auth-signup','重新填寫註冊資料','','quiet-btn')}</div>
    </form>`);
  $('#auth-form input[name=code]').focus();
}
function account() {
  const u=state.user;
  popup(`<span class="eyebrow">NTU EVENTS</span><h2 id="modal-title">${escapeHTML(u.user_name)}</h2>
  <p>${escapeHTML(u.email)}</p><p class="muted">${u.is_admin?'平台管理員':'一般使用者'}</p>
  <p class="muted">你可以以個人名義建立活動、收藏與報名其他人的活動。組織管理權限另列如下；成員身分不等於管理者。</p>
  ${(u.organizations||[]).map(o=>`<p>${escapeHTML(o.organization_name)} · ${text(o.member_role)} · ${text(o.status)}</p>`).join('')}
  <div class="actions">${btn('my-page','我的活動','','primary')}${btn('change-password','修改密碼')}${btn('logout','登出')}</div>`);
}
const hero = `<section class="hero" aria-labelledby="explore-title"><div class="hero-copy"><span class="eyebrow">NTU CAMPUS EVENTS</span>
  <h1 id="explore-title">探索臺大校園活動</h1><p>從椰林大道出發，找到下一場想參與的活動。</p></div>
  <div class="campus-art" aria-hidden="true"><i class="campus-sun"></i><div class="building"><i class="wing"></i><i class="tower"><b></b><b></b><b></b></i><i class="wing"></i></div><i class="tree"></i><i class="tree small"></i><i class="ground"></i></div></section>`;
function registrationState(e) {
  if(e.status!=='Published') return [words[e.status]||e.status,'off'];
  const now=taipeiNow();
  if(now>=e.end_time)return ['已結束','off'];
  if(now>=e.start_time)return ['進行中','off'];
  if(e.registration_status==='Confirmed') return ['已報名',''];
  if(now<e.registration_start)return ['尚未開放','off'];
  if(now>=e.registration_end)return ['報名截止','off'];
  if(e.registration_type==='External')return ['外部報名',''];
  if(e.confirmed_count>=e.capacity)return ['名額已滿','warn'];
  return ['開放報名',''];
}
function bookmark(e) {
  return `<button type="button" data-action="favorite" data-id="${numericId(e.event_id)}" data-active="${e.is_favorite?'0':'1'}"
   class="icon-btn ${e.is_favorite?'saved':''}" aria-pressed="${!!e.is_favorite}" aria-label="${e.is_favorite?'取消收藏':'收藏'}：${escapeHTML(e.title)}">${icon('bookmark')}</button>`;
}
function cardArt(date, rank=null) {
  const parts=date.split('-');
  return `<div class="card-art"><div class="art-lines" aria-hidden="true"></div><time class="date-stamp" datetime="${escapeHTML(date)}">
    <strong>${escapeHTML(parts[2])}</strong><small>${escapeHTML(parts[1])} 月<span>${escapeHTML(parts[0])}</span></small></time>
    ${rank!==null?`<span class="rank">第 ${rank} 名</span>`:''}</div>`;
}
function officialCard(e) {
  const o=e.official;
  const period=o.start_date===o.end_date ? dateText(o.start_date) : `${dateText(o.start_date)} 至 ${dateText(o.end_date)}`;
  return `<article class="card theme2">${cardArt(o.start_date)}
    <div class="card-main"><div class="card-top"><span class="tag official-tag">臺大官方活動</span></div>
    <h3><a class="card-title" href="${safeLink(o.official_url)}" target="_blank" rel="noopener noreferrer">${escapeHTML(o.title)}</a></h3>
    <div class="meta"><span>${icon('clock')}${period}</span><span>來源：${escapeHTML(o.source_name)}</span>
    ${(o.other_links||[]).map(link=>`<a class="local-session" href="${safeLink(link.url)}" target="_blank" rel="noopener noreferrer">${escapeHTML(link.source)}原文</a>`).join('')}
    ${e.event_id?`<a class="local-session" href="#event/${numericId(e.event_id)}">查看站內活動詳情</a>`:''}</div></div>
    ${e.event_id?bookmark(e):''}</article>`;
}
function cards(items, none, offset=null, personal=false) {
  if(!items.length)return empty(none);
  return `<div class="cards">${items.map((e,i)=>{
    if(e.official) return officialCard(e);
    const date=String(e.start_time||'').slice(0,10), id=numericId(e.event_id);
    const cat=(e.categories||[]).map(c=>escapeHTML(c.category_name)).join(' / ');
    const label=personal && e.registration_status && e.status==='Published'?words[e.registration_status]:registrationState(e)[0];
    const venue=e.location_type==='Online'?'線上活動':(e.venue_name||'實體場地');
    return `<article class="card theme${(numericId(e.categories?.[0]?.category_id)||id)%6}">
    ${cardArt(date, offset===null?null:offset+i+1)}
    <div class="card-main"><div class="card-top"><span class="tag">${cat||'活動'}</span><span class="status ${registrationState(e)[1]}">${escapeHTML(label)}</span></div>
    <h3><a class="card-title" href="#event/${id}">${escapeHTML(e.title)}</a></h3>
    <div class="meta"><span>${icon('clock')}${dateText(e.start_time)}</span><span>${icon('pin')}${escapeHTML(venue)}</span>
    <span>${icon('person')}${escapeHTML(e.organization_name||e.creator_name||'個人主辦')}${e.is_creator?' · 由你建立':''}</span>
    ${e.members_only?'<span class="tag">僅限主辦組織成員</span>':''}
    <span>${e.registration_type==='External'?'外部網站報名':`已報名 ${Number(e.confirmed_count)} / ${Number(e.capacity)} 人${['開放報名','已報名'].includes(registrationState(e)[0])?` · 剩 ${Math.max(0,Number(e.capacity)-Number(e.confirmed_count))} 席`:''}`}</span>
    ${offset===null?'':`<span>${rankingSort==='popular'?`近 ${Number(rankingPolicy.window_hours)} 小時 ${Number(e.view_count)} 人瀏覽`:`${Number(e.confirmed_count)} 人有效報名`}</span>`}</div></div>
    ${e.status==='Published'||e.is_favorite?bookmark(e):''}</article>`;
  }).join('')}</div>`;
}
function searchForm(){
  const f=state.filters; const cat=state.meta.categories.filter(c=>c.is_active);
  return `<form id="search-form" class="search-box"><div class="search-row"><div class="search-field">${icon('search')}
  <input name="q" aria-label="搜尋活動、主辦或地點" placeholder="搜尋活動、主辦或地點" maxlength="150" value="${escapeHTML(f.q)}"></div>
  ${btn('filters',icon('tune')+'篩選',`aria-expanded="${state.showFilters}" aria-controls="filters"`,'filter-btn')}
  <button class="btn primary" type="submit">搜尋</button></div><div id="filters" class="filters" ${state.showFilters?'':'hidden'}>
  <label>活動日期<input type="date" name="date" value="${escapeHTML(f.date)}"></label>
  <label>活動形式<select name="location_type">${options([{v:'',t:'全部形式'},{v:'Physical',t:'實體活動'},{v:'Online',t:'線上活動'}],'v','t',f.location_type)}</select></label>
  ${btn('reset-filters','清除篩選')}</div></form>
  <div class="header-line"><div class="inline"><h2>校園活動</h2></div>
  <label>排序<select name="sort" aria-label="活動排序">${options([{v:'upcoming',t:'活動日期'},{v:'popular',t:'近期熱門'},{v:'registrations',t:'報名人數'}],'v','t',f.sort)}</select></label></div>
  <div class="pills" role="group" aria-label="活動分類">${[{category_id:'',category_name:'全部活動'},...cat].map(c=>
    `<button class="pill-button ${String(c.category_id)===String(f.category_id)?'on':''}" data-action="category" data-id="${escapeHTML(c.category_id)}" aria-pressed="${String(c.category_id)===String(f.category_id)}">${escapeHTML(c.category_name)}</button>`).join('')}</div>`;
}
function pageLinks(data) {
  const page=Number(data.page), max=Math.max(1, Math.ceil(data.total/data.page_size));
  if(max<2)return '';
  return `<div class="pager">${btn('page','上一頁',`data-page="${page-1}" ${page<=1?'disabled':''}`)}<span>第 ${page} / ${max} 頁</span>${btn('page','下一頁',`data-page="${page+1}" ${page>=max?'disabled':''}`)}</div>`;
}
let rankingPolicy={window_hours:168};
let rankingSort='popular';
let rankingPage=1;
function officialDirectory(data) {
  const updated = data?.last_sync && new Date(data.last_sync).toLocaleString('zh-TW', {timeZone:'Asia/Taipei'});
  const rows = data?.events || [];
  const content = rows.length ? `<ul>${rows.map(e => `<li><a href="${safeLink(e.official_url)}" target="_blank" rel="noopener noreferrer">${escapeHTML(e.title)}</a>
    <small>${dateText(e.start_date)}${e.end_date!==e.start_date?' 至 '+dateText(e.end_date):''}</small></li>`).join('')}</ul>` :
    '<p>尚未取得活動清單，請稍後重新整理，或直接查看官方活動總表。</p>';
  return `<details class="panel official-directory"><summary>臺大官方活動${rows.length?'（'+rows.length+' 場）':''}</summary>
    <p class="muted">${updated?'最近成功更新 '+escapeHTML(updated)+'（臺北時間） · ':''}<a href="https://my.ntu.edu.tw/actregister/actionList.aspx" target="_blank" rel="noopener noreferrer">活動報名系統</a> · <a href="https://ann.cc.ntu.edu.tw/" target="_blank" rel="noopener noreferrer">校園公佈欄</a></p>${content}</details>`;
}
async function explore(ranking=false){
  const number=revision; const f=ranking?{sort:rankingSort,page:rankingPage}:state.filters;
  const params=new URLSearchParams();for (const [k,v] of Object.entries(f))if(v)params.set(k,v); params.set('page_size','12');
  if(!ranking) params.set('include_official','1');
  const data = await api('/events?'+params);
  rankingPolicy=data.ranking_policy || rankingPolicy;
  if(number!==revision)return;
  const head=ranking?`<div class="section-head"><span class="eyebrow">CAMPUS CHARTS</span><h1 class="page-title">活動排行榜</h1></div>
  <div class="pills">${[['popular','近期熱門'],['registrations','報名人數']].map(([id,t])=>btn('ranking-sort',t,`data-id="${id}" aria-pressed="${id===rankingSort}"`,'pill-button '+(id===rankingSort?'on':''))).join('')}</div>
  <p class="muted">${rankingSort==='popular'?`只列即將開始的公開活動，依過去 ${Number(rankingPolicy.window_hours)} 小時內符合資格的不重複瀏覽者數排序。`:'依站內有效報名人數排序。'}</p>`:hero+officialDirectory(data.official_directory)+searchForm();
  main.innerHTML=head+`<p class="result-count">共 ${Number(data.total).toLocaleString()} 場活動</p>`+
    cards(data.events,'沒有符合條件的活動，請調整搜尋條件。',ranking?(data.page-1)*data.page_size:null)+pageLinks(data);
}
function actionControls(e){
  const id=numericId(e.event_id), attrs=`data-id="${id}"`, [label,cls]=registrationState(e);
  const isOpen=['開放報名','外部報名'].includes(label);
  const url=safeLink(e.registration_url);
  let enroll='';
  if(e.is_creator){
    enroll='<span class="muted">你是這場活動的建立者</span>';
    if(e.registration_status==='Confirmed' && e.registration_type==='Internal')
      enroll+=btn('cancel-registration','取消既有報名',attrs,'danger');
  }
  else if(e.status==='Published' && e.registration_status==='Confirmed' && e.registration_type==='Internal')
    enroll=btn('cancel-registration','取消報名',attrs,'danger');
  else if(state.user?.is_admin && e.registration_type==='Internal')
    enroll='<span class="muted">平台營運者不能使用站內報名</span>';
  else if(e.members_only && !e.audience_eligible)
    enroll=`<span role="status" class="form-error">${state.user?'你不屬於此組織，無法報名':'此活動僅限組織成員，請先登入確認資格'}</span>${state.user?'':btn('login','登入確認資格')}`;
  else if(e.registration_type==='External' && isOpen && url)
    enroll=`<a class="btn primary" href="${url}" target="_blank" rel="noopener noreferrer">前往外部報名網站</a>`;
  else enroll=btn('register',isOpen?'立即報名':escapeHTML(label),attrs+(isOpen?'':' disabled'),'primary');
  const management=[];
  if(e.can_manage && ['Draft','Published'].includes(e.status)){
    management.push(`<a class="btn" href="#edit/${id}">編輯活動</a>`);
    if(e.status==='Draft')management.push(btn('event-status','發布活動',attrs+' data-status="Published"','lime'));
    management.push(btn('event-status','取消活動',attrs+' data-status="Cancelled"','danger'));
  }
  if(state.user?.is_admin && e.status!=='Removed')management.push(btn('event-status','下架活動',attrs+' data-status="Removed"','danger'));
  if((e.can_manage||state.user?.is_admin)&&e.registration_type==='Internal')management.push(btn('attendees','報名名單',attrs));
  return `<div class="actions">${enroll}${e.status==='Published'||e.is_favorite?bookmark(e):''}${management.join('')}</div>`;
}
function detail(e){
  state.event=e;
  const venue=e.location_type==='Online'?'線上活動':[e.venue_name,e.address].filter(Boolean).join(' · ');
  const online=safeLink(e.online_url), [label,cls]=registrationState(e);
  const facts=[['活動時間',dateText(e.start_time)+' ～ '+dateText(e.end_time)],['活動地點',escapeHTML(venue)+(online ? ` · <a class="text-link" href="${online}" target="_blank" rel="noopener noreferrer">線上連結</a>`:'')],
    ['報名資格',e.members_only?'僅限 '+escapeHTML(e.organization_name)+' 的成員與管理者':'不限組織身分'],['主辦',escapeHTML(e.organization_name||e.creator_name||'個人活動')],['報名方式',text(e.registration_type)],['報名期間',dateText(e.registration_start)+' ～ '+dateText(e.registration_end)],
    ['報名人數',e.registration_type==='Internal'?`${Number(e.confirmed_count)} / ${Number(e.capacity)} 人`:'由外部主辦單位統計']];
  main.innerHTML=`<a class="text-link" href="#explore">返回活動探索</a><article class="detail">
  <div class="pills"><span class="status ${cls}">${escapeHTML(label)}</span><span class="tag">${(e.categories||[]).map(c=>escapeHTML(c.category_name)).join(' / ')}</span></div>
  <h1>${escapeHTML(e.title)}</h1><dl class="facts">${facts.map(([k,v])=>`<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl>
  <h2>活動介紹</h2><p class="description">${escapeHTML(e.description)}</p><hr class="divider">${actionControls(e)}
  <div class="sync"><small id="sync-status" aria-live="polite">名額每 8 秒更新</small>${btn('sync-detail','立即更新','','quiet-btn')}</div></article>`;
}
let syncRequest=0;
let syncActive=false;
async function syncDetail(manual=false){
  const [page,id]=route();
  if(page!=='event'||state.event?.event_id!==numericId(id)||document.hidden||dialog.open||(syncActive&&!manual))return;
  const version=revision,seq=++syncRequest;
  const stillCurrent=()=>version===revision&&seq===syncRequest&&route().join('/')==='event/'+id;
  syncActive=true;
  try{
    const {event}=await api('/events/'+numericId(id)+'?refresh=1');
    if(!stillCurrent())return;
    if(JSON.stringify(event)!==JSON.stringify(state.event)||$('.detail .status')?.textContent!==registrationState(event)[0]){
      const focused=main.contains(document.activeElement)?document.activeElement.dataset.action:null;
      detail(event);
      if(focused)main.querySelector('[data-action="'+CSS.escape(focused)+'"]')?.focus({preventScroll:true});
    }
    const status=$('#sync-status');
    if(status)status.textContent='名額每 8 秒更新 · 最近同步 '+new Date().toLocaleTimeString('zh-TW',{hour12:false,timeZone:'Asia/Taipei'});
    if(manual)notice('活動資料已更新');
  }catch(e){
    if(!stillCurrent())return;
    if(e.status===404||e.status===403){state.event=null;main.innerHTML=empty(e.message)+'<a class="btn" href="#explore">返回活動探索</a>';}
    else if($('#sync-status'))$('#sync-status').textContent='同步失敗，可使用「立即更新」重試。';
    if(manual)notice(e.message);
  }finally{if(seq===syncRequest)syncActive=false;}
}
function personal(d) {
  const tabs={registrations:'報名紀錄',favorites:'收藏活動',managed:'我管理的活動'};
  main.innerHTML=`<div class="header-line"><div><span class="eyebrow">MY EVENTS</span><h1 class="page-title">我的活動</h1></div>
  <div class="actions"><a class="btn" href="#organizations">組織申請</a><a class="btn primary" href="#new">${icon('plus')}建立活動</a></div></div>
  <div class="pills">${Object.entries(tabs).map(([id,t])=>btn('mine-tab',escapeHTML(t)+' · '+d[id].length,`data-id="${id}" aria-pressed="${state.mineTab===id}"`,'tab '+(state.mineTab===id?'on':''))).join('')}</div>
  ${cards(d[state.mineTab],`目前沒有${tabs[state.mineTab]}。`,null,state.mineTab==='registrations')}`;
}
function organizationPage(d){
  const user=state.user;
  const applicationRows=(kind, records)=>records.map(r=>{
    const path=kind+'/'+numericId(r.application_id);
    const own=r.user_id===user.user_id;
    let controls='—';
    if(r.status==='Pending'&&own){
      controls=`<form data-application-action="withdraw" data-path="${path}"><button class="btn">撤回</button></form>`;
    }else if(r.status==='Pending'&&(kind==='creation'?user.is_admin:!user.is_admin)){
      controls=`<form data-application-action="review" data-path="${path}" class="stack">
        <label>審核結果<select name="status"><option value="Approved">核准</option><option value="Rejected">退回</option></select></label>
        <label>審核說明（退回必填）<input name="review_note" maxlength="2000"></label>
        <button class="btn">送出審核</button></form>`;
    }
    const detail=kind==='creation'
      ? [r.organization_type,r.description,r.applicant_position,r.qualification,r.contact_email,r.verification_note]
      : [r.application_type==='Promotion'?'升任': '加入',r.target_role==='Manager'?'負責人':'成員',r.qualification];
    return [escapeHTML(r.organization_name),own?'本人':escapeHTML(r.applicant_name),
      detail.filter(Boolean).map(escapeHTML).join('<br>'),text(r.status),escapeHTML(r.review_note||'—'),controls];
  });
  const membershipActions=(o)=>{
    const action=(name,label)=>`<form data-membership-action="${name}" data-id="${numericId(o.organization_id)}"><button class="btn">${label}</button></form>`;
    return (o.member_role==='Manager'?action('resign','辭任負責人'):'')+action('leave','退出組織');
  };
  const eligible=user.organizations.filter(o=>o.member_role==='Manager'&&o.status==='Approved');
  const closures=d.closures.map(r=>{
    const id=numericId(r.request_id);
    let action='—';
    if(r.status==='Pending'&&r.user_id===user.user_id){
      action=`<form data-closure-action="withdraw" data-id="${id}"><button class="btn">撤回關閉申請</button></form>`;
    }else if(r.status==='Pending'&&user.is_admin){
      action=`<form data-closure-action="review" data-id="${id}" class="stack">
        <label>審核結果<select name="status"><option value="Approved">核准關閉</option><option value="Rejected">退回</option></select></label>
        <label>審核說明（退回必填）<input name="review_note" maxlength="2000"></label>
        <button class="btn">送出審核</button></form>`;
    }
    return [escapeHTML(r.organization_name),escapeHTML(r.applicant_name),escapeHTML(r.reason),
      text(r.status),escapeHTML(r.review_note||'—'),action];
  });
  main.innerHTML=`<div class="section-head"><h1 class="page-title">組織申請</h1></div>
  <section class="panel"><h2>我的組織</h2>${table(['組織','角色','操作'],
    user.organizations.map(o=>[escapeHTML(o.organization_name),o.member_role==='Manager'?'負責人':'成員',membershipActions(o)]))}</section>
  ${user.is_admin?'':`
    <form id="application-create-form" class="panel stack">
      <h2>申請成立組織</h2>
      <label>組織名稱<input name="organization_name" required maxlength="100"></label>
      <label>類型<select name="organization_type"><option value="StudentAssociation">學生會</option><option value="Club">社團</option><option value="Team">團隊</option><option value="Other">其他</option></select></label>
      <label>組織介紹<textarea name="description" required maxlength="12000"></textarea></label>
      <label>申請人職務<input name="applicant_position" required maxlength="100"></label>
      <label>資格說明<textarea name="qualification" required maxlength="2000"></textarea></label>
      <label>聯絡信箱<input name="contact_email" type="email" required maxlength="255"></label>
      <label>驗證網址或佐證說明<textarea name="verification_note" required maxlength="2000"></textarea></label>
      <button class="btn primary">送出成立申請</button>
    </form>
    <form id="application-membership-form" class="panel stack">
      <h2>申請加入或升任</h2>
      <label>組織<select name="organization_id" required><option value="">請選擇</option>${options(state.meta.organizations,'organization_id','organization_name','')}</select></label>
      <label>申請類型<select name="application_type"><option value="Join">加入</option><option value="Promotion">升任負責人</option></select></label>
      <label>目標角色<select name="target_role"><option value="Member">成員</option><option value="Manager">負責人</option></select></label>
      <label>資格說明（申請負責人必填）<textarea name="qualification" maxlength="2000"></textarea></label>
      <button class="btn primary">送出成員申請</button>
    </form>`}
  ${!user.is_admin&&eligible.length?`<form id="closure-submit-form" class="panel stack">
    <h2>申請關閉組織</h2>
    <label>組織<select name="organization_id" required>${options(eligible,'organization_id','organization_name','')}</select></label>
    <label>關閉原因<textarea name="reason" required maxlength="2000"></textarea></label>
    <button class="btn">送出關閉申請</button></form>`:''}
  <section class="panel"><h2>關閉申請</h2>${table(['組織','申請人','原因','狀態','審核說明','操作'],closures)}</section>
  <section class="panel"><h2>成立申請</h2>${table(['組織','申請人','申請資料','狀態','審核說明','操作'],applicationRows('creation',d.creation))}</section>
  <section class="panel"><h2>加入與升任申請</h2>${table(['組織','申請人','申請資料','狀態','審核說明','操作'],applicationRows('membership',d.membership))}</section>
  <section class="panel"><h2>舊版申請紀錄</h2>${table(['組織','送出時間','狀態','審核說明'],d.legacy.map(r=>[escapeHTML(r.organization_name),dateText(r.created_at),text(r.status),escapeHTML(r.review_note||'—')]))}</section>`;
}

function eventEditor(e){
  const activeCategories=state.meta.categories.filter(c=>c.is_active), user=state.user;
  const orgs=user.organizations.filter(o=>o.member_role==='Manager'&&o.status==='Approved');
  if(e?.organization_id && !orgs.some(o=>o.organization_id===e.organization_id))
    orgs.push({organization_id:e.organization_id,organization_name:e.organization_name});
  const field=(name,label,type='text',other='')=>`<label>${label}<input name="${name}" type="${type}" value="${escapeHTML(type==='datetime-local'?String(e?.[name]||'').slice(0,16):e?.[name])}" ${other}></label>`;
  const current=e?.event_id;
  main.innerHTML=`<div class="wide-form"><a class="text-link" href="#${current?'event/'+numericId(current):'mine'}">${current?'返回活動':'返回我的活動'}</a>
  <div class="section-head"><h1 class="page-title">${current?'編輯活動':'建立活動'}</h1></div>
  <form id="event-form" class="panel form-grid" data-id="${current||''}"><div class="full">${field('title','活動名稱','text','required maxlength="150"')}</div>
  <label class="full">活動介紹<textarea name="description" required>${escapeHTML(e?.description)}</textarea></label>
  <label>主辦身分<select name="organization_id" ${current?'disabled':''}><option value="">以個人名義發起</option>${options(orgs,'organization_id','organization_name',e?.organization_id)}</select></label>
  ${current?`<input type="hidden" name="organization_id" value="${numericId(e.organization_id)||''}">`:''}
  <div class="full">${field('host_alias','個人主辦暱稱（選填）','text','maxlength="50" placeholder="留空使用帳號名稱；以組織名義時顯示組織名稱"')}</div>
  <label>發布狀態<select name="status">${options([{k:'Draft',v:'儲存草稿'},{k:'Published',v:'發布活動'}],'k','v',e?.status||'Draft')}</select></label>
  <p class="muted full">所有使用者都能以個人名義發起。社團、系學會、學生會及活動團隊，可先到「組織申請」提出代表申請；經核准後會出現在主辦身分選單。</p>
  <fieldset class="full"><legend>活動分類（可複選）</legend><div class="checks">${activeCategories.map(c=>`<label><input type="checkbox" name="category_ids" value="${numericId(c.category_id)}" ${e?.categories?.some(x=>x.category_id===c.category_id)?'checked':''}>${escapeHTML(c.category_name)}</label>`).join('')}</div></fieldset>
  ${field('start_time','活動開始（臺北時間）','datetime-local','required')}${field('end_time','活動結束','datetime-local','required')}
  <label>地點類型<select name="location_type">${options([{k:'Physical',v:'實體場地'},{k:'Online',v:'線上活動'}],'k','v',e?.location_type||'Physical')}</select></label>
  <div data-when="Physical">${field('venue_name','場地名稱','text','maxlength="150" placeholder="例如：社區活動中心、校外展演空間"')}</div>
  <div data-when="Physical" class="full">${field('address','地址／集合地點（選填）','text','maxlength="300" data-optional placeholder="縣市、路名、樓層或集合位置，不限臺大校內"')}</div>
  <div data-when="Online">${field('online_url','線上活動網址','url','maxlength="500"')}</div>
  <label>報名方式<select name="registration_type">${options([{k:'Internal',v:'站內報名'},{k:'External',v:'外部報名'}],'k','v',e?.registration_type||'Internal')}</select></label>
  <div data-when="Internal">${field('capacity','人數上限','number','min="1" step="1"')}</div>
  <div data-when="External">${field('registration_url','外部報名網址','url','maxlength="500"')}</div>
  <label class="full">報名資格<select name="members_only"><option value="false">不限組織身分</option><option value="true" ${e?.members_only?'selected':''}>僅限主辦組織的成員與管理者</option></select><small>須以你管理的組織名義舉辦並使用站內報名；不能限制其他組織。建立者本人不可報名。</small></label>
  ${field('registration_start','報名開始','datetime-local','required')}${field('registration_end','報名截止','datetime-local','required')}
  <div class="form-actions full"><button class="btn primary" type="submit">儲存活動</button><a class="btn" href="#mine">返回我的活動</a></div></form></div>`;
  editorInputs();
}
function editorInputs() {
  const form=$('#event-form');
  if(!form)return;
  const active=[form.elements.location_type.value,form.elements.registration_type.value];
  form.querySelectorAll('[data-when]').forEach(node=>{
    const show=active.includes(node.dataset.when);
    node.hidden=!show;
    node.querySelectorAll('select,input').forEach(input=>{input.disabled=!show;input.required=show&&!input.hasAttribute('data-optional');});
  });
}
function table(headers,rows){return rows.length?`<div class="table-scroll"><table><thead><tr>${headers.map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(x=>`<td>${x}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:empty('目前沒有資料。');}
const adminTabs={analytics:'數據分析',events:'活動公告',categories:'活動分類',organizations:'主辦單位',members:'成員授權',accounts:'帳號管理',requests:'組織代表申請'};
function accountActions(user){
  if(user.user_id===state.user.user_id)return '目前登入帳號';
  const id='data-id="'+numericId(user.user_id)+'"';
  const labels={Active:'恢復啟用',Suspended:'停權',Deactivated:'停用'};
  const buttons=Object.entries(labels).filter(([status])=>status!==user.account_status)
    .map(([status,label])=>btn('account-status',label,id+' data-status="'+status+'"'));
  buttons.push(btn('delete-account','刪除帳號',id+' data-email="'+escapeHTML(user.email)+'"','danger'));
  return buttons.join(' ');
}
function adminContent(d) {
  const a=d.analytics;
  if(state.adminTab==='requests')return `<section class="panel"><h2>組織代表申請</h2><p><a href="#organizations">審核組織成立與關閉申請</a></p><p>核准只授予該組織管理權，不授予平台管理員權限。請先確認申請人的代表資格。</p>${table(['組織','申請人','申請說明','狀態','審核'],(d.organization_requests||[]).map(r=>[escapeHTML(r.organization_name),escapeHTML(r.user_name)+'<br>'+escapeHTML(r.email),escapeHTML(r.reason),text(r.status),r.status==='Pending'?btn('request-review','審核',`data-id="${numericId(r.request_id)}"`):escapeHTML(r.review_note||'—')]))}</section>`;

  if(state.adminTab==='analytics') {
    const groups=[
      ['分類參與情形',['活動類別','活動','有效報名','收藏','近期瀏覽'],a.category_stats.map(x=>[escapeHTML(x.category_name),Number(x.event_count),Number(x.confirmed_count),Number(x.favorite_count),x.view_count===null?'暫無統計':Number(x.view_count)])],
      ['近期熱門搜尋',['關鍵字','搜尋次數'],a.search_terms.map(x=>[escapeHTML(x.term),Number(x.count)])],
      ['主辦單位成效',['主辦單位','活動','有效報名'],a.organization_stats.map(x=>[escapeHTML(x.organization_name),Number(x.event_count),Number(x.confirmed_count)])],
      ['活動名額使用情形',['活動名稱','人數上限','有效報名','名額使用率'],a.capacity_stats.map(x=>[`<a class="text-link" href="#event/${numericId(x.event_id)}">${escapeHTML(x.title)}</a>`,Number(x.capacity),Number(x.confirmed_count),x.capacity?Math.round(x.confirmed_count/x.capacity*100)+'%':'—'])],
      ['內部活動取消比例（目前狀態）',['活動','曾報名人數','有效','已取消','取消比例'],a.cancellation_stats.map(x=>[escapeHTML(x.title),Number(x.total),Number(x.confirmed),Number(x.cancelled),(x.cancelled_rate*100).toFixed(1)+'%'])],
      ['每月報名分布（最後一次報名月份）',['月份','報名人次','目前有效','目前取消'],a.monthly_stats.map(x=>[escapeHTML(x.month),Number(x.total),Number(x.confirmed),Number(x.cancelled)])],
      ['使用者參與紀錄',['使用者','信箱','有效報名','收藏'],a.activity_summary.map(x=>[escapeHTML(x.user_name),escapeHTML(x.email),Number(x.registration_count),Number(x.favorite_count)])]];
    return (d.analytics_available?'':'<p role="status">行為統計暫時無法使用；帳號管理與交易報表仍可操作。</p>')+`<section class="panel"><h2>查詢個人活動紀錄</h2><form id="activity-form" class="form-actions"><label>使用者電子郵件<input type="email" required name="email" placeholder="student@ntu.example"></label><button class="btn primary" type="submit">查詢</button></form><div id="activity-result"></div></section>`+
      groups.map(([title,fields,rows])=>`<section class="panel"><h2>${title}</h2>${table(fields,rows)}</section>`).join('');
  }
  if(state.adminTab==='accounts')return `<section class="panel"><h2>帳號管理</h2><p>以姓名或信箱搜尋，最多顯示 100 筆。停權與停用均保留報名歷史。</p>
    <form id="accounts-search" class="form-actions"><label>姓名或信箱<input name="q" maxlength="150"></label><button type="submit" class="btn primary">搜尋</button></form><div id="accounts-result"></div></section>`;
  if(state.adminTab==='events')return `<section class="panel"><h2>活動公告</h2>
    <label class="search-box">篩選活動名稱或發布狀態<input type="search" id="admin-filter" placeholder="搜尋此清單"></label>
    ${table(['活動名稱','發起人','狀態','管理'],d.events.map(e=>[`<a class="text-link" href="#event/${numericId(e.event_id)}">${escapeHTML(e.title)}</a>`,
    escapeHTML(e.organization_name||e.creator_name),text(e.status),e.status!=='Removed'?btn('event-status','下架',`data-id="${numericId(e.event_id)}" data-status="Removed"`,'danger'):'—']))}</section>`;
  if(state.adminTab==='categories')return `<section class="panel"><div class="header-line"><h2>活動分類</h2>${btn('category-edit','新增分類','','primary')}</div>
    ${table(['分類名稱','狀態','管理'],d.categories.map(c=>[escapeHTML(c.category_name),c.is_active?'啟用':'停用',btn('category-edit','編輯',`data-id="${numericId(c.category_id)}"`)]))}</section>`;
  if(state.adminTab==='organizations')return `<section class="panel"><div class="header-line"><h2>主辦單位</h2>${btn('org-edit','新增主辦單位','','primary')}</div>
    ${table(['單位名稱','簡介','狀態','管理'],d.organizations.map(o=>[escapeHTML(o.organization_name),escapeHTML(o.description),text(o.status),btn('org-edit','編輯',`data-id="${numericId(o.organization_id)}"`)]))}</section>`;
  return `<section class="panel"><div class="header-line"><h2>單位成員授權</h2>${btn('member-edit','設定成員權限','','primary')}</div>
    ${table(['主辦單位','使用者','電子郵件','單位角色','管理'],d.members.map(m=>{
      const org=d.organizations.find(o=>o.organization_id===m.organization_id);
      return [escapeHTML(org?.organization_name),escapeHTML(m.user_name),escapeHTML(m.email),text(m.member_role),btn('member-edit','編輯',`data-org="${numericId(m.organization_id)}" data-user="${numericId(m.user_id)}"`)];
    }))}</section>`;
}
function adminView(d){
  state.admin=d;
  main.innerHTML=`<div class="section-head"><span class="eyebrow">ADMINISTRATION</span><h1 class="page-title">平台管理後台</h1></div><div class="pills">
  ${Object.entries(adminTabs).map(([id,t])=>btn('admin-tab',t,`data-id="${id}" aria-pressed="${id===state.adminTab}"`,'tab '+(id===state.adminTab?'on':''))).join('')}</div>${adminContent(d)}`;
}
function adminDialog(action, dataset){
  const id=numericId(dataset.id);
  const d=state.admin;
  if(action==='category-edit'){
    const c=d.categories.find(x=>x.category_id===id);
    popup(`<h2 id="modal-title">${id?'編輯':'新增'}分類</h2><form id="category-form" class="stack" data-id="${id}">
      <label>分類名稱<input name="category_name" value="${escapeHTML(c?.category_name)}" maxlength="50" required></label>
      <label>分類狀態<select name="is_active"><option value="1">啟用</option><option value="0" ${c&&!c.is_active?'selected':''}>停用</option></select></label>
      <button class="btn primary">儲存分類</button></form>`);
  }else if(action==='org-edit'){
    const o=d.organizations.find(x=>x.organization_id===id);
    popup(`<h2 id="modal-title">${id?'編輯':'新增'}主辦單位</h2><form id="org-form" class="stack" data-id="${id}">
      <label>單位名稱<input name="organization_name" value="${escapeHTML(o?.organization_name)}" maxlength="100" required></label>
      <label>單位簡介<textarea name="description">${escapeHTML(o?.description)}</textarea></label>
      <label>單位狀態<select name="status">${options(['Pending','Approved','Suspended'].map(k=>({k,v:words[k]})),'k','v',o?.status||'Pending')}</select></label>
      <button class="btn primary">儲存單位</button></form>`);
  }else{
    const m=d.members.find(m=>m.organization_id===numericId(dataset.org)&&m.user_id===numericId(dataset.user));
    popup(`<h2 id="modal-title">設定成員權限</h2><form id="member-form" class="stack">
      <label>主辦單位<select required name="organization_id">${options(d.organizations,'organization_id','organization_name',m?.organization_id)}</select></label>
      <label>使用者信箱<input name="email" type="email" value="${escapeHTML(m?.email)}" required></label>
      <label>單位角色<select name="member_role">${options([{k:'Member',v:'成員'},{k:'Manager',v:'管理者'},{k:'Remove',v:'移除成員'}],'k','v',m?.member_role||'Member')}</select></label>
      <button class="btn primary">儲存權限</button></form>`);
  }
}
async function refresh(){
  const current=++revision;
  nav();
  const [page,id]=route();
  const valid=()=>current===revision;
  try{
    if(!state.initialized){
      const [me,meta]=await Promise.all([api('/me'),api('/meta')]);
      if(!valid())return;
      state.user=me.user;state.meta=meta;state.initialized=true;nav();
    }
    if(['mine','new','edit','admin','organizations'].includes(page) && !state.user){
      main.innerHTML=`<div class="panel"><h1>登入以繼續</h1>${btn('login','登入','','primary')}</div>`;return;
    }
    if(page==='explore'||page==='ranking') await explore(page==='ranking');
    else if(page==='event'||page==='edit'){
      if(!numericId(id))throw new Error('活動編號無效。');
      const data=await api('/events/'+numericId(id));
      if(valid()){
        if(page==='event')detail(data.event);
        else if(data.event.can_manage&&['Draft','Published'].includes(data.event.status))eventEditor(data.event);
        else throw new Error('無法編輯此活動。');
      }
    }
    else if(page==='new')eventEditor(null);
    else if(page==='organizations'){const [d,legacy,me,meta,closures]=await Promise.all([api('/organization-applications'),api('/organization-requests'),api('/me'),api('/meta'),api('/organization-closures')]);if(valid()){state.user=me.user;state.meta=meta;organizationPage({...d,legacy:legacy.requests,closures:closures.requests});}}
    else if(page==='mine'){const d=await api('/mine');if(valid())personal(d);}
    else if(page==='admin'){
      if(!state.user.is_admin)throw new Error('此頁面限平台管理員使用。');
      const d=await api('/admin');if(valid())adminView(d);
    }else location.hash='explore';
  }catch(e){if(valid())main.innerHTML=empty(e.message)+btn('retry','重新載入');}
}
function confirmAction(title, label, action, id, extra=''){
  popup(`<h2 id="modal-title">${escapeHTML(title)}</h2><div class="actions">${btn(action,label,`data-id="${numericId(id)}" ${extra}`,'danger')}${btn('dismiss','返回')}</div>`);
}
async function mutation(id, suffix, data, message){
  const [page,before]=route();
  ++syncRequest;syncActive=true;
  let result;
  try{result=await api('/events/'+numericId(id)+'/'+suffix,'POST',data);}
  finally{++syncRequest;syncActive=false;}
  if(dialog.open)dialog.close();
  if(page==='event'&&Number(before)===Number(id)&&route().join('/')===[page,before].join('/'))detail(result.event);
  else await refresh();
  notice(message);
}
async function clicked(b) {
  const {action,id,status}=b.dataset;
  switch(action){
    case 'request-review':popup(`<h2 id="modal-title">審核組織代表申請</h2><form id="request-review-form" class="stack" data-id="${numericId(id)}"><label>結果<select name="status"><option value="Rejected">退回申請</option><option value="Approved">核准組織管理權</option></select></label><label>審核說明<textarea name="review_note" maxlength="2000"></textarea></label><button class="btn primary">送出審核結果</button></form>`);break;
    case 'login':openAuth();break;
    case 'auth-login':openAuth('login',authSuccess);break;
    case 'auth-signup':openAuth('signup',authSuccess);break;
    case 'resend-code':{
      const form=b.form;
      const result=await api('/signup/resend','POST',{challenge_id:form.dataset.challenge});
      if(form.isConnected && dialog.open){openVerification(result);notice('已寄出新的驗證碼');}
      break;
    }
    case 'account':account();break;
    case 'change-password':popup(`<h2 id="modal-title">修改密碼</h2><form class="stack" id="password-form">
      <label>目前密碼<input type="password" name="current_password" required autocomplete="current-password"></label>
      <label>新密碼（至少 8 個字元）<input type="password" name="new_password" minlength="8" maxlength="512" required autocomplete="new-password"></label>
      <button class="btn primary" type="submit">更新密碼</button></form>`);break;
    case 'sync-detail':await syncDetail(true);break;
    case 'attendees':{
      const version=revision;
      const {attendees}=await api('/events/'+numericId(id)+'/attendees');
      if(version!==revision)return;
      popup(`<h2 id="modal-title">活動報名名單</h2>${table(['使用者','電子郵件','報名狀態','報名時間','取消時間'],attendees.map(r=>
        [escapeHTML(r.user_name),escapeHTML(r.email),text(r.status),dateText(r.registered_at),dateText(r.cancelled_at)||'—']))}`);
      dialog.classList.add('wide-dialog');break;
    }
    case 'my-page':dialog.close();location.hash='mine';break;
    case 'logout':await api('/logout','POST',{});state.user=null;state.admin=null;dialog.close();location.hash='explore';await refresh();notice('已登出');break;
    case 'dismiss':dialog.close();break;
    case 'filters':state.showFilters=!state.showFilters;$('#filters').hidden=!state.showFilters;b.setAttribute('aria-expanded',String(state.showFilters));break;
    case 'reset-filters':Object.assign(state.filters,{q:'',category_id:'',date:'',location_type:'',page:1});await refresh();break;
    case 'category':state.filters.category_id=id;state.filters.page=1;await refresh();break;
    case 'page':if(route()[0]==='ranking')rankingPage=Number(b.dataset.page);else state.filters.page=Number(b.dataset.page);await refresh();main.querySelector('.pills')?.scrollIntoView({block:'start'});break;
    case 'ranking-sort':rankingSort=id;rankingPage=1;await refresh();break;
    case 'mine-tab':state.mineTab=id;await refresh();break;
    case 'account-status':{
      if(!confirm('確定變更此帳號狀態？停權或停用後將無法繼續操作，歷史紀錄會保留。'))return;
      await api('/admin/accounts/status','POST',{user_id:numericId(id),account_status:b.dataset.status});
      $('#accounts-search').requestSubmit();notice('帳號狀態已更新');break;
    }
    case 'delete-account':{
      if(!confirm(`確定刪除 ${b.dataset.email} 的帳號？姓名、登入資料與收藏會移除，歷史報名會保留。刪除後無法復原，同一信箱可以重新驗證註冊。`))return;
      await api('/admin/accounts/'+numericId(id),'DELETE',{});
      $('#accounts-search').requestSubmit();notice('帳號已刪除，可使用同一信箱重新註冊');break;
    }
    case 'admin-tab':state.adminTab=id;adminView(state.admin);break;
    case 'favorite':case 'register':{
      const favorite=action==='favorite', active=b.dataset.active==='1';
      const update=()=>mutation(id,action,favorite?{active}:{},favorite?(active?'已加入收藏':'已取消收藏'):'報名成功');
      if(!authRequired(update))return;
      await update();break;
    }
    case 'cancel-registration':confirmAction('確定取消這場活動的報名？','確認取消報名','confirm-cancel',id);break;
    case 'confirm-cancel':await mutation(id,'cancel-registration',{},'已取消報名');break;
    case 'event-status':{
      const verbs={Published:'發布',Cancelled:'取消',Removed:'下架'};
      const verb=verbs[status];if(!verb)return;
      confirmAction('確定'+verb+'這場活動？','確認'+verb,'confirm-status',id,`data-status="${status}"`);break;
    }
    case 'confirm-status':await mutation(id,'status',{status},'活動狀態已更新');break;
    case 'category-edit':case 'org-edit':case 'member-edit':adminDialog(action,b.dataset);break;
    case 'retry':await refresh();break;
  }
}
async function submitted(form){
  const data=new FormData(form), payload=Object.fromEntries(data);
  if(form.id==='closure-submit-form'||form.dataset.closureAction){
    const suffix=form.dataset.closureAction?'/'+numericId(form.dataset.id)+'/'+form.dataset.closureAction:'';
    await api('/organization-closures'+suffix,'POST',payload);
    await refresh();notice('關閉申請已更新');return;
  }
  if(form.dataset.membershipAction){
    const action=form.dataset.membershipAction;
    const label=action==='resign'?'辭任負責人':'退出組織';
    if(!window.confirm('確定要'+label+'？'))return;
    await api('/organizations/'+numericId(form.dataset.id)+'/membership/'+action,'POST',{});
    await refresh();notice('組織成員資格已更新');return;
  }
  if(form.dataset.applicationAction){
    await api('/organization-applications/'+form.dataset.path+'/'+form.dataset.applicationAction,'POST',payload);
    await refresh();notice('申請狀態已更新');return;
  }
  switch(form.id){
    case 'application-create-form':case 'application-membership-form':{
      const kind=form.id==='application-create-form'?'creation':'membership';
      await api('/organization-applications/'+kind,'POST',payload);
      await refresh();notice('申請已送出');return;
    }
    case 'request-review-form':
      await api('/admin/organization-requests/'+numericId(form.dataset.id),'POST',payload);dialog.close();await refresh();notice('審核結果已儲存');return;

    case 'search-form':
      Object.assign(state.filters,{q:payload.q.trim(),location_type:payload.location_type,date:payload.date,page:1}); await refresh();return;
    case 'auth-form':{
      const mode=form.dataset.mode;
      if(mode==='signup/verify')payload.challenge_id=form.dataset.challenge;
      const result=await api('/'+mode,'POST',payload);
      if(mode==='signup'){
        if(form.isConnected && dialog.open)openVerification(result);
        return;
      }
      const user=result.user;
      state.user=user;dialog.close();notice('已登入 '+user.user_name);const cb=authSuccess;authSuccess=null;await refresh();
      if(cb)try{await cb();}catch(e){notice(e.message);}
      return;
    }
    case 'password-form':{
      const {user}=await api('/password','POST',payload);state.user=user;dialog.close();notice('密碼已更新');return;
    }
    case 'accounts-search':{
      const {accounts}=await api('/admin/accounts?'+new URLSearchParams({q:payload.q.trim()}));
      $('#accounts-result').innerHTML=table(['姓名','信箱','狀態','操作'],accounts.map(u=>[escapeHTML(u.user_name),escapeHTML(u.email),text(u.account_status),
        accountActions(u)]));return;
    }
    case 'activity-form':{
      const result=$('#activity-result');result.innerHTML='';
      const error=$('[role=alert]',form);if(error)error.hidden=true;
      const d=await api('/admin/activity?'+new URLSearchParams({email:payload.email.trim()}));
      result.innerHTML=`<h3>報名紀錄</h3>${table(['活動','狀態','報名時間','取消時間'],d.registrations.map(r=>[escapeHTML(r.title),text(r.status),dateText(r.registered_at),dateText(r.cancelled_at)||'—']))}
      <h3>收藏紀錄</h3>${table(['活動','收藏時間'],d.favorites.map(f=>[escapeHTML(f.title),dateText(f.created_at)]))}`;
      return;
    }
    case 'event-form':{
      const id=numericId(form.dataset.id);
      const input={...payload,members_only:payload.members_only==='true',category_ids:data.getAll('category_ids').map(Number),
        organization_id:numericId(payload.organization_id)||null,capacity:numericId(payload.capacity)||null,online_url:payload.online_url||null,registration_url:payload.registration_url||null};
      for(const key of ['start_time','end_time','registration_start','registration_end'])if(input[key].length===16)input[key]+=':00';
      if(input.registration_start>=input.registration_end || input.registration_end>input.start_time || input.start_time>=input.end_time)throw new Error('請依序設定報名開始、報名截止、活動開始與活動結束時間。');
      if(input.status==='Published'&&!input.category_ids.length)throw new Error('發布前請選擇至少一個分類。');
      const r=await api('/events'+(id?'/'+id:''),id?'PUT':'POST',input);
      notice('活動已儲存');location.hash='event/'+numericId(r.event.event_id);return;
    }
    case 'category-form':case 'org-form':case 'member-form':{
      const id=numericId(form.dataset.id);
      const resource={'category-form':'categories','org-form':'organizations','member-form':'members'}[form.id];
      if(resource==='categories')payload.is_active=payload.is_active==='1';
      if(resource==='members')payload.organization_id=numericId(payload.organization_id);
      await api('/admin/'+resource+(id?'/'+id:''),id?'PUT':'POST',payload);
      dialog.close();const [meta,me]=await Promise.all([api('/meta'),api('/me')]);state.meta=meta;state.user=me.user;await refresh();notice('已儲存');return;
    }
  }
}
document.addEventListener('click',async e=>{
  const b=e.target.closest('button[data-action]');
  if(!b||b.disabled)return;
  b.disabled=true;
  try{await clicked(b);}catch(err){if(dialog.open)formError(modalContent,err);else notice(err.message);}
  finally{b.disabled=false;}
});
document.addEventListener('submit',async e=>{
  const form=e.target;if(!(form instanceof HTMLFormElement))return;e.preventDefault();
  if(form.dataset.busy)return;
  form.dataset.busy='1';const b=form.querySelector('button[type="submit"],button:not([type])');if(b)b.disabled=true;
  try{await submitted(form);}catch(err){formError(form,err);}finally{delete form.dataset.busy;if(b)b.disabled=false;}
});
document.addEventListener('change',e=>{
  if(e.target.name==='application_type' && e.target.form?.id==='application-membership-form'){
    const role=e.target.form.elements.target_role;
    const promotion=e.target.value==='Promotion';
    if(promotion)role.value='Manager';
    role.options[0].disabled=promotion;
  }
  if(e.target.name==='sort'){state.filters.sort=e.target.value;state.filters.page=1;refresh();}
  if(['location_type','registration_type'].includes(e.target.name))editorInputs();
});
document.addEventListener('input',e=>{
  if(e.target.id==='admin-filter'){
    const query=e.target.value.trim().toLocaleLowerCase();
    main.querySelectorAll('tbody tr').forEach(tr=>{tr.hidden=!tr.textContent.toLocaleLowerCase().includes(query);});
  }
});
$('#close-modal').addEventListener('click',()=>dialog.close());
dialog.addEventListener('close',()=>dialog.classList.remove('wide-dialog'));
dialog.addEventListener('click',e=>{if(e.target===dialog){const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close();}});
window.addEventListener('hashchange',()=>{if(dialog.open)dialog.close();window.scrollTo(0,0);refresh();});
setInterval(()=>syncDetail(),8000);
window.addEventListener('focus',()=>syncDetail());
document.addEventListener('visibilitychange',()=>{if(!document.hidden)syncDetail();});
refresh();
