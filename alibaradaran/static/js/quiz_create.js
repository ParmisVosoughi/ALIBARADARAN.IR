/* ساخت آزمون درسی (مشاور). بیرون از قالب تا با CSP سازگار باشد؛ مقادیر اولیه از data-* فرم می‌آید. */
(function(){
var API='/counselor/quizzes/api/',$=function(s){return document.querySelector(s)},$$=function(s){return Array.prototype.slice.call(document.querySelectorAll(s))};
var fa=function(n){return String(n).replace(/\d/g,function(d){return '۰۱۲۳۴۵۶۷۸۹'[d]})},en=function(s){return String(s||'').replace(/[۰-۹]/g,function(d){return '۰۱۲۳۴۵۶۷۸۹'.indexOf(d)})};
var panes=$$('.qz-pane'),tabs=$$('.qz-step'),step=0,LV=['easy','medium','hard','very_hard'],MAXK={easy:'easyCount',medium:'mediumCount',hard:'hardCount',very_hard:'veryhardCount'},timer=null;
function go(n){step=Math.max(0,Math.min(3,n));panes.forEach(function(p,i){p.classList.toggle('is-on',i===step)});tabs.forEach(function(t,i){t.classList.toggle('is-on',i===step);t.classList.toggle('is-done',i<step)});$('#prev').style.visibility=step?'visible':'hidden';$('#next').style.display=step===3?'none':'';$('#submit').classList.toggle('u-hide',step!==3);$('#hint').textContent='';window.scrollTo({top:0,behavior:'smooth'})}
function fail(m){$('#hint').textContent=m;$('#hint').className='qz-chip qz-chip--bad'}
function valid(n){
 if(n>=0&&(!$('#title').value.trim()||!$('#grade_id').value||!$('#course_id').value)){fail('عنوان، پایه و درس را کامل کنید.');go(0);return false}
 if(n>=2&&total()<1){fail('حداقل یک سوال انتخاب کنید.');go(2);return false}
 return true}
function api(p){return fetch(API+p,{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(j){if(!j.ok)throw new Error(j.error||'خطا');return j})}
function opt(v,t){var o=document.createElement('option');o.value=v;o.textContent=t;return o}
// --- grades & courses
var G=$('#grade_id'),C=$('#course_id'),FORM=$('#qz-form'),SG=FORM.getAttribute('data-grade')||'',SC=FORM.getAttribute('data-course')||'';
api('grades').then(function(j){G.innerHTML='';G.appendChild(opt('','انتخاب پایه'));var groups={};j.items.forEach(function(g){var k=g.educationPeriodTitle||'سایر';if(!groups[k]){groups[k]=document.createElement('optgroup');groups[k].label=k;G.appendChild(groups[k])}groups[k].appendChild(opt(g.id,g.title))});if(SG){G.value=SG;loadCourses()}}).catch(function(e){G.innerHTML='';G.appendChild(opt('',e.message))});
function loadCourses(){C.disabled=true;C.innerHTML='';C.appendChild(opt('','در حال بارگذاری…'));$('#grade_name').value=G.selectedOptions[0]?G.selectedOptions[0].textContent:'';if(!G.value)return;api('courses?grade='+G.value).then(function(j){C.innerHTML='';C.appendChild(opt('','انتخاب درس'));j.items.forEach(function(c){C.appendChild(opt(c.courseId,c.courseName))});C.disabled=false;if(SC){C.value=SC;SC='';if(C.value)loadTree()}}).catch(function(e){C.innerHTML='';C.appendChild(opt('',e.message))})}
G.addEventListener('change',function(){SC='';loadCourses();clearTree()});
C.addEventListener('change',function(){$('#course_name').value=C.selectedOptions[0]?C.selectedOptions[0].textContent:'';loadTree()});
// --- topic tree
var tree=$('#tree');
function clearTree(){tree.innerHTML='<p class="muted">ابتدا پایه و درس را انتخاب کنید.</p>';collect()}
function build(list,host){list.forEach(function(n){var d=document.createElement('div');d.className='qz-node t'+n.type;var l=document.createElement('label'),cb=document.createElement('input');cb.type='checkbox';cb.dataset.id=n.key;cb.dataset.type=n.type;cb.dataset.title=n.title;l.appendChild(cb);l.appendChild(document.createTextNode(' '+n.title));d.appendChild(l);if(n.children&&n.children.length){var k=document.createElement('div');k.className='qz-kids';build(n.children,k);d.appendChild(k)}host.appendChild(d)})}
function loadTree(){if(!G.value||!C.value)return;tree.innerHTML='<p class="muted">در حال بارگذاری…</p>';api('detail?grade='+G.value+'&course='+C.value).then(function(j){var items=j.items||[];if(items.length===1&&items[0].type===1)items=items[0].children||[];tree.innerHTML='';if(!items.length){tree.innerHTML='<p class="muted">این درس فصل‌بندی ندارد؛ از کل درس سوال انتخاب می‌شود.</p>'}build(items,tree);collect()}).catch(function(e){tree.innerHTML='<p class="muted">'+e.message+'</p>'})}
tree.addEventListener('change',function(e){var cb=e.target;if(cb.tagName!=='INPUT')return;var node=cb.closest('.qz-node');node.querySelectorAll('.qz-kids input').forEach(function(x){x.checked=cb.checked;x.indeterminate=false});cb.indeterminate=false;var p=node.parentElement.closest('.qz-node');while(p){var kids=p.querySelectorAll(':scope > .qz-kids > .qz-node > label > input'),all=kids.length&&Array.prototype.every.call(kids,function(k){return k.checked&&!k.indeterminate}),any=Array.prototype.some.call(kids,function(k){return k.checked||k.indeterminate}),pc=p.querySelector(':scope > label > input');pc.checked=!!all;pc.indeterminate=!all&&any;p=p.parentElement.closest('.qz-node')}collect()});
function collect(){var ids={2:[],3:[],4:[]},names=[];$$('#tree input').forEach(function(cb){var on=cb.checked||cb.indeterminate;if(!on)return;var par=cb.closest('.qz-node').parentElement.closest('.qz-node'),parFull=par&&par.querySelector(':scope > label > input').checked;if(parFull)return;if(ids[cb.dataset.type])ids[cb.dataset.type].push(cb.dataset.id);if(cb.dataset.type==='2'||(!par&&cb.checked))names.push(cb.dataset.title)});
 $('#chapter_ids').value=ids[2].join(',');$('#subject_ids').value=ids[3].join(',');$('#object_ids').value=ids[4].join(',');$('#scope_text').value=names.join('، ').slice(0,480);refresh()}
function refresh(){clearTimeout(timer);if(!G.value||!C.value)return;timer=setTimeout(function(){api('counts?grade='+G.value+'&course='+C.value+'&chapters='+$('#chapter_ids').value+'&subjects='+$('#subject_ids').value+'&objects='+$('#object_ids').value).then(function(j){var c=j.counts||{},low={};Object.keys(c).forEach(function(k){low[k.toLowerCase()]=c[k]});LV.forEach(function(k){var m=+low[MAXK[k].toLowerCase()]||0;$('#max-'+k).textContent=fa(m);$('#'+k).dataset.max=m;if(+en($('#'+k).value)>m)$('#'+k).value=m});$('#avail-total').textContent='موجودی: '+fa(low.totalcount||0)+' سوال';sum()}).catch(function(e){$('#avail-total').textContent=e.message})},300)}
// --- counts
function val(k){return Math.max(0,parseInt(en($('#'+k).value),10)||0)}
function total(){return LV.reduce(function(s,k){return s+val(k)},0)}
function sum(){$('#total').textContent=fa(total())}
LV.forEach(function(k){var el=$('#'+k);el.addEventListener('input',function(){var m=+el.dataset.max;if(m>=0&&el.dataset.max!==undefined&&val(k)>m)el.value=m;sum()})});
document.addEventListener('click',function(e){var b=e.target.closest('[data-inc],[data-dec]');if(!b)return;var k=b.dataset.inc||b.dataset.dec,el=$('#'+k),m=el.dataset.max===undefined?200:+el.dataset.max,v=val(k)+(b.dataset.inc?1:-1);el.value=Math.max(0,Math.min(m,v));sum()});
// --- people
$('#all').addEventListener('click',function(){var boxes=$$('#people input:not(:disabled)'),on=boxes.some(function(b){return!b.checked});boxes.forEach(function(b){b.checked=on});this.textContent=on?'لغو انتخاب همه':'انتخاب همه'});
$('#q').addEventListener('input',function(){var t=this.value.trim();$$('#people .qz-person').forEach(function(p){p.style.display=p.textContent.indexOf(t)>-1?'':'none'})});
// --- nav
$('#next').addEventListener('click',function(){if(valid(step))go(step+1)});$('#prev').addEventListener('click',function(){go(step-1)});
tabs.forEach(function(t){t.addEventListener('click',function(){var n=+t.dataset.go;if(n<=step||valid(n-1))go(n)})});
$('#qz-form').addEventListener('submit',function(e){if(!valid(3)){e.preventDefault();return}if(!$$('#people input:checked').length){e.preventDefault();fail('حداقل یک دانش‌آموز را انتخاب کنید.')}});
// --- خلاصهٔ آزمون در مرحلهٔ آخر (قبل از ارسال)
function summary(){var box=$('#qz-summary');if(!box)return;box.textContent='';
 var rows=[['عنوان',$('#title').value.trim()||'—'],['پایه و درس',[$('#grade_name').value,$('#course_name').value].filter(Boolean).join(' – ')||'—'],['محدوده',$('#scope_text').value||'کل درس'],['تعداد سوال',fa(total())+' سوال'],['زمان',fa(val('exam_minutes'))+' دقیقه'],['دانش‌آموزان انتخاب‌شده',fa($$('#people input:checked').length)+' نفر']];
 rows.forEach(function(r){var d=document.createElement('div'),t=document.createElement('dt'),v=document.createElement('dd');t.textContent=r[0];v.textContent=r[1];d.appendChild(t);d.appendChild(v);box.appendChild(d)})}
var goBase=go;go=function(n){goBase(n);if(step===3)summary()};
var ppl=$('#people');if(ppl)ppl.addEventListener('change',summary);
go(0);sum();
})();
