const KulikovFamilyLayoutV2=(()=>{
  const W=280,H=180,PAIR_GAP=44,UNIT_GAP=95,ROW=360,PAD=42;
  class UF {
    constructor(ids){this.p=new Map(ids.map(id=>[id,id]));}
    find(x){let p=x;while(this.p.get(p)!==p)p=this.p.get(p);while(x!==p){const q=this.p.get(x);this.p.set(x,p);x=q;}return p;}
    join(a,b){a=this.find(a);b=this.find(b);if(a!==b)this.p.set(b,a);}
  }
  const mean=xs=>xs.reduce((s,x)=>s+x,0)/xs.length;
  const familyKey=ids=>ids.slice().sort().join('+');
  function separate(row,desired){
    let prefix=0;const blocks=[],prefixes=[];
    for(let i=0;i<row.length;i++){
      const u=row[i];prefixes[i]=prefix;const v=desired(u)-u.width/2-prefix;
      blocks.push({first:i,last:i,sum:v,n:1});
      while(blocks.length>1&&blocks.at(-2).sum/blocks.at(-2).n>blocks.at(-1).sum/blocks.at(-1).n){const b=blocks.pop(),a=blocks.pop();blocks.push({first:a.first,last:b.last,sum:a.sum+b.sum,n:a.n+b.n});}
      prefix+=u.width+UNIT_GAP;
    }
    for(const b of blocks)for(let i=b.first;i<=b.last;i++)row[i].x=b.sum/b.n+prefixes[i];
  }
  function topology(ids,rels){
    const same=new UF(ids),warnings=[],parentsByChild=new Map(),conflicts=[];
    for(const r of rels){if(r.relationship_type!=='parent-child')same.join(r.person_a_id,r.person_b_id);else{const a=parentsByChild.get(r.person_b_id)||[];a.push(r);parentsByChild.set(r.person_b_id,a);}}
    // Co-parent alignment is a drawing constraint, never a marriage assertion.
    for(const rs of parentsByChild.values()){const ps=[...new Set(rs.map(r=>r.person_a_id))];if(ps.length===2)same.join(ps[0],ps[1]);}
    const units=new Map(),owner=new Map();
    for(const id of ids){const key=same.find(id);if(!units.has(key))units.set(key,{id:key,ids:[],parents:new Set(),children:new Set(),rank:0,x:0});units.get(key).ids.push(id);owner.set(id,key);}
    const reaches=(start,target)=>{const seen=new Set(),queue=[start];while(queue.length){const id=queue.shift();if(id===target)return true;if(seen.has(id))continue;seen.add(id);queue.push(...units.get(id).children);}return false;};
    for(const r of rels.filter(r=>r.relationship_type==='parent-child')){const a=owner.get(r.person_a_id),b=owner.get(r.person_b_id);if(a===b||reaches(b,a)){conflicts.push(r.relationship_id);warnings.push(r.relationship_id+': связь '+r.person_a_id+' → '+r.person_b_id+' конфликтует с поколениями. Проверьте направление «родитель → ребёнок».');continue;}units.get(a).children.add(b);units.get(b).parents.add(a);}
    const indegree=new Map([...units].map(([id,u])=>[id,u.parents.size]));const queue=[...units.values()].filter(u=>!u.parents.size);let count=0;
    while(queue.length){const u=queue.shift();count++;for(const id of u.children){const v=units.get(id);v.rank=Math.max(v.rank,u.rank+1);indegree.set(id,indegree.get(id)-1);if(!indegree.get(id))queue.push(v);}}
    if(count!==units.size)warnings.push('Цикл родительства: нужна проверка направлений.');
    // Move short ancestral lines closer to their children where longer lines set the depth.
    for(const u of [...units.values()].sort((a,b)=>b.rank-a.rank)){
      if(u.children.size)u.rank=Math.min(...[...u.children].map(id=>units.get(id).rank))-1;
      u.ids.sort();
      u.width=u.ids.length*W+(u.ids.length-1)*PAIR_GAP;
    }
    return {units,owner,warnings,conflicts,parentsByChild,rels};
  }

  function relationsForDrawing(rels){
    const grouped=new Map();
    for(const r of rels){
      const pair=[r.person_a_id,r.person_b_id];
      if(r.relationship_type!=='parent-child')pair.sort();
      const key=[r.relationship_type,...pair].join('/');
      if(!grouped.has(key))grouped.set(key,{...r,recordIds:[]});
      grouped.get(key).recordIds.push(r.relationship_id);
    }
    return [...grouped.values()];
  }

  // Each subtree receives a horizontal interval wide enough for its branches.
  // In a pedigree with several parents, other parent edges still take part in scoring.
  function seedPlacement(part,reverse,flip,seed){
    const {units,rels,owner}=part;
    const priority=id=>{
      if(!seed)return 0;
      let h=seed;for(const c of id)h=Math.imul(h^c.charCodeAt(0),16777619);
      h=Math.imul(h^(h>>>16),0x45d9f3b);return h>>>0;
    };
    const ordered=[...units.values()].sort((a,b)=>a.rank-b.rank||priority(a.id)-priority(b.id)||a.id.localeCompare(b.id));
    if(reverse)ordered.reverse();
    const forest=new Map(ordered.map(u=>[u.id,[]])),roots=[];
    const forward=reverse?'children':'parents',backward=reverse?'parents':'children';
    for(const u of ordered){
      const neighbours=[...u[forward]].map(id=>units.get(id)).sort((a,b)=>
        Math.abs(u.rank-a.rank)-Math.abs(u.rank-b.rank)||(flip?-1:1)*a.id.localeCompare(b.id));
      if(neighbours.length)forest.get(neighbours[0].id).push(u);else roots.push(u);
    }
    const spans=new Map(),anchors=new Map(),gap=UNIT_GAP*1.7;
    const span=us=>us.reduce((sum,v)=>sum+spans.get(v.id),0)+gap*Math.max(0,us.length-1);
    for(const u of ordered.slice().reverse())spans.set(u.id,Math.max(u.width,span(forest.get(u.id))));
    const stack=[[roots,0]];
    while(stack.length){
      const [siblings,start]=stack.pop();let x=start;
      for(const u of siblings){
        const width=spans.get(u.id),centre=x+width/2,children=forest.get(u.id);
        anchors.set(u.id,centre);u.x=centre-u.width/2;
        if(children.length)stack.push([children,centre-span(children)/2]);
        x+=width+gap;
      }
    }
    const rows=[];for(const u of ordered)(rows[u.rank]??=[]).push(u);
    const lines=rows.filter(Boolean);
    for(const row of lines){row.sort((a,b)=>a.x-b.x);separate(row,u=>anchors.get(u.id));}
    const centre=u=>u.x+u.width/2;
    for(let pass=0;pass<6;pass++){
      for(const row of pass%2?lines.slice().reverse():lines){
        const targets=new Map();
        for(const u of row){
          const ns=[...u[pass%2?backward:forward]].map(id=>centre(units.get(id))).sort((a,b)=>a-b);
          const target=ns.length?(ns[(ns.length-1)>>1]+ns[ns.length>>1])/2:anchors.get(u.id);
          targets.set(u.id,.65*target+.35*anchors.get(u.id));
        }
        row.sort((a,b)=>targets.get(a.id)-targets.get(b.id)||a.id.localeCompare(b.id));
        separate(row,u=>targets.get(u.id));
      }
    }
    for(const unit of ordered){
      const goals=new Map(unit.ids.map(id=>[id,[]]));
      for(const r of rels){
        const a=owner.get(r.person_a_id),b=owner.get(r.person_b_id);
        if(a===b)continue;
        if(a===unit.id)goals.get(r.person_a_id).push(centre(units.get(b)));
        if(b===unit.id)goals.get(r.person_b_id).push(centre(units.get(a)));
      }
      const target=id=>goals.get(id).length?mean(goals.get(id)):centre(unit);
      unit.ids.sort((a,b)=>target(a)-target(b)||a.localeCompare(b));
    }
    return rows;
  }

  // Relax from several subtree orders using the individual attachment points in
  // a couple. A small pull to the seed interval keeps independent branches apart.
  function relax(part,rows,anchor,visit){
    const {owner,units,rels}=part,incident=new Map();
    for(const r of rels){
      if(r.relationship_type!=='parent-child'||owner.get(r.person_a_id)===owner.get(r.person_b_id))continue;
      for(const [id,other,side] of [[r.person_a_id,r.person_b_id,'down'],[r.person_b_id,r.person_a_id,'up']]){
        const k=owner.get(id);if(!incident.has(k))incident.set(k,{up:[],down:[]});
        incident.get(k)[side].push([id,other]);
      }
    }
    const offset=(u,id)=>u.ids.indexOf(id)*(W+PAIR_GAP)+W/2;
    for(let i=0;i<8;i++){
      const orderedRows=i%2?rows.filter(Boolean).reverse():rows.filter(Boolean);
      for(const row of orderedRows){
        const targets=new Map();
        for(const u of row){
          const aims=(incident.get(u.id)?.[i%2?'down':'up']||[]).map(([id,other])=>{
            const v=units.get(owner.get(other));return v.x+offset(v,other)-offset(u,id)+u.width/2;
          });
          targets.set(u.id,aims.length ? .96*mean(aims)+.04*anchor.get(u.id) : u.x+u.width/2);
        }
        row.sort((a,b)=>targets.get(a.id)-targets.get(b.id)||a.id.localeCompare(b.id));
        separate(row,u=>targets.get(u.id));
      }
      if(i>2)visit(rows);
    }
  }
  function quality(d){
    let length=0;
    for(const r of d.routes)for(let i=1;i<r.points.length;i++){
      length+=Math.abs(r.points[i][0]-r.points[i-1][0])+Math.abs(r.points[i][1]-r.points[i-1][1]);
    }
    return [d.metrics.hits.length,d.metrics.crossings.length,Math.round(length)];
  }
  function better(a,b){for(let i=0;i<a.length;i++)if(a[i]!==b[i])return a[i]<b[i];return false;}
  function capture(units){return [...units.values()].map(u=>({unit:u,x:u.x,ids:u.ids.slice()}));}
  function restore(plan){for(const {unit,x,ids} of plan){unit.x=x;unit.ids=ids.slice();}}
  function rowsOf(units){
    const rows=[];for(const u of units.values())(rows[u.rank]??=[]).push(u);
    for(const row of rows.filter(Boolean))row.sort((a,b)=>a.x-b.x||a.id.localeCompare(b.id));return rows;
  }
  // Undirected branch intervals also cover branches connected through a marriage.
  // Generations still determine y; walking from different junctions changes only x.
  function placeFromJunction(part,root,reverse){
    const units=part.units,seen=new Set([root.id]),queue=[root],children=new Map(),width=new Map();
    for(let i=0;i<queue.length;i++){
      const u=queue[i],next=[...u.parents,...u.children].map(id=>units.get(id)).filter(v=>!seen.has(v.id));
      next.sort((a,b)=>(reverse?-1:1)*(a.rank-b.rank||a.id.localeCompare(b.id)));
      for(const v of next){seen.add(v.id);queue.push(v);}children.set(u.id,next);
    }
    for(const u of queue.slice().reverse()){
      const next=children.get(u.id);width.set(u.id,Math.max(u.width,next.reduce((s,v)=>s+width.get(v.id),0)+Math.max(0,next.length-1)*UNIT_GAP));
    }
    const centres=new Map([[root.id,width.get(root.id)/2]]);
    for(const u of queue){
      const next=children.get(u.id),centre=centres.get(u.id);
      let x=centre-(next.reduce((s,v)=>s+width.get(v.id),0)+Math.max(0,next.length-1)*UNIT_GAP)/2;
      u.x=centre-u.width/2;u.ids.sort();
      for(const v of next){centres.set(v.id,x+width.get(v.id)/2);x+=width.get(v.id)+UNIT_GAP;}
    }
    const rows=rowsOf(units);for(const row of rows.filter(Boolean))separate(row,u=>centres.get(u.id));
    return {rows,centres};
  }
  function planPart(ids,rels){
    const part=topology(ids,rels),seedsByOrder=new Map();
    function considerSeed(rows){
      const candidate=quality(renderPart(part,rows));
      const signature=rows.filter(Boolean).map(row=>row.map(u=>u.ids.join('+')).join('/')).join('|');
      const previous=seedsByOrder.get(signature);
      if(!previous||better(candidate,previous.score))seedsByOrder.set(signature,{score:candidate,plan:capture(part.units)});
    }
    const seeds=ids.length>8&&ids.length<=160?[0,1,2,3,4,5]:[0];
    for(const seed of seeds)for(const reverse of [false,true])for(const flip of [false,true]){
      const rows=seedPlacement(part,reverse,flip,seed);considerSeed(rows);
      const anchors=new Map([...part.units.values()].map(u=>[u.id,u.x+u.width/2]));
      relax(part,rows,anchors,considerSeed);
    }
    if(part.units.size>2&&part.units.size<=80){
      const junctions=[...part.units.values()].sort((a,b)=>(b.parents.size+b.children.size)-(a.parents.size+a.children.size)||a.id.localeCompare(b.id)).slice(0,8);
      for(const root of junctions)for(const reverse of [false,true]){
        const {rows,centres}=placeFromJunction(part,root,reverse);considerSeed(rows);
        relax(part,rows,centres,considerSeed);
      }
    }
    const candidates=[...seedsByOrder.values()].sort((a,b)=>better(a.score,b.score)?-1:better(b.score,a.score)?1:0);
    let winner;
    for(const candidate of candidates.slice(0,ids.length>160?1:4)){
      const result=ids.length>160?candidate:refinePlacement(part,candidate);
      if(!winner||better(result.score,winner.score))winner=result;
      if(!winner.score[0]&&!winner.score[1])break;
    }
    restore(winner.plan);const rows=rowsOf(part.units);
    part.rows=rows;part.plan=capture(part.units);
    const extent=renderPart(part,rows);
    const xs=extent.routes.flatMap(r=>r.points.map(p=>p[0])).concat([...part.units.values()].flatMap(u=>[u.x,u.x+u.width]));
    part.left=Math.min(...xs);part.width=Math.max(...xs)-part.left;
    part.depth=rows.length;return part;
  }

  // A single-row swap cannot untangle a branch if both ends of its connections
  // must move together. Try each detachable subtree on both sides of its junction.
  function moveBranches(part,score){
    const units=part.units,neighbours=u=>[...u.children,...u.parents].map(id=>units.get(id));
    for(const junction of units.values())for(const first of neighbours(junction)){
      const branch=new Set(),stack=[first];let detachable=true;
      while(stack.length&&detachable){
        const u=stack.pop();if(branch.has(u))continue;branch.add(u);
        for(const v of neighbours(u)){
          if(v===junction){if(u!==first)detachable=false;}
          else if(!branch.has(v))stack.push(v);
        }
      }
      if(!detachable||branch.size>units.size/2)continue;
      let left=Infinity,right=-Infinity;
      for(const u of branch){left=Math.min(left,u.x);right=Math.max(right,u.x+u.width);}
      const start=capture(units);let winner=start;
      for(const dx of [junction.x-UNIT_GAP-right,junction.x+junction.width+UNIT_GAP-left]){
        restore(start);
        for(const u of branch)u.x+=dx;
        const trial=rowsOf(units);
        for(const row of trial.filter(Boolean))separate(row,u=>u.x+u.width/2);
        const next=quality(renderPart(part,trial));
        if(better(next,score)){score=next;winner=capture(units);}
      }
      restore(winner);
      if(!score[0]&&!score[1])return score;
    }
    return score;
  }
  function refinePlacement(part,candidate){
    restore(candidate.plan);let score=candidate.score;
    const rows=rowsOf(part.units);
    // Score actual routed segments, including spouse and sibling lines, after each trial.
    // Limit expensive local refinement on very large components.
    const limit=part.units.size>100?1:5;
    for(let pass=0;pass<limit;pass++){
      let improved=false;
      const consider=(apply,undo)=>{
        apply();const next=quality(renderPart(part,rows));
        if(better(next,score)){score=next;improved=true;}else undo();
      };
      for(const row of rows.filter(Boolean)){
        for(const u of row)for(let i=1;i<u.ids.length;i++){
          const swap=()=>{[u.ids[i-1],u.ids[i]]=[u.ids[i],u.ids[i-1]];};consider(swap,swap);
        }
        for(let i=1;i<row.length;i++){
          const a=row[i-1],b=row[i],ax=a.x,bx=b.x;
          consider(()=>{a.x=bx+b.width-a.width;b.x=ax;row[i]=a;row[i-1]=b;},
                   ()=>{a.x=ax;b.x=bx;row[i-1]=a;row[i]=b;});
        }
      }
      // Slide within a branch's free space. Never squeeze the gap between neighbouring cards.
      for(const row of rows.filter(Boolean))for(let i=0;i<row.length;i++){
        const u=row[i],x=u.x,lo=i?row[i-1].x+row[i-1].width+UNIT_GAP:x-2*(W+UNIT_GAP);
        const hi=i+1<row.length?row[i+1].x-u.width-UNIT_GAP:x+2*(W+UNIT_GAP);
        if(hi-lo<1)continue;
        for(const target of [lo,hi,(lo+hi)/2]){
          if(Math.abs(u.x-target)<1)continue;
          const before=u.x;consider(()=>{u.x=target;},()=>{u.x=before;});
        }
      }
      if(!improved||!score[0]&&!score[1])break;
    }
    if((score[0]||score[1])&&part.units.size<=80)score=moveBranches(part,score);
    return {score,plan:capture(part.units)};
  }

  let previousKey=null,previousParts=null;
  function arrange(ids,relations,overrides={}){
    const sorted=ids.slice().sort();
    const key=JSON.stringify([sorted,relations.map(r=>[r.relationship_id,r.relationship_type,r.person_a_id,r.person_b_id])]);
    if(key!==previousKey){
      const rels=relationsForDrawing(relations),sets=new UF(sorted);
      for(const r of rels)sets.join(r.person_a_id,r.person_b_id);
      const groups=new Map();for(const id of sorted){const root=sets.find(id);if(!groups.has(root))groups.set(root,{ids:[],rels:[]});groups.get(root).ids.push(id);}
      for(const r of rels)groups.get(sets.find(r.person_a_id)).rels.push(r);
      const parts=[...groups.values()].sort((a,b)=>b.ids.length-a.ids.length||a.ids[0].localeCompare(b.ids[0])).map(g=>planPart(g.ids,g.rels));
      // Keep each connected family in its own area. Small separate families wrap below.
      const shelfWidth=Math.max(1250,Math.min(2600,(parts[0]?.width||0)+PAD));
      let x=0,rank=0,shelfDepth=0;
      for(const p of parts){
        if(x&&x+p.width>shelfWidth){rank+=shelfDepth+1;x=0;shelfDepth=0;}
        p.offsetRank=rank;p.offsetX=x+PAD-p.left;
        x+=p.width+UNIT_GAP*2;shelfDepth=Math.max(shelfDepth,p.depth);
      }
      previousParts=parts;previousKey=key;
    }
    const parts=previousParts,units=new Map(),rows=[];
    for(const p of parts){restore(p.plan);for(const u of p.units.values()){
      u.x+=p.offsetX;units.set(u.id,u);(rows[u.rank+p.offsetRank]??=[]).push(u);
    }}
    for(const row of rows.filter(Boolean)){
      row.sort((a,b)=>a.x-b.x);
      const hasOverride=row.some(u=>Number.isFinite(overrides[u.id]));if(!hasOverride)continue;
      for(const u of row)if(Number.isFinite(overrides[u.id]))u.x=overrides[u.id];
      const anchor=Math.max(0,row.findIndex(u=>u.id===overrides._anchor));
      for(let i=anchor-1;i>=0;i--)row[i].x=Math.min(row[i].x,row[i+1].x-row[i].width-UNIT_GAP);
      for(let i=anchor+1;i<row.length;i++)row[i].x=Math.max(row[i].x,row[i-1].x+row[i-1].width+UNIT_GAP);
    }
    const nodes=new Map(),routes=[],junctions=[],warnings=[],conflicts=[];
    for(const p of parts){
      const d=renderPart(p,p.rows),dy=p.offsetRank*ROW;
      for(const [id,n] of d.nodes)nodes.set(id,{...n,y:n.y+dy,rank:n.rank+p.offsetRank});
      for(const r of d.routes)routes.push({...r,points:r.points.map(([x,y])=>[x,y+dy])});
      for(const j of d.junctions)junctions.push({...j,y:j.y+dy});
      warnings.push(...d.warnings);conflicts.push(...d.conflicts);
    }
    return {nodes,units,rows,routes,junctions,warnings,conflicts,metrics:measure(nodes,routes)};
  }

  function renderPart(part,rows){
    const {units,parentsByChild,rels,warnings,conflicts}=part;
    const nodes=new Map();for(const u of units.values())u.ids.forEach((id,i)=>nodes.set(id,{id,x:u.x+i*(W+PAIR_GAP),y:PAD+u.rank*ROW,w:W,h:H,rank:u.rank,unit:u.id}));
    const groups=new Map();
    for(const [child,allRs] of parentsByChild){const rs=allRs.filter(r=>!conflicts.includes(r.relationship_id));if(!rs.length)continue;const ps=[...new Set(rs.map(r=>r.person_a_id))].sort();const parentSets=ps.length<=2?[ps]:ps.map(p=>[p]);for(const parents of parentSets){const key=familyKey(parents)+'@children';if(!groups.has(key))groups.set(key,{id:key,parents,children:[],rels:[]});const f=groups.get(key);f.children.push(child);f.rels.push(...rs.filter(r=>parents.includes(r.person_a_id)));}}
    const routes=[],junctions=[],buses=[];
    const add=(id,points,rs,people,kind)=>{const compact=points.filter((p,i)=>!i||p[0]!==points[i-1][0]||p[1]!==points[i-1][1]);if(compact.length>1)routes.push({id,points:compact,relIds:rs.flatMap(r=>r.recordIds),people,kind});};
    const lateralLanes=new Map();
    const laterals=rels.filter(r=>r.relationship_type!=='parent-child').map(r=>{
      const pair=[nodes.get(r.person_a_id),nodes.get(r.person_b_id)].sort((a,b)=>a.x-b.x);
      return {r,left:pair[0],right:pair[1]};
    }).sort((a,b)=>(a.right.x-a.left.x)-(b.right.x-b.left.x)||a.left.x-b.left.x);
    for(const {r,left,right} of laterals){
      const people=[left.id,right.id];
      if(right.x-left.x-W<PAIR_GAP+1){
        add(r.relationship_id,[[left.x+W,left.y+H/2],[right.x,right.y+H/2]],[r],people,r.relationship_type);
      }else{
        const tracks=lateralLanes.get(left.rank)||[];
        let lane=tracks.findIndex(intervals=>intervals.every(([a,b])=>right.x<a||left.x>b));
        if(lane<0){lane=tracks.length;tracks.push([]);}
        tracks[lane].push([left.x,right.x]);lateralLanes.set(left.rank,tracks);
        const y=left.y-18-lane*14;
        // Reserve the middle port for descent lines so a spouse or sibling
        // entering from above cannot cover the person's incoming parent edge.
        const lx=left.x+W*.70, rx=right.x+W*.30;
        add(r.relationship_id,[[lx,left.y],[lx,y],[rx,y],[rx,right.y]],[r],people,r.relationship_type);
      }
    }
    for(const f of groups.values()){
      const ps=f.parents.map(id=>nodes.get(id)).sort((a,b)=>a.x-b.x),cs=f.children.map(id=>nodes.get(id));const yChild=Math.min(...cs.map(n=>n.y));let sx,sy;
      const marriage=ps.length===2&&rels.some(r=>r.relationship_type==='spouse'&&f.parents.includes(r.person_a_id)&&f.parents.includes(r.person_b_id));
      if(marriage&&Math.abs(ps[0].y-ps[1].y)<1&&ps[1].x-ps[0].x-W<PAIR_GAP+1){sx=(ps[0].x+W+ps[1].x)/2;sy=ps[0].y+H/2;junctions.push({x:sx,y:sy,people:f.parents});}
      else if(ps.length===1){sx=ps[0].x+W/2;sy=ps[0].y+H;}
      else{const by=Math.max(...ps.map(n=>n.y+H))+20;const xs=ps.map(n=>n.x+W/2);sx=(Math.min(...xs)+Math.max(...xs))/2;sy=by;for(const p of ps)add(f.id+'-parent-'+p.id,[[p.x+W/2,p.y+H],[p.x+W/2,by],[sx,by]],f.rels.filter(r=>r.person_a_id===p.id),f.parents,'parent-join');junctions.push({x:sx,y:sy,people:f.parents});}
      const xs=[sx,...cs.map(n=>n.x+W/2)];buses.push({...f,sx,sy,yChild,left:Math.min(...xs),right:Math.max(...xs),row:Math.max(...ps.map(n=>n.rank)),lane:0});
    }
    buses.sort((a,b)=>a.row-b.row||a.left-b.left);
    const lanes=new Map();
    for(const f of buses){const rowLanes=lanes.get(f.row)||[];let lane=rowLanes.findIndex(end=>end+24<f.left);if(lane<0)lane=rowLanes.length;rowLanes[lane]=f.right;lanes.set(f.row,rowLanes);f.lane=lane;
      const y=Math.min(f.yChild-28,Math.max(f.sy+24,PAD+f.row*ROW+H+48+lane*18));
      add(f.id+'-trunk',[[f.sx,f.sy],[f.sx,y]],f.rels,[...f.parents,...f.children],'parent-trunk');
      add(f.id+'-bus',[[f.left,y],[f.right,y]],f.rels,[...f.parents,...f.children],'parent-bus');
      for(const child of f.children){const n=nodes.get(child),rs=f.rels.filter(r=>r.person_b_id===child);add(f.id+'-'+child,[[n.x+W/2,y],[n.x+W/2,n.y]],rs,[...f.parents,child],'parent-child');}
    }
    for(const a of routes.filter(r=>r.kind==='parent-join'))for(const b of routes.filter(r=>r.kind==='parent-trunk'&&r.people.some(id=>a.people.includes(id)))){
      for(let i=1;i<a.points.length;i++)for(let j=1;j<b.points.length;j++){const aa=a.points[i-1],ab=a.points[i],ba=b.points[j-1],bb=b.points[j];const av=Math.abs(aa[0]-ab[0])<.01,bv=Math.abs(ba[0]-bb[0])<.01;if(av===bv)continue;const v=av?[aa,ab]:[ba,bb],h=av?[ba,bb]:[aa,ab],x=v[0][0],y=h[0][1];if(x>Math.min(h[0][0],h[1][0])&&x<Math.max(h[0][0],h[1][0])&&y>Math.min(v[0][1],v[1][1])&&y<Math.max(v[0][1],v[1][1]))junctions.push({x,y,people:a.people});}
    }
    for(const [i,r]of rels.filter(r=>conflicts.includes(r.relationship_id)).entries()){const a=nodes.get(r.person_a_id),b=nodes.get(r.person_b_id),side=Math.max(...[...nodes.values()].map(n=>n.x+n.w))+48+i*24;add(r.relationship_id,[[a.x+W/2,a.y+H],[a.x+W/2,a.y+H+24],[side,a.y+H+24],[side,b.y-24],[b.x+W/2,b.y-24],[b.x+W/2,b.y]],[r],[r.person_a_id,r.person_b_id],'generation-conflict');}
    const metrics=measure(nodes,routes);
    return {nodes,units,rows,routes,junctions,warnings,conflicts,metrics};
  }
  function measure(nodes,routes){
    const segs=routes.flatMap(r=>r.points.slice(1).map((p,i)=>({a:r.points[i],b:p,r}))),crossings=[],hits=[];
    const near=(a,b)=>Math.abs(a-b)<.01;
    for(let i=0;i<segs.length;i++){
      const s=segs[i],sv=near(s.a[0],s.b[0]);
      for(const n of nodes.values()){
        const inside=sv?s.a[0]>n.x+.1&&s.a[0]<n.x+n.w-.1&&Math.max(Math.min(s.a[1],s.b[1]),n.y+.1)<Math.min(Math.max(s.a[1],s.b[1]),n.y+n.h-.1):s.a[1]>n.y+.1&&s.a[1]<n.y+n.h-.1&&Math.max(Math.min(s.a[0],s.b[0]),n.x+.1)<Math.min(Math.max(s.a[0],s.b[0]),n.x+n.w-.1);
        if(inside)hits.push({route:s.r.id,node:n.id});
      }
      for(let j=0;j<i;j++){
        const t=segs[j],tv=near(t.a[0],t.b[0]);if(s.r.relIds.some(id=>t.r.relIds.includes(id)))continue;
        if(((s.r.kind==='parent-join'&&t.r.kind==='parent-trunk')||(t.r.kind==='parent-join'&&s.r.kind==='parent-trunk'))&&s.r.people.some(id=>t.r.people.includes(id)))continue;
        if(sv===tv){if(sv&&near(s.a[0],t.a[0])&&Math.max(Math.min(s.a[1],s.b[1]),Math.min(t.a[1],t.b[1]))+.1<Math.min(Math.max(s.a[1],s.b[1]),Math.max(t.a[1],t.b[1])))crossings.push([s.r.id,t.r.id]);else if(!sv&&near(s.a[1],t.a[1])&&Math.max(Math.min(s.a[0],s.b[0]),Math.min(t.a[0],t.b[0]))+.1<Math.min(Math.max(s.a[0],s.b[0]),Math.max(t.a[0],t.b[0])))crossings.push([s.r.id,t.r.id]);continue;}
        const v=sv?s:t,h=sv?t:s,x=v.a[0],y=h.a[1];if(x>Math.min(h.a[0],h.b[0])+.1&&x<Math.max(h.a[0],h.b[0])-.1&&y>Math.min(v.a[1],v.b[1])+.1&&y<Math.max(v.a[1],v.b[1])-.1)crossings.push([s.r.id,t.r.id]);
      }
    }return {crossings,hits};
  }
  return {arrange,measure,W,H,ROW};
})();
if(typeof module!=='undefined')module.exports=KulikovFamilyLayoutV2;


// Build only geometry. Source records and names never enter the layout engine.
if (require.main === module) {
  const fs = require('node:fs');
  const {groups, edges} = JSON.parse(fs.readFileSync(0, 'utf8'));
  const ids = groups.flatMap(group => group.members);
  const diagram = KulikovFamilyLayoutV2.arrange(ids, edges);
  const represented = new Set(diagram.routes.flatMap(route => route.relIds));
  if (diagram.metrics.hits.length || diagram.conflicts.length || edges.some(edge => !represented.has(edge.relationship_id))) {
    throw new Error('Family branches must represent every relationship without running through cards.');
  }
  if (diagram.metrics.crossings.length) throw new Error('Review crossing or overlapping branch lines before publication.');
  const branchGroups = groups.map(group => {
    const nodes = group.members.map(id => ({...diagram.nodes.get(id), group: group.id}));
    const x = Math.min(...nodes.map(n => n.x)) - 35;
    const y = Math.min(...nodes.map(n => n.y)) - 80;
    return {...group, x, y, w: Math.max(...nodes.map(n => n.x + n.w)) + 35 - x,
      h: Math.max(...nodes.map(n => n.y + n.h)) + 35 - y, nodes};
  });
  const branches = {groups: branchGroups, routes: diagram.routes, junctions: diagram.junctions};
  const compact = require('./compact_branches.cjs').compactBranches(branches);
  const nodes = new Map(compact.groups.flatMap(g=>g.nodes.map(n=>[n.id,n])));
  const check = KulikovFamilyLayoutV2.measure(nodes,compact.routes);
  if (check.hits.length || check.crossings.length) throw new Error('Compaction introduced a collision.');
  process.stdout.write(JSON.stringify(compact));
}
