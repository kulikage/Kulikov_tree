// Compact an already routed orthogonal drawing. Preserve the horizontal order
// wherever two cards, ports or vertical wires occupy the same height. Features
// on different rows are free to use the same horizontal space.
const CARD_WIDTH = 208;
const CARD_HEIGHT = 112;
const ROW_GAP = 72;
const round = value => Math.round(value * 10000) / 10000;

function compactGroup(nodes, routes, joints) {
  const features = [];
  const xs = new Map();
  const bounds = new Map();
  function column(x) {
    const key = round(x);
    if (!xs.has(key)) xs.set(key, xs.size);
    return xs.get(key);
  }
  function feature(x, top, bottom, card = false) {
    features.push({x: round(x), top, bottom, card});
    column(x);
  }
  // position(to) >= position(from) + distance
  function constrain(a, b, distance) {
    const from = column(a), to = column(b);
    if (from === to) return;
    const key = from + '/' + to;
    if (!bounds.has(key) || bounds.get(key).distance < distance) bounds.set(key,{from,to,distance});
  }
  for (const n of nodes) {
    feature(n.x,n.y,n.y+n.h,true);
    feature(n.x+n.w,n.y,n.y+n.h,true);
    constrain(n.x,n.x+n.w,CARD_WIDTH);
    constrain(n.x+n.w,n.x,-CARD_WIDTH);
  }
  for (const r of routes) {
    for (const [i,[x,y]] of r.points.entries()) {
      const next = r.points[i+1];
      if (next && round(next[0])===round(x)) feature(x,Math.min(y,next[1]),Math.max(y,next[1]));
      else feature(x,y,y);
    }
  }
  for (const j of joints) feature(j.x,j.y,j.y);
  for (const f of features) {
    for (const n of nodes) {
      if (f.bottom<n.y || f.top>n.y+n.h || f.x<=round(n.x) || f.x>=round(n.x+n.w)) continue;
      // Keep attachment points at the same fractional position on their card.
      const offset = (f.x-round(n.x))*CARD_WIDTH/n.w;
      constrain(n.x,f.x,offset); constrain(f.x,n.x,-offset);
    }
  }
  // A close couple (or siblings drawn side by side) must stay together,
  // including the junction where a line to their children begins.
  for (const r of routes) {
    if (!['spouse','sibling'].includes(r.kind) || r.points.length!==2) continue;
    const [a,b]=r.points;
    if (a[1]!==b[1]) continue;
    const scale=CARD_WIDTH/nodes[0].w;
    const left=Math.min(a[0],b[0]),right=Math.max(a[0],b[0]);
    const ports=[left,...joints.filter(j=>j.y===a[1] && j.x>left && j.x<right).map(j=>j.x),right].sort((a,b)=>a-b);
    for (let i=1;i<ports.length;i++) {
      const x=ports[i-1], next=ports[i], gap=(next-x)*scale;
      constrain(x,next,gap);constrain(next,x,-gap);
    }
  }
  features.sort((a,b)=>a.x-b.x);
  for (let i=0;i<features.length;i++) {
    const a=features[i];
    for (const b of features.slice(i+1)) {
      if (b.x===a.x || b.bottom<a.top || a.bottom<b.top) continue;
      const gap = a.card && b.card ? 24 : a.card || b.card ? 13 : 10;
      constrain(a.x,b.x,Math.min(gap,(b.x-a.x)*CARD_WIDTH/nodes[0].w));
    }
  }
  // Longest paths give the smallest possible width for these separations.
  // Average the left- and right-packed solutions so short rows sit between
  // the two extremes instead of collecting at the left edge of the canvas.
  const edges = [...bounds.values()];
  function pack(backward) {
    const positions = Array(xs.size).fill(0);
    for (let pass=0;pass<=xs.size;pass++) {
      let changed=false;
      for (const e of edges) {
        const from=backward?e.to:e.from, to=backward?e.from:e.to;
        const value=positions[from]+e.distance;
        if (value>positions[to]+0.0001) {positions[to]=value;changed=true;}
      }
      if (!changed) return positions;
    }
    throw new Error('Conflicting horizontal clearances');
  }
  const left=pack(false),right=pack(true),width=Math.max(...left);
  const x = value => {const i=xs.get(round(value));return round((left[i]+width-right[i])/2);};
  const top=Math.min(...nodes.map(n=>n.y));
  const oldHeight=nodes[0].h;
  const levels=[...new Set(nodes.map(n=>n.y))].sort((a,b)=>a-b);
  // Use actual ranks for connections which skip a generation.
  const ranks=new Map(nodes.map(n=>[n.y,n.rank]));
  const pitch=levels.length>1?(levels[1]-levels[0])/(ranks.get(levels[1])-ranks.get(levels[0])):oldHeight*2;
  function y(value) {
    const row=Math.floor((value-top)/pitch), offset=value-top-row*pitch;
    const inRow=offset<=oldHeight ? offset/oldHeight*CARD_HEIGHT : CARD_HEIGHT+(offset-oldHeight)/(pitch-oldHeight)*ROW_GAP;
    return round(row*(CARD_HEIGHT+ROW_GAP)+inRow);
  }
  const point=([a,b])=>[x(a),y(b)];
  return {
    nodes:nodes.map(n=>({...n,x:x(n.x),y:y(n.y),w:CARD_WIDTH,h:CARD_HEIGHT})),
    routes:routes.map(r=>({...r,points:r.points.map(point)})),
    joints:joints.map(j=>({...j,x:x(j.x),y:y(j.y)}))
  };
}

function compactBranches(branches) {
  const result={groups:[],routes:[],junctions:[]};
  let shelfX=0,shelfY=0,shelfHeight=0,maxWidth=0;
  for (const g of branches.groups) {
    const members=new Set(g.members);
    const part=compactGroup(g.nodes,branches.routes.filter(r=>members.has(r.people[0])),
                            branches.junctions.filter(j=>members.has(j.people[0])));
    const points=part.routes.flatMap(r=>r.points);
    const x0=Math.min(...part.nodes.map(n=>n.x),...points.map(p=>p[0]));
    const x1=Math.max(...part.nodes.map(n=>n.x+n.w),...points.map(p=>p[0]));
    const y0=Math.min(...part.nodes.map(n=>n.y),...points.map(p=>p[1]));
    const y1=Math.max(...part.nodes.map(n=>n.y+n.h),...points.map(p=>p[1]));
    const w=x1-x0+36, h=y1-y0+42;
    if (shelfX && shelfX+w>maxWidth) {shelfY+=shelfHeight+22;shelfX=0;shelfHeight=0;}
    const dx=shelfX+18-x0,dy=shelfY+28-y0;
    const translated=part.nodes.map(n=>({...n,x:round(n.x+dx),y:round(n.y+dy)}));
    result.groups.push({...g,x:shelfX,y:shelfY,w:round(w),h:round(h),nodes:translated});
    for (const r of part.routes) result.routes.push({...r,points:r.points.map(([x,y])=>[round(x+dx),round(y+dy)])});
    for (const j of part.joints) result.junctions.push({...j,x:round(j.x+dx),y:round(j.y+dy)});
    maxWidth=Math.max(maxWidth,w);
    shelfX+=w+18;shelfHeight=Math.max(shelfHeight,h);
  }
  return result;
}
module.exports = {compactBranches};
