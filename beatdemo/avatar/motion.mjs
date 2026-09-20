// Only stable, fresh beats may advance the dance clock. Not a beat detector.
export class BeatMotion {
  constructor() { this.reset(); }
  reset() {
    this.generation = -1; this.index = 0; this.anchor = -Infinity;
    this.packetAt = -Infinity; this.state = 'waiting'; this.bpm = null;
    this.phase = 0; this.weight = 0; this.period = .5;
  }
  ingest(packet, now) {
    if (packet.generation !== this.generation) {
      this.reset(); this.generation = packet.generation;
    }
    this.packetAt = now; this.state = packet.state; this.bpm = packet.bpm;
    if (packet.beat) {
      this.index = packet.beat.index;
      this.anchor = now - packet.beat.age_ms / 1000;
      this.lag = packet.beat.output_lag_ms;
    } else { this.anchor = -Infinity; this.index = 0; }
  }
  frame(now, dt) {
    dt = Math.min(.05, Math.max(0, dt));
    const connected = now - this.packetAt < 1.5;
    const valid = this.bpm >= 55 && this.bpm <= 215;
    const targetPeriod = valid ? 60 / this.bpm : this.period;
    this.period += (targetPeriod - this.period) * (1 - Math.exp(-dt / .25));
    const age = now - this.anchor;
    const fresh = age >= 0 && age < 1.5 * targetPeriod;
    const active = connected && fresh && valid && this.state === 'stable';
    if (active) {
      const targetPhase = this.index + age / targetPeriod;
      // Wrap the correction to the nearest four-beat cycle; never snap a pose.
      const error = ((targetPhase - this.phase + 2) % 4 + 4) % 4 - 2;
      this.phase += dt / this.period + Math.max(-2, Math.min(2, error * 5)) * dt;
    }
    this.weight += ((active ? 1 : 0) - this.weight) * (1 - Math.exp(-dt / .22));
    const listening = connected && ['capturing', 'recapturing', 'stable'].includes(this.state);
    const pulse = listening && age >= 0 ? Math.exp(-age / .13) : 0;
    return {phase: this.phase, weight: this.weight, pulse, active, connected,
            mode: !connected ? '连接中断 · 动作已收回' : active ? '稳定跟拍' :
              this.state === 'stopped' ? '已停止' : this.state === 'waiting' ? '等待收音' : '捕捉中 · 逐拍轻律动'};
  }
}
