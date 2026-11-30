import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {numericChanges,numericLabels,numericSegments} from './numeric';
import './styles.css';

type Account = {token:string; name:string; role:string};
type Info = {title:string; counterparty:string; start:string|null; end:string|null; assignee:string};
type Summary = {id:number; info:Info; pending:number; ocr_pending:number; next_due:string|null};
type Correction = {id:number; text:string; reason:string; by:string; at:string};
type Block = {id:number; page:number|null; text:string; box:number[]|null; source?:string; correction_id?:number; corrections?:Correction[]};
type ClauseCandidate = {id:number; page:number|null; reason:string};
type OcrUpdate = {id:number; cited_correction_ids:number[]; latest_correction_id:number};
type Ref = {id:number; quote:string; page?:number|null; start?:number; correction_id?:number;source?:string};
type Rule = {kind:string; date?:string; local_time?:string; time_zone?:string; event?:string; event_policy?:string; event_options?:string[]; days?:number; inclusive?:boolean; unit?:string; adjust?:string; start?:string; count?:number; short_month?:string};
type Draft = {party:string; beneficiary:string; action:string; condition:string; condition_confirmed?:boolean; exception:string; exception_status?:'unreviewed'|'not_applicable'|'applies'; target:string; deadline_text:string; assignee:string; reason:string; rule:Rule; events:Record<string,string>; holidays:string[]; calendar_id?:number|null; refs:Ref[]; previous_id:number|null; source?:string};
type Item = {id:number; revision:number; state:string; progress:string; data:Draft; qualifier_reasons?:string[]; clause_candidates?:ClauseCandidate[]; ocr_updates?:OcrUpdate[]; ocr_review_versions?:Record<string,number>; schedule:{dates?:string[]; kind?:string; occurrences?:Record<string,string>; local_time?:string|null; schedule_status?:string; source_time?:{date:string; time:string; zone:string}; explanation?:string; calendar?:{version:string}}; history:{at:string; by:string; action:string; note:string; evidence:string; occurrence?:string; attachment?:{id:number; filename:string}; schedule_before?:string[]; schedule_proposed?:string[]; clause_qualifiers_checked?:boolean; unlinked_clause_candidates?:number[]; unlinked_clause_candidate_details?:ClauseCandidate[]; ocr_review_details?:OcrUpdate[]; ocr_review_carried_versions?:Record<string,number>}[]};
type Version = {id:number; number:number; filename:string; state:string; blocks:Block[]; obligations:Item[]; job:{state:string; details:{error?:string; issue_count?:number; retry_batches?:number; recovered_batches?:number; issues?:{blocks:number[];stage:string}[]}}|null};
type Contract = Summary & {versions:Version[]};
type Entry = {id:number; title:string; action:string; assignee:string; status:string; date:string|null; local_time:string|null; explanation:string; progress:string; version:number; contract_id:number; version_id:number};
type Settings = {provider:string|null; external:boolean; ready:boolean; ocr_ready:boolean};
type Answer = {answer:string; verified_answer?:boolean; refs?:Block[]; items?:{date:string|null; action:string; refs:Ref[]; reason?:string}[]};
type Member = {id:number; name:string; role:string};
type Api = <T>(path:string, init?:RequestInit)=>Promise<T>;
type Activity = {analyses:{id:number; title:string; version:number; state:string; model:string; error:string}[];evaluation:{count:number;base:number;lora:number;device:string}|null;calendar:{version:string}};
type Comparison = {previous:{id:number; number:number}|null;ops:{kind:'added'|'removed'|'changed'; before:Block[]; after:Block[]}[]};
type AnalysisStatus = {job:Version['job'];active:boolean};
type ReviewType = 'qualifier'|'deadline'|'ocr'|'analysis';
type ReviewEntry = {key:string;contract_id:number;version_id:number;version:number;id:number|null;title:string;action:string;reasons:string[];state:string;review_types?:ReviewType[]};
type CalendarProfile = {id:number;name:string;name_key:string;revision:number;weekend:number[];holidays:string[]};
type CalendarImpact = {calendar:string;items:{id:number;contract_id:number;version_id:number;title:string;action:string;before:string[];after:string[]}[]};
const empty = ():Draft => ({party:'',beneficiary:'',action:'',condition:'',exception:'',target:'',deadline_text:'',assignee:'',reason:'',rule:{kind:'unknown'},events:{},holidays:[],refs:[],previous_id:null});
const write = (method:string, value:unknown):RequestInit => ({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});
const states:Record<string,string> = {candidate:'후보',review:'검토 중',approved:'승인',rejected:'기각',superseded:'새 버전으로 대체됨',retired:'일정 종료',todo:'미착수',doing:'진행 중',done:'완료',hold:'보류',queued:'분석 대기 중',running:'분석 중',waiting:'검토 대기',finished:'검토 완료',failed:'실패'};
const isPendingAnalysis = (state?:string) => state==='queued'||state==='running';
const seoul = () => new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const recurrence = (item:Item|null) => item&&(item.schedule.kind??item.data.rule.kind)==='monthly' ? item.schedule.dates??[] : [];
const initialProgress = (state?:string) => state==='doing'?'done':'doing';
const referenceKey = (ref:Ref) => [ref.id,ref.correction_id??0,ref.start??0,ref.quote].join('|');
const draftKey = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), byte=>byte.toString(16).padStart(2,'0')).join('');
const timeZones = [['Asia/Seoul','서울'],['UTC','UTC'],['Asia/Tokyo','도쿄'],['Asia/Singapore','싱가포르'],
  ['Europe/London','런던'],['Europe/Paris','파리'],['America/New_York','뉴욕'],['America/Los_Angeles','로스앤젤레스']];
function Field({label,value,set,type='text',required=false}:{label:string;value:string;set:(value:string)=>void;type?:string;required?:boolean}) {
  return <label>{label}<input type={type} value={value} required={required} onChange={e=>set(e.target.value)}/></label>;
}
function App() {
  const [account,setAccount]=useState<Account|null>(null);
  const session=React.useRef<Account|null>(null);
  const [tab,setTab]=useState('contracts');
  const [list,setList]=useState<Summary[]>([]);
  const [reviewQueue,setReviewQueue]=useState<ReviewEntry[]|null>(null);
  const [agenda,setAgenda]=useState<Entry[]>([]);
  const [contract,setContract]=useState<Contract|null>(null);
  const [selected,setSelected]=useState<number|null>(null);
  const [item,setItem]=useState<Item|null>(null);
  const [draft,setDraft]=useState<Draft>(empty);
  const draftRequest=React.useRef('');
  const [preview,setPreview]=useState<{forDraft:Draft;result:Item['schedule']}|null>(null);
  const [highlight,setHighlight]=useState<number|null>(null);
  const [settings,setSettings]=useState<Settings|null>(null);
  const [calendars,setCalendars]=useState<CalendarProfile[]>([]);
  const [consent,setConsent]=useState(false);
  const [partialReviewed,setPartialReviewed]=useState(false);
  const [activeAnalysis,setActiveAnalysis]=useState<boolean|null>(null);
  const [question,setQuestion]=useState('');
  const [answer,setAnswer]=useState<Answer|null>(null);
  const [notice,setNotice]=useState('');
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [query,setQuery]=useState('');
  const [month,setMonth]=useState(seoul().slice(0,7));
  const [view,setView]=useState('table');
  const [filter,setFilter]=useState('');
  const [note,setNote]=useState('');
  const [evidence,setEvidence]=useState('');
  const [progress,setProgress]=useState('doing');
  const [occurrence,setOccurrence]=useState('');
  const [replacePrevious,setReplacePrevious]=useState(false);
  const [verifiedOcrNumbers,setVerifiedOcrNumbers]=useState(false);
  const [verifiedOcrUpdates,setVerifiedOcrUpdates]=useState(false);
  const [ocrBlankPages,setOcrBlankPages]=useState<number[]>([]);
  const [ocrStartPage,setOcrStartPage]=useState('1');
  const [verifiedQualifiers,setVerifiedQualifiers]=useState(false);
  const [name,setName]=useState('');
  const [password,setPassword]=useState('');
  const version=contract?.versions.find(v=>v.id===selected);
  const clauseCandidates=item?.clause_candidates??[];
  const ocrUpdates=item?.ocr_updates??[];
  const needsOcrNumbers=!!item&&(item.state!=='approved'||replacePrevious||!!ocrUpdates.length)
    &&item.data.rule.kind!=='unknown'&&item.data.refs.some(ref=>ref.source==='ocr'||ref.source==='ocr_corrected');
  const focusedBlock=version?.blocks.find(block=>block.id===highlight);
  const staleAnswer=answer?.refs?.some(ref=>{
    const block=version?.blocks.find(entry=>entry.id===ref.id);
    return block?.source==='ocr'&&(block.corrections?.at(-1)?.id??0)!==(ref.correction_id??0);
  });
  const unsaved=!!item&&JSON.stringify(draft)!==JSON.stringify(item.data);
  const canReview=account?.role==='admin'||account?.role==='reviewer';
  const canRecord=canReview||(account?.role==='assignee'&&item?.data.assignee===account.name);
  const archived=item?.state==='superseded'||item?.state==='retired';
  const canEdit=canReview&&!archived&&item?.progress!=='done';
  const occurrenceDates=recurrence(item);
  const prior=contract?.versions.flatMap(v=>v.obligations).find(o=>o.id===item?.data.previous_id);

  function clearSession() {
    session.current=null;
    setAccount(null);setContract(null);setSelected(null);setList([]);setAgenda([]);
    setCalendars([]);
    setReviewQueue(null);
    setTab('contracts');setConsent(false);setAnswer(null);setQuestion('');setSettings(null);setPreview(null);pick(null);
  }
  async function api<T>(path:string, init:RequestInit={}, current=account) {
    const headers=new Headers(init.headers);
    if(current) headers.set('Authorization','Bearer '+current.token);
    const response=await fetch('/api'+path,{...init,headers});
    const data=await response.json();
    if(current&&session.current?.token!==current.token) throw new Error('로그인 세션이 변경됐습니다.');
    if(!response.ok) {
      if(response.status===401 && current) clearSession();
      throw new Error(typeof data.detail==='string'?data.detail:'필수 입력 값과 형식을 확인하세요.');
    }
    return data as T;
  }
  async function act(fn:()=>Promise<void>, message='') {
    setBusy(true); setError(''); setNotice('');
    try {await fn(); setNotice(message);} catch(e) {setError(String((e as Error).message));} finally {setBusy(false);}
  }
  function pick(value:Item|null, requested?:string|null) {
    setItem(value); setDraft(value?structuredClone(value.data):empty()); setNote(''); setEvidence('');
    if(!value) draftRequest.current='';
    const dates=recurrence(value);
    const day=requested&&dates.includes(requested)?requested:dates.find(d=>value?.schedule.occurrences?.[d]!=='done')??dates[0]??'';
    setOccurrence(day);setReplacePrevious(false);setVerifiedOcrNumbers(false);setVerifiedOcrUpdates(false);setVerifiedQualifiers(false);
    setProgress(initialProgress(value?.schedule.occurrences?.[day]??value?.progress));
    const first=value?.data.refs[0];
    if(first) jump(first.id); else setHighlight(null);
  }
  function jump(id:number) {
    setHighlight(id);
    requestAnimationFrame(()=>document.getElementById('block-'+id)?.scrollIntoView({block:'nearest'}));
  }
  async function load(id:number, versionId?:number, itemId?:number, date?:string|null) {
    const result=await api<Contract>('/contracts/'+id);
    const current=result.versions.find(v=>v.id===versionId)??result.versions[0];
    setContract(result); setSelected(current?.id??null); setTab('contracts');
    pick(current?.obligations.find(o=>o.id===itemId)??null,date);
  }
  async function refresh(current=account) {
    const [contracts, entries, options, profiles]=await Promise.all([api<Summary[]>('/contracts',{},current),
      api<Entry[]>('/agenda',{},current),api<Settings>('/ai/settings',{},current),api<CalendarProfile[]>('/calendars',{},current)]);
    setList(contracts); setAgenda(entries); setSettings(options);setCalendars(profiles);
  }
  useEffect(()=>{if(account) void act(()=>refresh(account));},[account]);
  useEffect(()=>{
    if(!account||tab!=='review') return;
    setReviewQueue(null);
    let current=true;
    api<ReviewEntry[]>('/review-queue').then(entries=>{if(current) setReviewQueue(entries);}).catch((reason:Error)=>{
      if(current) {setReviewQueue([]);setError(reason.message);}
    });
    return ()=>{current=false;};
  },[tab,account?.token]);
  useEffect(()=>{setConsent(false);setAnswer(null);setPartialReviewed(false);setActiveAnalysis(null);setOcrBlankPages([]);setOcrStartPage('1');},[selected]);
  useEffect(()=>{
    if(!account||!contract||!version||!isPendingAnalysis(version.job?.state)) return;
    const contractId=contract.id;
    const versionId=version.id;
    let current=true;
    let polling=false;
    async function inspectAnalysis() {
      if(polling) return;
      polling=true;
      try {
        const result=await api<AnalysisStatus>('/versions/'+versionId+'/analysis-status');
        if(!current) return;
        setActiveAnalysis(result.active);
        if(!isPendingAnalysis(result.job?.state)) {
          const [detail,summaries]=await Promise.all([
            api<Contract>('/contracts/'+contractId),api<Summary[]>('/contracts')
          ]);
          if(current) {setContract(detail);setList(summaries);}
        } else if(!result.active) {
          window.clearInterval(timer);
        } else if(result.job?.state!==version?.job?.state) {
          setContract(value=>value?{...value,versions:value.versions.map(entry=>entry.id===versionId?
            {...entry,job:result.job}:entry)}:null);
        }
      } catch(error) {
        if(current) {window.clearInterval(timer);setError((error as Error).message);}
      } finally {
        polling=false;
      }
    }
    const timer=window.setInterval(()=>void inspectAnalysis(),2500);
    void inspectAnalysis();
    return ()=>{current=false;window.clearInterval(timer);};
  },[account?.token,contract?.id,version?.id,version?.job?.state,activeAnalysis===true]);
  async function download(path:string, filename:string) {
    const token=account?.token;
    const response=await fetch('/api'+path,{headers:{Authorization:'Bearer '+token}});
    if(!response.ok) throw new Error('파일을 내려받을 수 없습니다.');
    const blob=await response.blob();
    if(!token||session.current?.token!==token) throw new Error('로그인 세션이 변경됐습니다.');
    const url=URL.createObjectURL(blob);
    const link=document.createElement('a'); link.href=url; link.download=filename; link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function textField(label:string,key:keyof Pick<Draft,'party'|'beneficiary'|'action'|'condition'|'exception'|'target'|'deadline_text'|'assignee'|'reason'>) {
    return <Field label={label} value={draft[key]} required={key==='action'} set={value=>setDraft(d=>({
      ...d,[key]:value,...(key==='exception'?{exception_status:'unreviewed' as const}:{}),
      ...(key==='condition'?{condition_confirmed:false}:{})
    }))}/>;
  }
  function rule(key:string,value:string|number|boolean|undefined) {
    setDraft(d=>({...d,rule:{...d.rule,[key]:value}}));
  }
  const visible=agenda.filter(a=>(!filter||a.status===filter)&&
    (view==='table'||!!a.date?.startsWith(month)));
  const [year,mon]=month.split('-').map(Number);
  const days=month ? new Date(year,mon,0).getDate() : 0;
  const offset=month ? (new Date(year,mon-1,1).getDay()+6)%7 : 0;
  return <>
    <header><div className="brand"><span className="mark" aria-hidden="true">▤</span> 계약 의무 관리</div>
      {account&&<><nav aria-label="주 메뉴">{[['contracts','계약'],['agenda','일정'],['review','검토 대기'],['settings','설정']].map(([key,label])=>
        <button key={key} className={tab===key?'active':''} onClick={()=>setTab(key)}>{label}</button>)}</nav>
        <div className="account">{account.name} <button className="ghost" onClick={()=>act(async()=>{await api('/logout',{method:'POST'});clearSession();})}>로그아웃</button></div></>}
    </header>
    <main aria-busy={busy}>
      {error&&<p className="alert" role="alert">{error}</p>}
      {notice&&<p className="notice" role="status">{notice}</p>}
      {busy&&<p className="notice" role="status">처리 중입니다…</p>}
      {!account?<section className="signin card"><h1>로그인</h1><form onSubmit={e=>{e.preventDefault();void act(async()=>{const value=await api<Account>('/login',write('POST',{name,password}),null);setPassword('');session.current=value;setAccount(value);});}}>
        <Field label="계정" value={name} set={setName} required/><Field label="비밀번호" type="password" value={password} set={setPassword} required/>
        <button className="primary" disabled={busy}>로그인</button></form></section>
      :<fieldset className="workspace" disabled={busy}>
      {tab==='settings'&&<section className="card"><h1>모델 설정</h1>
        <p>{settings?.ready?settings.provider+' 연결 설정됨':'모델 연결 설정 필요'}</p>
        <p>외부 모델은 전송 동의를 확인한 뒤 실행합니다.</p>
        {account.role==='admin'&&<><Admin api={api} contracts={list} act={act}/>
          <CalendarAdmin profiles={calendars} api={api} act={act} reload={()=>refresh()}
            open={(entry)=>act(()=>load(entry.contract_id,entry.version_id,entry.id))}/></>}
      </section>}
      {tab==='review'&&<ReviewQueue entries={reviewQueue}
        open={entry=>act(()=>load(entry.contract_id,entry.version_id,entry.id??undefined))}/>}
      {tab==='agenda'&&<section className="card"><div className="bar"><h1>업무 일정</h1><button onClick={()=>act(()=>download('/agenda.ics','obligations.ics'))}>일정 내보내기</button></div>
        {agenda.some(a=>a.progress!=='done'&&['기한 초과','오늘 마감','7일 이내'].includes(a.status))&&
          <p className="notice">기한 알림 · {['기한 초과','오늘 마감','7일 이내'].map(status=>status+' '+agenda.filter(a=>a.status===status).length+'건').join(' · ')}</p>}
        <div className="bar filters"><label>보기<select value={view} onChange={e=>setView(e.target.value)}><option value="table">표</option><option value="month">월간 달력</option></select></label>
        {view==='month'&&<Field label="조회 월" type="month" value={month} set={setMonth}/>}
        <label>기한 상태<select value={filter} onChange={e=>setFilter(e.target.value)}><option value="">전체</option>{['확정일','기한 초과','오늘 마감','7일 이내','기한 미정','예외로 일정 제외'].map(s=><option key={s}>{s}</option>)}</select></label></div>
        {view==='month'?<><div className="calendar">{['월','화','수','목','금','토','일'].map(d=><strong key={d}>{d}</strong>)}
          {Array.from({length:offset},(_,i)=><div key={'spacer'+i}/>)}
          {Array.from({length:days},(_,i)=><div key={i}><b>{i+1}</b>{visible.filter(a=>Number(a.date?.slice(-2))===i+1).map(a=><span key={a.id}>{a.action}</span>)}</div>)}</div>
          {agenda.some(a=>!a.date)&&<p>날짜가 없는 의무는 표에서 확인할 수 있습니다.</p>}</>
          :<div className="scroll"><table><thead><tr><th>기한</th><th>계약</th><th>의무</th><th>담당자</th><th>상태</th><th>계산 근거</th></tr></thead><tbody>{visible.map(a=><tr key={a.id+'-'+a.date}><td>{a.date??'미정'}{a.local_time&&' '+a.local_time}</td><td>{a.title} · v{a.version}</td><td><button onClick={()=>act(()=>load(a.contract_id,a.version_id,a.id,a.date))}>{a.action}</button></td><td>{a.assignee||'미배정'}</td><td>{a.status} · {states[a.progress]}</td><td>{a.explanation}</td></tr>)}</tbody></table>
          {!visible.length&&<p>표시할 승인 의무가 없습니다.</p>}</div>}
      </section>}
      {tab==='contracts'&&!contract&&<div className="landing"><section className="card"><h1>계약 목록</h1><Field label="계약명 또는 상대방 검색" value={query} set={setQuery}/>
        {list.filter(c=>(c.info.title+' '+c.info.counterparty).toLowerCase().includes(query.toLowerCase())).map(c=><button className="contract-row" key={c.id} onClick={()=>act(()=>load(c.id))}><strong>{c.info.title}</strong><span>{c.info.counterparty||'상대방 미입력'} · {c.info.start??'시작 미정'} ~ {c.info.end??'종료 미정'}</span><span>검토 대기 {c.pending}건{c.ocr_pending>0&&' · OCR 보정 재검토 '+c.ocr_pending+'건'}{c.next_due&&' · 다음 기한 '+c.next_due}</span></button>)}
        {!list.length&&<p>등록된 계약이 없습니다.</p>}</section>
        {canReview&&<section className="card"><h2>계약 등록</h2><form onSubmit={e=>{
          e.preventDefault();const form=new FormData(e.currentTarget);
          const info=Object.fromEntries(['title','counterparty','start','end','assignee'].map(key=>[key,form.get(key)||(['start','end'].includes(key)?null:'')]));
          const upload=new FormData();upload.append('info',JSON.stringify(info));upload.append('file',form.get('file') as File);
          void act(async()=>{const result=await api<{id:number;version:number}>('/contracts',{method:'POST',body:upload});await refresh();await load(result.id,result.version);},'계약을 등록했습니다.');
        }}>
          <label>계약명<input name="title" required maxLength={150}/></label><label>상대방<input name="counterparty"/></label>
          <div className="pair"><label>시작일<input name="start" type="date"/></label><label>종료일<input name="end" type="date"/></label></div>
          <label>내부 담당자<input name="assignee"/></label><label>원문 파일<input name="file" type="file" accept=".txt,.pdf,.docx" required/></label>
          <button className="primary">계약 등록</button>
        </form></section>}</div>}
      {tab==='contracts'&&contract&&version&&<>
        <div className="bar titlebar"><div><button className="ghost" onClick={()=>{setContract(null);setAnswer(null);}}>← 계약 목록</button><h1>{contract.info.title}</h1></div>
          <label>문서 버전<select value={version.id} onChange={e=>{setSelected(Number(e.target.value));pick(null);setAnswer(null);}}>
            {contract.versions.map(v=><option value={v.id} key={v.id}>v{v.number} · {v.filename}</option>)}</select></label></div>
        <div className="desk">
        <section className="card"><div className="bar"><h2>계약 원문</h2><button onClick={()=>act(()=>download('/versions/'+version.id+'/original',version.filename))}>원본 받기</button></div>
          {version.state==='ocr_required'&&<><p className="alert">텍스트가 없는 페이지가 있습니다. OCR 확인이 필요합니다.</p>
            {canReview&&settings?.ocr_ready&&<Field label="OCR 시작 페이지" type="number" value={ocrStartPage} set={setOcrStartPage}/>}
            {canReview&&(settings?.ocr_ready?<button onClick={()=>act(async()=>{
              const result=await api<{state:string;unresolved_pages:number[];blank_pages?:number[]}>('/versions/'+version.id+'/ocr',write('POST',{start_page:Number(ocrStartPage)}));
              await load(contract.id,version.id,item?.id);
              setOcrBlankPages(result.blank_pages??[]);
              if(result.unresolved_pages.length) throw new Error('인식되지 않은 페이지 '+result.unresolved_pages.join(', ')+'쪽을 확인하세요.');
            },'OCR 인식 문단을 저장했습니다.')}>한국어 OCR 실행</button>:<p>서버에 Tesseract 한국어 언어팩을 설정하세요.</p>)}</>}
          {version.state==='parsed_ocr'&&<p className="notice">OCR 인식 텍스트가 포함되어 있습니다. 근거를 원본 PDF와 대조하세요.</p>}
          {!!ocrBlankPages.length&&<p className="notice">흰색 빈 페이지 {ocrBlankPages.join(', ')}쪽은 텍스트 없이 처리했습니다. 원본 PDF는 보존됩니다.</p>}
          <SourceSearch key={version.id} blocks={version.blocks} openBlock={jump}/>
          <div className="source">{version.blocks.map(b=><SourceBlock key={version.id+'-'+b.id} block={b}
            highlighted={highlight===b.id} references={draft.refs.filter(ref=>ref.id===b.id)} canReference={!!canEdit}
            compare={b.source==='ocr'&&b.box?()=>{
              setHighlight(b.id);
              requestAnimationFrame(()=>document.getElementById('ocr-comparison')?.scrollIntoView({block:'nearest'}));
            }:undefined}
            add={ref=>{
              setHighlight(b.id);setDraft(current=>{
                const match=(other:Ref)=>referenceKey(other)===referenceKey(ref);
                return {...current,refs:current.refs.some(match)?current.refs.filter(old=>!match(old)):[...current.refs,ref]};
              });
            }}
            saveCorrection={canReview?async(text,reason,previous)=>act(async()=>{
              await api<Correction>('/versions/'+version.id+'/ocr/'+b.id+'/corrections',
                write('POST',{text,reason,previous_id:previous}));
              const [refreshed,summaries]=await Promise.all([
                api<Contract>('/contracts/'+contract.id),api<Summary[]>('/contracts')
              ]);
              setList(summaries);
              setContract(current=>current?.id===refreshed.id?refreshed:current);
              setItem(current=>current&&current.id===item?.id?
                refreshed.versions.flatMap(v=>v.obligations).find(entry=>entry.id===current.id)??current:current);
              setVerifiedOcrUpdates(false);setVerifiedOcrNumbers(false);setVerifiedQualifiers(false);
            },'OCR 보정 이력을 저장했습니다.'):undefined}
          />)}</div>
          {focusedBlock?.box&&(focusedBlock.source==='ocr'
            ? <OcrComparison version={version.id} block={focusedBlock} token={account.token}
                references={draft.refs.filter(ref=>ref.id===focusedBlock.id)}/>
            : <Region version={version.id} block={focusedBlock.id} token={account.token}/>)}
        </section>
        <section className="card"><div className="bar"><h2>의무 검토</h2>{canReview&&<button onClick={()=>pick(null)}>새 의무</button>}</div>
          {version.obligations.map(o=><button className={'contract-row '+(item?.id===o.id?'selected':'')} key={o.id} onClick={()=>pick(o)}><strong>{o.data.action}</strong><span>{states[o.state]} · {states[o.progress]}{o.data.source==='demo'?' · 샘플 분석':''}</span></button>)}
          {!version.obligations.length&&<p>원문에서 근거를 선택해 의무를 등록하세요.</p>}
          {(canReview||item)&&<form className="editor" onSubmit={e=>{e.preventDefault();void act(async()=>{
            const payload={...draft,...(item?{revision:item.revision}:{})};
            const request=write(item?'PUT':'POST',payload);
            const headers=new Headers(request.headers);
            if(!item) {
              draftRequest.current ||= draftKey();
              headers.set('Idempotency-Key',draftRequest.current);
            }
            const result=await api<{id:number}>(item?'/obligations/'+item.id:'/versions/'+version.id+'/obligations',{...request,headers});
            await refresh();await load(contract.id,version.id,result.id);
          },'의무를 저장했습니다.');}}>
            <h3>{item?'의무 상세':'수동 의무 등록'}</h3>
            <fieldset disabled={!canEdit}>
            <div className="pair">{textField('계약상 의무 주체','party')}{textField('수혜 당사자','beneficiary')}{textField('의무 행위','action')}{textField('대상','target')}{textField('내부 담당자','assignee')}{textField('조건','condition')}{textField('예외','exception')}{textField('기한 원문','deadline_text')}</div>
            {draft.condition.trim()&&<label className="check"><input type="checkbox" checked={!!draft.condition_confirmed}
              onChange={e=>setDraft(d=>({...d,condition_confirmed:e.target.checked}))}/>기한 계산에 필요한 조건 충족을 확인했습니다.</label>}
            {draft.exception.trim()&&<label>예외 적용 여부
              <select value={draft.exception_status??'unreviewed'} onChange={e=>{
                const value=e.target.value as Draft['exception_status'];
                setDraft(d=>({...d,exception_status:value}));
              }}>
                <option value="unreviewed">확인 필요</option>
                <option value="not_applicable">이 의무에는 예외 미적용</option>
                <option value="applies">이 의무에 예외 적용</option>
              </select>
            </label>}
            <label>기한 유형<select value={draft.rule.kind} onChange={e=>setDraft(d=>({...d,rule:{kind:e.target.value},
              calendar_id:e.target.value==='relative'?d.calendar_id:null}))}>
              <option value="unknown">미정</option><option value="fixed">고정일</option><option value="relative">사건 상대일</option><option value="monthly">매월 반복</option>
            </select></label>
            {draft.rule.kind==='fixed'&&<div className="pair"><Field label="고정일" type="date" value={draft.rule.date??''} set={s=>rule('date',s||undefined)}/>
              <Field label="명시된 마감 시각" type="time" value={draft.rule.local_time??''} set={s=>setDraft(d=>({
                ...d,rule:{...d.rule,local_time:s||undefined,time_zone:s?d.rule.time_zone:undefined}
              }))}/>
              {draft.rule.local_time&&<label>원문에 명시된 시간대<select value={draft.rule.time_zone??'Asia/Seoul'} onChange={e=>rule('time_zone',e.target.value)}>
                {timeZones.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>}</div>}
            {draft.rule.kind==='relative'&&<div className="pair">
              <RelativeEvents draft={draft} setDraft={setDraft}/>
              <Field label="일수" type="number" value={String(draft.rule.days??'')} set={s=>rule('days',s?Number(s):undefined)}/>
              <label>초일<select value={String(draft.rule.inclusive??'')} onChange={e=>rule('inclusive',e.target.value===''?undefined:e.target.value==='true')}><option value="">확인 필요</option><option value="true">포함</option><option value="false">제외</option></select></label>
              <label>일수 종류<select value={draft.rule.unit??''} onChange={e=>rule('unit',e.target.value||undefined)}><option value="">확인 필요</option><option value="calendar">달력일</option><option value="business">사용자 달력 영업일</option></select></label>
              <label>휴일 조정<select value={draft.rule.adjust??''} onChange={e=>rule('adjust',e.target.value||undefined)}><option value="">확인 필요</option><option value="none">없음</option><option value="next">다음 영업일</option><option value="previous">이전 영업일</option></select></label>
              {!!calendars.length&&<label>영업일 달력<select value={draft.calendar_id??''} onChange={e=>setDraft(d=>({
                ...d,calendar_id:e.target.value?Number(e.target.value):null
              }))}><option value="">이 의무의 지정 휴일 사용</option>
                {calendars.map(calendar=><option key={calendar.id} value={calendar.id}>{calendar.name} v{calendar.revision}</option>)}
              </select></label>}
              {!draft.calendar_id&&<HolidayField value={draft.holidays} set={holidays=>setDraft(d=>({...d,holidays}))}/>}
            </div>}
            {draft.rule.kind==='monthly'&&<div className="pair">
              <Field label="반복 시작일" type="date" value={draft.rule.start??''} set={s=>rule('start',s||undefined)}/>
              <Field label="반복 횟수" type="number" value={String(draft.rule.count??'')} set={s=>rule('count',s?Number(s):undefined)}/>
              <label>짧은 달<select value={draft.rule.short_month??''} onChange={e=>rule('short_month',e.target.value||undefined)}><option value="">확인 필요</option><option value="last">월말</option><option value="skip">건너뛰기</option></select></label></div>}
            {contract.versions.some(v=>v.number<version.number)&&<label>이전 승인 의무<select value={draft.previous_id??''} onChange={e=>setDraft(d=>({...d,previous_id:e.target.value?Number(e.target.value):null}))}><option value="">연결하지 않음</option>{contract.versions.filter(v=>v.number<version.number).flatMap(v=>v.obligations.filter(o=>o.state==='approved'||o.id===item?.data.previous_id).map(o=><option key={o.id} value={o.id}>v{v.number} · {o.data.action}</option>))}</select></label>}
            {textField('확인 사유','reason')}
            </fieldset>
            {!!clauseCandidates.length&&<section className="refs" aria-label="연결할 조건·예외 후보">
              <h3>연결할 조건·예외 후보</h3>
              <p className="muted">원문을 대조하고 이 의무에 적용되는 문단만 근거에 추가하세요. 연결하지 않는 후보는 검토 메모에 판단을 남기세요.</p>
              {clauseCandidates.map(candidate=>{
                const block=version.blocks.find(entry=>entry.id===candidate.id);
                if(!block) return null;
                const added=draft.refs.some(ref=>ref.id===candidate.id);
                return <div key={candidate.id}>
                  <p>{candidate.reason}{candidate.page&&' · '+candidate.page+'쪽'}</p>
                  <div className="bar">
                    <button type="button" onClick={()=>jump(candidate.id)}>문단 {candidate.id} 원문 보기</button>
                    {canEdit&&<button type="button" disabled={added} onClick={()=>{
                      setDraft(current=>({...current,refs:[...current.refs,{id:block.id,quote:block.text,start:0}]}));
                      jump(block.id);
                    }}>{added?'근거에 추가됨':'문단 '+candidate.id+' 근거 추가'}</button>}
                  </div>
                </div>;
              })}
            </section>}
            <div className="refs">{draft.refs.map(r=><div className="bar" key={referenceKey(r)}>
              <button type="button" onClick={()=>jump(r.id)}>문단 {r.id}{r.correction_id&&' · 보정 '+r.correction_id} · {r.quote}</button>
              {canEdit&&<button type="button" aria-label={'문단 '+r.id+' 구절 제거'} onClick={()=>setDraft(value=>({
                ...value,refs:value.refs.filter(ref=>referenceKey(ref)!==referenceKey(r))
              }))}>제거</button>}
            </div>)}</div>
            {canEdit&&<><div className="buttons">
              <button type="button" disabled={!draft.refs.length||!draft.action.trim()} onClick={()=>act(async()=>{
                const result=await api<Item['schedule']>('/versions/'+version.id+'/obligations/preview',write('POST',draft));
                setPreview({forDraft:draft,result});
              })}>기한 계산 미리보기</button><button className="primary">의무 저장</button></div>
              {preview?.forDraft===draft&&<p className="notice">예상 기한 {preview.result.dates?.join(', ')||'미정'}
                {preview.result.local_time&&' '+preview.result.local_time+' 서울'} · {preview.result.explanation}</p>}</>}
          </form>}
          {item&&<><div className="status"><strong>{states[item.state]} · {states[item.progress]}</strong>
            {item.schedule.explanation&&<p>{item.schedule.dates?.join(', ')||(item.schedule.schedule_status==='exception_applies'?'예외로 일정 제외':'기한 미정')}{item.schedule.local_time&&' '+item.schedule.local_time+' 서울'} · {item.schedule.explanation} · {item.schedule.calendar?.version}</p>}
            {item.schedule.source_time&&item.schedule.source_time.zone!=='Asia/Seoul'&&<p>원문 시각 {item.schedule.source_time.date} {item.schedule.source_time.time} · {item.schedule.source_time.zone}</p>}</div>
          {canReview&&!archived&&(item.progress!=='done'||item.schedule.dates)&&<section className="actions"><Field label="검토 메모" value={note} set={setNote}/>
            {!!ocrUpdates.length&&<section aria-label="OCR 보정 갱신 검토">
              <p className="alert">최근 OCR 보정과 저장된 근거가 다릅니다. 원문을 대조해 근거와 기한을 정리하거나, 기존 근거를 유지하는 사유를 검토 메모에 남기세요.</p>
              {ocrUpdates.map(update=><button key={update.id} type="button" onClick={()=>jump(update.id)}>문단 {update.id} · 근거 {update.cited_correction_ids.map(id=>id?'보정 '+id:'인식본').join(', ')} → 최근 보정 {update.latest_correction_id}</button>)}
              <label className="check"><input type="checkbox" checked={verifiedOcrUpdates} onChange={e=>setVerifiedOcrUpdates(e.target.checked)}/>최신 OCR 보정과 저장된 근거를 대조했습니다.</label>
            </section>}
            {(item.state!=='approved'||replacePrevious||!!ocrUpdates.length)&&!!item.qualifier_reasons?.length&&<div>
              <p className="notice">{item.qualifier_reasons.join(' · ')}</p>
              <label className="check"><input type="checkbox" checked={verifiedQualifiers}
                onChange={e=>setVerifiedQualifiers(e.target.checked)}/>인용 원문에서 조건·예외의 적용 여부를 확인했습니다.</label>
              {!!clauseCandidates.length&&<small>근거에 추가하지 않은 후보가 있으면 검토 메모에 적용 여부를 남기세요.</small>}
            </div>}
            {needsOcrNumbers&&
              <label className="check"><input type="checkbox" checked={verifiedOcrNumbers}
                onChange={e=>setVerifiedOcrNumbers(e.target.checked)}/>원본 PDF에서 OCR 인식 날짜와 숫자를 확인했습니다.</label>}
            {prior?.state==='approved'&&item.progress!=='done'&&<label className="check"><input type="checkbox" checked={replacePrevious}
              onChange={e=>setReplacePrevious(e.target.checked)}/>승인 시 이전 의무 «{prior.data.action}»의 일정을 대체합니다.</label>}
            <div className="buttons">{['review','approved','rejected','retired'].filter(s=>{
              if(s==='retired') return !!item.schedule.dates;
              return item.progress!=='done'&&(s!==item.state||s==='approved'&&(replacePrevious||!!ocrUpdates.length));
            }).map(s=><button key={s} disabled={!note.trim()||s==='approved'&&(unsaved||!!item.qualifier_reasons?.length&&!verifiedQualifiers||!!ocrUpdates.length&&!verifiedOcrUpdates||needsOcrNumbers&&!verifiedOcrNumbers)} onClick={()=>act(async()=>{
              await api('/obligations/'+item.id+'/review',write('POST',{revision:item.revision,state:s,note,
                replace_previous:s==='approved'&&replacePrevious,confirm_ocr_numbers:s==='approved'&&verifiedOcrNumbers,
                confirm_clause_qualifiers:s==='approved'&&verifiedQualifiers,
                ocr_review_versions:s==='approved'&&verifiedOcrUpdates?item.ocr_review_versions??{}:{}}));await refresh();await load(contract.id,version.id,item.id);
            },'검토 상태를 저장했습니다.')}>{states[s]}</button>)}</div>
            {unsaved&&<p className="notice">수정한 의무를 저장한 뒤 승인할 수 있습니다.</p>}</section>}
          {item.state==='approved'&&canRecord&&<form className="actions" onSubmit={e=>{e.preventDefault();
          const chosenFile=new FormData(e.currentTarget).get('evidence_file');
          void act(async()=>{
            const info={revision:item.revision,state:progress,note,evidence,occurrence:occurrence||null};
            const endpoint='/obligations/'+item.id+'/progress';
            if(chosenFile instanceof File&&chosenFile.name) {
              const body=new FormData();body.append('info',JSON.stringify(info));body.append('file',chosenFile);
              await api(endpoint+'-with-file',{method:'POST',body});
            } else await api(endpoint,write('POST',info));
            await refresh();await load(contract.id,version.id,item.id,occurrence);
          },'이행 기록을 저장했습니다.');}}>
            <h3>이행 기록</h3>
            {!!occurrenceDates.length&&<label>반복 회차<select value={occurrence} onChange={e=>{
              setOccurrence(e.target.value);setProgress(initialProgress(item.schedule.occurrences?.[e.target.value]??item.progress));
            }}>{occurrenceDates.map(d=><option key={d} value={d}>{d} · {states[item.schedule.occurrences?.[d]??item.progress]}</option>)}</select></label>}
            <label>이행 상태<select value={progress} onChange={e=>setProgress(e.target.value)}>{['todo','doing','done','hold'].map(s=><option value={s} key={s}>{states[s]}</option>)}</select></label>
            <Field label="이행 메모" value={note} set={setNote} required/>
            <Field label="완료 증빙 번호 또는 링크" value={evidence} set={setEvidence}/>
            <label>증빙 파일<input key={item.id+'-'+item.revision} name="evidence_file" type="file" accept=".pdf,.png,.jpg,.jpeg,.txt"/></label>
            {progress==='done'&&<small>완료를 기록하려면 증빙 번호, 링크 또는 파일이 필요합니다.</small>}
            {progress==='done'&&!!ocrUpdates.length&&<p className="alert">완료 기록 전에 검토자가 최근 OCR 보정과 저장된 근거를 대조·확인해야 합니다.</p>}
            <button disabled={progress==='done'&&!!ocrUpdates.length}>이행 저장</button>
          </form>}
          <h3>변경 이력</h3><ul className="history">{item.history.map((h,i)=><li key={i}>{new Date(h.at).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})} · {h.by} · {states[h.action]??h.action}{h.occurrence&&' · '+h.occurrence}{h.note&&' · '+h.note}{h.evidence&&' · 증빙 '+h.evidence}{h.clause_qualifiers_checked&&' · 조건·예외 원문 확인'}{h.unlinked_clause_candidates?.length&&' · 근거에 연결하지 않은 후보 문단 '+h.unlinked_clause_candidates.join(', ')}
            {h.unlinked_clause_candidate_details?.map(candidate=><p className="muted" key={candidate.id}>문단 {candidate.id} · {candidate.reason}</p>)}
            {h.ocr_review_details?.map(update=><p className="muted" key={'ocr-'+update.id}>OCR 최신 보정 대조 · 문단 {update.id} · 근거 {update.cited_correction_ids.map(id=>id?'보정 '+id:'인식본').join(', ')} → 보정 {update.latest_correction_id}</p>)}
            {Object.entries(h.ocr_review_carried_versions??{}).map(([id,correction])=><p className="muted" key={'ocr-carried-'+id}>이전 OCR 보정 확인 유지 · 문단 {id} · 보정 {correction}</p>)}
            {h.attachment&&<button onClick={()=>act(()=>download('/obligations/'+item.id+'/evidence/'+h.attachment!.id,h.attachment!.filename))}>{h.attachment.filename} 받기</button>}
            {h.schedule_before&&h.schedule_proposed&&(' · 변경 전 '+(h.schedule_before.join(', ')||'미정')+' → 변경안 '+(h.schedule_proposed.join(', ')||'미정'))}</li>)}</ul></>}
        </section></div>
        <div className="desk supplementary"><section className="card"><h2>문서 버전 비교</h2>
          {contract.versions.length<2?<p>비교할 이전 문서가 없습니다.</p>:<VersionDiff key={version.id}
            previous={contract.versions.find(v=>v.number===version.number-1)} current={version}
            api={api} jump={jump} openPrior={(prior,block)=>act(async()=>{await load(contract.id,prior);jump(block);})}/>}
          {canReview&&<form onSubmit={e=>{e.preventDefault();const body=new FormData(e.currentTarget);void act(async()=>{const v=await api<{version:number}>('/contracts/'+contract.id+'/versions',{method:'POST',body});await load(contract.id,v.version);},'문서 버전을 추가했습니다.');}}>
            <label>새 버전 파일<input name="file" type="file" accept=".txt,.pdf,.docx" required/></label>
            <label className="check"><input type="checkbox" name="ocr" value="true"/>별도 OCR 처리본</label><button>버전 추가</button></form>}
        </section><section className="card"><h2>분석과 근거 검색</h2>
          <p>{version.job?states[version.job.state]:settings?.ready?'분석을 시작할 수 있습니다.':'모델 연결 설정이 필요합니다.'}</p>
          {version.job?.state==='failed'&&<p className="alert">{version.job.details.error==='JSONDecodeError'?'모델이 읽을 수 있는 형식으로 답하지 못했습니다.':'모델 연결 또는 근거 검증에 실패했습니다.'}</p>}
          {!!version.job?.details.retry_batches&&<p>문단별로 다시 분석한 묶음 {version.job.details.retry_batches}개 · 유효한 후보를 찾은 묶음 {version.job.details.recovered_batches??0}개</p>}
          {!!version.job?.details.issue_count&&<><p className="alert">분석 또는 근거 검증 누락 {version.job.details.issue_count}건을 수동으로 확인하세요.</p>
            <div className="buttons">{Array.from(new Set(version.job.details.issues?.flatMap(issue=>issue.blocks))).map(id=>
              <button key={id} onClick={()=>jump(id)}>문단 {id}</button>)}</div></>}
          {canReview&&version.job?.state==='waiting'&&!!version.job.details.issue_count&&
            <label className="check"><input type="checkbox" checked={partialReviewed} onChange={e=>setPartialReviewed(e.target.checked)}/>분석이 누락된 문단을 수동으로 검토했습니다.</label>}
          {settings?.external&&<label className="check"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/>이번 작업에 한해 OpenAI에 선택 버전 원문·OCR 보정, 문단 위치 및 입력한 질문을 전송하는 데 동의합니다.</label>}
          <div className="buttons">{canReview&&settings?.ready&&!['waiting','finished'].includes(version.job?.state??'')&&<button
            disabled={(settings.external&&!consent)||(isPendingAnalysis(version.job?.state)&&activeAnalysis!==false)} onClick={()=>act(async()=>{
            setConsent(false);setPartialReviewed(false);
            const queued=await api<{state:string;active:boolean}>('/versions/'+version.id+'/analyze',write('POST',{consent,background:true}));
            const [detail,summaries]=await Promise.all([api<Contract>('/contracts/'+contract.id),api<Summary[]>('/contracts')]);
            setContract(detail);setList(summaries);setActiveAnalysis(queued.active);
          },'분석 요청을 등록했습니다.')}>{version.job?.state==='failed'?'분석 재시도':isPendingAnalysis(version.job?.state)?
            activeAnalysis===false?'분석 이어서 실행':states[version.job!.state]:'모델 분석'}</button>}
          {canReview&&version.job?.state==='waiting'&&<button disabled={!!version.job.details.issue_count&&!partialReviewed} onClick={()=>act(async()=>{
            await api('/versions/'+version.id+'/finish-review',write('POST',{acknowledge_partial:partialReviewed}));await load(contract.id,version.id);
          },'모델 후보 검토를 마쳤습니다.')}>분석 검토 마치기</button>}</div>
          <form onSubmit={e=>{e.preventDefault();void act(async()=>{setConsent(false);setAnswer(null);setAnswer(await api<Answer>('/versions/'+version.id+'/ask',write('POST',{text:question,consent})));});}}>
            <Field label="질문" value={question} set={setQuestion} required/><button>근거 조회</button></form>
          {answer&&<div className="refs">{answer.verified_answer
            ?<><small>원문 인용 후보 · 적용 여부 확인 필요</small><blockquote>{answer.answer}</blockquote></>
            :<p>{answer.answer}</p>}
            {staleAnswer&&<p className="alert">조회 이후 OCR 보정이 갱신됐습니다. 다시 조회해 최신 보정을 확인하세요.</p>}
            {answer.refs?.map(r=><button key={r.id} onClick={()=>jump(r.id)}>문단 {r.id}{r.correction_id?' · OCR 보정 '+r.correction_id:r.source==='ocr'?' · OCR 인식본 · PDF 대조 필요':''} · {r.text}</button>)}
            {answer.items?.map((i,index)=><div key={index}>
              {i.date&&i.date+' · '}{i.action}{i.reason&&' · '+i.reason}{' '}
              {i.refs.map(r=><button key={referenceKey(r)} onClick={()=>jump(r.id)}>문단 {r.id}{r.correction_id&&' · OCR 보정 '+r.correction_id} · {r.quote}</button>)}
            </div>)}</div>}
        </section></div>
      </>}
      </fieldset>}
    </main>
  </>;
}
function ReviewQueue({entries,open}:{entries:ReviewEntry[]|null;open:(entry:ReviewEntry)=>void}) {
  const [type,setType]=useState<ReviewType|''>('');
  const [query,setQuery]=useState('');
  const queryText=normalizedSource(query);
  const visible=entries?.filter(entry=>(!type||entry.review_types?.includes(type))
    && normalizedSource([entry.title,entry.action,...entry.reasons].join(' ')).includes(queryText));
  return <section className="card">
    <h1>검토 대기함</h1>
    <div className="pair">
      <label>검토 유형<select value={type} onChange={event=>setType(event.target.value as ReviewType|'')}>
        <option value="">전체 유형</option>
        <option value="qualifier">조건·예외</option>
        <option value="deadline">기한 확인</option>
        <option value="ocr">OCR 날짜·숫자</option>
        <option value="analysis">모델 분석 완료</option>
      </select></label>
      <Field label="검토 항목 검색" value={query} set={setQuery}/>
    </div>
    {entries===null&&<p role="status">검토 항목을 불러오는 중입니다.</p>}
    {visible&&<p role="status">검토 항목 {visible.length}건</p>}
    {visible?.map(entry=><button className="contract-row" key={entry.key} onClick={()=>open(entry)}>
      <strong>{entry.title} v{entry.version} · {entry.action}</strong><span>{entry.reasons.join(' · ')}</span>
    </button>)}
    {visible?.length===0&&<p>조건에 맞는 검토 항목이 없습니다.</p>}
  </section>;
}

function normalizedSource(text:string) {
  return text.normalize('NFC').toLowerCase().trim().replace(/\s+/g,' ');
}

function matchesSource(block:Block,query:string) {
  return normalizedSource(block.text).includes(query)
    || normalizedSource(block.corrections?.at(-1)?.text??'').includes(query);
}

function SourceSearch({blocks,openBlock}:{blocks:Block[];openBlock:(id:number)=>void}) {
  const [input,setInput]=useState('');
  const [result,setResult]=useState<{query:string;index:number}|null>(null);
  const matches=React.useMemo(()=>{
    if(!result?.query) return [];
    return blocks.filter(block=>matchesSource(block,result.query));
  },[blocks,result?.query]);
  const activeIndex=matches.length?Math.min(result?.index??0,matches.length-1):0;

  function move(offset:number) {
    if(!result||!matches.length) return;
    const index=(activeIndex+offset+matches.length)%matches.length;
    setResult({...result,index});
    openBlock(matches[index].id);
  }

  return <form className="source-search" onSubmit={event=>{
    event.preventDefault();
    const query=normalizedSource(input);
    const first=query&&blocks.find(block=>matchesSource(block,query));
    setResult(query?{query,index:0}:null);
    if(first) openBlock(first.id);
  }}>
    <div className="bar">
      <Field label="현재 문서 버전에서 찾기" value={input} set={setInput}/>
      <button>원문 찾기</button>
    </div>
    {result&&<div className="bar">
      <p role="status">{matches.length
        ? (activeIndex+1)+' / '+matches.length+' 문단 · 문단 '+matches[activeIndex].id
        : '일치하는 문단이 없습니다.'}</p>
      {matches.length>1&&<><button type="button" onClick={()=>move(-1)}>이전 결과</button>
        <button type="button" onClick={()=>move(1)}>다음 결과</button></>}
    </div>}
  </form>;
}

function SourceBlock({block,highlighted,references,canReference,add,saveCorrection,compare}:{
  block:Block;highlighted:boolean;references:Ref[];canReference:boolean;add:(ref:Ref)=>void;
  saveCorrection?:(text:string,reason:string,previous:number|null)=>Promise<void>;
  compare?:()=>void;
}) {
  const latest=block.corrections?.at(-1);
  const [open,setOpen]=useState(false);
  const [corrected,setCorrected]=useState('');
  const [reason,setReason]=useState('');
  const [selectionNote,setSelectionNote]=useState('');
  const correctionLabel=React.useId();
  const paragraph=React.useRef<HTMLParagraphElement>(null);
  const whole:Ref={id:block.id,quote:block.text,start:0};
  const chosen=references.some(ref=>referenceKey(ref)===referenceKey(whole));
  function selectText() {
    const selection=window.getSelection();
    const container=paragraph.current;
    if(!container||!selection||selection.rangeCount!==1) return;
    const range=selection.getRangeAt(0);
    const quote=range.toString();
    if(!quote.trim()||!container.contains(range.startContainer)||!container.contains(range.endContainer)) {
      setSelectionNote('현재 문단에서 인용할 글을 드래그해 선택하세요.');
      return;
    }
    const prefix=document.createRange();
    prefix.selectNodeContents(container);
    prefix.setEnd(range.startContainer,range.startOffset);
    add({id:block.id,quote,start:Array.from(prefix.toString()).length});
    setSelectionNote('');
    selection.removeAllRanges();
  }
  const cited=highlighted?references.find(ref=>!ref.correction_id):undefined;
  const characters=Array.from(block.text);
  const start=cited?.start??0;
  const end=start+Array.from(cited?.quote??'').length;
  return <article id={'block-'+block.id} className={highlighted?'highlight':''}>
    <div className="bar"><small>{block.page&&block.page+'쪽 · '}문단 {block.id}{block.source==='ocr'&&' · OCR 인식'}</small>
      {compare&&<button type="button" onClick={compare}>문단 {block.id} PDF 대조</button>}
      {canReference&&<button type="button" aria-pressed={chosen} onClick={()=>add(whole)}>근거 {chosen?'제외':'선택'}</button>}</div>
    <p ref={paragraph}>{cited?<>{characters.slice(0,start).join('')}<mark>{characters.slice(start,end).join('')}</mark>{characters.slice(end).join('')}</>:block.text}</p>
    {canReference&&<button type="button" onMouseDown={e=>e.preventDefault()} onClick={selectText}>선택한 구절 추가</button>}
    {selectionNote&&<p role="status">{selectionNote}</p>}
    {block.source==='ocr'&&<>
      {!!block.corrections?.length&&<details open={highlighted&&references.some(ref=>!!ref.correction_id)}>
        <summary>OCR 보정 이력 {block.corrections.length}건</summary>
        {block.corrections.map(entry=><div key={entry.id}>
          <small>보정 {entry.id} · {entry.by} · {entry.reason}</small><p>{entry.text}</p>
          {canReference&&<button type="button" onClick={()=>add({id:block.id,quote:entry.text,start:0,correction_id:entry.id})}>보정 {entry.id} 근거 선택</button>}
        </div>)}
      </details>}
      {saveCorrection&&<button type="button" onClick={()=>{setOpen(!open);setCorrected(latest?.text??block.text);setReason('');}}>OCR 보정 {open?'닫기':'기록'}</button>}
      {open&&saveCorrection&&<form onSubmit={e=>{e.preventDefault();void saveCorrection(corrected,reason,latest?.id??null);}}>
        <label htmlFor={correctionLabel}>보정 텍스트</label>
        <textarea id={correctionLabel} value={corrected} onChange={e=>setCorrected(e.target.value)} maxLength={5000} rows={4} required/>
        <Field label="원본 대조 사유" value={reason} set={setReason} required/>
        <button disabled={corrected===(latest?.text??block.text)}>보정 저장</button>
      </form>}
    </>}
  </article>;
}
function NumericText({text}:{text:string}) {
  return <p className="numeric-text">{numericSegments(text).map((part,index)=>
    part.numeric?<mark key={index}>{part.text}</mark>:part.text
  )}</p>;
}

function OcrComparison({version,block,token,references}:{
  version:number;block:Block;token:string;references:Ref[];
}) {
  const latest=block.corrections?.at(-1);
  const compared=(block.corrections??[]).filter(entry=>
    entry.id===latest?.id||references.some(ref=>ref.correction_id===entry.id));
  return <section id="ocr-comparison" className="ocr-comparison" aria-label="OCR 날짜·금액 원본 대조">
    <h3>문단 {block.id} · 날짜·금액 대조</h3>
    <div className="ocr-comparison-grid">
      <div><h4>원본 PDF 영역</h4><Region version={version} block={block.id} token={token}/></div>
      <div>
        <h4>OCR 인식 결과</h4><NumericText text={block.text}/>
        {compared.map(entry=>{
          const changes=numericChanges(block.text,entry.text);
          return <React.Fragment key={entry.id}>
            <h4>{entry.id===latest?.id?'최근 보정 ':'근거로 선택한 보정 '}{entry.id}</h4>
            <NumericText text={entry.text}/>
            {!!changes.length&&<><p className="notice">OCR 인식 결과와 숫자 표현이 다릅니다. PDF 원본을 확인하세요.</p>
              <ul>{changes.map(({kind,before,after})=><li key={kind}>{numericLabels[kind]} 인식값 {before.join(', ')||'없음'} → 보정값 {after.join(', ')||'없음'}</li>)}</ul></>}
          </React.Fragment>;
        })}
      </div>
    </div>
  </section>;
}

function Region({version,block,token}:{version:number;block:number;token:string}) {
  const [image,setImage]=useState<string|null>(null);
  const [failed,setFailed]=useState(false);
  useEffect(()=>{
    const abort=new AbortController();
    let url:string|undefined;
    setImage(null);setFailed(false);
    void fetch('/api/versions/'+version+'/regions/'+block,{headers:{Authorization:'Bearer '+token},signal:abort.signal})
      .then(response=>{if(!response.ok) throw new Error();return response.blob();})
      .then(blob=>{if(!abort.signal.aborted){url=URL.createObjectURL(blob);setImage(url);}})
      .catch(()=>{if(!abort.signal.aborted) setFailed(true);});
    return ()=>{abort.abort();if(url) URL.revokeObjectURL(url);};
  },[version,block,token]);
  return image?<img className="region" alt={'PDF 원문 문단 '+block+' 강조 영역'} src={image}/>:<p>{failed?'PDF 미리보기를 열 수 없습니다.':'PDF 영역을 불러오는 중입니다.'}</p>;
}
function Admin({api,contracts,act}:{api:Api;contracts:Summary[];act:(fn:()=>Promise<void>,message?:string)=>Promise<void>}) {
  const [accounts,setAccounts]=useState<Member[]>([]);
  const [contract,setContract]=useState('');
  const [access,setAccess]=useState<{owner:number;members:number[]}|null>(null);
  const [activity,setActivity]=useState<Activity|null>(null);
  const loadAccounts=async()=>setAccounts(await api<Member[]>('/admin/users'));
  const loadAccess=async(id:string)=>setAccess(id?await api<{owner:number;members:number[]}>('/admin/contracts/'+id+'/access'):null);
  useEffect(()=>{void act(async()=>{await Promise.all([loadAccounts(),api<Activity>('/admin/activity').then(setActivity)]);});},[]);
  return <section className="actions"><h2>사용자 및 계약 접근</h2>
    <form onSubmit={e=>{
      e.preventDefault(); const form=e.currentTarget;
      const data=Object.fromEntries(new FormData(form));
      void act(async()=>{await api('/admin/users',write('POST',data));form.reset();await loadAccounts();},'계정을 만들었습니다.');
    }}>
      <div className="pair"><label>새 계정명<input name="name" required/></label>
      <label>초기 비밀번호<input type="password" name="password" minLength={12} required/></label></div>
      <label>역할<select name="role"><option value="viewer">열람자</option><option value="assignee">담당자</option><option value="reviewer">검토자</option><option value="admin">관리자</option></select></label>
      <button>계정 추가</button>
    </form>
    <label>접근을 관리할 계약<select value={contract} onChange={e=>{const selection=e.target.value;setContract(selection);void act(()=>loadAccess(selection));}}>
      <option value="">계약 선택</option>{contracts.map(c=><option key={c.id} value={c.id}>{c.info.title}</option>)}
    </select></label>
    <ul>{accounts.map(member=><li key={member.id}>{member.name} · {({admin:'관리자',reviewer:'검토자',assignee:'담당자',viewer:'열람자'} as Record<string,string>)[member.role]}
      {access&&contract&&member.role!=='admin'&&member.id!==access.owner&&<button onClick={()=>act(async()=>{
        await api('/admin/contracts/'+contract+'/access/'+member.id,{method:access.members.includes(member.id)?'DELETE':'PUT'});
        await loadAccess(contract);
      },'접근 권한을 변경했습니다.')}>{access.members.includes(member.id)?'접근 철회':'접근 부여'}</button>}</li>)}</ul>
    {activity&&<><h2>달력과 분석 실행</h2><p>{activity.calendar.version} · 토·일 휴무. 지정 휴일은 의무 검토에서 관리합니다.</p>
      {activity.evaluation&&<p>합성 {activity.evaluation.device==='cuda'?'GPU':'CPU'} 시험 {activity.evaluation.count}건 · 의무 추출 F1 기본 {activity.evaluation.base?.toFixed(2)??'미정'} · LoRA {activity.evaluation.lora?.toFixed(2)??'미정'}</p>}
      {activity.analyses.length===0?<p>분석 실행 기록이 없습니다.</p>:<ul>{activity.analyses.map(run=><li key={run.id}>{run.title} v{run.version} · {states[run.state]} · {run.model}</li>)}</ul>}</>}
  </section>;
}
function CalendarAdmin({profiles,api,act,reload,open}:{
  profiles:CalendarProfile[];api:Api;act:(fn:()=>Promise<void>,message?:string)=>Promise<void>;
  reload:()=>Promise<void>;open:(item:CalendarImpact['items'][number])=>void;
}) {
  const [chosen,setChosen]=useState<number|null>(null);
  const [name,setName]=useState('');
  const [weekend,setWeekend]=useState<number[]>([5,6]);
  const [holidays,setHolidays]=useState<string[]>([]);
  const [impact,setImpact]=useState<CalendarImpact|null>(null);
  const latest=profiles.filter((profile,i)=>profiles.findIndex(p=>p.name_key===profile.name_key)===i);
  function useProfile(profile?:CalendarProfile) {
    setChosen(profile?.id??null);setName(profile?.name??'');
    setWeekend(profile?.weekend??[5,6]);setHolidays(profile?.holidays??[]);setImpact(null);
  }
  return <section className="actions"><h2>영업일 달력 관리</h2>
    <form onSubmit={e=>{e.preventDefault();void act(async()=>{
      const profile=await api<CalendarProfile>('/admin/calendars',write('POST',{name,weekend,holidays,previous_id:chosen}));
      await reload();useProfile(profile);
      setImpact(await api<CalendarImpact>('/admin/calendars/'+profile.id+'/impact'));
    },'달력 버전을 저장했습니다.');}}>
      <label>달력 원본<select value={chosen??''} onChange={e=>useProfile(latest.find(p=>p.id===Number(e.target.value)))}>
        <option value="">새 달력 만들기</option>{latest.map(profile=><option value={profile.id} key={profile.id}>{profile.name} v{profile.revision}</option>)}
      </select></label>
      <label>달력 이름<input value={name} disabled={!!chosen} onChange={e=>setName(e.target.value)} maxLength={120} required/></label>
      <fieldset><legend>휴무 요일</legend><div className="buttons">{['월','화','수','목','금','토','일'].map((label,i)=>
        <label className="check" key={i}><input type="checkbox" checked={weekend.includes(i)} onChange={()=>
          setWeekend(days=>days.includes(i)?days.filter(d=>d!==i):[...days,i])}/>{label}</label>)}</div></fieldset>
      <HolidayField value={holidays} set={setHolidays}/>
      <div className="buttons"><button disabled={!name.trim()||weekend.length===7}>{chosen?'새 버전 저장':'달력 만들기'}</button>
        {chosen&&<button type="button" onClick={()=>act(async()=>setImpact(await api<CalendarImpact>('/admin/calendars/'+chosen+'/impact')))}>
          재검토 대상 확인</button>}</div>
    </form>
    {impact&&<>{impact.items.length?<><p>{impact.calendar}를 적용하면 아래 일정이 달라집니다. 의무에서 달력 버전을 변경하고 재승인하세요.</p>
      <ul>{impact.items.map(entry=><li key={entry.id}><button onClick={()=>open(entry)}>{entry.title} · {entry.action}</button> {entry.before.join(', ')||'미정'} → {entry.after.join(', ')||'미정'}</li>)}</ul></>:
      <p>날짜가 달라지는 승인 의무가 없습니다.</p>}</>}
  </section>;
}
function HolidayField({value,set}:{value:string[];set:(value:string[])=>void}) {
  const [day,setDay]=useState('');
  return <div><Field label="사용자 달력 휴일" type="date" value={day} set={setDay}/>
    <button type="button" disabled={!day||value.includes(day)} onClick={()=>{set([...value,day]);setDay('');}}>휴일 추가</button>
    {value.map(d=><button type="button" key={d} onClick={()=>set(value.filter(v=>v!==d))}>{d} 제거</button>)}</div>;
}
function RelativeEvents({draft,setDraft}:{draft:Draft;setDraft:React.Dispatch<React.SetStateAction<Draft>>}) {
  const policy=draft.rule.event_policy??'single';
  const options=draft.rule.event_options??[];
  function setDate(name:string,date:string) {
    if(!name) return;
    setDraft(current=>{
      const events={...current.events};
      if(date) events[name]=date;else delete events[name];
      return {...current,events};
    });
  }
  return <>
    <label>기준 사건 계산 방식<select value={policy} onChange={e=>{
      const value=e.target.value;
      setDraft(current=>({...current,rule:{...current.rule,event_policy:value,
        event_options:options.length?options:[draft.rule.event??'','']}}));
    }}>
      <option value="single">하나의 사건</option><option value="all_latest">모든 사건 중 가장 늦은 날</option>
      <option value="any_earliest">모든 사건 중 가장 이른 날</option>
    </select></label>
    {policy==='single'?<>
      <Field label="기준 사건" value={draft.rule.event??''} set={event=>setDraft(current=>({...current,rule:{...current.rule,event}}))}/>
      <Field label="발생일" type="date" value={draft.events[draft.rule.event??'']??''} set={date=>setDate(draft.rule.event??'',date)}/>
    </>:<>
      {options.map((name,index)=><React.Fragment key={index}>
        <Field label={'기준 사건 '+(index+1)} value={name} required set={value=>setDraft(current=>({...current,rule:{
          ...current.rule,event_options:options.map((label,i)=>i===index?value:label)
        }}))}/>
        <Field label={'발생일 '+(index+1)} type="date" value={draft.events[name]??''} set={date=>setDate(name,date)}/>
        {options.length>2&&<button type="button" onClick={()=>setDraft(current=>({...current,rule:{
          ...current.rule,event_options:options.filter((_,i)=>i!==index)
        }}))}>사건 {index+1} 제거</button>}
      </React.Fragment>)}
      {options.length<5&&<button type="button" onClick={()=>setDraft(current=>({...current,rule:{
        ...current.rule,event_options:[...options,'']
      }}))}>기준 사건 추가</button>}
    </>}
  </>;
}
function VersionDiff({previous,current,api,jump,openPrior}:{
  previous?:Version;current:Version;api:Api;jump:(id:number)=>void;openPrior:(version:number,block:number)=>void;
}) {
  const [diff,setDiff]=useState<Comparison|null>(null);
  const [error,setError]=useState('');
  useEffect(()=>{
    if(!previous) return;
    let active=true;
    api<Comparison>('/versions/'+current.id+'/comparison').then(result=>{if(active) setDiff(result);})
      .catch((reason:Error)=>{if(active) setError(reason.message);});
    return ()=>{active=false;};
  },[current.id,previous?.id]);
  if(!previous) return <p>직전 문서 버전이 없습니다.</p>;
  const linked=new Set(current.obligations.map(o=>o.data.previous_id));
  const priorApproved=previous.obligations.filter(o=>['approved','superseded','retired'].includes(o.state));
  const compare=(draft:Draft)=>[draft.action,draft.party,draft.condition,draft.deadline_text].filter(Boolean).join(' · ');
  const labels={added:'추가 후보',removed:'삭제 후보',changed:'변경 후보'};
  return <><p>v{previous.number} → v{current.number}</p>
    {error&&<p role="alert">{error}</p>}
    {!diff&&!error&&<p>변경 범위를 불러오는 중입니다.</p>}
    {diff&&(!diff.ops.length?<p>문단 순서와 텍스트가 일치합니다.</p>:
      <details><summary>변경 범위 {diff.ops.length}곳</summary>{diff.ops.map((op,index)=><section key={index} className="actions">
        <strong>{labels[op.kind]}</strong>
        <div className="pair">
          <div>{op.before.map(b=><p key={b.id}><button onClick={()=>openPrior(previous.id,b.id)}>이전 문단 {b.id}</button> {b.text}</p>)}</div>
          <div>{op.after.map(b=><p key={b.id}><button onClick={()=>jump(b.id)}>현재 문단 {b.id}</button> {b.text}</p>)}</div>
        </div></section>)}</details>)}
    <ul>{current.obligations.filter(o=>o.state!=='rejected').map(o=>{
      const prior=priorApproved.find(item=>item.id===o.data.previous_id);
      return <li key={'current'+o.id}>{prior?'연결된 의무 · '+compare(prior.data)+' → '+compare(o.data):'추가 또는 연결 검토 · '+compare(o.data)}</li>;
    })}{priorApproved.filter(o=>o.state==='approved'&&!linked.has(o.id)).map(o=><li key={'prior'+o.id}>삭제 또는 연결 검토 · {compare(o.data)}</li>)}</ul></>;
}
createRoot(document.getElementById('root')!).render(<App/>);
