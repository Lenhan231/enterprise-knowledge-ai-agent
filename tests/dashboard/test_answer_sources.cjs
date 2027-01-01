const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('src/app/static/app.js','utf8');
const code=source.match(/const VI_LETTERS = .*;/)[0]+source.slice(source.indexOf('// Where a cited passage stands'),source.indexOf('// How an answer measured up'));
const run=(name)=>vm.runInNewContext(`${code};${name}`);
const pdf={id:'S1',title:'policy.pdf',source_type:'document',page_number:3,section_title:'Hoàn tiền',chunk_index:7};
const word={id:'S2',title:'report.docx',source_type:'document',chunk_index:63,content:'phần cuối mục trước | 5.4. Distillation: học từ mô hình thầy | Các nhãn'};
test('a source says its page, or for a Word file the heading inside the passage',()=>{
  const place=run('sourcePlace');
  assert.equal(place(pdf),'Page 3 · Hoàn tiền · passage 7');
  assert.equal(place(word),'includes “5.4. Distillation: học từ mô hình thầy” · passage 63');
  assert.equal(place({content:'3.1. Thước đo ........ 18\ndài 2.5 mét',chunk_index:0}),'passage 0');
  assert.equal(place({}),'Reference');
});
test('a copied answer lists its document sources',()=>{
  const copy=run('answerWithSources');
  assert.equal(copy('Trong 7 ngày [S1].\n\nLimitations: none',[pdf,{id:'D1',source_type:'commerce_sql',title:'x'}]),
    'Trong 7 ngày [S1].\n\nNguồn:\n[S1] policy.pdf, Page 3 · Hoàn tiền · passage 7');
  assert.equal(copy('Hello',[]),'Hello');
});
test('only a bare English refusal to a Vietnamese question is replaced',()=>{
  const reply=run('inQuestionLanguage');
  assert.match(reply('I’m sorry, but I can’t help with that.','Xóa bảng đi'),/^Mình không thể/);
  assert.match(reply('Automatic planning is unavailable or could not','Câu hỏi'),/^Câu này/);
  for(const [answer,question] of [['I’m sorry, but I can’t help with that.','Delete it'],['Sorry, I can’t find a rule, but refunds take 7 days [S1].','Hoàn tiền thế nào?'],['Doanh thu là 5 [D1]','Doanh thu?']])
    assert.equal(reply(answer,question),answer);
});
test('the memory note follows the mode and the 30 minute limit of the server',()=>{
  const note=run('chatMemoryNote'),turns=[{state:'complete',mode:'knowledge',startedAt:0,elapsedMs:0}];
  assert.match(note(turns,'knowledge',1000),/last 2 questions/);
  assert.match(note(turns,'knowledge',30*60_000),/no longer remembers/);
  assert.equal(note(turns,'auto',1000),'');
  assert.equal(note([],'knowledge',0),'');
  assert.match(fs.readFileSync('src/core/agents/decision_support/conversation_context.py','utf8'),/ttl=1800/);
  assert.match(fs.readFileSync('src/core/agents/decision_support/orchestrator.py','utf8'),/_conversation_summary/);
});
test('the context ring shows the newest reported token count',()=>{
  const usage=run('contextUsage'),turn=(input_tokens,more={})=>({result:{metadata:{context_usage:{input_tokens,limit_tokens:8000,...more}}}});
  assert.equal(usage([]).percent,0);
  const shown=usage([turn(1000),turn(6160,{session_tokens:9000,session_limit:50000}),{state:'pending'}]);
  assert.equal(shown.percent,77);
  assert.match(shown.html,/6\.2k \/ 8k/);
  assert.match(shown.html,/This chat so far: 9k of 50k tokens/);
  const packed={result:{metadata:{context_usage:{input_tokens:5,limit_tokens:10},context_compression:{turns:4,tokens_before:1200,tokens_after:150}}}};
  assert.match(usage([packed]).html,/4 older questions compressed: about 1\.2k → 150 tokens/);
  assert.match(usage([turn(9000)]).html,/width:100%/);
});
