import {test} from 'node:test';
import assert from 'node:assert/strict';
import {BeatMotion} from '../beatdemo/avatar/motion.mjs';
const packet=(state='stable',index=10)=>({generation:1,state,bpm:120,beat:{index,age_ms:80,output_lag_ms:80}});
test('capture never enables looping dance; beats still pulse',()=>{
  const m=new BeatMotion();m.ingest(packet('capturing'),10);
  const p=m.frame(10,.016);assert.equal(p.active,false);assert.equal(p.weight,0);assert.ok(p.pulse>0);
});
test('stable dance uses delayed beat time; no unbounded extrapolation',()=>{
  const m=new BeatMotion();m.ingest(packet(),10);
  assert.equal(m.anchor,9.92);assert.equal(m.frame(10,.016).active,true);
  assert.equal(m.frame(10.8,.016).active,false);
  assert.equal(m.frame(12,.016).connected,false);
});
test('stop and new session clear previous beat',()=>{
  const m=new BeatMotion();m.ingest(packet(),10);m.frame(10,.016);
  m.ingest({generation:1,state:'stopped',bpm:null,beat:null},10.1);
  assert.equal(m.frame(10.1,.016).pulse,0);
  m.ingest({generation:2,state:'waiting',bpm:null,beat:null},11);
  assert.equal(m.index,0);assert.equal(m.weight,0);
});
test('sustained beats advance phase at tempo without discontinuities',()=>{
  const m=new BeatMotion();let previous=0;
  for(let i=0;i<600;i++){
    const t=i/60;
    if(i%30===0)m.ingest(packet('stable',1+i/30),t);
    const p=m.frame(t,1/60);
    assert.ok(Math.abs(p.phase-previous)<.1);previous=p.phase;
  }
  assert.ok(m.weight>.99);assert.ok(m.phase>19&&m.phase<22);
});
