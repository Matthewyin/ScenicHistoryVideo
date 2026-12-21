// 本机 Chrome 同步求值，输出纯数据。画面合成沿用各引擎的原始帧。
function sample(job, order) {
  const libs = [gsap, MotionPathPlugin, DrawSVGPlugin];
  if (libs.some(lib => lib.version !== "3.15.0")) throw Error("GSAP 或插件版本不符");
  gsap.registerPlugin(MotionPathPlugin, DrawSVGPlugin);
  const tl = gsap.timeline({paused:true, defaults:{ease:"none", lazy:false}});
  const at = key => {
    const f = typeof key === "string" ? job.cues[key] : key;
    if (!Number.isInteger(f) || f < 0) throw Error("未锁定整数词点或动作帧 " + key);
    return f;
  };
  const tracks = job.tracks.map(t => {
    const start = at(t.start), end = at(t.end), stop = at(t.stop ?? end-1);
    if (!(start < stop && stop < end && start >= job.start && end <= job.end))
      throw Error("轨道区间不符 " + t.id);
    const target = {p:0, x:0, y:0};
    const ease = job.easing[t.id] ?? t.ease ?? "none";
    if (!/^(none|(power[1-4]|sine|expo)\.(in|out|inOut))$/.test(ease)) throw Error("不支持的缓动");
    const vars = {duration:(stop-start)/job.fps, ease};
    if (t.path) vars.motionPath = {path:t.path, resolution:32};
    tl.to(target, {...vars, p:1}, start/job.fps);
    let line, points;
    if (t.stroke) {
      line = document.createElementNS("http://www.w3.org/2000/svg","path");
      line.setAttribute("d",t.stroke);
      line.setAttribute("stroke","black");
      document.querySelector("svg").appendChild(line);
      const len = line.getTotalLength();
      if (!(len>0 && len<20000)) throw Error("单条轮廓长度异常");
      points = Array.from({length:Math.ceil(len)+1},(_,i)=>{
        const p = line.getPointAtLength(i);
        return [+p.x.toFixed(2), +p.y.toFixed(2)];
      });
      tl.fromTo(line,{drawSVG:"0% 0%"},{duration:vars.duration, ease, drawSVG:"0% 100%"},start/job.fps);
    }
    return {target,start,end,points,line};
  });
  // 从终点回到原点，保证第零帧也初始化路径插件。
  tl.seek(tl.duration(),true).seek(0,true);
  gsap.ticker.sleep();
  const frames = {};
  for (const f of order) {
    tl.seek(f/job.fps,true);
    frames[f] = tracks.map(({target,start,end,line})=>{
      if (f<start || f>=end) return null;
      const {p,x,y}=target;
      return [gsap.utils.clamp(0,1,p),x,y,line ? gsap.utils.clamp(0,line.getTotalLength(),DrawSVGPlugin.getPosition(line)[1]) : 0];
    });
  }
  return {frames,lines:tracks.map(t=>t.points),version:libs.map(l=>l.version)};
}
