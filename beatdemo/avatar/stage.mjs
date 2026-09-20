import * as THREE from 'three';
import {GLTFLoader} from './vendor/GLTFLoader.js';
import {BeatMotion} from './motion.mjs';

const byId = id => document.getElementById(id);
const motion = new BeatMotion();
let paused = false, mixer, idle, dance, model, duration = 1;
const scene = new THREE.Scene();
scene.background = new THREE.Color('#101721');
scene.fog = new THREE.Fog('#101721', 16, 36);
const camera = new THREE.PerspectiveCamera(38, innerWidth/innerHeight, .1, 100);
camera.position.set(7, 4.5, 11); camera.lookAt(0, 2, 0);
let renderer;
try {
  renderer = new THREE.WebGLRenderer({antialias:true});
} catch (error) {
  byId('load').textContent = 'WebGL 不可用，请用支持 WebGL 的浏览器打开。';
  throw error;
}
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;
document.body.prepend(renderer.domElement);
scene.add(new THREE.HemisphereLight(0xd8fff0, 0x343047, 2.5));
const key = new THREE.DirectionalLight(0xffffff, 3.5);
key.position.set(4, 8, 5); key.castShadow = true; key.shadow.mapSize.set(1024,1024);
scene.add(key);
const rim = new THREE.DirectionalLight(0x71d9bd, 3);rim.position.set(-4,4,-3);scene.add(rim);
const ground = new THREE.Mesh(new THREE.PlaneGeometry(200,200), new THREE.MeshStandardMaterial({color:0x121e28,roughness:1}));
ground.rotation.x = -Math.PI/2;ground.receiveShadow = true;ground.position.y = -.03;scene.add(ground);
const ring = new THREE.Mesh(new THREE.RingGeometry(2.4,2.44,96),new THREE.MeshBasicMaterial({color:0x66d7b5,transparent:true,opacity:.4,side:THREE.DoubleSide}));
ring.rotation.x = -Math.PI/2;ring.position.y = .005;scene.add(ring);
const grid = new THREE.GridHelper(30,30,0x263e47,0x1b2b35);grid.position.y=-.015;scene.add(grid);
const dancer = new THREE.Group();dancer.position.x=-.65;scene.add(dancer);
new GLTFLoader().load('./models/RobotExpressive.glb', gltf => {
  model = gltf.scene; dancer.add(model);
  model.traverse(n => {if(n.isMesh){n.castShadow=true;n.receiveShadow=true;}});
  mixer = new THREE.AnimationMixer(model);
  const idleClip = gltf.animations.find(c=>c.name==='Idle');
  const danceClip = gltf.animations.find(c=>c.name==='Dance');
  if(!idleClip || !danceClip){byId('load').textContent='模型缺少动作，无法开始。';return;}
  idle=mixer.clipAction(idleClip).play();dance=mixer.clipAction(danceClip).play();
  dance.paused=true;dance.setEffectiveWeight(0);duration=danceClip.duration;
  byId('load').textContent='模型就绪 · 本地骨骼动画';
},undefined,()=>{byId('load').textContent='模型加载失败，请重新打开舞台。';});

const stream = new EventSource('/events');
stream.onmessage = event => {
  const packet = JSON.parse(event.data);
  motion.ingest(packet,performance.now()/1000);
  byId('bpm').textContent=packet.bpm ? packet.bpm.toFixed(1) : '—';
  byId('count').textContent=packet.count ?? 0;
  byId('lag').textContent=packet.beat ? `检测输出滞后 ${Math.round(packet.beat.output_lag_ms)} ms` : '等待拍点';
};
stream.onerror=()=>{byId('status').textContent='连接中断 · 等待重连';};
byId('pause').onclick=()=>{paused=!paused;byId('pause').textContent=paused?'恢复动作':'暂停动作';};
let last=performance.now()/1000;
renderer.setAnimationLoop(()=>{
  const now=performance.now()/1000, dt=Math.min(.05,now-last);last=now;
  const pose=motion.frame(now,dt);
  byId('status').textContent=paused?'动作已暂停':pose.mode;
  byId('status').style.color=pose.active&&!paused?'#79d9ba':'#e7be79';
  if(mixer&&dance&&!paused){
    dance.time=((pose.phase%4+4)%4)/4*duration;
    dance.setEffectiveWeight(pose.weight);idle.setEffectiveWeight(1-pose.weight);
    mixer.update(dt);
    // A short visible accent follows each actual beat, including capture mode.
    dancer.position.y=.10*pose.pulse;
    dancer.rotation.z=.025*pose.pulse*(motion.index%2 ? 1 : -1);
  }
  ring.scale.setScalar(1+(paused?0:.06*pose.pulse));
  ring.material.opacity=.25+(paused?0:.55*pose.pulse);
  document.querySelectorAll('.beats i').forEach((el,i)=>el.classList.toggle('on',!paused&&pose.connected&&pose.pulse>.03&&i===(motion.index-1)%4));
  renderer.render(scene,camera);
});
addEventListener('resize',()=>{camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();renderer.setSize(innerWidth,innerHeight);});
addEventListener('pagehide',()=>stream.close());
