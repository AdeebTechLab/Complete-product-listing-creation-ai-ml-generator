'use strict';
const $=id=>document.getElementById(id), keys=['detected_item','category','condition_estimate','suggested_title','suggested_description','extracted_features','tags','long_description','focus_keyword'];
let active=null, records=[];try{records=JSON.parse(localStorage.getItem('vc-records')||'[]');if(!Array.isArray(records))records=[]}catch{};
const status=(t,kind='info')=>{ $('status').textContent=t; $('status').dataset.kind=kind; };
function read(){let o={};for(const k of keys)o[k]=$(k).value.trim();o.extracted_features=o.extracted_features.split('\n').map(x=>x.trim()).filter(Boolean);o.tags=o.tags.split(',').map(x=>x.trim()).filter(Boolean);o.platform=$('platform').value;return o}
function fill(o){linkedPhoto=null;for(const k of keys)$(k).value=Array.isArray(o[k])?o[k].join(k==='tags'?', ':'\n'):o[k]||'';$('platform').value=o.platform||'Generic';quality()}
// Editorial heuristics only; no live search volume or marketplace ranking data.
function analyzeSEO(o){
  const words=t=>(t.toLowerCase().match(/[\p{L}\p{N}]+/gu)||[]);
  const normalize=t=>words(t).join(' ');
  const textHas=(text,term)=>!!normalize(term)&&(' '+normalize(text)+' ').includes(' '+normalize(term)+' ');
  const title=o.suggested_title.trim(), desc=o.suggested_description.trim(), tags=o.tags.filter(t=>normalize(t));
  const unique=new Set(tags.map(normalize));
  const keyword=o.focus_keyword.trim()||tags[0]||'';
  const allText=[title,desc,...o.extracted_features].join(' ');
  const matches=tags.filter(t=>textHas(allText,t)).length;
  const checks=[
   {name:'Title length',weight:15,pass:title.length>=15&&title.length<=70,tip:'Use a descriptive product-first title, 15–70 characters.'},
   {name:'Focus keyword in title',weight:15,pass:textHas(title,keyword),tip:'Include the focus keyword naturally in the title if it accurately describes the item.'},
   {name:'Description completeness',weight:15,pass:desc.length>=80&&desc.length<=2000,tip:'Write 80–2,000 characters of factual product information.'},
   {name:'Focus keyword in description',weight:10,pass:textHas(desc,keyword),tip:'Mention the focus keyword naturally in the description.'},
   {name:'Search tag diversity',weight:15,pass:tags.length>=5&&tags.length<=8&&unique.size===tags.length,tip:'Use 5–8 distinct, relevant tags without duplicates.'},
   {name:'Tag coverage',weight:10,pass:tags.length>0&&matches/tags.length>=0.6,tip:'Align tags with terms actually supported by the title, description or visible features.'},
   {name:'Visible product features',weight:10,pass:new Set(o.extracted_features.map(normalize).filter(Boolean)).size>=2,tip:'Add at least two distinct, observable features.'},
   {name:'Category and condition',weight:10,pass:!!o.category&&!!o.condition_estimate,tip:'Confirm category and condition; use Unable to Determine for uncertain condition.'}
  ];
  return {keyword,checks,score:checks.reduce((sum,c)=>sum+(c.pass?c.weight:0),0)};
}
function quality(){
  const o=read(), {keyword,checks,score}=analyzeSEO(o);
  $('score').textContent=score+'%';$('quality').value=score;
  $('title-count').textContent=o.suggested_title.length+' / 70';
  $('keyword-used').textContent=keyword?'Checking: '+keyword:'Uses the first search tag if blank.';
  $('checks').replaceChildren(...checks.map(c=>{
    const row=document.createElement('div');row.className='seo-row';
    const top=document.createElement('div');top.className='seo-top';
    const label=document.createElement('span');label.textContent=c.name;
    const points=document.createElement('span');points.className=c.pass?'seo-pass':'seo-fix';points.textContent=(c.pass?'✓ ':'')+(c.pass?c.weight:0)+' / '+c.weight;
    top.append(label,points);row.append(top);
    if(!c.pass){const tip=document.createElement('p');tip.textContent=c.tip;row.append(tip)}
    return row
  }));
}
keys.forEach(k=>$(k).addEventListener('input',quality));
const pages={create:['Create listing','Create a product listing','Turn product photos into editable marketplace listings with AI.'],history:['Saved listings','Your saved listings','Open, edit and export your product drafts.'],bulk:['Bulk generation','Generate in bulk','Process multiple products and save their listings.'],market:['Market research','Market research','Compare prices and competitor keyword coverage.']};
function view(v){for(const id of Object.keys(pages))$(id).classList.toggle('hidden',id!==v);for(const b of document.querySelectorAll('[data-view]')){const on=b.dataset.view===v;b.classList.toggle('active',on);if(on)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}[$('crumb').textContent,$('page-title').textContent,$('page-subtitle').textContent]=pages[v];if(v==='history')render();window.scrollTo(0,0)}
document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>view(b.dataset.view));function setTheme(dark){document.body.classList.toggle('dark',dark);$('theme').setAttribute('aria-pressed',String(dark));$('theme-label').textContent=dark?'Light mode':'Dark mode';try{localStorage.setItem('vc-theme',dark?'dark':'light')}catch{}}
try{setTheme(localStorage.getItem('vc-theme')==='dark')}catch{}
$('theme').onclick=()=>setTheme(!document.body.classList.contains('dark'));
$('new-listing').onclick=()=>{if(read().suggested_title&&!confirm('Start a new listing? Unsaved changes will be cleared.'))return;active=null;fill({});$('photos').value='';$('photos').dispatchEvent(new Event('change'));$('visualout').replaceChildren();status('');view('create')};
let urls=[];$('photos').onchange=()=>{urls.forEach(URL.revokeObjectURL);urls=[];$('preview').replaceChildren();$('filecount').textContent=$('photos').files.length? $('photos').files.length+' photo(s) selected':'No photos selected';for(const f of $('photos').files){const img=document.createElement('img');img.alt=f.name;img.src=URL.createObjectURL(f);urls.push(img.src);$('preview').append(img)};onAnglePhotosChanged()};
const dropzone=$('dropzone');
for(const event of ['dragenter','dragover'])dropzone.addEventListener(event,e=>{e.preventDefault();dropzone.classList.add('dragging')});
for(const event of ['dragleave','drop'])dropzone.addEventListener(event,e=>{e.preventDefault();dropzone.classList.remove('dragging')});
dropzone.addEventListener('drop',e=>{const files=e.dataTransfer.files;if(files.length>6){status('Select no more than six photos.','error');return}if(!files.length)return;$('photos').files=files;$('photos').dispatchEvent(new Event('change'));});
function form(files){if(!files.length||files.length>6)throw Error('Select 1–6 images.');let f=new FormData();for(const x of files){if(x.size>10*1024*1024)throw Error('Each image must be under 10 MB.');f.append('images',x)}return f}
async function api(path,body,json=false,signal){let r=await fetch('/api/v1/'+path+'/',{method:'POST',body:json?JSON.stringify(body):body,headers:json?{'Content-Type':'application/json'}:{},signal:signal?AbortSignal.any([signal,AbortSignal.timeout(180000)]):AbortSignal.timeout(180000)});let d=await r.json();if(!r.ok)throw Error(d.error?.message||JSON.stringify(d.detail||d));return d}
function run(id,fn){$(id).onclick=async()=>{const b=$(id);b.disabled=true;const label=b.textContent;b.textContent='Working…';status('Working…','busy');try{await fn();status('Done.')}catch(e){status(e.message,'error')}finally{b.disabled=false;b.textContent=label}}}
run('generate',async()=>{const batch=photoBatch,platform=$('platform').value;const f=form($('photos').files);f.append('platform',platform);const o=await api('generate-listing',f);if(batch!==photoBatch)throw Error('Photo changed. Generate the listing again.');active=null;fill({...o,platform});linkedPhoto=batch});
$('demo').onclick=()=>{active=null;fill({detected_item:'Example backpack',category:'Fashion',condition_estimate:'Unable to Determine',suggested_title:'Example black backpack with front pocket',suggested_description:'Sample listing for demonstration only. Black backpack with a visible front pocket and adjustable shoulder straps.',extracted_features:['Black exterior','Front pocket'],tags:['backpack','bag','black','pocket','travel']});status('Sample data — not AI analysis.')};
run('expand',async()=>{let o=read();delete o.long_description;delete o.focus_keyword;let d=await api('expand-description',o,true);$('long_description').value=d.long_description});
// Keep image generation independent of listing generation. Obsolete results cannot replace
// the gallery after the user changes products.
let angleRevision=0, photoBatch=0, linkedPhoto=null, angleTimer=null, angleController=null;
const angleStatus=(message,kind='info')=>{ $('angle-status').textContent=message;$('angle-status').dataset.kind=kind; };
function cancelAngleWork(){angleRevision++;clearTimeout(angleTimer);angleTimer=null;angleController?.abort();angleController=null;$('visuals').disabled=false;$('visuals').textContent='✧ Generate product photos';}
function onAnglePhotosChanged(){
  photoBatch++;linkedPhoto=null;
  cancelAngleWork();$('visualout').replaceChildren();angleStatus('');
  const files=[...$('photos').files];
  if(!files.length)return;
  if(files.length>6||files.some(x=>x.size>10*1024*1024)){angleStatus('Select 1–6 images, no more than 10 MB each.','error');return;}
  if($('auto-angles').checked){angleStatus('Preparing angle generation…');angleTimer=setTimeout(()=>generateAngles(),600);}
}
function renderAngles(items){
  const cards=items.map((x,i)=>{
    const card=document.createElement('figure');card.className='angle-card';
    const img=document.createElement('img');img.alt='AI-generated illustration — '+x.label;img.src='data:image/jpeg;base64,'+x.data_base64;
    const caption=document.createElement('figcaption');const title=document.createElement('b');title.textContent=x.label;
    const note=document.createElement('small');note.textContent='AI-generated · '+(x.review_note||'Check requested viewpoint');
    const link=document.createElement('a');link.href=img.src;link.download='AI-generated-angle-'+(i+1)+'.jpg';link.textContent='↓ Download JPG';
    caption.append(title,note,link);card.append(img,caption);return card;
  });$('visualout').replaceChildren(...cards);
}
async function generateAngles(){
  if(angleController)return;
  clearTimeout(angleTimer);angleTimer=null;
  const files=[...$('photos').files], count=Number($('angle-count').value);
  let body;try{body=form(files)}catch(e){angleStatus(e.message,'error');return;}
  if(linkedPhoto===photoBatch){
    const product=read();
    const identity=[product.detected_item,...product.extracted_features].filter(Boolean).join(', ').slice(0,120);
    if(identity)body.append('detected_item',identity);
  }
  body.append('view_mode','studio');body.append('presentation',$('presentation').value);body.append('model_style',$('model-style').value);body.append('angle_count',String(count));
  const revision=++angleRevision, controller=new AbortController();angleController=controller;
  $('visuals').disabled=true;$('visuals').textContent='Generating photos…';
  $('visualout').replaceChildren();angleStatus('Generating '+count+' requested viewpoints. Gemini will compare the results with your first photo.');
  try{
    const data=await api('generate-images',body,false,controller.signal);
    if(revision!==angleRevision)return;
    const items=(Array.isArray(data.images)?data.images:[]).filter(x=>x&&typeof x.data_base64==='string'&&x.data_base64&&typeof x.label==='string');
    if(!items.length)throw Error('No images were returned. Try again with a clear photo.');
    renderAngles(items);
    angleStatus(items.length+' of '+count+' requested views generated.'+(items.length<count?' Some views failed or were filtered. Review before spending more credits.':''));
  }catch(e){if(revision===angleRevision&&!controller.signal.aborted)angleStatus('Photo generation failed: '+(e.message||'Try again.'),'error');}
  finally{if(revision===angleRevision){angleController=null;$('visuals').disabled=false;$('visuals').textContent='✧ Generate product photos';}}
}
$('visuals').onclick=generateAngles;
$('auto-angles').onchange=()=>{if(!$('auto-angles').checked&&angleTimer!==null){clearTimeout(angleTimer);angleTimer=null;angleStatus('Automatic generation paused. Click Generate product photos when ready.');}};

function persist(){localStorage.setItem('vc-records',JSON.stringify(records));render()}
function save(o,id){if(!o.suggested_title)throw Error('Title required.');const item={...o,id:id||crypto.randomUUID(),updated:new Date().toISOString()};records=[item,...records.filter(x=>x.id!==item.id)];persist();return item.id}
run('save',async()=>{active=save(read(),active)});function render(){$('count').textContent=records.length;$('entries').replaceChildren();if(!records.length){const empty=document.createElement('p');empty.className='empty';empty.textContent='No saved listings yet. Create a listing and save it to see it here.';$('entries').append(empty)}for(const o of records){let row=document.createElement('div');row.className='entry';let t=document.createElement('span');t.textContent=o.suggested_title+' · '+o.platform;let open=document.createElement('button');open.textContent='Edit';open.onclick=()=>{active=o.id;fill(o);view('create')};let del=document.createElement('button');del.textContent='Delete';del.className='secondary';del.onclick=()=>{if(confirm('Delete this listing?')){records=records.filter(x=>x.id!==o.id);if(active===o.id)active=null;persist()}};row.append(t,open,del);$('entries').append(row)}}render();
function download(name,content,type){let u=URL.createObjectURL(new Blob([content],{type}));let a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}
const csvCell=v=>'"'+String(v??'').replace(/^[\s]*[=+\-@]/,"'$&").replaceAll('"','""')+'"';function csv(rows){let cols=['platform',...keys];return [cols.join(','),...rows.map(o=>cols.map(k=>csvCell(Array.isArray(o[k])?o[k].join('; '):o[k])).join(','))].join('\r\n')}
$('json').onclick=()=>download('listing.json',JSON.stringify(read(),null,2),'application/json');$('csv').onclick=()=>download('listing.csv',csv([read()]),'text/csv');$('allcsv').onclick=()=>download('listings.csv',csv(records),'text/csv');run('copy',async()=>navigator.clipboard.writeText(JSON.stringify(read(),null,2)));
run('bulkgo',async()=>{const platform=$('bulk-platform').value;let fs=[...$('bulkfiles').files];if(!fs.length||fs.length>20)throw Error('Choose 1–20 images.');$('bulklog').replaceChildren();for(const f of fs){let p=document.createElement('p');$('bulklog').append(p);try{const body=form([f]);body.append('platform',platform);save({...await api('generate-listing',body),platform});p.textContent=f.name+': saved'}catch(e){p.textContent=f.name+': '+e.message}}});
$('estimate').onclick=()=>{let a=$('prices').value.split(',').map(x=>Number(x.trim()));if(a.length<2||a.some(x=>!Number.isFinite(x)||x<=0)){$('priceout').textContent='Enter at least two positive prices.';return}a.sort((x,y)=>x-y);let m=(a[Math.floor((a.length-1)/2)]+a[Math.ceil((a.length-1)/2)])/2;$('priceout').textContent=`Comparable range: ${a[0]}–${a.at(-1)}; median: ${m}. Not a verified valuation.`};
$('compare').onclick=()=>{let words=new Set($('competitor').value.toLowerCase().match(/[\p{L}\p{N}]+/gu)||[]);let tags=read().tags;let missing=tags.filter(t=>!t.toLowerCase().split(/\s+/).every(w=>words.has(w)));$('compareout').textContent=tags.length?'Your tags absent from competitor text: '+(missing.join(', ')||'none'):'Create a listing with tags first.'};quality();
