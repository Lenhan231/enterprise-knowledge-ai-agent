const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('src/app/static/app.js','utf8');
const code=source.slice(source.indexOf('const ANSWER_MATH'),source.indexOf('// How an answer measured up'));
const katex={renderToString:(tex,{displayMode})=>{if(tex==='\\bad')throw new Error('bad');return `<math${displayMode?' display':''}>${tex}</math>`;}};
const render=(window)=>vm.runInNewContext(code+';renderAnswerBody',{window,escapeHtml:(s)=>s.replace(/&/g,'&amp;').replace(/</g,'&lt;')});
const draw=render({katex});
test('formulas are drawn, also across lines and beside a citation',()=>{
  assert.equal(draw('$$ \\frac{a}{b} $$ [S2]').includes('<math display>\\frac{a}{b}</math>'),true);
  assert.equal(draw('$$\nx_1\n$$'),'<p><math display>x_1</math></p>');
  assert.equal(draw('tập $Rel(q)$ và \\(a^2\\)'),'<p>tập <math>Rel(q)</math> và <math>a^2</math></p>');
  assert.equal(draw('vị trí $i$.'),'<p>vị trí <math>i</math>.</p>');
  assert.equal(draw('| a | b |\n|---|---|\n| $|x|_1$ | 2 |').includes('<td><math>|x|_1</math></td>'),true);
});
test('money, broken LaTeX and a missing library leave the text as written',()=>{
  for(const text of ['giá $5 (cũ) và $10','$100 và $200','$$\\bad$$'])assert.equal(draw(text),`<p>${text}</p>`);
  assert.equal(render({})('$$x_1$$'),'<p>$$x_1$$</p>');
  assert.equal(draw('<b> $x_1$').startsWith('<p>&lt;b>'),true);
});
test('the word-by-word reveal keeps a formula whole',()=>{
  const reveal=source.slice(source.indexOf('function typeOutText'),source.indexOf('const STAGE_STATUS'));
  assert.match(reveal,/closest\("\.cite-ref, \.katex"\)/);
});
