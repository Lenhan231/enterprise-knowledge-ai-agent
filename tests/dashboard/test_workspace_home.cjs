const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('src/app/static/app.js','utf8');
function workspace(role='operations') {
  const nodes=new Map(),shows=[];
  const node=id=>{
    if(!nodes.has(id))nodes.set(id,{id,hidden:false,dataset:{},attrs:{},classList:{add(){},remove(){},toggle(){}},
      setAttribute(k,v){this.attrs[k]=v;},getAttribute(k){return this.attrs[k];},querySelectorAll(){return [];},replaceChildren(){},addEventListener(){}});
    return nodes.get(id);
  };
  const tabs=['dashboard','knowledge','general-chat','upload','invoice-review','processing'];
  const buttons=tabs.map(name=>{const n=node('tab-button-'+name);n.dataset.tabTarget=name;n.attrs['aria-controls']='tab-'+name;return n;});
  const panels=tabs.map(name=>node('tab-'+name));
  const permissions={operations:['view_corpus','ask_documents','view_analytics'],employee:['view_corpus','ask_documents']}[role]||[];
  const context=vm.createContext({currentUser:{role,permissions},activeTab:'home',setTimeout:()=>1,clearTimeout(){},countUp(){},
    $:selector=>selector.startsWith('[data-tab-target=') ? buttons.find(b=>b.dataset.tabTarget===selector.split('"')[1]) : node(selector.replace(/^#/,'')),
    document:{querySelectorAll:s=>s==='.workspace-tab'?buttons:panels},
    window:{businessOverview:{show:allowed=>shows.push(['home',allowed])},dashboardWorkspace:{show:()=>shows.push(['dashboard'])},reportWorkspace:{show:()=>shows.push(['reports'])}}});
  vm.runInContext(source.slice(source.indexOf('function selectWorkspaceTab('),source.indexOf('$("#workspace-home-link").addEventListener')),context);
  return {context,node,buttons,panels,shows};
}
test('login lands on chat; the hidden overview, dashboard and reports cannot be opened',()=>{
  const env=workspace();env.context.syncWorkspaceTabs();
  const onlyChat=()=>{
    assert.equal(env.context.activeTab,'general-chat');
    assert.equal(env.node('tab-general-chat').hidden,false);
    assert.equal(env.node('workspace-home').hidden,true);
    assert(env.panels.filter(p=>p.id!=='tab-general-chat').every(p=>p.hidden));
  };
  onlyChat();
  assert.equal(env.buttons.find(b=>b.dataset.tabTarget==='general-chat').tabIndex,0);
  for(const hidden of ['home','dashboard','knowledge']){env.context.selectWorkspaceTab(hidden);onlyChat();}
  assert.deepEqual(env.shows,[]);
});
test('only an administrator gets the invoice tab',()=>{
  const env=workspace();const tab=env.buttons.find(b=>b.dataset.tabTarget==='invoice-review');
  for(const [role,permissions,hidden] of [['admin',['ask_documents','upload_documents'],false],['admin',['ask_documents'],true],['operations',['ask_documents','upload_documents'],true]]){
    env.context.syncWorkspaceTabs({role,permissions});assert.equal(tab.hidden,hidden,role);
  }
  env.context.currentUser={role:'admin',permissions:['ask_documents','upload_documents']};
  env.context.syncWorkspaceTabs();env.context.selectWorkspaceTab('invoice-review');
  assert.equal(env.node('tab-invoice-review').hidden,false);
});
test('slow login metadata does not reveal report headers',async()=>{
  const env=workspace();let resolve;
  Object.assign(env.context,{sessionSubject:'previous',sessionGeneration:1,activeTab:'dashboard',
    chooseBackend(){},backendTimer:1,clearInvoiceReviewCaches(){},resetConversationState(){},
    loadCorpusStats:()=>new Promise(done=>{resolve=done;})});
  const start=source.indexOf('async function loadWorkspace('),end=source.indexOf('$("#workspace-tabs").addEventListener',start);
  vm.runInContext(source.slice(start,end),env.context);
  const pending=env.context.loadWorkspace({username:'new-user',role:'operations',permissions:['view_corpus','ask_documents','view_analytics']});
  assert.equal(env.node('.intro').hidden,true);
  assert.equal(env.node('.agent-overview').hidden,true);
  assert.equal(env.node('.stats').hidden,true);
  resolve();await pending;
  assert.equal(env.node('.intro').hidden,true);
  assert.deepEqual(env.shows,[]);
});
test('a role without analytics lands on its first allowed tab, never a blank home or Reports',()=>{
  const env=workspace('employee');env.context.syncWorkspaceTabs();
  assert.equal(env.context.activeTab,'general-chat');
  assert.equal(env.node('tab-general-chat').hidden,false);
  assert.equal(env.node('workspace-home').hidden,true);
  assert.equal(env.buttons.find(b=>b.dataset.tabTarget==='knowledge').hidden,true,'Reports needs view_analytics like its API');
  assert.deepEqual(env.shows,[]);
  env.context.selectWorkspaceTab('dashboard');
  assert.equal(env.context.activeTab,'general-chat');
  env.context.currentUser=null;
  env.context.selectWorkspaceTab('home');
  assert.deepEqual(env.shows,[]);
});
test('a different login starts at chat and home is outside dashboard markup',()=>{
  assert.match(source,/let activeTab = "home"/);
  const start=source.indexOf('async function loadWorkspace('),end=source.indexOf('  if (hasPermission(user, "upload_documents"))',start);
  const env=workspace();Object.assign(env.context,{sessionSubject:'previous',sessionGeneration:1,activeTab:'dashboard',
    chooseBackend(){},backendTimer:1,clearInvoiceReviewCaches(){},resetConversationState(){},setInterval(){}});
  vm.runInContext(source.slice(start,end)+'}',env.context);
  env.context.loadWorkspace({username:'new-user',role:'operations',permissions:['view_corpus','ask_documents','view_analytics']});
  assert.equal(env.context.activeTab,'general-chat');
  const html=fs.readFileSync('src/app/static/index.html','utf8');
  assert(!html.includes('data-tab-target="home"'));
  assert(!html.includes('id="dw-overview"'));
  assert(html.indexOf('id="workspace-home"')<html.indexOf('id="tab-dashboard"'));
  assert(html.indexOf('/static/business-overview.js')<html.indexOf('/static/app.js'));
});
test('a 403 chat error says the user lacks access; other errors keep the service message',()=>{
  const start=source.indexOf('function renderChatTranscript('),end=source.indexOf('\n}\n',start)+2;
  const made=[],el=()=>{const e={dataset:{},append(){},innerHTML:''};made.push(e);return e;};
  const context=vm.createContext({document:{createElement:el},escapeHtml:s=>String(s),displayName:(_,v)=>v});
  vm.runInContext(source.slice(start,end),context);
  const root={replaceChildren(){},append(){}};
  context.renderChatTranscript(root,[{id:1,mode:'auto',question:'q',state:'error',error:'Forbidden',errorStatus:403}],false);
  assert.match(made.at(-1).innerHTML,/không có quyền/);
  assert.doesNotMatch(made.at(-1).innerHTML,/service configuration|error-message|role="alert"/);
  context.renderChatTranscript(root,[{id:2,mode:'auto',question:'q',state:'error',error:'Server error',errorStatus:500}],false);
  assert.match(made.at(-1).innerHTML,/class="error-message" role="alert">Server error\. Please check service configuration/);
  const announce=source.slice(source.indexOf('function announceTurn('),source.indexOf('\n}\n',source.indexOf('function announceTurn('))+2);
  const announcer={textContent:''};
  vm.runInContext(announce,Object.assign(context,{$:()=>announcer,document:{querySelector:()=>null}}));
  context.announceTurn({id:1,state:'error',errorStatus:403});
  assert.equal(announcer.textContent,'Bạn không có quyền xem dữ liệu này.');
  context.announceTurn({id:2,state:'error',errorStatus:500});
  assert.equal(announcer.textContent,'The answer could not be completed');
});
test('an empty chat shows the document count and never mentions sales data',async()=>{
  const start=source.indexOf('async function loadWorkspace('),end=source.indexOf('$("#workspace-tabs").addEventListener',start);
  const corpus=source.slice(source.indexOf('function renderCorpus('),source.indexOf('function renderParsedChunkInspector('));
  for (const [role,permissions] of [['employee',['view_corpus','ask_documents']],['admin',['view_corpus','ask_documents','view_analytics']]]) {
    const env=workspace();
    Object.assign(env.context,{sessionSubject:'previous',sessionGeneration:1,chooseBackend(){},backendTimer:1,clearInvoiceReviewCaches(){},resetConversationState(){},loadCorpusStats:async()=>{},hasPermission:undefined,formatNumber:String});
    vm.runInContext(source.slice(start,end)+source.slice(source.indexOf('function hasPermission('),source.indexOf('function syncWorkspaceTabs('))+corpus,env.context);
    await env.context.loadWorkspace({username:role,role,permissions});
    assert.equal(env.node('general-chat-question').placeholder.includes('sales data'),false,role);
    env.context.document.querySelector=()=>env.node('status-dot');
    env.context.renderCorpus({documents:[],document_count:8,chunk_count:1});
    assert.equal(env.node('chat-library-head').innerHTML,'<strong>8 documents</strong> are ready to ask.',role);
  }
});
test('a withheld answer says so in the language of the answer; only admins get the draft',()=>{
  const grab=(head,close)=>{const i=source.indexOf(head);return source.slice(i,source.indexOf(close,i)+close.length);};
  const context=vm.createContext({escapeHtml:String,formatNumber:String,SEAL_MARK:''});
  vm.runInContext([grab('const VI_LETTERS','\n'),grab('const OUTCOME_TEXT','\n};\n'),grab('function answerOutcome(','\n}\n'),
    'const titles={vi:OUTCOME_TEXT.vi.withheldTitle,en:OUTCOME_TEXT.en.withheldTitle};this.titles=titles;'].join('\n'),context);
  const outcome=(answer,extra)=>context.answerOutcome({answer,claim_verification:{status:'rejected',reason:'x'},...extra},[{id:'S1'}]);
  assert.equal(outcome('Chưa hiển thị câu trả lời').title,context.titles.vi);
  assert.equal(outcome('Answer withheld').title,context.titles.en);
  assert.equal(outcome('Answer withheld').badge,'');
  assert.match(outcome('Answer withheld',{withheld_draft:'the draft'}).badge,/not shown to users.*the draft/);
});
test('Sales route is greyed for roles without analytics and follows the signed-in user',async()=>{
  const start=source.indexOf('async function loadWorkspace('),end=source.indexOf('$("#workspace-tabs").addEventListener',start);
  const env=workspace();const changes=[];
  Object.assign(env.context,{sessionSubject:'x',sessionGeneration:1,chooseBackend(){},backendTimer:1,clearInvoiceReviewCaches(){},resetConversationState(){},loadCorpusStats:async()=>{},Event:class{constructor(t){this.type=t;}}});
  vm.runInContext(source.slice(start,end),env.context);
  const mode=env.node('general-chat-mode'),sales=env.node("general-chat-mode option[value='sql']");
  mode.dispatchEvent=e=>changes.push(e.type);
  mode.value='sql';
  await env.context.loadWorkspace({username:'viewer',role:'employee',permissions:['view_corpus','ask_documents']});
  assert.equal(sales.disabled,true);assert.match(sales.title,/analytics/);
  assert.equal(mode.value,'auto');assert.deepEqual(changes,['change']);
  await env.context.loadWorkspace({username:'admin',role:'admin',permissions:['view_corpus','ask_documents','view_analytics']});
  assert.equal(sales.disabled,false);assert.equal(sales.hidden,false);assert.equal(sales.title,'');
  mode.value='sql';
  await env.context.loadWorkspace({username:'ops',role:'operations',permissions:['view_corpus','ask_documents','view_analytics']});
  assert.equal(sales.hidden,true,'Sales is offered to administrators only');assert.equal(mode.value,'auto');
  await env.context.loadWorkspace({username:'viewer2',role:'employee',permissions:['view_corpus','ask_documents']});
  assert.equal(sales.disabled,true,'a later login in the same page re-applies the restriction');
});
test('route menu shows a disabled Sales item that clicks and arrow keys skip',()=>{
  const start=source.indexOf('(() => {\n  const select = document.getElementById("general-chat-mode");'),end=source.indexOf('})();',start)+5;
  const el=(extra={})=>{const h={};return Object.assign({hidden:false,attrs:{},dataset:{},classList:{add(){},remove(){},toggle(){}},
    setAttribute(k,v){this.attrs[k]=v;},addEventListener(t,f){h[t]=f;},fire(t,e){return h[t](e);},focus(){doc.activeElement=this;},closest(){return this;}},extra);};
  const doc={activeElement:null,addEventListener(){}};
  const options=[{value:'auto',textContent:'Auto',selected:true,disabled:false,title:''},{value:'knowledge',textContent:'Documents only',selected:false,disabled:false,title:''},
    {value:'sql',textContent:'Sales data',selected:false,disabled:true,title:'Requires analytics access'}];
  const select=el({options,get selectedIndex(){return options.findIndex(o=>o.selected);},get value(){return options.find(o=>o.selected).value;},
    set value(v){options.forEach(o=>o.selected=o.value===v);},dispatchEvent(){},closest:()=>el({after(){}})});
  let items=[];
  const menu=el({hidden:true,querySelector:s=>items.find(i=>s.includes('aria-checked')&&i.dataset.value===select.value),querySelectorAll:s=>items.filter(i=>!s.includes(':not(:disabled)')||!i.disabled)});
  Object.defineProperty(menu,'innerHTML',{set(html){this.html=html;items=[...html.matchAll(/data-value="([^"]+)"([^>]*)>/g)].map(m=>el({dataset:{value:m[1]},disabled:/ disabled/.test(m[2])}));}});
  const pill=el(),wrap=el({contains:()=>false,querySelector:s=>s==='.route-pill'?pill:s==='.route-menu'?menu:el()});
  Object.assign(doc,{getElementById:id=>id==='general-chat-mode'?select:el({value:''}),createElement:()=>wrap});
  vm.runInContext(source.slice(start,end),vm.createContext({document:doc,escapeHtml:String,MutationObserver:class{observe(){}},setTimeout,Event:class{}}));
  pill.fire('click',{stopPropagation(){}});
  assert.match(menu.html,/data-value="sql" disabled aria-disabled="true" title="Requires analytics access"/);
  const sales=items.find(i=>i.dataset.value==='sql');
  menu.fire('click',{target:sales,stopPropagation(){}});
  assert.equal(select.value,'auto','a disabled item does not change the route');
  items.find(i=>i.dataset.value==='knowledge').focus();
  menu.fire('keydown',{key:'ArrowDown',preventDefault(){}});
  assert.notEqual(doc.activeElement,sales,'arrow keys skip the disabled item');
  options[2].disabled=false;pill.fire('click',{stopPropagation(){}});pill.fire('click',{stopPropagation(){}});
  menu.fire('click',{target:items.find(i=>i.dataset.value==='sql'),stopPropagation(){}});
  assert.equal(select.value,'sql','an enabled Sales item can be chosen (admin)');
});
test('administrators never get the quick PDF button; an uploader gets it for a PDF',()=>{
  const env=workspace(),grab=name=>source.slice(source.indexOf(`function ${name}(`),source.indexOf('\n}\n',source.indexOf(`function ${name}(`))+2);
  vm.runInContext(grab('hasPermission')+grab('updateQuickPdfButton'),env.context);
  for(const [role,name,hidden] of [['admin','a.pdf',true],['document_uploader','a.pdf',false],['document_uploader','a.docx',true]]){
    env.context.currentUser={role,permissions:['upload_documents','classify_documents']};env.node('upload-file').files=[{name}];
    env.context.updateQuickPdfButton();assert.equal(env.node('quick-pdf-button').hidden,hidden,role+name);
  }
});
