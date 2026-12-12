'use strict';

const $ = (selector, root = document) => root.querySelector(selector);
const main = $('#main');
const dialog = $('#modal');
const modalContent = $('#modal-content');
const state = {user:null, meta:{categories:[],venues:[],organizations:[]}, event:null, admin:null, adminList:null,
  filters:{q:'', category_id:'', date:'', location_type:'', sort:'upcoming', page:1}, showFilters:false,
  mineTab:'registrations', adminTab:'inbox', orgFilter:{kind:'', status:''}, initialized:false,
  adminQuery:{inbox:{kind:'',status:'Pending',q:'',page:1}, organizations:{q:'',status:'',page:1},
    accounts:{q:'',status:'',page:1}, events:{q:'',status:'',page:1}}};
let revision = 0;
let noticeTimer;
let authSuccess;
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const safeLink = value => {
  try { const u = new URL(value); return ['http:', 'https:'].includes(u.protocol) ? escapeHTML(u.href) : ''; }
  catch { return ''; }
};
const words = {Draft:'草稿',Published:'已發布',Cancelled:'已取消',Removed:'已下架',Confirmed:'報名成功',
  Active:'啟用',Deactivated:'已停用',Approved:'已核准',Pending:'待審核',Rejected:'已退回',Suspended:'已停權',Withdrawn:'已撤回',
  Closing:'關閉中',Closed:'已關閉',Member:'成員',Manager:'負責人',Internal:'站內報名',External:'外部報名'};
const text = value => escapeHTML(words[value] ?? value);
const orgTypes = {StudentAssociation:'學生會',Club:'社團',Team:'團隊',Other:'其他'};
const applicationKinds = {creation:'成立組織',join:'加入組織',promotion:'升任負責人',closure:'關閉組織',legacy:'舊版代表申請'};
const initial = name => escapeHTML(String(name || '?').trim().slice(0,1) || '?');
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
  const page=route()[0], admin=state.user?.is_admin;
  document.body.classList.toggle('is-admin',!!admin);
  const links=[['explore','活動探索'],['ranking','排行榜']];
  if(admin) links.push(['admin','管理後台']);
  else links.push(['mine','我的活動'],['organizations','組織']);
  $('#nav').innerHTML=links.map(([id,label])=>`<a href="#${id}" ${page===id?'class="active" aria-current="page"':''}>${label}</a>`).join('');
  $('#user-nav').innerHTML=state.user?btn('account', `<span class="avatar" aria-hidden="true">${initial(state.user.user_name)}</span>`+escapeHTML(state.user.user_name),'','user-btn'):
    btn('login', '登入','','primary');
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
  if(u.is_admin){
    popup(`<span class="eyebrow">平台管理員</span><h2 id="modal-title">${escapeHTML(u.user_name)}</h2>
    <p>${escapeHTML(u.email)}</p>
    <p class="muted">平台管理員負責審核組織、維護分類與帳號、下架違規活動，不參與報名、收藏或發起活動。</p>
    <div class="actions">${btn('go','前往管理後台','data-href="admin"','primary')}${btn('edit-name','修改名稱')}${btn('change-password','修改密碼')}${btn('logout','登出')}</div>`);
    return;
  }
  const orgs=(u.organizations||[]);
  popup(`<span class="eyebrow">我的帳號</span><h2 id="modal-title">${escapeHTML(u.user_name)}</h2>
  <p>${escapeHTML(u.email)}</p>
  ${orgs.length?`<ul class="plain-list">${orgs.map(o=>`<li><b>${escapeHTML(o.organization_name)}</b><span class="muted">${text(o.member_role)} · ${text(o.status)}</span></li>`).join('')}</ul>`
    :'<p class="muted">你目前沒有加入任何組織。可以到「組織」申請加入或成立組織。</p>'}
  <div class="actions">${btn('go','我的活動','data-href="mine"','primary')}${btn('go','組織','data-href="organizations"')}${btn('edit-name','修改名稱')}${btn('change-password','修改密碼')}${btn('logout','登出')}</div>`);
}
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
function statusClass(label) {
  return {'開放報名':'open','已報名':'joined','報名成功':'joined','名額已滿':'full','外部報名':'ext'}[label] || 'off';
}
function dateBlock(value, large=false) {
  const date=String(value||'').slice(0,10), parts=date.split('-');
  const day=new Date(date+'T00:00:00');
  const weekday=Number.isNaN(day.getTime())?'':'週'+'日一二三四五六'[day.getDay()];
  return `<time class="date-block${large?' large':''}" datetime="${escapeHTML(date)}"><strong>${escapeHTML(parts[2]||'')}</strong>
    <small>${escapeHTML(Number(parts[1])||'')} 月 ${weekday}</small></time>`;
}
function seats(e) {
  if(e.registration_type!=='Internal'||!Number(e.capacity))
    return `<span class="seat-text">${e.registration_type==='External'?'由外部網站統計報名':''}</span>`;
  const count=Number(e.confirmed_count), cap=Number(e.capacity);
  const pct=Math.min(100,Math.round(count/cap*100)), left=Math.max(0,cap-count);
  const open=registrationState(e)[0]==='開放報名';
  return `<div class="seats"><div class="meter${pct>=80?' hot':''}" role="img" aria-label="名額已使用 ${pct}%"><span style="width:${pct}%"></span></div>
    <span class="seat-text"><b>${count.toLocaleString()}</b> / ${cap.toLocaleString()} 人 · ${pct}%${open?` · <em>剩 ${left.toLocaleString()} 席</em>`:''}</span></div>`;
}
function officialCard(e) {
  const o=e.official;
  const period=o.start_date===o.end_date ? dateText(o.start_date) : `${dateText(o.start_date)} 至 ${dateText(o.end_date)}`;
  return `<article class="ticket official">${dateBlock(o.start_date)}
    <div class="ticket-main"><p class="kicker"><span class="tag official-tag">臺大官方活動</span><span>來源：${escapeHTML(o.source_name)}</span></p>
    <h3><a class="card-title" href="${safeLink(o.official_url)}" target="_blank" rel="noopener noreferrer">${escapeHTML(o.title)} ↗</a></h3>
    <p class="meta"><span>${icon('clock')}${period}</span>
    ${(o.other_links||[]).map(link=>`<a class="local-session" href="${safeLink(link.url)}" target="_blank" rel="noopener noreferrer">${escapeHTML(link.source)}原文</a>`).join('')}
    ${e.event_id?`<a class="local-session" href="#event/${numericId(e.event_id)}">查看站內活動詳情</a>`:''}</p></div>
    <div class="ticket-side"><span class="status ext">官網報名</span></div>
    ${e.event_id&&!state.user?.is_admin?bookmark(e):'<span class="bookmark-gap"></span>'}</article>`;
}
function ticket(e, rank=null, personal=false) {
  if(e.official) return officialCard(e);
  const id=numericId(e.event_id), [label]=registrationState(e);
  const shown=personal && e.registration_status && e.status==='Published'?words[e.registration_status]:label;
  const cat=(e.categories||[]).map(c=>escapeHTML(c.category_name)).join(' / ')||'活動';
  const venue=e.location_type==='Online'?'線上活動':(e.venue_name||'實體場地');
  const extra=rank===null?'':`<span>${rankingSort==='popular'?`近 ${Number(rankingPolicy.window_hours)} 小時 ${Number(e.view_count)} 人瀏覽`:`${Number(e.confirmed_count)} 人有效報名`}</span>`;
  return `<article class="ticket">${rank!==null?`<span class="rank-no" aria-label="第 ${rank} 名">${String(rank).padStart(2,'0')}</span>`:''}${dateBlock(e.start_time)}
    <div class="ticket-main"><p class="kicker"><span class="tag">${cat}</span><span>${escapeHTML(e.organization_name||e.creator_name||'個人主辦')}${e.is_creator?' · 由你建立':''}</span>
    ${e.members_only?'<span class="tag line">僅限組織成員</span>':''}</p>
    <h3><a class="card-title" href="#event/${id}">${escapeHTML(e.title)}</a></h3>
    <p class="meta"><span>${icon('clock')}${dateText(e.start_time)}</span><span>${icon('pin')}${escapeHTML(venue)}</span>${extra}</p></div>
    <div class="ticket-side"><span class="status ${statusClass(shown)}">${escapeHTML(shown)}</span>${seats(e)}</div>
    ${(e.status==='Published'||e.is_favorite)&&!state.user?.is_admin?bookmark(e):'<span class="bookmark-gap"></span>'}</article>`;
}
function cards(items, none, offset=null, personal=false) {
  if(!items.length)return empty(none);
  return `<div class="tickets">${items.map((e,i)=>ticket(e, offset===null?null:offset+i+1, personal)).join('')}</div>`;
}
function spotlightHTML(spot) {
  const e=spot?.event;
  if(!e)return `<section class="intro"><p class="eyebrow">NTU EVENTS · 校園活動佈告欄</p><h1 class="page-title">這學期，總有一場等你出席。</h1></section>`;
  const id=numericId(e.event_id), left=Math.max(0,Number(e.capacity)-Number(e.confirmed_count));
  const kicker={almost_full:'即將額滿',popular:'近期最熱門',upcoming:'最快開始'}[spot.reason]||'推薦活動';
  const lead={almost_full:`只剩 ${left.toLocaleString()} 個名額`,popular:`過去 ${Number(rankingPolicy.window_hours)} 小時最多同學看過`,upcoming:'現在就能報名'}[spot.reason]||'';
  const venue=e.location_type==='Online'?'線上活動':(e.venue_name||'實體場地');
  const joined=e.registration_status==='Confirmed';
  return `<section class="spotlight" aria-labelledby="spotlight-title">
    <div class="spotlight-copy"><p class="kicker"><span class="flag">${kicker}</span>${escapeHTML(lead)}</p>
      <h1 id="spotlight-title"><a href="#event/${id}">${escapeHTML(e.title)}</a></h1>
      <p class="spotlight-meta">${dateText(e.start_time)} · ${escapeHTML(venue)} · ${escapeHTML(e.organization_name||e.creator_name||'個人主辦')}</p>
      ${seats(e)}
      <div class="actions"><a class="btn primary big" href="#event/${id}">${joined?'查看我的報名':'查看並報名 →'}</a></div></div>
    <div class="spotlight-art" aria-hidden="true">${dateBlock(e.start_time,true)}<span class="pin-note">${kicker}</span></div>
  </section>`;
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
  <div class="pills" role="group" aria-label="活動分類">${[{category_id:'',category_name:'全部活動'},{category_id:'official',category_name:'臺大官方活動'},...cat].map(c=>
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
function officialList(data){
  const rows=data?.events||[];
  const updated=data?.last_sync&&new Date(data.last_sync).toLocaleString('zh-TW',{timeZone:'Asia/Taipei'});
  const note=`<p class="result-count">共 ${rows.length} 場臺大官方活動${updated?' · 最近同步 '+escapeHTML(updated)+'（臺北時間）':''} · 來源：<a class="text-link" href="https://my.ntu.edu.tw/actregister/actionList.aspx" target="_blank" rel="noopener noreferrer">活動報名系統</a>、<a class="text-link" href="https://ann.cc.ntu.edu.tw/" target="_blank" rel="noopener noreferrer">校園公佈欄</a></p>`;
  if(!rows.length)return note+empty('尚未取得官方活動清單，請稍後重新整理。');
  return note+`<div class="tickets">${rows.map(e=>`<article class="ticket official">${dateBlock(e.start_date)}
    <div class="ticket-main"><p class="kicker"><span class="tag official-tag">臺大官方活動</span></p>
    <h3><a class="card-title" href="${safeLink(e.official_url)}" target="_blank" rel="noopener noreferrer">${escapeHTML(e.title)} ↗</a></h3>
    <p class="meta"><span>${icon('clock')}${dateText(e.start_date)}${e.end_date&&e.end_date!==e.start_date?' 至 '+dateText(e.end_date):''}</span></p></div>
    <div class="ticket-side"><span class="status ext">官網報名</span></div></article>`).join('')}</div>`;
}
async function explore(ranking=false){
  const number=revision; const f=ranking?{sort:rankingSort,page:rankingPage}:state.filters;
  const official=!ranking&&f.category_id==='official';
  const params=new URLSearchParams();for (const [k,v] of Object.entries(f))if(v&&!(official&&k==='category_id'))params.set(k,v); params.set('page_size','12');
  if(!ranking) params.set('include_official','1');
  const browsing=!ranking && Number(f.page)===1 && !f.q && !f.category_id && !f.date && !f.location_type;
  const [data,spot]=await Promise.all([api('/events?'+params), browsing?api('/spotlight').catch(()=>null):null]);
  rankingPolicy=data.ranking_policy || rankingPolicy;
  if(number!==revision)return;
  const head=ranking?`<div class="section-head"><span class="eyebrow">CAMPUS CHARTS</span><h1 class="page-title">活動排行榜</h1></div>
  <div class="tabs" role="group" aria-label="排行方式">${[['popular','近期熱門'],['registrations','報名人數']].map(([id,t])=>btn('ranking-sort',t,`data-id="${id}" aria-pressed="${id===rankingSort}"`,'tab '+(id===rankingSort?'on':''))).join('')}</div>
  <p class="muted">${rankingSort==='popular'?`來看看過去這幾天大家都在關注什麼吧！`:'名額快滿了 衝啊！！'}</p>`
  :(browsing?spotlightHTML(spot):'')+searchForm();
  if(official){main.innerHTML=head+officialList(data.official_directory);return;}
  main.innerHTML=head+`<p class="result-count">共 ${Number(data.total).toLocaleString()} 場活動</p>`+
    cards(data.events,'沒有符合條件的活動，請調整搜尋條件。',ranking?(data.page-1)*data.page_size:null)+pageLinks(data);
}
function enrollControls(e){
  const id=numericId(e.event_id), attrs=`data-id="${id}"`, [label]=registrationState(e);
  const isOpen=['開放報名','外部報名'].includes(label);
  const url=safeLink(e.registration_url);
  if(state.user?.is_admin) return '<p class="muted">平台管理員負責營運管理，不參與報名與收藏。</p>';
  if(e.is_creator){
    let html='<p class="muted">你是這場活動的建立者，不能報名自己的活動。</p>';
    if(e.registration_status==='Confirmed' && e.registration_type==='Internal')
      html+=btn('cancel-registration','取消既有報名',attrs,'danger');
    return html;
  }
  if(e.status==='Published' && e.registration_status==='Confirmed' && e.registration_type==='Internal')
    return btn('cancel-registration','取消報名',attrs,'danger');
  if(e.members_only && !e.audience_eligible)
    return `<p role="status" class="form-error">${state.user?'你不屬於此組織，無法報名':'此活動僅限組織成員，請先登入確認資格'}</p>${state.user?'':btn('login','登入確認資格','','primary')}`;
  if(e.registration_type==='External' && isOpen && url)
    return `<a class="btn primary big" href="${url}" target="_blank" rel="noopener noreferrer">前往外部報名網站 ↗</a>`;
  return btn('register',isOpen?'立即報名':escapeHTML(label),attrs+(isOpen?'':' disabled'),'primary big');
}
function manageControls(e){
  const id=numericId(e.event_id), attrs=`data-id="${id}"`, management=[];
  if(e.can_manage && ['Draft','Published'].includes(e.status)){
    management.push(`<a class="btn" href="#edit/${id}">編輯活動</a>`);
    if(e.status==='Draft')management.push(btn('event-status','發布活動',attrs+' data-status="Published"','primary'));
    management.push(btn('event-status','取消活動',attrs+' data-status="Cancelled"','danger'));
  }
  if((e.can_manage||state.user?.is_admin)&&e.registration_type==='Internal')management.push(btn('attendees','報名名單',attrs));
  if(state.user?.is_admin && e.status!=='Removed')management.push(btn('event-status','下架活動',attrs+' data-status="Removed"','danger'));
  return management.join('');
}
function detail(e){
  state.event=e;
  const venue=e.location_type==='Online'?'線上活動':[e.venue_name,e.address].filter(Boolean).join(' · ');
  const online=safeLink(e.online_url), [label]=registrationState(e);
  const host=e.organization_name||e.creator_name||'個人活動';
  const facts=[['活動時間',dateText(e.start_time)+' ～ '+dateText(e.end_time)],['活動地點',escapeHTML(venue)+(online ? ` · <a class="text-link" href="${online}" target="_blank" rel="noopener noreferrer">線上連結</a>`:'')],
    ['報名期間',dateText(e.registration_start)+' ～ '+dateText(e.registration_end)],
    ['報名資格',e.members_only?'僅限 '+escapeHTML(e.organization_name)+' 的成員與負責人':'不限組織身分'],
    ['報名方式',text(e.registration_type)],['報名人數',e.registration_type==='Internal'?`${Number(e.confirmed_count)} / ${Number(e.capacity)} 人`:'由外部主辦單位統計']];
  const manage=manageControls(e);
  const saved=(e.status==='Published'||e.is_favorite)&&!state.user?.is_admin?bookmark(e):'';
  main.innerHTML=`<a class="text-link" href="#explore">← 返回活動探索</a><div class="detail-layout"><article class="detail">
  <div class="pills"><span class="status ${statusClass(label)}">${escapeHTML(label)}</span><span class="tag">${(e.categories||[]).map(c=>escapeHTML(c.category_name)).join(' / ')||'活動'}</span>
  ${e.members_only?'<span class="tag line">僅限主辦組織成員</span>':''}</div>
  <h1>${escapeHTML(e.title)}</h1>
  <div class="host-line"><span class="avatar large" aria-hidden="true">${initial(host)}</span><div><b>${escapeHTML(host)}</b><small>${e.organization_name?'組織主辦':'個人主辦'}</small></div></div>
  <dl class="facts">${facts.map(([k,v])=>`<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl>
  <h2>活動介紹</h2><p class="description">${escapeHTML(e.description)}</p>
  ${manage?`<section class="manage-box"><p class="eyebrow">主辦與管理</p><div class="actions">${manage}</div></section>`:''}</article>
  <aside class="ticket-card" aria-label="報名">
    <div class="ticket-card-top">${dateBlock(e.start_time,true)}<small>${dateText(e.start_time).slice(11)} 開始</small></div>
    <div class="ticket-card-body">${seats(e)}<div class="stack-actions">${enrollControls(e)}${saved}</div>
    <div class="sync"><small id="sync-status" aria-live="polite">名額每 8 秒更新</small>${btn('sync-detail','立即更新','','quiet-btn')}</div></div>
  </aside></div>`;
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
  const tabs={registrations:'報名紀錄',favorites:'收藏活動',managed:'我主辦的活動'};
  main.innerHTML=`<div class="header-line"><div><span class="eyebrow">MY EVENTS</span><h1 class="page-title">我的活動</h1></div>
  <div class="actions"><a class="btn" href="#organizations">組織</a><a class="btn primary" href="#new">${icon('plus')}建立活動</a></div></div>
  <div class="tabs" role="group" aria-label="我的活動分類">${Object.entries(tabs).map(([id,t])=>btn('mine-tab',escapeHTML(t)+` <span class="count">${d[id].length}</span>`,`data-id="${id}" aria-pressed="${state.mineTab===id}"`,'tab '+(state.mineTab===id?'on':''))).join('')}</div>
  ${cards(d[state.mineTab],`目前沒有${tabs[state.mineTab]}。`,null,state.mineTab==='registrations')}`;
}
function organizationRecords(d){
  const me=state.user.user_id;
  const managed=new Set(state.user.organizations.filter(o=>o.member_role==='Manager').map(o=>o.organization_id));
  const records=[];
  for(const r of d.creation)records.push({kind:'creation',org:r.organization_name,applicant:r.applicant_name,own:r.user_id===me,
    detail:[orgTypes[r.organization_type]||r.organization_type,r.applicant_position&&('申請人職務：'+r.applicant_position),r.qualification],
    status:r.status,note:r.review_note,at:r.created_at,path:'creation/'+numericId(r.application_id)});
  for(const r of d.membership){
    const kind=r.application_type==='Promotion'?'promotion':'join';
    records.push({kind,org:r.organization_name,applicant:r.applicant_name,own:r.user_id===me,
      detail:[kind==='join'?'申請成為'+(r.target_role==='Manager'?'負責人':'成員'):'',r.qualification],status:r.status,note:r.review_note,at:r.created_at,
      path:'membership/'+numericId(r.application_id),reviewable:r.status==='Pending'&&r.user_id!==me&&managed.has(r.organization_id)});
  }
  for(const r of d.closures)records.push({kind:'closure',org:r.organization_name,applicant:r.applicant_name,own:r.user_id===me,
    detail:[r.reason],status:r.status,note:r.review_note,at:r.created_at,closure:numericId(r.request_id)});
  for(const r of d.legacy)records.push({kind:'legacy',org:r.organization_name,applicant:state.user.user_name,own:true,
    detail:[r.reason],status:r.status,note:r.review_note,at:r.created_at});
  return records.sort((a,b)=>(b.reviewable===true)-(a.reviewable===true)||(b.status==='Pending')-(a.status==='Pending')||String(b.at).localeCompare(String(a.at)));
}
function recordControls(r){
  if(r.reviewable)return btn('app-review','審核',`data-path="${r.path}" data-name="${escapeHTML(r.applicant)}" data-kind="${r.kind}"`,'primary');
  if(r.status==='Pending'&&r.own&&r.path)return btn('app-withdraw','撤回',`data-path="${r.path}"`);
  if(r.status==='Pending'&&r.own&&r.closure)return btn('closure-withdraw','撤回',`data-id="${r.closure}"`);
  return '—';
}
function organizationPage(d){
  const user=state.user, me=user.user_id;
  const promoting=new Set(d.membership.filter(a=>a.user_id===me&&a.status==='Pending'&&a.application_type==='Promotion').map(a=>a.organization_id));
  const closing=new Set(d.closures.filter(r=>r.status==='Pending').map(r=>r.organization_id));
  const mine=user.organizations.map(o=>{
    const id=numericId(o.organization_id), manager=o.member_role==='Manager', name=escapeHTML(o.organization_name);
    const acts=[];
    if(!manager&&o.status==='Approved')acts.push(promoting.has(o.organization_id)?'<span class="muted">升任申請審核中</span>':btn('apply-promotion','申請升任負責人',`data-id="${id}" data-name="${name}"`));
    const lastManager=manager&&Number(o.manager_count)<=1;
    if(manager&&!lastManager)acts.push(btn('membership','辭任負責人',`data-id="${id}" data-membership="resign"`));
    if(manager&&o.status==='Approved'&&!closing.has(o.organization_id))acts.push(btn('apply-closure','申請關閉組織',`data-id="${id}" data-name="${name}"`));
    if(!lastManager)acts.push(btn('membership','退出組織',`data-id="${id}" data-membership="leave"`,'danger'));
    return `<article class="org-row"><span class="avatar large" aria-hidden="true">${initial(o.organization_name)}</span>
      <div class="org-row-main"><h3>${name}</h3><p class="muted">${manager?'<b class="role-tag">負責人</b>':'成員'} · ${text(o.status)}</p>
      ${lastManager?'<p class="muted small">你是唯一的負責人，所以不能辭任或退出。想交棒的話，先核准一位成員升任負責人；不再經營的話，可以申請關閉組織（由平台管理員審核）。</p>':''}</div>
      <div class="actions">${acts.join('')}</div></article>`;
  });
  const records=organizationRecords(d);
  const f=state.orgFilter;
  const toReview=records.filter(r=>r.reviewable).length;
  const shown=records.filter(r=>(!f.kind||(f.kind==='review'?r.reviewable:r.kind===f.kind))&&(!f.status||r.status===f.status));
  const kinds=[['','全部'],...(toReview?[['review',`待我審核 ${toReview}`]]:[]),...Object.entries(applicationKinds)];
  main.innerHTML=`<div class="header-line"><div><span class="eyebrow">ORGANIZATIONS</span><h1 class="page-title">組織</h1></div>
    <div class="actions">${btn('apply-join','申請加入組織','','primary')}${btn('apply-create','申請成立組織')}</div></div>
    <section class="block"><h2>我的組織</h2>${mine.length?`<div class="org-list">${mine.join('')}</div>`:empty('你目前沒有加入任何組織。可以用上方按鈕申請加入既有組織，或申請成立新組織。')}
    <p class="muted small">只有組織負責人可以用組織名義發起活動、審核加入與升任申請。成員可以參加組織限定活動。</p></section>
    <section class="block"><div class="header-line"><h2>申請紀錄</h2>
      <label>狀態<select name="org-status-filter">${options([{k:'',v:'全部狀態'},...['Pending','Approved','Rejected','Withdrawn'].map(k=>({k,v:words[k]}))],'k','v',f.status)}</select></label></div>
      <div class="tabs small" role="group" aria-label="申請類型">${kinds.map(([k,t])=>btn('org-filter',escapeHTML(t),`data-id="${k}" aria-pressed="${f.kind===k}"`,'tab '+(f.kind===k?'on':''))).join('')}</div>
      ${table(['類型','組織','申請人','內容','送出時間','狀態','審核說明','操作'],shown.map(r=>[
        `<span class="tag">${applicationKinds[r.kind]}</span>`,escapeHTML(r.org),r.own?'本人':escapeHTML(r.applicant),
        r.detail.filter(Boolean).map(escapeHTML).join('<br>')||'—',dateText(r.at),`<span class="status ${r.status==='Pending'?'open':r.status==='Approved'?'joined':'off'}">${text(r.status)}</span>`,
        escapeHTML(r.note||'—'),recordControls(r)]))}
    </section>`;
}
function eventEditor(e){
  const user=state.user;
  const activeCategories=state.meta.categories.filter(c=>c.is_active).sort((a,b)=>(a.category_name==='其他')-(b.category_name==='其他'));
  const orgs=user.organizations.filter(o=>o.member_role==='Manager'&&o.status==='Approved');
  const memberOnly=user.organizations.filter(o=>o.member_role!=='Manager');
  if(e?.organization_id && !orgs.some(o=>o.organization_id===e.organization_id))
    orgs.push({organization_id:e.organization_id,organization_name:e.organization_name});
  const field=(name,label,type='text',other='')=>`<label>${label}<input name="${name}" type="${type}" value="${escapeHTML(e?.[name])}" ${other}></label>`;
  const when=(name,label)=>{const v=String(e?.[name]||'');return `<fieldset class="datetime"><legend>${label}</legend>
    <label><span class="sr-only">${label}日期</span><input type="date" name="${name}__date" value="${escapeHTML(v.slice(0,10))}" required></label>
    <label><span class="sr-only">${label}時間</span><input type="time" name="${name}__time" value="${escapeHTML(v.slice(11,16))}" step="60" required></label></fieldset>`;};
  const current=e?.event_id;
  main.innerHTML=`<div class="wide-form"><a class="text-link" href="#${current?'event/'+numericId(current):'mine'}">${current?'← 返回活動':'← 返回我的活動'}</a>
  <div class="section-head"><h1 class="page-title">${current?'編輯活動':'建立活動'}</h1></div>
  <form id="event-form" class="form-grid" data-id="${current||''}">
  <div class="full">${field('title','活動名稱','text','required maxlength="150"')}</div>
  <label class="full">活動介紹<textarea name="description" required>${escapeHTML(e?.description)}</textarea></label>
  <label>主辦身分 <small class="hint">只有組織負責人可以用組織名義發起活動</small><select name="organization_id" ${current?'disabled':''}><option value="">以個人名義發起</option>${options(orgs,'organization_id','organization_name',e?.organization_id)}</select>
    ${memberOnly.length&&!current?`<small>你在 ${memberOnly.map(o=>escapeHTML(o.organization_name)).join('、')} 是成員；升任負責人後才能以組織名義發起。</small>`:''}</label>
  ${current?`<input type="hidden" name="organization_id" value="${numericId(e.organization_id)||''}">`:''}
  <label>發布狀態<select name="status">${options([{k:'Draft',v:'儲存草稿'},{k:'Published',v:'發布活動'}],'k','v',e?.status||'Draft')}</select></label>
  <div class="full" data-personal>${field('host_alias','個人主辦暱稱（選填）','text','maxlength="50" placeholder="留空使用帳號名稱"')}</div>
  <fieldset class="full"><legend>活動分類（可複選）</legend><div class="checks">${activeCategories.map(c=>`<label><input type="checkbox" name="category_ids" value="${numericId(c.category_id)}" ${e?.categories?.some(x=>x.category_id===c.category_id)?'checked':''}>${escapeHTML(c.category_name)}</label>`).join('')}</div></fieldset>
  ${when('start_time','活動開始（臺北時間）')}${when('end_time','活動結束')}
  <label>地點類型<select name="location_type">${options([{k:'Physical',v:'實體場地'},{k:'Online',v:'線上活動'}],'k','v',e?.location_type||'Physical')}</select></label>
  <div data-when="Physical">${field('venue_name','場地名稱','text','maxlength="150" placeholder="例如：第一學生活動中心、校外展演空間"')}</div>
  <div data-when="Physical" class="full">${field('address','地址／集合地點（選填）','text','maxlength="300" data-optional placeholder="縣市、路名、樓層或集合位置，不限臺大校內"')}</div>
  <div data-when="Online">${field('online_url','線上活動網址','url','maxlength="500"')}</div>
  <label>報名方式<select name="registration_type">${options([{k:'Internal',v:'站內報名'},{k:'External',v:'外部報名'}],'k','v',e?.registration_type||'Internal')}</select></label>
  <div data-when="Internal">${field('capacity','人數上限','number','min="1" step="1"')}</div>
  <div data-when="External">${field('registration_url','外部報名網址','url','maxlength="500"')}</div>
  <label class="full">報名資格<select name="members_only"><option value="false">不限組織身分</option><option value="true" ${e?.members_only?'selected':''}>僅限主辦組織的成員與負責人</option></select>
    <small>須以你擔任負責人的組織名義舉辦，並使用站內報名。建立者本人不可報名。</small></label>
  ${when('registration_start','報名開始')}${when('registration_end','報名截止')}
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
  const org=[...form.querySelectorAll('[name=organization_id]')].map(x=>x.value).find(Boolean);
  const audience=form.elements.members_only;
  audience.disabled=!org||form.elements.registration_type.value!=='Internal';
  if(audience.disabled)audience.value='false';
  const personalOnly=form.querySelector('[data-personal]');
  if(personalOnly){personalOnly.hidden=!!org;personalOnly.querySelector('input').disabled=!!org;}
}
function table(headers,rows){return rows.length?`<div class="table-scroll"><table><thead><tr>${headers.map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(x=>`<td>${x}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:empty('目前沒有資料。');}
const adminTabs={inbox:'待審核',organizations:'組織',accounts:'帳號',events:'活動',categories:'分類',analytics:'數據分析'};
const adminLists={inbox:'/admin/applications',organizations:'/admin/organizations',accounts:'/admin/accounts',events:'/admin/events'};
const queryString=obj=>new URLSearchParams(Object.entries(obj).filter(([,v])=>v!==''&&v!==null&&v!==undefined));
async function loadAdmin(full=true){
  if(full||!state.admin)state.admin=await api('/admin');
  const path=adminLists[state.adminTab];
  state.adminError='';state.adminList=null;
  if(path){
    try{state.adminList=await api(path+'?'+queryString(state.adminQuery[state.adminTab]));}
    catch(e){state.adminError=e.message||'讀取失敗';}
  }
}
function adminPager(list){
  const max=Math.max(1,Math.ceil(list.total/list.page_size));
  return `<div class="pager"><span class="muted">共 ${Number(list.total).toLocaleString()} 筆</span>${max<2?'':`${btn('admin-page','← 上一頁',`data-page="${list.page-1}" ${list.page<=1?'disabled':''}`)}<span>第 ${list.page} / ${max} 頁</span>${btn('admin-page','下一頁 →',`data-page="${list.page+1}" ${list.page>=max?'disabled':''}`)}`}</div>`;
}
function adminFilter(fields){
  const q=state.adminQuery[state.adminTab];
  return `<form id="admin-filter-form" class="filter-bar" role="search">
    <label class="grow">搜尋<input name="q" maxlength="150" value="${escapeHTML(q.q)}" placeholder="${fields.placeholder}"></label>
    ${fields.selects.map(([name,label,opts])=>`<label>${label}<select name="${name}">${options(opts,'k','v',q[name])}</select></label>`).join('')}
    <button class="btn primary" type="submit">套用</button></form>`;
}
const statusOptions=(keys,all='全部')=>[{k:'',v:all},...keys.map(k=>({k,v:words[k]}))];
function accountActions(user){
  if(user.user_id===state.user.user_id)return '<span class="muted">目前登入帳號</span>';
  const id='data-id="'+numericId(user.user_id)+'"';
  const buttons=[btn('account-activity','活動紀錄',`data-email="${escapeHTML(user.email)}"`)];
  buttons.push(user.account_status==='Active'?btn('account-status','停權',id+' data-status="Suspended"'):btn('account-status','恢復',id+' data-status="Active"','primary'));
  buttons.push(btn('delete-account','刪除',id+' data-email="'+escapeHTML(user.email)+'"','danger'));
  return `<div class="actions compact">${buttons.join('')}</div>`;
}
function adminContent(d, list) {
  const a=d.analytics;
  if(adminLists[state.adminTab]&&!list)return `<section class="block"><p class="form-error" role="alert">這個分頁讀取失敗：${escapeHTML(state.adminError)}</p>
    <p class="muted">若剛更新過程式，請在終端機按 Ctrl+C 後重新執行 python3 server.py，再重新整理頁面。</p>${btn('admin-tab','重新載入',`data-id="${state.adminTab}"`)}</section>`;
  if(state.adminTab==='inbox'){
    return `<section class="block">${adminFilter({placeholder:'組織名稱、申請人姓名或信箱',selects:[
      ['kind','類型',[{k:'',v:'全部類型'},{k:'creation',v:'成立組織'},{k:'closure',v:'關閉組織'},{k:'legacy',v:'舊版代表申請'}]],
      ['status','狀態',statusOptions(['Pending','Approved','Rejected','Withdrawn'],'全部狀態')]]})}
      <p class="muted small">加入與升任申請由各組織的負責人審核；平台管理員只審核組織的成立與關閉。</p>
      ${table(['類型','組織','申請人','內容','送出時間','狀態','操作'],list.applications.map(r=>[
        `<span class="tag">${applicationKinds[r.kind]}</span>`,escapeHTML(r.organization_name),
        `${escapeHTML(r.applicant_name)}<br><small class="muted">${escapeHTML(r.applicant_email)}</small>`,
        [r.organization_type&&orgTypes[r.organization_type],r.summary,r.applicant_position&&'申請人職務：'+r.applicant_position,r.qualification&&'資格：'+r.qualification,
         r.contact_email&&'聯絡：'+r.contact_email,r.verification_note&&'佐證：'+r.verification_note].filter(Boolean).map(escapeHTML).join('<br>'),
        dateText(r.created_at),`<span class="status ${r.status==='Pending'?'open':r.status==='Approved'?'joined':'off'}">${text(r.status)}</span>${r.review_note?`<br><small class="muted">${escapeHTML(r.review_note)}</small>`:''}`,
        r.status==='Pending'?btn('admin-review','審核',`data-kind="${r.kind}" data-id="${numericId(r.id)}" data-name="${escapeHTML(r.organization_name)}"`,'primary'):'—']))}
      ${adminPager(list)}</section>`;
  }
  if(state.adminTab==='organizations'){
    return `<section class="block"><div class="header-line"><h2>組織管理</h2>${btn('org-edit','新增組織','','primary')}</div>
      ${adminFilter({placeholder:'組織名稱',selects:[['status','狀態',statusOptions(['Pending','Approved','Suspended','Closing','Closed'],'全部狀態')]]})}
      ${table(['組織','狀態','負責人','成員','活動','操作'],list.organizations.map(o=>[
        `<b>${escapeHTML(o.organization_name)}</b><br><small class="muted">${escapeHTML(orgTypes[o.organization_type]||'')}</small>`,text(o.status),
        o.manager_count?`${escapeHTML(o.manager_names)}${o.manager_count>3?` 等 ${Number(o.manager_count)} 人`:''}`:'<span class="form-error">尚無負責人</span>',
        Number(o.member_count).toLocaleString(),Number(o.event_count).toLocaleString(),
        `<div class="actions compact">${orgStatusButton(o)}${btn('org-members','成員與負責人',`data-id="${numericId(o.organization_id)}" data-name="${escapeHTML(o.organization_name)}"`)}${['Closing','Closed'].includes(o.status)?'':btn('org-edit','編輯資料',`data-id="${numericId(o.organization_id)}"`)}</div>`]))}
      ${adminPager(list)}</section>`;
  }
  if(state.adminTab==='accounts'){
    return `<section class="block">${adminFilter({placeholder:'姓名或電子郵件',selects:[['status','狀態',statusOptions(['Active','Suspended'],'全部狀態')]]})}
      <p class="muted small">停權後無法登入，報名與組織紀錄都會保留，可隨時恢復；組織唯一的負責人不能被停權，需先指派其他負責人。刪除會移除姓名、登入資料與收藏，報名紀錄仍保留以維持資料一致。</p>
      ${table(['使用者','電子郵件','狀態','所屬組織','建立時間','操作'],list.accounts.map(u=>[
        `${escapeHTML(u.user_name)}${u.is_admin?' <span class="tag">平台管理員</span>':''}`,escapeHTML(u.email),text(u.account_status),
        Number(u.organization_count),dateText(u.created_at).slice(0,10),accountActions(u)]))}
      ${adminPager(list)}</section>`;
  }
  if(state.adminTab==='events'){
    return `<section class="block">${adminFilter({placeholder:'活動名稱或主辦者',selects:[['status','狀態',statusOptions(['Published','Draft','Cancelled','Removed'],'全部狀態')]]})}
      ${table(['活動','主辦','開始時間','報名','狀態','操作'],list.events.map(e=>[
        `<a class="text-link" href="#event/${numericId(e.event_id)}">${escapeHTML(e.title)}</a>`,escapeHTML(e.host_name),dateText(e.start_time),
        e.registration_type==='Internal'?`${Number(e.confirmed_count)} / ${Number(e.capacity)}`:'外部報名',text(e.status),
        e.status!=='Removed'?btn('event-status','下架',`data-id="${numericId(e.event_id)}" data-status="Removed"`,'danger'):'—']))}
      ${adminPager(list)}</section>`;
  }
  if(state.adminTab==='categories')return `<section class="block"><div class="header-line"><h2>活動分類</h2>${btn('category-edit','新增分類','','primary')}</div>
    ${table(['分類名稱','狀態','管理'],d.categories.map(c=>[escapeHTML(c.category_name),c.is_active?'啟用':'停用',btn('category-edit','編輯',`data-id="${numericId(c.category_id)}"`)]))}</section>`;
  const groups=[
    ['分類參與情形',['活動類別','活動','有效報名','收藏','近期瀏覽'],a.category_stats.map(x=>[escapeHTML(x.category_name),Number(x.event_count),Number(x.confirmed_count),Number(x.favorite_count),x.view_count===null?'暫無統計':Number(x.view_count)])],
    ['近期熱門搜尋',['關鍵字','搜尋次數'],a.search_terms.map(x=>[escapeHTML(x.term),Number(x.count)])],
    ['組織成效',['組織','活動','有效報名'],a.organization_stats.map(x=>[escapeHTML(x.organization_name),Number(x.event_count),Number(x.confirmed_count)])],
    ['活動名額使用情形',['活動名稱','人數上限','有效報名','名額使用率'],a.capacity_stats.map(x=>[`<a class="text-link" href="#event/${numericId(x.event_id)}">${escapeHTML(x.title)}</a>`,Number(x.capacity),Number(x.confirmed_count),x.capacity?Math.round(x.confirmed_count/x.capacity*100)+'%':'—'])],
    ['內部活動取消比例（目前狀態）',['活動','曾報名人數','有效','已取消','取消比例'],a.cancellation_stats.map(x=>[escapeHTML(x.title),Number(x.total),Number(x.confirmed),Number(x.cancelled),(x.cancelled_rate*100).toFixed(1)+'%'])],
    ['每月報名分布（最後一次報名月份）',['月份','報名人次','目前有效','目前取消'],a.monthly_stats.map(x=>[escapeHTML(x.month),Number(x.total),Number(x.confirmed),Number(x.cancelled)])],
    ['使用者參與紀錄',['使用者','信箱','有效報名','收藏'],a.activity_summary.map(x=>[escapeHTML(x.user_name),escapeHTML(x.email),Number(x.registration_count),Number(x.favorite_count)])]];
  return (d.analytics_available?'':'<p role="status" class="form-error">行為統計暫時無法使用；帳號管理與交易報表仍可操作。</p>')+
    `<p class="muted small">點標題展開或收合各項分析。</p><div class="reports">`+groups.map(([title,fields,rows],i)=>`<details class="report" ${i===0?'open':''}><summary><span>${title}</span><small>${rows.length} 筆</small></summary>${table(fields,rows)}</details>`).join('')+'</div>';
}
function orgStatusButton(o){
  const next={Pending:['Approved','核准','primary'],Approved:['Suspended','停權','danger'],Suspended:['Approved','恢復','']}[o.status];
  return next?btn('org-status',next[1],`data-id="${numericId(o.organization_id)}" data-status="${next[0]}" data-label="${next[1]}"`,next[2]):'';
}
function adminView(d, list){
  const pending=Object.values(d.pending||{}).reduce((s,n)=>s+Number(n),0), totals=d.totals||{};
  main.innerHTML=`<div class="header-line"><div><span class="eyebrow">ADMINISTRATION</span><h1 class="page-title">平台管理後台</h1></div>
    <dl class="kpis"><div><dt>待審核</dt><dd>${pending}</dd></div><div><dt>帳號</dt><dd>${Number(totals.accounts||0).toLocaleString()}</dd></div>
    <div><dt>組織</dt><dd>${Number(totals.organizations||0).toLocaleString()}</dd></div><div><dt>活動</dt><dd>${Number(totals.events||0).toLocaleString()}</dd></div></dl></div>
  <div class="tabs" role="group" aria-label="管理項目">${Object.entries(adminTabs).map(([id,t])=>btn('admin-tab',t+(id==='inbox'&&pending?` <span class="count hot">${pending}</span>`:''),`data-id="${id}" aria-pressed="${id===state.adminTab}"`,'tab '+(id===state.adminTab?'on':''))).join('')}</div>
  ${adminContent(d, list)}`;
}
async function openMembers(id, name, q='', page=1){
  const data=await api(`/admin/organizations/${numericId(id)}/members?`+queryString({q,page,page_size:10}));
  const max=Math.max(1,Math.ceil(data.total/data.page_size));
  const managers=Number(state.adminList?.organizations?.find(o=>o.organization_id===numericId(id))?.manager_count??2);
  popup(`<span class="eyebrow">成員與負責人</span><h2 id="modal-title">${escapeHTML(name)}</h2>
    <form id="org-members-form" class="filter-bar" data-id="${numericId(id)}" data-name="${escapeHTML(name)}"><label class="grow">搜尋成員<input name="q" value="${escapeHTML(q)}" placeholder="姓名或電子郵件"></label><button class="btn">搜尋</button></form>
    ${table(['使用者','角色','加入時間','操作'],data.members.map(m=>{
      const attrs=`data-org="${numericId(id)}" data-name="${escapeHTML(name)}" data-email="${escapeHTML(m.email)}" data-last="${m.member_role==='Manager'&&managers<=1?1:0}"`;
      return [`${escapeHTML(m.user_name)}<br><small class="muted">${escapeHTML(m.email)}</small>`,text(m.member_role),dateText(m.joined_at).slice(0,10),
        `<div class="actions compact">${m.member_role==='Manager'?btn('member-role','改為成員',attrs+' data-role="Member"'):btn('member-role','設為負責人',attrs+' data-role="Manager"')}${btn('member-role','移除',attrs+' data-role="Remove"','danger')}</div>`];}))}
    <div class="pager"><span class="muted">共 ${data.total} 人</span>${max<2?'':`${btn('members-page','← 上一頁',`data-id="${numericId(id)}" data-name="${escapeHTML(name)}" data-q="${escapeHTML(q)}" data-page="${data.page-1}" ${data.page<=1?'disabled':''}`)}<span>${data.page} / ${max}</span>${btn('members-page','下一頁 →',`data-id="${numericId(id)}" data-name="${escapeHTML(name)}" data-q="${escapeHTML(q)}" data-page="${data.page+1}" ${data.page>=max?'disabled':''}`)}`}</div>
    <form id="member-form" class="filter-bar" data-id="${numericId(id)}" data-name="${escapeHTML(name)}"><label class="grow">以電子郵件加入成員<input name="email" type="email" required placeholder="someone@ntu.example"></label>
      <label>角色<select name="member_role"><option value="Member">成員</option><option value="Manager">負責人</option></select></label><button class="btn primary">加入</button></form>`);
  dialog.classList.add('wide-dialog');
}
function adminDialog(action, dataset){
  const id=numericId(dataset.id);
  if(action==='category-edit'){
    const c=state.admin.categories.find(x=>x.category_id===id);
    popup(`<h2 id="modal-title">${id?'編輯':'新增'}分類</h2><form id="category-form" class="stack" data-id="${id}">
      <label>分類名稱<input name="category_name" value="${escapeHTML(c?.category_name)}" maxlength="50" required></label>
      <label>分類狀態<select name="is_active"><option value="1">啟用</option><option value="0" ${c&&!c.is_active?'selected':''}>停用</option></select></label>
      <button class="btn primary">儲存分類</button></form>`);
  }else if(action==='org-edit'){
    const o=state.adminList?.organizations?.find(x=>x.organization_id===id);
    const locked=o&&['Closing','Closed'].includes(o.status);
    popup(`<h2 id="modal-title">${id?'編輯':'新增'}組織</h2><form id="org-form" class="stack" data-id="${id}">
      <label>組織名稱<input name="organization_name" value="${escapeHTML(o?.organization_name)}" maxlength="100" required></label>
      <label>組織簡介<textarea name="description">${escapeHTML(o?.description)}</textarea></label>
      <input type="hidden" name="status" value="${escapeHTML(o?.status||'Approved')}">
      ${locked?`<p class="muted">此組織${text(o.status)}，請透過「待審核」中的關閉申請處理。</p>`:
      `<p class="muted small">${id?'組織狀態請用列表上的「核准／停權／恢復」按鈕調整。':'平台直接新增的組織會是「已核准」，之後到「成員與負責人」指派負責人。'}</p>`}
      <button class="btn primary" ${locked?'disabled':''}>儲存組織</button></form>`);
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
      main.innerHTML=`<div class="block"><h1>登入以繼續</h1>${btn('login','登入','','primary')}</div>`;return;
    }
    if(['mine','new','organizations'].includes(page) && state.user.is_admin){
      main.innerHTML=`<div class="block"><h1 class="page-title">此功能屬於一般使用者</h1><p>平台管理員負責審核與維運，不提供報名、收藏、發起活動或組織申請。</p><a class="btn primary" href="#admin">前往管理後台</a></div>`;return;
    }
    if(page==='explore'||page==='ranking') await explore(page==='ranking');
    else if(page==='event'||page==='edit'){
      if(!numericId(id))throw new Error('活動編號無效。');
      const [data,me]=await Promise.all([api('/events/'+numericId(id)),page==='edit'?api('/me'):null]);
      if(valid()){
        if(me)state.user=me.user;
        if(page==='event')detail(data.event);
        else if(data.event.can_manage&&['Draft','Published'].includes(data.event.status))eventEditor(data.event);
        else throw new Error('無法編輯此活動。');
      }
    }
    else if(page==='new'){const [me,meta]=await Promise.all([api('/me'),api('/meta')]);if(valid()){state.user=me.user;state.meta=meta;eventEditor(null);}}
    else if(page==='organizations'){const [d,legacy,me,meta,closures]=await Promise.all([api('/organization-applications'),api('/organization-requests'),api('/me'),api('/meta'),api('/organization-closures')]);if(valid()){state.user=me.user;state.meta=meta;nav();organizationPage({...d,legacy:legacy.requests,closures:closures.requests});}}
    else if(page==='mine'){const d=await api('/mine');if(valid())personal(d);}
    else if(page==='admin'){
      if(!state.user.is_admin)throw new Error('此頁面限平台管理員使用。');
      await loadAdmin(true);if(valid())adminView(state.admin,state.adminList);
    }else location.hash='explore';
  }catch(e){if(valid())main.innerHTML=`<div class="block"><p class="form-error" role="alert">${escapeHTML(e.message||'讀取失敗')}</p>${page==='admin'?'<p class="muted">若剛更新過程式，請在終端機按 Ctrl+C 後重新執行 python3 server.py，再重新整理頁面。</p>':''}${btn('retry','重新載入')}</div>`;}
}
async function rerenderAdmin(full=false){await loadAdmin(full);if(route()[0]==='admin')adminView(state.admin,state.adminList);}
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
const reviewForm=(id, attrs, approveLabel, noteRequired=true)=>`<form id="${id}" class="stack" ${attrs}>
  <label>審核結果<select name="status"><option value="Approved">${approveLabel}</option><option value="Rejected">退回</option></select></label>
  <label>審核說明${noteRequired?'（退回時必填）':''}<textarea name="review_note" maxlength="2000"></textarea></label>
  <button class="btn primary">送出審核結果</button></form>`;
function joinOptions(orgs, keyword){
  const k=keyword.trim().toLocaleLowerCase();
  const shown=orgs.filter(o=>!k||o.organization_name.toLocaleLowerCase().includes(k));
  return shown.length?shown.map(o=>`<option value="${numericId(o.organization_id)}">${escapeHTML(o.organization_name)}</option>`).join('')
    :'<option value="" disabled>沒有符合的組織</option>';
}
function joinableOrganizations(){
  const mine=new Set(state.user.organizations.map(o=>o.organization_id));
  return state.meta.organizations.filter(o=>o.status==='Approved'&&!mine.has(o.organization_id));
}
async function openAttendees(id){
  const version=revision;
  const {attendees}=await api('/events/'+numericId(id)+'/attendees');
  if(version!==revision)return;
  const manage=numericId(state.event?.event_id)===numericId(id)&&state.event.can_manage&&state.event.end_time>taipeiNow();
  const confirmed=attendees.filter(r=>r.status==='Confirmed').length;
  popup(`<h2 id="modal-title">活動報名名單</h2><p class="muted">有效報名 ${confirmed} 人${manage?' · 主辦者可以移除報名者，名額會立即釋出':''}</p>
    ${table(['使用者','電子郵件','報名狀態','報名時間','取消時間',...(manage?['操作']:[])],attendees.map(r=>
    [escapeHTML(r.user_name),escapeHTML(r.email),text(r.status),dateText(r.registered_at),dateText(r.cancelled_at)||'—',
     ...(manage?[r.status==='Confirmed'?btn('remove-attendee','移除',`data-id="${numericId(id)}" data-user="${numericId(r.user_id)}" data-name="${escapeHTML(r.user_name)}"`,'danger'):'—']:[])]))}`);
  dialog.classList.add('wide-dialog');
}
async function clicked(b) {
  const {action,id,status}=b.dataset;
  switch(action){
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
    case 'go':dialog.close();location.hash=b.dataset.href;break;
    case 'change-password':popup(`<h2 id="modal-title">修改密碼</h2><form class="stack" id="password-form">
      <label>目前密碼<input type="password" name="current_password" required autocomplete="current-password"></label>
      <label>新密碼（至少 8 個字元）<input type="password" name="new_password" minlength="8" maxlength="512" required autocomplete="new-password"></label>
      <button class="btn primary" type="submit">更新密碼</button></form>`);break;
    case 'sync-detail':await syncDetail(true);break;
    case 'attendees':await openAttendees(id);break;
    case 'remove-attendee':{
      if(!window.confirm(`確定將 ${b.dataset.name} 移出報名名單？名額會釋出，紀錄會保留為「已取消」。`))return;
      const {event}=await api(`/events/${numericId(id)}/attendees/${numericId(b.dataset.user)}/remove`,'POST',{});
      if(route()[0]==='event'&&numericId(route()[1])===numericId(id))detail(event);
      await openAttendees(id);notice('已移除報名者');break;
    }
    case 'edit-name':popup(`<h2 id="modal-title">修改名稱</h2><form class="stack" id="name-form">
      <label>顯示名稱<input name="user_name" maxlength="50" required value="${escapeHTML(state.user.user_name)}"></label>
      <button class="btn primary" type="submit">儲存名稱</button></form>`);break;
    case 'logout':await api('/logout','POST',{});state.user=null;state.admin=null;state.adminList=null;dialog.close();location.hash='explore';await refresh();notice('已登出');break;
    case 'dismiss':dialog.close();break;
    case 'filters':state.showFilters=!state.showFilters;$('#filters').hidden=!state.showFilters;b.setAttribute('aria-expanded',String(state.showFilters));break;
    case 'reset-filters':Object.assign(state.filters,{q:'',category_id:'',date:'',location_type:'',page:1});await refresh();break;
    case 'category':state.filters.category_id=id;state.filters.page=1;await refresh();break;
    case 'page':if(route()[0]==='ranking')rankingPage=Number(b.dataset.page);else state.filters.page=Number(b.dataset.page);await refresh();main.querySelector('.result-count')?.scrollIntoView({block:'start'});break;
    case 'ranking-sort':rankingSort=id;rankingPage=1;await refresh();break;
    case 'mine-tab':state.mineTab=id;await refresh();break;
    // Organizations (regular users)
    case 'apply-create':popup(`<span class="eyebrow">組織</span><h2 id="modal-title">申請成立組織</h2><form id="application-create-form" class="stack">
      <label>組織名稱<input name="organization_name" required maxlength="100"></label>
      <label>類型<select name="organization_type">${options(Object.entries(orgTypes).map(([k,v])=>({k,v})),'k','v','Club')}</select></label>
      <label>組織介紹<textarea name="description" required maxlength="12000"></textarea></label>
      <label>申請人職務<input name="applicant_position" required maxlength="100" placeholder="例如：社長、會長"></label>
      <label>資格說明<textarea name="qualification" required maxlength="2000"></textarea></label>
      <label>聯絡信箱<input name="contact_email" type="email" required maxlength="255" value="${escapeHTML(state.user.email)}"></label>
      <label>驗證網址或佐證說明<textarea name="verification_note" required maxlength="2000"></textarea></label>
      <p class="muted small">由平台管理員審核；核准後你會成為這個組織的負責人。</p>
      <button class="btn primary">送出成立申請</button></form>`);break;
    case 'apply-join':{
      const orgs=joinableOrganizations();
      popup(`<span class="eyebrow">組織</span><h2 id="modal-title">申請加入組織</h2>${orgs.length?`<form id="application-join-form" class="stack">
        <label>搜尋組織<input id="join-search" autocomplete="off" placeholder="輸入關鍵字篩選，例如：桌球"></label>
        <label>選擇組織<select name="organization_id" id="join-select" size="${Math.min(6,Math.max(2,orgs.length))}" required>${joinOptions(orgs,'')}</select></label>
        <label>給負責人的話（選填）<textarea name="qualification" maxlength="2000" placeholder="例如：系級、想參加的活動"></textarea></label>
        <p class="muted small">清單只列出已核准、你還沒加入的組織。由該組織的負責人審核；核准後你會成為成員，可參加組織限定活動。之後可在「我的組織」申請升任負責人。</p>
        <button class="btn primary">送出加入申請</button></form>`:'<p>目前沒有其他可以加入的組織。你已加入所有已核准的組織，或其他組織還在審核中。</p>'}`);
      $('#join-search')?.focus();break;
    }
    case 'apply-promotion':popup(`<span class="eyebrow">${escapeHTML(b.dataset.name)}</span><h2 id="modal-title">申請升任負責人</h2>
      <form id="application-promotion-form" class="stack" data-id="${numericId(id)}">
      <label>資格說明（必填）<textarea name="qualification" required maxlength="2000" placeholder="例如：現任幹部職務、交接安排"></textarea></label>
      <p class="muted small">由這個組織現任的負責人審核。負責人可以用組織名義發起活動、審核加入申請。</p>
      <button class="btn primary">送出升任申請</button></form>`);break;
    case 'apply-closure':popup(`<span class="eyebrow">${escapeHTML(b.dataset.name)}</span><h2 id="modal-title">申請關閉組織</h2>
      <form id="closure-submit-form" class="stack" data-id="${numericId(id)}">
      <label>關閉原因<textarea name="reason" required maxlength="2000"></textarea></label>
      <p class="muted small">送出後組織會進入「關閉中」，不能再發布新活動；由平台管理員審核。仍有尚未結束的已發布活動時無法核准。</p>
      <button class="btn danger">送出關閉申請</button></form>`);break;
    case 'membership':{
      const label=b.dataset.membership==='resign'?'辭任負責人':'退出組織';
      if(!window.confirm('確定要'+label+'？'))return;
      await api('/organizations/'+numericId(id)+'/membership/'+b.dataset.membership,'POST',{});
      await refresh();notice('組織成員資格已更新');break;
    }
    case 'org-filter':state.orgFilter.kind=id;await refresh();break;
    case 'app-withdraw':
      if(!window.confirm('確定撤回這筆申請？'))return;
      await api('/organization-applications/'+b.dataset.path+'/withdraw','POST',{});await refresh();notice('申請已撤回');break;
    case 'closure-withdraw':
      if(!window.confirm('確定撤回關閉申請？組織會恢復為已核准。'))return;
      await api('/organization-closures/'+numericId(id)+'/withdraw','POST',{});await refresh();notice('關閉申請已撤回');break;
    case 'app-review':popup(`<span class="eyebrow">${applicationKinds[b.dataset.kind]}</span><h2 id="modal-title">審核 ${escapeHTML(b.dataset.name)} 的申請</h2>
      ${reviewForm('app-review-form',`data-path="${b.dataset.path}"`,b.dataset.kind==='promotion'?'核准升任負責人':'核准加入')}`);break;
    // Admin
    case 'admin-tab':state.adminTab=id;await rerenderAdmin(false);break;
    case 'admin-page':state.adminQuery[state.adminTab].page=Number(b.dataset.page);await rerenderAdmin(false);main.querySelector('.tabs')?.scrollIntoView({block:'start'});break;
    case 'admin-review':{
      const labels={creation:'核准成立',closure:'核准關閉',legacy:'核准代表權'};
      popup(`<span class="eyebrow">${applicationKinds[b.dataset.kind]}</span><h2 id="modal-title">${escapeHTML(b.dataset.name)}</h2>
        ${reviewForm('admin-review-form',`data-kind="${b.dataset.kind}" data-id="${numericId(id)}"`,labels[b.dataset.kind],b.dataset.kind!=='legacy')}`);break;
    }
    case 'org-members':await openMembers(id,b.dataset.name);break;
    case 'members-page':await openMembers(id,b.dataset.name,b.dataset.q,Number(b.dataset.page));break;
    case 'member-role':{
      const verbs={Manager:'設為負責人',Member:'改為一般成員',Remove:'移出組織'};
      const warn=b.dataset.last==='1'&&b.dataset.role!=='Manager'?'\n\n注意：這是該組織唯一的負責人，執行後組織將暫時沒有負責人，請盡快指派新的負責人。':'';
      if(!window.confirm(`確定將 ${b.dataset.email} ${verbs[b.dataset.role]}？${warn}`))return;
      await api('/admin/members','POST',{organization_id:numericId(b.dataset.org),email:b.dataset.email,member_role:b.dataset.role});
      await openMembers(b.dataset.org,b.dataset.name);await rerenderAdmin(false);notice('成員權限已更新');break;
    }
    case 'account-activity':{
      const d=await api('/admin/activity?'+new URLSearchParams({email:b.dataset.email}));
      popup(`<span class="eyebrow">活動紀錄</span><h2 id="modal-title">${escapeHTML(b.dataset.email)}</h2>
        <h3>報名紀錄</h3>${table(['活動','狀態','報名時間','取消時間'],d.registrations.map(r=>[escapeHTML(r.title),text(r.status),dateText(r.registered_at),dateText(r.cancelled_at)||'—']))}
        <h3>收藏紀錄</h3>${table(['活動','收藏時間'],d.favorites.map(f=>[escapeHTML(f.title),dateText(f.created_at)]))}`);
      dialog.classList.add('wide-dialog');break;
    }
    case 'account-status':{
      if(!confirm(b.dataset.status==='Active'?'確定恢復此帳號？':'確定停權此帳號？停權後無法登入，歷史紀錄會保留，之後可以恢復。'))return;
      await api('/admin/accounts/status','POST',{user_id:numericId(id),account_status:b.dataset.status});
      await rerenderAdmin(false);notice('帳號狀態已更新');break;
    }
    case 'delete-account':{
      if(!confirm(`確定刪除 ${b.dataset.email} 的帳號？姓名、登入資料與收藏會移除，歷史報名會保留。刪除後無法復原，同一信箱可以重新驗證註冊。`))return;
      await api('/admin/accounts/'+numericId(id),'DELETE',{});
      await rerenderAdmin(true);notice('帳號已刪除，可使用同一信箱重新註冊');break;
    }
    // Events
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
    case 'category-edit':case 'org-edit':adminDialog(action,b.dataset);break;
    case 'org-status':{
      const o=state.adminList?.organizations?.find(x=>x.organization_id===numericId(id));
      if(!o)return;
      const warn=b.dataset.status==='Suspended'?'\n\n停權後，負責人不能再以組織名義發起或管理活動，學生也不能申請加入。':'';
      if(!window.confirm(`確定${b.dataset.label}「${o.organization_name}」？${warn}`))return;
      await api('/admin/organizations/'+numericId(id),'PUT',{organization_name:o.organization_name,description:o.description||'',status:b.dataset.status});
      state.meta=await api('/meta');await rerenderAdmin(true);notice(`已${b.dataset.label}組織`);break;
    }
    case 'retry':await refresh();break;
  }
}
async function submitted(form){
  const data=new FormData(form), payload=Object.fromEntries(data);
  switch(form.id){
    case 'application-create-form':
      await api('/organization-applications/creation','POST',payload);dialog.close();await refresh();notice('成立申請已送出');return;
    case 'application-join-form':{
      const org=joinableOrganizations().find(o=>o.organization_id===numericId(payload.organization_id));
      if(!org)throw new Error('請從清單中選擇一個可加入的組織。');
      await api('/organization-applications/membership','POST',{organization_id:org.organization_id,application_type:'Join',target_role:'Member',qualification:payload.qualification||''});
      dialog.close();await refresh();notice('加入申請已送出，等待組織負責人審核');return;
    }
    case 'name-form':{
      const {user}=await api('/profile','POST',{user_name:payload.user_name.trim()});
      state.user=user;nav();dialog.close();notice('名稱已更新');if(route()[0]!=='explore')await refresh();return;
    }
    case 'application-promotion-form':
      await api('/organization-applications/membership','POST',{organization_id:numericId(form.dataset.id),application_type:'Promotion',target_role:'Manager',qualification:payload.qualification});
      dialog.close();await refresh();notice('升任申請已送出');return;
    case 'closure-submit-form':
      await api('/organization-closures','POST',{organization_id:numericId(form.dataset.id),reason:payload.reason});
      dialog.close();await refresh();notice('關閉申請已送出');return;
    case 'app-review-form':
      await api('/organization-applications/'+form.dataset.path+'/review','POST',payload);dialog.close();await refresh();notice('審核結果已儲存');return;
    case 'admin-review-form':{
      const ident=numericId(form.dataset.id), kind=form.dataset.kind;
      const path={creation:`/organization-applications/creation/${ident}/review`,closure:`/organization-closures/${ident}/review`,legacy:`/admin/organization-requests/${ident}`}[kind];
      await api(path,'POST',payload);dialog.close();await rerenderAdmin(true);notice('審核結果已儲存');return;
    }
    case 'admin-filter-form':
      Object.assign(state.adminQuery[state.adminTab],{...payload,q:(payload.q||'').trim(),page:1});await rerenderAdmin(false);return;
    case 'org-members-form':await openMembers(form.dataset.id,form.dataset.name,(payload.q||'').trim());return;
    case 'member-form':
      await api('/admin/members','POST',{organization_id:numericId(form.dataset.id),email:payload.email,member_role:payload.member_role});
      await openMembers(form.dataset.id,form.dataset.name);await rerenderAdmin(false);notice('已加入成員');return;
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
      state.user=user;dialog.close();notice('已登入 '+user.user_name);const cb=authSuccess;authSuccess=null;
      if(user.is_admin&&['mine','new','organizations'].includes(route()[0]))location.hash='admin';
      await refresh();
      if(cb&&!user.is_admin)try{await cb();}catch(e){notice(e.message);}
      return;
    }
    case 'password-form':{
      const {user}=await api('/password','POST',payload);state.user=user;dialog.close();notice('密碼已更新');return;
    }
    case 'event-form':{
      const id=numericId(form.dataset.id);
      const input={...payload,members_only:payload.members_only==='true',category_ids:data.getAll('category_ids').map(Number),
        organization_id:numericId(payload.organization_id)||null,capacity:numericId(payload.capacity)||null,online_url:payload.online_url||null,registration_url:payload.registration_url||null};
      for(const key of ['start_time','end_time','registration_start','registration_end']){
        const day=input[key+'__date'], time=input[key+'__time'];
        delete input[key+'__date'];delete input[key+'__time'];
        if(!day||!time)throw new Error('請完整填寫每個日期與時間。');
        input[key]=`${day}T${time.slice(0,5)}:00`;
      }
      if(input.registration_start>=input.registration_end || input.registration_end>input.start_time || input.start_time>=input.end_time)throw new Error('請依序設定報名開始、報名截止、活動開始與活動結束時間。');
      if(input.status==='Published'&&!input.category_ids.length)throw new Error('發布前請選擇至少一個分類。');
      const r=await api('/events'+(id?'/'+id:''),id?'PUT':'POST',input);
      notice('活動已儲存');location.hash='event/'+numericId(r.event.event_id);return;
    }
    case 'category-form':case 'org-form':{
      const id=numericId(form.dataset.id);
      const resource=form.id==='category-form'?'categories':'organizations';
      if(resource==='categories')payload.is_active=payload.is_active==='1';
      await api('/admin/'+resource+(id?'/'+id:''),id?'PUT':'POST',payload);
      dialog.close();state.meta=await api('/meta');await rerenderAdmin(true);notice('已儲存');return;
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
  if(e.target.name==='sort'){state.filters.sort=e.target.value;state.filters.page=1;refresh();}
  if(e.target.name==='org-status-filter'){state.orgFilter.status=e.target.value;refresh();}
  if(['location_type','registration_type','organization_id'].includes(e.target.name))editorInputs();
});
document.addEventListener('input',e=>{
  if(e.target.id==='join-search'){const select=$('#join-select');if(select)select.innerHTML=joinOptions(joinableOrganizations(),e.target.value);}
});
$('#close-modal').addEventListener('click',()=>dialog.close());
dialog.addEventListener('close',()=>dialog.classList.remove('wide-dialog'));
dialog.addEventListener('click',e=>{if(e.target===dialog){const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close();}});
window.addEventListener('hashchange',()=>{if(dialog.open)dialog.close();window.scrollTo(0,0);refresh();});
setInterval(()=>syncDetail(),8000);
window.addEventListener('focus',()=>syncDetail());
document.addEventListener('visibilitychange',()=>{if(!document.hidden)syncDetail();});
refresh();
