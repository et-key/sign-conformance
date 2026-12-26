// Run only trusted, locally built Sign modules. No sources are evaluated as JS.
import {readFileSync, writeFileSync, mkdirSync} from 'node:fs';
import {resolve, join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import assert from 'node:assert/strict';

const [root, out, revision, npmVersion, baseline] = process.argv.slice(2);
assert(root && out && /^\d+\.\d+\.\d+$/.test(npmVersion) && /^[a-f0-9]{40}$/.test(revision), 'node adapter/run.mjs ROOT OUTPUT ADAPTER_BLOB');
const adapterBytes=readFileSync(new URL(import.meta.url));
assert.equal(revision,createHash('sha1').update('blob '+adapterBytes.length+'\0').update(adapterBytes).digest('hex'),'adapter blob ID');
const manifest = JSON.parse(readFileSync('releases/2026-12-26-cross-v1.json'));
const pins = JSON.parse(readFileSync(new URL('sources.json', import.meta.url)));
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const file = path => readFileSync(join(root, path));
const load = path => import(pathToFileURL(resolve(root, path)));
const cases = new Map(manifest.cases.map(c => [c.id,c]));
function write(name,data) {
  const path=name+'.json';
  if (baseline) {
    assert.notEqual(resolve(baseline),resolve(out));
    const prior=JSON.parse(readFileSync(join(baseline,path)));
    // Require matching observations, dependencies, binaries and implementation versions.
    if (prior.environment) {
      prior.reproducibility=rep;
      prior.environment.command=runtime.command;
    }
    assert.deepEqual(data,prior);
  }
  writeFileSync(join(out,path),JSON.stringify(data,null,2)+'\n');
}
mkdirSync(out,{recursive:true});
for (const [path,expected] of Object.entries(pins)) {
  const bytes=file(path);
  const blob=createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex');
  assert.equal(blob,expected,path);
}
const lock=sha(file('package-lock.json'));
assert.equal(lock,sha(readFileSync(new URL('package-lock.json',import.meta.url))));
const digests = paths => Object.fromEntries(paths.map(p=>[p,sha(file(p))]));
const alpha = async name => {
  const dir=name+'/javascript/';
  return {...await load(dir+'interpret.js'), ...await load(dir+'resolve.js')};
};
const a1=await alpha('alpha1');
const a2=await alpha('alpha2');
const core=await load('experimental/core0.2/dist/src/evaluate.js');
const runtime = {
  os:process.platform,arch:process.arch,node:process.version,
  npm:npmVersion,
  lock_sha256:lock,adapter_sha256:sha(readFileSync(new URL(import.meta.url))),
  artifacts:digests(['alpha1/javascript/parser.js','alpha2/javascript/parser.js',
    ...['evaluate','operators','syntax'].map(n=>'experimental/core0.2/dist/src/'+n+'.js')]),
  build:['npm ci --ignore-scripts','(cd alpha1/javascript && npm run build:parser)',
    '(cd alpha2/javascript && npm run build:parser)',
    '(cd experimental/core0.2 && ../../node_modules/.bin/tsc)'],
  command:'node adapter/run.mjs ROOT OUTPUT '+revision+' $(npm --version)'+(baseline?' BASELINE':'')
};
const refs=manifest.provenance_refs;
const runner = name => ({name,revision:refs[name==='core0.2'?'core':'sign-main-8335f53'].commit,adapter_revision:revision});
const rep=baseline?{status:'verified',missing:[]}:{status:'unverified',missing:['independent clean build comparison']};
const main=refs['sign-main-8335f53'].commit;
const id='cross-'+revision.slice(0,12)+'-'+main.slice(0,12);

class OutsideObservation extends Error {}
function encode(v,api) {
  if (api ? v===api.UNIT : v?.type==='void') return {type:'unit'};
  const n=api?v:v?.type==='int'?v.value:null;
  if (typeof n==='bigint') return {type:'int',value:String(n)};
  if ((api ? v instanceof api.Seq : v?.type==='seq') && v.items.length>=2)
    return {type:'seq',items:v.items.map(x=>encode(x,api))};
  throw new OutsideObservation();
}
const messages = xs => xs?.map(({severity,reason,line})=>({severity,reason,line})) ?? null;
function observe(source,api,skip=0) {
  const empty={values:null,notices:null,diagnostics:null};
  try {
    const r=api?api.interpret(source):core.evaluateProgram(source);
    if (!Array.isArray(r?.values)) return {...empty,outcome:'missing'};
    const values=r.values.filter(row=>row.line>skip).map(row=>encode(row.value,api));
    return {outcome:'ok',values,notices:messages(r.notices),diagnostics:messages(r.diagnostics)};
  } catch(e) {
    if (e instanceof OutsideObservation || e.reason==='interpret-not-yet')
      return {...empty,outcome:'unsupported',diagnostics:[{reason:e.reason??'observation-type',line:e.line}]};
    if (api && e.reason && Number.isInteger(e.line)) {
      let stage='value';
      try { api.resolve(source); } catch(readError) {
        if (readError.reason!==e.reason || readError.line!==e.line) return {...empty,outcome:'error'};
        stage='read';
      }
      return {...empty,outcome:'refused',refusal:{stage,reason:e.reason,line:e.line}};
    }
    return {...empty,outcome:'error'};
  }
}
function entry(c,api,skip=0) {
  assert.equal(sha(c.source),c.source_sha256);
  return {case_id:c.id,source_sha256:c.source_sha256,...observe(c.source,api,skip)};
}
// Exercise missing output and unexpected failures separately from Sign refusals.
assert.equal(observe('',{interpret:()=>({})}).outcome,'missing');
assert.equal(observe('',{interpret:()=>{throw new Error()}}).outcome,'error');
const entries=manifest.cases.filter(c=>!['B1-explicit','C1-subject'].includes(c.id)).map(c=>entry(c,a1));
const {version,definition_sha256}=manifest.scopes['cross-v1'];
write('alpha1',{kind:'result',run_id:id,manifest_release:manifest.release,gate:'alpha1-gate',
  scope_definitions:{'cross-v1':{version,definition_sha256}},runner:runner('alpha1'),
  environment:runtime,reproducibility:rep,entries});

// Read the fixed string literals, never import or execute the test suite.
const block=file('alpha1/javascript/test/interpret.test.js').toString().split('\n').slice(25,34);
assert.equal(sha(block.join('\n')+'\n'),'e616ded59add0a03d6a9203273b563132f9eda03aa666cca36ae8db3aeda73cb');
const defs=block.slice(1,-1).map(line=>JSON.parse(line.trim().replace(/,$/,'')));
function relative(obs,offset) {
  const v=structuredClone(obs);
  for (const x of [...v.notices??[],...v.diagnostics??[],v.refusal]) if (x?.line) x.line-=offset;
  return v;
}
const checks=[];
for (const key of ['C1','C2','U1','R1','R2','P1','U2','H1','H2']) {
  const lines=cases.get(key).source.split('\n');
  const body=lines.pop();
  assert(lines.every(line=>defs.includes(line)));
  const full=[...defs,body].join('\n');
  const long=observe(full,a1);
  const {case_id,source_sha256,...short}=entries.find(e=>e.case_id===key);
  const equal=!['error','missing'].includes(long.outcome) &&
    isDeepStrictEqual(relative(long,defs.length),relative(short,lines.length));
  checks.push({case_id,source_sha256,full_sha256:sha(full),full:long,equal});
}
write('std',{run_id:id,checks});
assert(checks.every(c=>c.equal));
const pair=['B1','B1-explicit'];
for (const [name,api,keys] of [['alpha2',a2,pair],['core0.2',null,[...pair,'C1','C1-subject']]]) {
  // Only the subject probe has a definition row in this closed input set.
  write(name,{kind:'observation-only',manifest_release:manifest.release,run_id:id,
    ...(api ? {read:keys.map(k=>{
      const r=api.resolve(cases.get(k).source);
      return {case_id:k,display:r.trees.map(t=>api.show(t)),diagnostics:messages(r.diagnostics)};
    })} : {}),
    runner:runner(name),environment:runtime,reproducibility:rep,
    entries:keys.map(k=>entry(cases.get(k),api,k==='C1-subject'?1:0))});
}
