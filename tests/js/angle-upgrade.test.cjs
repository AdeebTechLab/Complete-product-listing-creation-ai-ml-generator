const assert=require('node:assert/strict');
const fs=require('node:fs'), vm=require('node:vm'), path=require('node:path');
const js=fs.readFileSync(path.join(__dirname,'../../public/dashboard.js'),'utf8');
const source=js.slice(js.indexOf('let angleRevision='),js.indexOf('\nfunction persist'));
function el(){return {dataset:{},children:[],append(...x){this.children.push(...x)},replaceChildren(...x){this.children=x}}}
const ids={};for(const id of ['angle-status','visuals','visualout','photos','auto-angles','angle-count','presentation','model-style'])ids[id]=el();
ids.photos.files=[{size:123}];ids['auto-angles'].checked=true;ids['angle-count'].value='3';
ids.presentation.value='auto';ids['model-style'].value='female';
let calls=[],resolve;
const ctx=vm.createContext({$:id=>ids[id],document:{createElement:()=>el()},clearTimeout,setTimeout,AbortController,form:()=>new FormData(),api:(_path,body,_json,signal)=>{calls.push({body,signal});return new Promise(r=>{resolve=r})}});
vm.runInContext(source,ctx);
(async()=>{
vm.runInContext('onAnglePhotosChanged()',ctx);
await new Promise(r=>setTimeout(r,700));
assert.equal(calls.length,1);assert.equal(calls[0].body.get('view_mode'),'studio');assert.equal(calls[0].body.get('angle_count'),'3');assert.equal(calls[0].body.get('presentation'),'auto');assert.equal(calls[0].body.get('model_style'),'female');
resolve({images:[{label:'Front',data_base64:'abc'},{label:'Side',data_base64:'def'}]});
await new Promise(r=>setImmediate(r));
assert.equal(ids.visualout.children.length,2);assert.match(ids['angle-status'].textContent,/2 of 3/);
const promise=vm.runInContext('generateAngles()',ctx);const oldResolve=resolve;
ids.photos.files=[];vm.runInContext('onAnglePhotosChanged()',ctx);
assert.equal(calls[1].signal.aborted,true);
oldResolve({images:[{label:'Obsolete',data_base64:'abc'}]});await promise;
assert.equal(ids.visualout.children.length,0);
console.log('Angle frontend mock tests passed: auto upload, requested count, partial output, stale result protection.');
})().catch(e=>{console.error(e);process.exitCode=1});
