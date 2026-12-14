(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const canvas = $("stateCanvas"), ctx = canvas.getContext("2d");
  const parentOrigin=new URLSearchParams(location.search).get("parentOrigin");
  const state = { data:null, baseData:null, selected:null, sessionId:null, yaw:-0.65, pitch:0.42, zoom:1, axisX:"momentum", axisY:"energy", palette:"spectrum", drag:null, frame:0, playing:false, timer:null, allowedOrigin:parentOrigin||location.origin };
  const catalog = {
    jw_ground_state: {
      label:"Fermiones · General spin-orbital · Jordan–Wigner",
      presets:{
        two_modes_one_particle:{label:"2 modos · 1 partícula · hopping",modes:2,particles:1,unit:"MeV",reference:-0.08309518948453004},
        four_modes_two_particles:{label:"4 modos · 2 partículas · términos 1 y 2 cuerpos",modes:4,particles:2,unit:"MeV",reference:null}
      }
    }
  };
  const presetSelect=$("presetSelect"), hSelect=$("hamiltonianSelect");
  function setStatus(text,ok=false){$("connectionStatus").lastElementChild.textContent=text;$("connectionStatus").querySelector(".status-dot").style.background=ok?"var(--green)":"var(--gold)";}
  function resize(){const r=canvas.getBoundingClientRect(),dpr=Math.min(devicePixelRatio||1,2);canvas.width=Math.max(1,Math.floor(r.width*dpr));canvas.height=Math.max(1,Math.floor(r.height*dpr));ctx.setTransform(dpr,0,0,dpr,0,0);draw();}
  function project(n,w,h,range){
    const x=(n._x??0)/range.x,y=(n._y??0)/range.y,z=(n._amp??0)/range.z;
    const cy=Math.cos(state.yaw),sy=Math.sin(state.yaw),cp=Math.cos(state.pitch),sp=Math.sin(state.pitch);
    const rx=x*cy-y*sy, ry=x*sy+y*cy, rz=z;
    const py=ry*cp-rz*sp,pz=ry*sp+rz*cp;
    const scale=Math.min(w,h)*.31*state.zoom,depth=4+pz;
    return {x:w/2+rx*scale*4/depth,y:h*.59-py*scale*4/depth,depth};
  }
  function axisValue(node,index,axis){
    if(state.data?.current_state_space==="partial:configuration"&&node.partial_position){
      if(axis===state.data.x_observable)return Number(node.partial_position.x);
      if(axis===state.data.y_observable)return Number(node.partial_position.y);
    }
    if(axis==="basis_index")return index;
    const metadata=node.metadata||{};
    if(axis.startsWith("observable:")){
      const key=axis.slice(11);
      if(key===metadata.x_observable)return Number(node.o1??node.R_components?.O1??node.R?.[0]);
      if(key===metadata.y_observable)return Number(node.o2??node.R_components?.O2??node.R?.[1]);
      return Number(node.observables?.[key]);
    }
    if(axis===metadata.x_observable)return Number(node.o1??node.R_components?.O1??node.R?.[0]);
    if(axis===metadata.y_observable)return Number(node.o2??node.R_components?.O2??node.R?.[1]);
    if(Object.prototype.hasOwnProperty.call(node.observables||{},axis))return Number(node.observables[axis]);
    return Number(node[axis]);
  }
  function configureAxes(payload,preserveSelection=false){
    const previousX=state.axisX,previousY=state.axisY;
    const declared=payload.state_observable_spaces||[];
    const spaces=declared.length?{
      x:declared,y:declared,
      default_x:declared.some(v=>v.id==="momentum")?"momentum":(declared.some(v=>v.id==="position")?"position":"basis_index"),
      default_y:declared.some(v=>v.id==="energy")?"energy":declared[0]?.id
    }:(payload.coordinate_spaces||{});
    const xs=(spaces.x||[]).filter(v=>v.available),ys=(spaces.y||[]).filter(v=>v.available);
    const xsel=$("axisXSelect"),ysel=$("axisYSelect");
    const fill=(sel,items)=>{sel.innerHTML="";items.forEach(item=>{const o=document.createElement("option");o.value=item.id;o.textContent=item.label+(item.unit&&item.unit!=="unspecified"?" ("+item.unit+")":"");sel.appendChild(o);});};
    fill(xsel,xs.length?xs:[{id:"basis_index",label:"Índice de base",unit:""}]);fill(ysel,ys.length?ys:[{id:"energy",label:"Energía",unit:""}]);
    state.axisX=preserveSelection&&xs.some(v=>v.id===previousX)?previousX:(spaces.default_x||xsel.options[0]?.value||"basis_index");
    state.axisY=preserveSelection&&ys.some(v=>v.id===previousY)?previousY:(spaces.default_y||ysel.options[0]?.value||"energy");
    xsel.value=state.axisX;ysel.value=state.axisY;
    $("axisXLegend").textContent="X · "+(xsel.selectedOptions[0]?.textContent||state.axisX);
    $("axisYLegend").textContent="Y · "+(ysel.selectedOptions[0]?.textContent||state.axisY);
  }
  function configureStateSpaces(payload){
    const select=$("stateSpaceSelect"),items=payload.state_representations||[];
    select.innerHTML="";
    items.forEach(item=>{const option=document.createElement("option");option.value=item.id;option.textContent="Auxiliar · Fock · "+item.label;select.appendChild(option);});
    const modeGeometry=payload.fermionic_mode_geometry||{};
    (modeGeometry.representations||[]).forEach(item=>{
      const option=document.createElement("option");
      option.value="mode:"+item.id;
      option.textContent="Modos · "+item.label;
      select.appendChild(option);
    });
    if(!select.options.length){const option=document.createElement("option");option.value="position";option.textContent="Configuración";select.appendChild(option);}
    if(payload.graph_type==="mode"){
      const option=document.createElement("option");
      option.value="mode:mode";option.textContent="Modos individuales · posiciones propias";
      select.appendChild(option);
    }

    const preferred=payload.graph_type==="mode"?"mode:mode":(payload.default_state_space||"occupation");
    select.value=preferred;
    if(select.value!==preferred&&modeGeometry.default_representation){
      const modeValue="mode:"+modeGeometry.default_representation;
      if([...select.options].some(option=>option.value===modeValue))select.value=modeValue;
    }
    $("axisZLegend").textContent="Z · amplitud en "+(select.selectedOptions[0]?.textContent||"posición");
  }
  function applyStateSpace(id){
    const base=state.baseData;if(!base)return;
    const isMode=id.startsWith("mode:");
    const modeId=isMode?id.slice(5):null;
    const modeGeometry=base.fermionic_mode_geometry||{};
    const rep=id==="partial:configuration"
      ?base.partial_configuration_projection
      :id==="mode:mode"&&base.graph_type==="mode"
        ?{id:"mode",label:"Modos fermiónicos individuales",nodes:base.nodes,couplings:base.couplings,cycles:base.polygons||[]}
        :isMode
          ?(modeGeometry.representations||[]).find(item=>item.id===modeId)
          :(base.state_representations||[]).find(item=>item.id===id);
    if(!rep)return;
    state.data={
      ...base,
      nodes:structuredClone(rep.nodes),
      couplings:structuredClone(rep.couplings||[]),
      coordinate_spaces:isMode&&modeGeometry.coordinate_spaces?structuredClone(modeGeometry.coordinate_spaces):base.coordinate_spaces,
      basisLabel:(id==="partial:configuration"?"Representación Fermiónica de Laffita · coincidencia parcial · ":isMode?"Representación Fermiónica de Laffita · modos · ":"Representación Fermiónica de Laffita · configuraciones · ")+rep.label,
      current_state_space:id,
      x_observable:base.x_observable||base.state_observable_spaces?.[0]?.id||state.axisX,
      y_observable:base.y_observable||state.axisY,
      vertex_semantics:id==="partial:configuration"||isMode||base.graph_type==="mode"?"independent_fermionic_field_modes":"complete_fermionic_fock_configurations",
      geometryCycles:structuredClone(rep.cycles||rep.polygons||[])
    };
    state.selected=state.data.nodes[0]?.id??null;
    configureAxes(state.data,true);
    configureFullEngineControls(state.data);
    $("axisZLegend").textContent="Z · amplitud en "+rep.label;
    $("basisCaption").textContent=state.data.basisLabel;
    $("visualTitle").textContent=id==="partial:configuration"?"Representación Fermiónica de Laffita · configuraciones parciales":isMode?"Representación Fermiónica de Laffita · grafo de modos":"Representación Fermiónica de Laffita · grafo de configuraciones";
    renderDetails();draw();
  }
  function paletteColor(key){
    let hash=2166136261;
    for(let i=0;i<key.length;i++){hash^=key.charCodeAt(i);hash=Math.imul(hash,16777619);}
    const unit=(hash>>>0)/4294967295;
    let hue=unit*360,saturation=78,lightness=66;
    if(state.palette==="pastel"){saturation=62;lightness=77;}
    else if(state.palette==="contrast"){saturation=96;lightness=59;hue=Math.round(hue/30)*30;}
    else if(state.palette==="warm"){hue=8+unit*62;saturation=82;lightness=64;}
    else if(state.palette==="cool"){hue=165+unit*135;saturation=78;lightness=64;}
    return `hsl(${Math.round(hue)} ${saturation}% ${lightness}%)`;
  }
  function draw(){
    const w=canvas.clientWidth,h=canvas.clientHeight;if(!w||!h)return;
    ctx.clearRect(0,0,w,h);
    const g=ctx.createRadialGradient(w*.5,h*.48,10,w*.5,h*.5,Math.max(w,h)*.7);g.addColorStop(0,"#172b40");g.addColorStop(1,"#09111b");ctx.fillStyle=g;ctx.fillRect(0,0,w,h);
    const data=state.data;if(!data||!data.nodes?.length){drawAxes(w,h);return;}
    const entanglementGroups=(data.collective_overlaps||[]).filter(group=>group.entangled_across_declared_cut===true&&group.collective_position&&[group.collective_position.x,group.collective_position.y,group.collective_position.z].every(value=>Number.isFinite(Number(value))));
    const entangledMembers=new Map();
    entanglementGroups.forEach((group,index)=>(group.mode_indices||[]).forEach(mode=>{
      const node=data.nodes.find(item=>Number(item.metadata?.mode_index)===Number(mode));
      if(!node)return;
      const memberships=entangledMembers.get(node.id)||[];
      memberships.push({group,index});
      entangledMembers.set(node.id,memberships);
    }));
    const nodes=data.nodes.map((n,i)=>({...n,_basisIndex:i,_x:axisValue(n,i,state.axisX),_y:axisValue(n,i,state.axisY),_amp:geometricHeight(n)}));
    const maxAbs=(arr,key)=>Math.max(1e-9,...arr.map(n=>Math.abs(Number(n[key])||0)));
    const range={x:maxAbs(nodes,"_x"),y:maxAbs(nodes,"_y"),z:Math.max(1,...nodes.map(n=>Math.abs(n._amp)),...entanglementGroups.map(g=>Math.abs(Number(g.collective_position.z)||0)))};
    const individualPoints=new Map(nodes.map(n=>[n.id,{...project(n,w,h,range),node:n}]));
    const points=new Map(nodes.map(n=>{
      const memberships=entangledMembers.get(n.id)||[];
      // A mode in exactly one confirmed cut can occupy that group's collective
      // position. Multiple overlapping cuts have distinct collective positions;
      // keep the individual mode anchored and show every membership as a ring.
      const position=memberships.length===1?memberships[0].group.collective_position:null;
      const visualNode=position?{...n,_x:Number(position.x),_y:Number(position.y),_amp:Number(position.z)}:n;
      return [n.id,{...project(visualNode,w,h,range),node:n,visualNode,entanglement:memberships}];
    }));
    state.renderPoints=points;
    drawAxes(w,h);
    let declaredPolygons=[];
    try{declaredPolygons=JSON.parse($("laffitaPolygons").value.trim()||"[]");}catch(_error){}
    [...(data.geometryCycles||data.polygons||[]),...declaredPolygons].forEach(cycle=>{
      const polygon=(cycle.vertices||[]).map(vertex=>points.get(String(vertex))||points.get(nodes[Number(vertex)]?.id)).filter(Boolean);
      if(polygon.length<3)return;
      ctx.beginPath();ctx.moveTo(polygon[0].x,polygon[0].y);
      polygon.slice(1).forEach(point=>ctx.lineTo(point.x,point.y));
      ctx.closePath();
      ctx.fillStyle="rgba(89,169,255,.12)";
      ctx.strokeStyle="rgba(89,169,255,.52)";
      ctx.lineWidth=1.2;ctx.fill();ctx.stroke();
    });
    let declaredChains=[];
    try{declaredChains=JSON.parse($("laffitaChains").value.trim()||"[]");}catch(_error){}
    [...(data.chains||[]),...declaredChains].forEach(chain=>{
      const vertices=(chain.nodes||chain.vertices||[]).map(id=>points.get(String(id))).filter(Boolean);
      if(vertices.length<2)return;
      ctx.beginPath();ctx.moveTo(vertices[0].x,vertices[0].y);
      vertices.slice(1).forEach(point=>ctx.lineTo(point.x,point.y));
      ctx.strokeStyle="rgba(255,205,115,.8)";ctx.lineWidth=2;ctx.setLineDash([7,4]);ctx.stroke();ctx.setLineDash([]);
    });
    (data.couplings||[]).forEach(c=>{
      const a=points.get(c.source),b=points.get(c.target);if(!a||!b)return;
      const rawWeight=c.value??c.weight;
      const cv=complexParts(rawWeight),strength=Number.isFinite(Number(c.magnitude))?Math.abs(Number(c.magnitude)):complexMagnitude(rawWeight),width=1+Math.min(5,strength*3);
      const edgeColor=c.active===false?"rgba(150,164,180,.55)":(cv.real<0?"rgba(255,123,123,.8)":"rgba(80,214,160,.8)");
      const dx=b.x-a.x,dy=b.y-a.y,distance=Math.hypot(dx,dy),bend=c.directed?(distance<18?26:Math.min(24,distance*.16)):0;
      const normal=distance>1e-6?{x:-dy/distance,y:dx/distance}:{x:0,y:-1};
      const control={x:(a.x+b.x)/2+normal.x*bend,y:(a.y+b.y)/2+normal.y*bend};
      ctx.beginPath();ctx.moveTo(a.x,a.y);if(c.directed)ctx.quadraticCurveTo(control.x,control.y,b.x,b.y);else ctx.lineTo(b.x,b.y);
      ctx.strokeStyle=edgeColor;ctx.lineWidth=width;ctx.setLineDash(c.active===false?[5,4]:[]);ctx.stroke();ctx.setLineDash([]);
      let mx=(a.x+b.x)/2,my=(a.y+b.y)/2;
      if(c.directed){
        const t=.82,one=1-t,tip={x:one*one*a.x+2*one*t*control.x+t*t*b.x,y:one*one*a.y+2*one*t*control.y+t*t*b.y};
        const tangent={x:2*one*(control.x-a.x)+2*t*(b.x-control.x),y:2*one*(control.y-a.y)+2*t*(b.y-control.y)},angle=Math.atan2(tangent.y,tangent.x),size=9;
        ctx.beginPath();ctx.moveTo(tip.x,tip.y);ctx.lineTo(tip.x-size*Math.cos(angle-.48),tip.y-size*Math.sin(angle-.48));ctx.lineTo(tip.x-size*Math.cos(angle+.48),tip.y-size*Math.sin(angle+.48));ctx.closePath();ctx.fillStyle=edgeColor;ctx.fill();
        const vectorStart={x:one*one*a.x+2*one*t*control.x+t*t*b.x,y:one*one*a.y+2*one*t*control.y+t*t*b.y};
        ctx.beginPath();ctx.moveTo(vectorStart.x,vectorStart.y);ctx.lineTo(vectorStart.x+tangent.x*.08,vectorStart.y+tangent.y*.08);ctx.strokeStyle=edgeColor;ctx.lineWidth=2;ctx.stroke();
        mx=control.x;my=control.y;
      }
      ctx.fillStyle="#b5c5d8";ctx.font="10px system-ui";ctx.fillText(c.label||String(strength.toPrecision(3)),mx+5,my-5);
    });
    (data.hyperedges||[]).forEach(edge=>{
      const incident=(edge.vertices||[]).map(id=>points.get(String(id))).filter(Boolean);
      if(incident.length<2)return;
      const center={x:incident.reduce((s,p)=>s+p.x,0)/incident.length,y:incident.reduce((s,p)=>s+p.y,0)/incident.length};
      const isEntanglement=edge.metadata?.relationship_type==="entanglement_candidate";
      const edgeColor=isEntanglement?"rgba(255,190,92,.9)":"rgba(183,142,255,.82)";
      const inputs=new Set(edge.inputs||[]),outputs=new Set(edge.outputs||[]);
      const drawPort=(from,to,arrow)=>{
        ctx.beginPath();ctx.moveTo(from.x,from.y);ctx.lineTo(to.x,to.y);
        ctx.strokeStyle=edgeColor;ctx.lineWidth=isEntanglement?2.5:2;ctx.setLineDash(isEntanglement?[2,4]:[5,3]);ctx.stroke();ctx.setLineDash([]);
        if(arrow){
          const angle=Math.atan2(to.y-from.y,to.x-from.x),size=7;
          ctx.beginPath();ctx.moveTo(to.x,to.y);
          ctx.lineTo(to.x-size*Math.cos(angle-.48),to.y-size*Math.sin(angle-.48));
          ctx.lineTo(to.x-size*Math.cos(angle+.48),to.y-size*Math.sin(angle+.48));
          ctx.closePath();ctx.fillStyle=edgeColor;ctx.fill();
        }
      };
      ctx.fillStyle=isEntanglement?"#ffd18a":"#d3c0ff";ctx.font="10px system-ui";
      ctx.fillText(isEntanglement?"Entrelazamiento candidato":"Interacción",center.x+5,center.y-5);
      incident.forEach(point=>{
        const id=String(point.node.id);
        const isInput=inputs.has(id),isOutput=outputs.has(id);
        if(!inputs.size&&!outputs.size)drawPort(point,center,false);
        else{
          if(isInput)drawPort(point,center,true);
          if(isOutput)drawPort(center,point,true);
        }
      });
      ctx.fillStyle="#c6a8ff";ctx.font="10px system-ui";
      ctx.fillText(edge.label||edge.id,center.x+5,center.y-5);
    });
    const coincidenceKey=node=>[node._x,node._y,node._amp].map(value=>Number(value).toPrecision(9)).join("|");
    const coincidenceCounts=new Map();nodes.forEach(node=>{const key=coincidenceKey(node);coincidenceCounts.set(key,(coincidenceCounts.get(key)||0)+1);});
    const nodeColor=(node)=>{
      const memberships=entangledMembers.get(node.id)||[];
      if(memberships.length)return paletteColor("entangled-memberships:"+memberships.map(item=>item.group.id).sort().join("|"));
      const key=coincidenceKey(node);
      return paletteColor((coincidenceCounts.get(key)||0)>1?"coincident:"+key:"node:"+node.id);
    };
    [...points.values()].sort((a,b)=>a.depth-b.depth).forEach(p=>{
      const selected=state.selected===p.node.id,r=selected?9:6+Math.min(5,p.node._amp*5),color=nodeColor(p.node),memberships=p.entanglement||[],blink=memberships.length>0&&((Math.floor(performance.now()/420)%2)===0);
      ctx.save();ctx.globalAlpha=blink?0.22:1;
      ctx.beginPath();ctx.arc(p.x,p.y,r,0,Math.PI*2);ctx.fillStyle=selected?"#fff":color;ctx.shadowColor=color;ctx.shadowBlur=selected?22:12;ctx.fill();ctx.shadowBlur=0;
      ctx.strokeStyle=selected?"#fff":color;ctx.lineWidth=selected?2.5:1.8;ctx.stroke();
      memberships.forEach((membership,index)=>{ctx.beginPath();ctx.arc(p.x,p.y,r+5+index*4,0,Math.PI*2);ctx.strokeStyle=paletteColor("entangled:"+membership.group.id);ctx.lineWidth=1.8;ctx.setLineDash([3,3]);ctx.stroke();ctx.setLineDash([]);});
      ctx.restore();
      const visualCoincidents=[...points.values()].filter(other=>Math.hypot(other.x-p.x,other.y-p.y)<1.5);
      const labelIndex=visualCoincidents.findIndex(other=>other.node.id===p.node.id),labelCount=visualCoincidents.length;
      const labelAngle=(labelIndex/Math.max(1,labelCount))*Math.PI*2-Math.PI/2;
      const labelRadius=labelCount>1?24+Math.ceil(labelCount/8)*8:12;
      const labelX=p.x+Math.cos(labelAngle)*labelRadius,labelY=p.y+Math.sin(labelAngle)*labelRadius;
      if(labelCount>1||data.stateKind==="vacuum"){ctx.beginPath();ctx.moveTo(p.x,p.y);ctx.lineTo(labelX,labelY);ctx.strokeStyle=memberships.length?nodeColor(p.node):"rgba(210,225,242,.38)";ctx.lineWidth=1;ctx.stroke();}
      if(data.stateKind==="vacuum"||labelCount>1||nodes.length<=32||p.node.probability>1e-10||selected){ctx.fillStyle=memberships.length?nodeColor(p.node):"#e8eef6";ctx.font="11px system-ui";ctx.textAlign="center";ctx.fillText(p.node.label||p.node.id,labelX,labelY-4);ctx.textAlign="start";}
    });
    const modePoints=new Map(nodes.map(n=>[Number(n.metadata?.mode_index),individualPoints.get(n.id)]).filter(([index,point])=>Number.isFinite(index)&&point));
    const drawCollectiveMarker=(position,label,members,color,dash)=>{
      if(!position||!Number.isFinite(Number(position.x))||!Number.isFinite(Number(position.y))||!Number.isFinite(Number(position.z)))return;
      const pseudo={_x:Number(position.x),_y:Number(position.y),_amp:Number(position.z)};
      const center=project(pseudo,w,h,range);
      (members||[]).forEach(index=>{
        const member=modePoints.get(Number(index));if(!member)return;
        ctx.beginPath();ctx.setLineDash(dash||[4,4]);ctx.moveTo(member.x,member.y);ctx.lineTo(center.x,center.y);
        ctx.strokeStyle=color;ctx.lineWidth=1.3;ctx.stroke();ctx.setLineDash([]);
      });
      ctx.beginPath();ctx.arc(center.x,center.y,12,0,Math.PI*2);
      ctx.setLineDash(dash||[4,3]);ctx.strokeStyle=color;ctx.lineWidth=2;ctx.stroke();ctx.setLineDash([]);
      ctx.fillStyle=color;ctx.font="10px system-ui";ctx.fillText(label,center.x+14,center.y+4);
    };
    // Partial-configuration coincidence is not a fermionic mode vertex and is intentionally not rendered.
    (data.collective_overlaps||[]).forEach(group=>{
      const isEntangled=group.entangled_across_declared_cut===true;
      drawCollectiveMarker(group.collective_position,(isEntangled?"Ψ · ":"Σ · ")+group.label,group.mode_indices,isEntangled?paletteColor("entangled:"+group.id):"rgba(150,165,180,.85)",isEntangled?[6,3]:[2,5]);
    });
    if(entanglementGroups.length&&!state.blinkLoop){state.blinkLoop=true;const pulse=()=>{if(!state.data?.collective_overlaps?.some(group=>group.entangled_across_declared_cut===true)){state.blinkLoop=false;return;}draw();requestAnimationFrame(pulse);};requestAnimationFrame(pulse);}
    const zBasis=$("stateSpaceSelect").selectedOptions[0]?.textContent||state.data.current_state_space||state.data.default_state_space||"posición";
    const xLabel=$("axisXSelect").selectedOptions[0]?.textContent||state.axisX;
    const yLabel=$("axisYSelect").selectedOptions[0]?.textContent||state.axisY;
    const basisId=state.data.current_state_space||state.data.default_state_space||"occupation";
    const vertexDescription=basisId==="occupation"
      ?"Vértices: configuraciones completas de Fock |n⟩, con nᵢ∈{0,1}."
      :"Vértices: estados propios de la base "+zBasis+".";
    $("dataNotice").textContent=state.data.vertex_semantics==="complete_fermionic_fock_configurations"
      ?vertexDescription+" La altura geométrica sigue Z="+zValueLabel()+"; la probabilidad de configuración es Pₙ=|Cₙ|² y la fase se conserva como atributo complejo, no como coordenada Z. X: "+xLabel+(state.axisX==="basis_index"?" (coordenada auxiliar, no observable físico)":"")+". Y: "+yLabel+(state.axisY==="basis_index"?" (coordenada auxiliar, no observable físico)":"")+". Aristas: elementos no nulos del Hamiltoniano transformado entre configuraciones. "+(state.data.geometryWarning||"")
      :"Vértices: modos fermiónicos independientes. Z = √Nᵢ; en el sector de una partícula coincide con |cᵢ|. La fase solo se declara cuando la fija una coherencia disponible. X: "+xLabel+". Y: "+yLabel+". Las aristas son acoplamientos explícitos del Hamiltoniano. No se infiere acoplamiento por proximidad.";
  }
  function drawAxes(w,h){
    const o={x:w*.17,y:h*.8},len=Math.min(w,h)*.22;
    const axes=[{x:len,y:0,c:"#59a9ff",t:"X · "+($("axisXSelect").selectedOptions[0]?.textContent||state.axisX)},{x:0,y:-len,c:"#50d6a0",t:"Y · "+($("axisYSelect").selectedOptions[0]?.textContent||state.axisY)},{x:len*.5,y:-len*.55,c:"#f1bd62",t:"Z · "+(zValueLabel())}];
    axes.forEach(a=>{ctx.beginPath();ctx.moveTo(o.x,o.y);ctx.lineTo(o.x+a.x,o.y+a.y);ctx.strokeStyle=a.c;ctx.lineWidth=2;ctx.stroke();ctx.fillStyle=a.c;ctx.font="12px system-ui";ctx.fillText(a.t,o.x+a.x+5,o.y+a.y-5);});
  }
  function complexParts(value){
    if(value&&typeof value==="object"&&Number.isFinite(Number(value.real)))return {real:Number(value.real),imag:Number(value.imag)||0};
    return {real:Number(value)||0,imag:0};
  }
  function complexMagnitude(value){const z=complexParts(value);return Math.hypot(z.real,z.imag);}
  function formatComplex(value){
    const z=complexParts(value),imagSign=z.imag<0?" − ":" + ";
    return fmt(z.real)+imagSign+fmt(Math.abs(z.imag))+"i";
  }
  function complexPhase(value,fallback){const z=complexParts(value);return (z.real!==0||z.imag!==0)?Math.atan2(z.imag,z.real):(Number(fallback)||0);}
  function amplitude(n){return complexMagnitude(n.amplitude);}
  function geometricHeight(n){
    return state.data?.current_state_space==="partial:configuration"&&Array.isArray(n.projected_position3d)
      ?Number(n.projected_position3d[2]):amplitude(n);
  }
  function zValueLabel(){
    return state.data?.vertex_semantics==="independent_fermionic_field_modes"||state.data?.graph_type==="mode"
      ?"√Nᵢ (|cᵢ| en el sector de una partícula)"
      :"|Cₙ| (módulo de amplitud de configuración)";
  }
  function renderDetails(){
    const d=state.data;if(!d)return;
    $("totalEnergy").textContent=Number.isFinite(d.energy)?Number(d.energy).toPrecision(7):"—";
    $("energyUnit").textContent=d.energyUnit||"Unidad no especificada";
    $("modelName").textContent=d.modelLabel||"General spin-orbital";
    $("statevectorEnergy").textContent=Number.isFinite(d.statevector_energy)?Number(d.statevector_energy).toPrecision(7):"—";
    $("sectorProbability").textContent=Number.isFinite(d.sector_probability)?(100*Number(d.sector_probability)).toFixed(5)+" %":"—";
    $("stateLabel").textContent=d.stateKind==="vacuum"?"Vacío de Fock · sin fermiones":d.stateKind==="operator_transformed"?"Transformado por operadores":d.stateKind==="basis_transformed"?"Cambio de base":d.stateKind==="ground"?"Fundamental (VQE)":d.stateKind==="stationary"?"Estacionario":d.stateKind==="many_body"?"Análisis de muchos cuerpos":d.stateKind==="temporal"?"Evolución física":"Estado recibido";
    $("basisCaption").textContent=d.basisLabel||"Base declarada por el modelo";
    if($("visualTitle"))$("visualTitle").textContent=d.vertex_semantics==="independent_fermionic_field_modes"?"Representación Fermiónica de Laffita · grafo de modos":"Representación Fermiónica de Laffita · grafo de configuraciones";
    const node=(d.nodes||[]).find(n=>n.id===state.selected);
    const isModeNode=node?.metadata?.vertex_semantics==="independent_fermionic_field_mode"||d.vertex_semantics==="independent_fermionic_field_modes"||d.graph_type==="mode";
    const nodeRows=node?[
      [isModeNode?"Modo fermiónico":"Configuración de Fock",node.label||node.id],
      ...(!isModeNode?[["Modos ocupados",(node.occupation||[]).join(", ")||"Vacío"],["Número de fermiones",fmt(node.particle_number)]]:[]),
      [isModeNode?"Coordenada de ocupación Zᵢ = √Nᵢ":"Amplitud compleja de configuración Cₙ",
        isModeNode?fmt(complexMagnitude(node.amplitude)):formatComplex(node.amplitude)],
      [isModeNode?"Ocupación esperada Nᵢ = |Zᵢ|²":"Módulo |Cₙ|",fmt(isModeNode?(node.metadata?.occupation_probability??node.probability):complexMagnitude(node.amplitude))],
      [isModeNode?"Probabilidad de ocupación del modo":"Probabilidad de configuración |Cₙ|²",fmt(node.probability)],
      [isModeNode?"Fase de Zᵢ":"Fase de Cₙ",
        isModeNode?"no aplica: Zᵢ es real y no negativa":fmt(node.amplitude?.phase??node.relative_phase)],
      ...(isModeNode?[
        ["Fase relativa de coherencia",node.metadata?.relative_phase===null||node.metadata?.relative_phase===undefined?"no determinada":fmt(node.metadata.relative_phase)+" rad"],
        ["Coherencias Γᵢⱼ",JSON.stringify(node.metadata?.coherence_row||[])]
      ]:[]),
      ["Vector geométrico Rᵢ",JSON.stringify([Number(node.o1??node.O1??0),Number(node.o2??node.O2??0),geometricHeight(node)])],
      ["Observable X",fmt(node.o1??node.O1??node.observables?.[state.axisX])],
      ["Observable Y",fmt(node.o2??node.O2??node.observables?.[state.axisY])],
      ["Momento",fmt(node.momentum)],["Energía diagonal",fmt(node.energy)],
      ...(node.metadata?.mode_index!==undefined?[["Índice del modo",node.metadata.mode_index],["Fase relativa de coherencia",node.metadata.relative_phase===null?"no determinada":fmt(node.metadata.relative_phase)]]:[]),
      ...(node.partial_position?[["Posición individual conservada",JSON.stringify(node.individual_position3d)],["Posición proyectada parcial",JSON.stringify(node.partial_position)]]:[]),
      ...((node.partial_configuration_groups||[]).length?[["Coincidencia por configuración parcial",(node.partial_configuration_groups||[]).join(", ")]]:[]),
      ...((node.collective_groups||[]).length?[["Solapamientos colectivos",(node.collective_groups||[]).join(", ")]]:[]),
      ...Object.entries(node.observables||{}).map(([key,value])=>["Observable · "+key,fmt(value)])
    ]:[];
    $("nodeDetails").innerHTML=node?nodeRows.map(([k,v])=>'<div class="detail-line"><span>'+escapeHtml(k)+'</span><strong>'+escapeHtml(v)+'</strong></div>').join(""):'<span class="muted">Selecciona un vértice.</span>';
    const edges=d.couplings||[],allNodes=d.nodes||[],hyperedges=d.hyperedges||[];
    const edgeMarkup=edges.map(c=>{
      const i=allNodes.findIndex(n=>n.id===c.source),j=allNodes.findIndex(n=>n.id===c.target);
      const a=allNodes[i],b=allNodes[j];
      const vector=a&&b?[
        axisValue(b,j,state.axisX)-axisValue(a,i,state.axisX),
        axisValue(b,j,state.axisY)-axisValue(a,i,state.axisY),
        geometricHeight(b)-geometricHeight(a)
      ]:[0,0,0];
      const weight=complexParts(c.value??c.weight),phase=Math.atan2(weight.imag,weight.real);
      const complexLabel=fmt(weight.real)+(weight.imag>=0?" + ":" − ")+fmt(Math.abs(weight.imag))+"i";
      const ampA=complexParts(a?.amplitude),ampB=complexParts(b?.amplitude);
      const deltaA={real:ampB.real-ampA.real,imag:ampB.imag-ampA.imag};
      const phaseKnown=a?.metadata?.amplitude_phase_known!==false&&b?.metadata?.amplitude_phase_known!==false;
      const deltaALabel=phaseKnown?formatComplex(deltaA):"indeterminada · fase de modo no fijada por coherencia";
      const relationState=c.structural===false?"relación no estructural":c.active===false?"relación estructural · coeficiente inactivo":"relación estructural · acoplamiento activo";
      return '<div class="coupling-line"><span>'+escapeHtml(c.source+' ↔ '+c.target)+'<br><small>'+escapeHtml(relationState)+(c.directed?" · dirigida":" · no dirigida")+'</small><br><small>ΔR visual = ('+vector.map(v=>Number(v).toPrecision(3)).join(', ')+')</small><br><small>ΔA = '+escapeHtml(deltaALabel)+'</small><br><small>φ(w) = '+escapeHtml(fmt(phase))+' rad</small></span><strong>'+escapeHtml(complexLabel)+'<br><small>|w| = '+escapeHtml(fmt(c.magnitude??Math.hypot(weight.real,weight.imag)))+'</small></strong></div>';
    }).join("");
        const chains=d.chains||[];
    const chainMarkup=chains.map(chain=>'<div class="coupling-line"><span>'+escapeHtml(chain.id||"cadena")+'<br><small>Ruta ordenada: '+escapeHtml((chain.nodes||chain.vertices||[]).join(" → "))+'</small></span><strong>cadena</strong></div>').join("");
const hyperMarkup=hyperedges.map(edge=>{
      const semantics=edge.port_semantics||"bidirectional";
      const relation=edge.metadata?.relationship_type;
      const relationLabel=relation==="entanglement_candidate"?"Relación de entrelazamiento candidata":edge.metadata?.physical_origin||"Interacción estructural";
      const relationState=edge.structural===false?"relación no estructural":edge.active===false?"relación estructural · coeficiente inactivo":"relación estructural · coeficiente activo";
      const criterion=edge.metadata?.criterion||"";
      const partition=edge.metadata?.partition;
      return '<div class="coupling-line"><span>'+escapeHtml(edge.label||edge.id)+'<br><small>'+escapeHtml(relationLabel)+' · '+escapeHtml(relationState)+'</small><br><small>V = {'+escapeHtml((edge.vertices||[]).join(", "))+'}</small><br><small>Entradas: {'+escapeHtml((edge.inputs||[]).join(", "))+'} · Salidas: {'+escapeHtml((edge.outputs||[]).join(", "))+'}</small>'+(criterion?'<br><small>Criterio: '+escapeHtml(criterion)+'</small>':"")+(partition?'<br><small>Partición: {'+escapeHtml((partition.subsystem_modes||[]).join(", "))+'} | {'+escapeHtml((partition.complement_modes||[]).join(", "))+'}</small>':"")+'</span><strong>'+escapeHtml(semantics)+'</strong></div>';
    }).join("");
    $("couplingList").innerHTML=(edgeMarkup||(!hyperMarkup?'<span class="muted">No se recibieron acoplamientos binarios.</span>':""))+hyperMarkup;
    const cycles=d.geometryCycles||[];
    $("geometryDetails").innerHTML=cycles.length?cycles.map((cycle,i)=>{
      const points=(cycle.vertices||[]).map(vertex=>allNodes.find((n,k)=>String(n.id)===String(vertex))||allNodes.find((n,k)=>Number(n.vertex_index??k)===Number(vertex))).filter(Boolean);
      if(points.length<3)return "";
      const maxAxis=(axis)=>Math.max(1e-9,...allNodes.map((n,k)=>Math.abs(Number(axisValue(n,k,axis))||0)));
      const rangeX=maxAxis(state.axisX),rangeY=maxAxis(state.axisY);
      const rangeZ=Math.max(1,...allNodes.map(n=>Math.abs(geometricHeight(n))));
      const coords=points.map(n=>[
        axisValue(n,allNodes.indexOf(n),state.axisX)/rangeX,
        axisValue(n,allNodes.indexOf(n),state.axisY)/rangeY,
        geometricHeight(n)/rangeZ
      ]);
      let perimeter=0,area=[0,0,0];
      for(let k=0;k<coords.length;k++){
        const a=coords[k],b=coords[(k+1)%coords.length];
        perimeter+=Math.hypot(b[0]-a[0],b[1]-a[1],b[2]-a[2]);
        area[0]+=a[1]*b[2]-a[2]*b[1];area[1]+=a[2]*b[0]-a[0]*b[2];area[2]+=a[0]*b[1]-a[1]*b[0];
      }
      const areaNorm=.5*Math.hypot(...area);
      const planarity=cycle.is_planar===true?"plano":cycle.is_planar===false?"no plano":"no declarado";
      const backendArea=Number.isFinite(Number(cycle.area))?'<span>Área del motor: '+fmt(cycle.area)+' · '+escapeHtml(cycle.area_kind||"tipo no declarado")+'</span>':"";
      return '<div class="geometry-cycle"><strong>Ciclo '+(i+1)+' · '+escapeHtml((cycle.vertices||[]).join(" → "))+'</strong><span>Perímetro visual (X,Y,Z actuales): '+fmt(perimeter)+'</span><span>Área vectorial visual: '+fmt(areaNorm)+'</span>'+backendArea+'<span>Planaridad: '+planarity+' · residuo '+fmt(cycle.planarity_residual)+'</span></div>';
    }).join(""):'<span class="muted">No hay ciclos cerrados en el grafo de acoplamientos. No se calcula área ni perímetro de un polígono inexistente.</span>';
    if((d.partial_configuration_groups||[]).length||(d.collective_overlaps||[]).length){
      const partialMarkup=(d.partial_configuration_groups||[]).map(group=>
        '<div class="geometry-cycle"><strong>Coincidencia parcial · '+escapeHtml(group.id)+'</strong><span>Modos completos distintos: '+escapeHtml((group.mode_indices||[]).join(", "))+'</span><span>Posición compartida representacional: '+escapeHtml(JSON.stringify(group.coincident_position))+'</span><span>Regla: '+escapeHtml(group.coincidence_rule||"no declarada")+'</span></div>'
      ).join("");
      const collectiveMarkup=(d.collective_overlaps||[]).map(group=>
        '<div class="geometry-cycle"><strong>Solapamiento colectivo · '+escapeHtml(group.label||group.id)+'</strong><span>Modos: '+escapeHtml((group.mode_indices||[]).join(", "))+'</span><span>χₛ: '+(group.chi_S===null?"no determinado":group.chi_S)+'</span><span>Entrelazamiento según el corte declarado: '+(group.entangled_across_declared_cut===null?"requiere criterio mixto":group.entangled_across_declared_cut?"sí":"no")+'</span><span>Intensidad normalizada: '+fmt(group.collective_intensity)+'</span><span>Posición colectiva: '+escapeHtml(JSON.stringify(group.collective_position))+'</span><span>Conjuntos solapados: '+escapeHtml((group.overlapping_collective_sets||[]).join(", ")||"ninguno")+'</span></div>'
      ).join("");
      $("geometryDetails").innerHTML+=partialMarkup+collectiveMarkup;
    }
    const cyclePhases=d.geometric_invariants?.cycle_phase_invariants||d.cycle_phase_invariants||[];
    if(cyclePhases.length){
      $("geometryDetails").innerHTML+=cyclePhases.map(item=>
        '<div class="geometry-cycle"><strong>Fase de ciclo · '+escapeHtml(item.cycle_id)+'</strong><span>Vértices: '+escapeHtml((item.vertices||[]).join(" → "))+'</span><span>Producto de acoplamientos: '+escapeHtml(item.defined?formatComplex(item.coupling_product):"no definido")+'</span><span>Fase: '+(item.defined?fmt(item.cycle_phase_radians)+" rad":"no definida")+'</span></div>'
      ).join("");
    }
    if(d.correlation_hierarchy?.correlations){
      const orders=Object.values(d.correlation_hierarchy.correlations);
      const magnitude=d.coherence_magnitude_matrix||[];
      const preview=magnitude.slice(0,8).map(row=>row.slice(0,8).map(value=>Number(value).toPrecision(3)).join(" · ")).join(" / ");
      $("geometryDetails").innerHTML+='<div class="geometry-cycle"><strong>Jerarquía de correlaciones fermiónicas</strong><span>Órdenes calculados: '+orders.map(item=>item.order).join(", ")+'</span><span>Γ⁽¹⁾: matriz de correlación compleja · Kᵢⱼ=|Γᵢⱼ|</span><span>Kᵢⱼ (vista parcial): '+escapeHtml(preview||"no disponible")+'</span><span>Orden máximo: '+d.correlation_hierarchy.max_order_computed+'</span></div>';
    }
    const transition=d.reconfiguration_from_previous;
    if(transition){
      const changed=(transition.node_maps||[]).filter(item=>item.delta_O1!==0||item.delta_O2!==0||item.delta_A?.real!==0||item.delta_A?.imag!==0).length;
      $("geometryDetails").innerHTML+='<div class="geometry-cycle"><strong>Reconfiguración desde el frame anterior</strong><span>Nodos modificados: '+changed+' / '+(transition.node_count||0)+'</span><span>Altas/bajas de acoplamientos: '+(transition.added_couplings||[]).length+' / '+(transition.removed_couplings||[]).length+'</span><span>Cambios de orientación/peso: '+(transition.coupling_direction_changes||[]).length+' / '+(transition.coupling_weight_changes||[]).length+'</span><span>Puertos de hiperaristas modificados: '+(transition.hyperedge_port_changes||[]).length+'</span><span>Topología de incidencia preservada: '+(transition.topology_preserving?"sí":"no")+'</span></div>';
    }
    const lattice=d.fock_occupation_lattice||state.baseData?.fock_occupation_lattice||{};
    const physical=lattice.physical_invariants||d.physical_invariants||{};
    const modePhysical=d.fermionic_mode_geometry?.physical_invariants||d.physical_invariants||{};
    const invariantRows=[
      ["Norma del estado",physical.state_norm],
      ["Número esperado de fermiones",physical.particle_number_expectation],
      ["Paridad fermiónica esperada",physical.fermion_parity_expectation],
      ["Energía esperada",physical.energy_expectation],
      ["Probabilidad por sector N",lattice.sector_probabilities?Object.entries(lattice.sector_probabilities).map(([n,p])=>"N="+n+": "+(100*Number(p)).toFixed(3)+"%").join(" · "):null],
      ["Suma de probabilidades Fock",physical.configuration_probability_sum],
      ["Espectro de ocupaciones naturales",Array.isArray(modePhysical.natural_occupation_spectrum)?modePhysical.natural_occupation_spectrum.map(x=>Number(x).toPrecision(4)).join(", "):null],
      ["Sectores de número activos",Array.isArray(lattice.active_particle_sectors)?lattice.active_particle_sectors.join(", "):null]
    ];
    $("physicalInvariants").innerHTML=invariantRows.map(([key,value])=>
      '<div class="detail-line"><span>'+escapeHtml(key)+'</span><strong>'+escapeHtml(typeof value==="string"?value:Array.isArray(value)?value.join(", "):fmt(value))+'</strong></div>'
    ).join("");
    const levels=state.baseData?.stationaryStates||[];
    $("levelsList").innerHTML=levels.length?levels.map((level,i)=>'<button class="level-button" type="button" data-level="'+i+'" aria-pressed="'+(d.stateKind==="stationary"&&d.stationaryId===level.id)+'"><span>'+(escapeHtml(level.label||level.id||("Estado propio "+(i+1))))+'</span><strong>'+escapeHtml(fmt(level.energy??level.eigenenergy))+'</strong></button>').join(""):'<span class="muted">El backend aún no ha enviado el espectro.</span>';
    $("emptyState").hidden=Boolean(d.nodes?.length);
    const playbackCount=(d.frames?.length||d.optimization_history?.length||0);$("timeControls").hidden=playbackCount<1;$("timeSlider").max=String(Math.max(0,playbackCount-1));$("timeSlider").value=String(Math.min(state.frame,Math.max(0,playbackCount-1)));
    const s=$("stateSelect");s.querySelector('[value="stationary"]').disabled=!(d.stationaryStates?.length);s.querySelector('[value="temporal"]').disabled=!(d.frames?.length);s.querySelector('[value="operator_transformed"]').disabled=d.stateKind!=="operator_transformed";s.querySelector('[value="basis_transformed"]').disabled=d.stateKind!=="basis_transformed";s.querySelector('[value="many_body"]').disabled=d.stateKind!=="many_body";
  }
  function fmt(v){return v===null||v===undefined||!Number.isFinite(Number(v))?"No definido":Number(v).toPrecision(5);}
  function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
  const STORE_PREFIX="qsv:v1:";
  function stableId(payload){
    const id=payload.run_id||payload.sessionId||payload.id;
    return String(id||("local-"+Date.now()+"-"+Math.random().toString(36).slice(2,9))).replace(/[^a-zA-Z0-9._-]/g,"_");
  }
  function saveSession(payload){
    const id=stableId(payload),key=STORE_PREFIX+"run:"+id;
    let history=[];
    try{history=JSON.parse(localStorage.getItem(key)||"[]");}catch{history=[];}
    if(!Array.isArray(history))history=history?[history]:[];
    const previous=history[history.length-1];
    // Replayed SSE snapshots are idempotent: do not append the same payload twice.
    if(previous&&JSON.stringify(previous.payload)===JSON.stringify(payload))return id;
    const entry={schema:"qsv-session/1.0",sessionId:id,runId:payload.run_id||null,
      revision:history.length+1,savedAt:new Date().toISOString(),model:payload.modelLabel||payload.model_id||"unknown",
      status:payload.status||"received",source:"Quantum App backend",payload:payload};
    history.push(entry);
    // Append-only history: never replace a previous run or revision automatically.
    localStorage.setItem(key,JSON.stringify(history));
    const indexKey=STORE_PREFIX+"index";
    let index=[];try{index=JSON.parse(localStorage.getItem(indexKey)||"[]");}catch{index=[];}
    if(!Array.isArray(index))index=[];
    if(!index.includes(id)){index.push(id);localStorage.setItem(indexKey,JSON.stringify(index));}
    return id;
  }
  function configureOperatorControls(payload){
    const geometry=payload.fermionic_mode_geometry||{};
    const count=Number(geometry.mode_count||payload.mode_count||payload.n_modes||payload.n_qubits||0);
    const first=$("operatorModeI"),second=$("operatorModeJ");
    first.innerHTML="";second.innerHTML="";
    for(let i=0;i<count;i++){
      for(const select of [first,second]){
        const option=document.createElement("option");option.value=String(i);option.textContent="Modo "+i;select.appendChild(option);
      }
    }
    const needsSecond=["transfer","annihilate_create","pair_create","pair_annihilate"].includes($("operatorTypeSelect").value);
    $("operatorModeJLabel").hidden=!needsSecond;
    const ready=Boolean(payload.run_id)&&count>0;
    $("applyOperatorButton").disabled=!ready;
    $("applyLaffitaOperatorButton").disabled=!(Array.isArray(payload.statevector)&&count>0);
    $("resetOperatorButton").disabled=!ready||!(payload.operator_sequence||[]).length;
    const transition=payload.operator_transition;
    $("operatorStatus").textContent=transition
      ?"Operadores aplicados: "+transition.operators_applied+" · ΔN = "+Number(transition.particle_number_change).toPrecision(4)+" · Δ paridad = "+Number(transition.fermion_parity_change).toPrecision(3)+" · probabilidad acumulada = "+(100*transition.success_probability).toPrecision(4)+" %"
      :"Estado VQE original · N esperado = "+Number(geometry.particle_number_expectation??0).toPrecision(5);
  }
  function sendOperatorSequence(operations){
    if(!state.data?.run_id){$("operatorStatus").textContent="No hay una ejecución válida seleccionada.";return;}
    $("applyOperatorButton").disabled=true;$("resetOperatorButton").disabled=true;
    $("operatorStatus").textContent="Aplicando operadores fermiónicos y reconstruyendo el retículo…";
    window.parent.postMessage({
      type:"QSV_OPERATOR_REQUEST",
      run_id:state.data.run_id,
      operations
    },state.allowedOrigin);
  }
  function applyOperatorInLaffitaEngine(){
    const data=state.baseData||state.data;
    try{
      const initial=data?.frames?.[state.frame]?.statevector||data?.statevector;
      const n=Number(data?.n_modes??data?.mode_count);
      if(!Array.isArray(initial)||!Number.isInteger(n)||n<1)throw new Error("El motor de operadores requiere un vector puro y el número de modos.");
      const type=$("operatorTypeSelect").value,i=Number($("operatorModeI").value),j=Number($("operatorModeJ").value);
      const request={type};
      if(type==="create"||type==="annihilate")request.mode=i;
      else if(type==="transfer"){request.source_mode=i;request.target_mode=j;}
      else{request.first_mode=i;request.second_mode=j;}
      const graphType=(state.data?.current_state_space||data.default_state_space||"").startsWith("mode:")?"mode":"fock";
      if(graphType==="mode"&&(state.axisX==="basis_index"||state.axisY==="basis_index"))throw new Error("Selecciona dos observables físicos antes de aplicar operadores al grafo de modos.");
      const interactionTerms=JSON.parse($("manyBodyInteractionTerms").value.trim()||"[]");
      const hyperedges=JSON.parse($("laffitaHyperedges").value.trim()||"[]");
      const hyperedgeSamples=JSON.parse($("laffitaHyperedgeSamples").value.trim()||"[]");
      const structuralEdges=JSON.parse($("laffitaStructuralEdges").value.trim()||"[]");
      if(!Array.isArray(interactionTerms)||!Array.isArray(hyperedges)||!Array.isArray(hyperedgeSamples)||!Array.isArray(structuralEdges))throw new Error("Conexiones, interacciones e hiperaristas deben ser arreglos JSON.");
      if(graphType==="fock"&&(interactionTerms.length||hyperedges.length||hyperedgeSamples.length||structuralEdges.length))throw new Error("Las conexiones estructurales y las hiperaristas requieren la representación de modos.");
      const payload={n_modes:n,statevector:initial,hamiltonian:data.hamiltonian,graph_type:graphType,
        x_observable:state.axisX,y_observable:state.axisY,operations:[request],
        observable_matrices:data.observable_matrices,mode_momenta:data.mode_momenta,
        mode_labels:data.mode_labels,structural_edges:structuralEdges,interaction_terms:interactionTerms,hyperedges,units:data.units};
      $("applyLaffitaOperatorButton").disabled=true;
      $("operatorStatus").textContent="Aplicando operador CAR y calculando la reconfiguración de Laffita…";
      window.parent.postMessage({type:"QSV_LAFFITA_REQUEST",operation:"apply-operators",payload},state.allowedOrigin);
    }catch(error){$("operatorStatus").textContent="No se pudo aplicar: "+error.message;configureOperatorControls(data||{});}
  }
  function configureManyBodyControls(payload){
    const button=$("runManyBodyButton");
    if(!button)return;
    const statevector=payload?.statevector||payload?.frames?.[state.frame]?.statevector;
    const densityMatrix=payload?.density_matrix||payload?.frames?.[state.frame]?.density_matrix;
    const hasState=Array.isArray(statevector)||Array.isArray(densityMatrix);
    const count=Number(payload?.n_modes??payload?.mode_count??payload?.fermionic_mode_geometry?.mode_count);
    const validAxes=state.axisX!=="basis_index"&&state.axisY!=="basis_index";
    button.disabled=!(hasState&&Number.isFinite(count)&&count>0&&validAxes);
    const openButton=$("runOpenSystemButton");
    if(openButton){
      const hasHamiltonian=Array.isArray(payload?.hamiltonian);
      openButton.disabled=!(hasState&&hasHamiltonian&&Number.isFinite(count)&&count>0&&validAxes);
      $("openSystemStatus").textContent=openButton.disabled
        ?"Se necesita estado, Hamiltoniano y número de modos."
        :"Motor Lindblad disponible · "+count+" modos · el estado se propagará como matriz de densidad.";
    }
    const labels=$("manyBodyModeLabels");
    if(labels&&payload?.mode_labels&&!labels.value.trim())labels.value=JSON.stringify(payload.mode_labels,null,2);
    const orderInput=$("manyBodyCorrelationOrder");
    if(orderInput&&Number.isFinite(count)&&count>0){
      orderInput.max=String(Math.min(12,count));
      if(Number(orderInput.value)>count)orderInput.value=String(Math.min(2,count));
    }
    $("manyBodyStatus").textContent=button.disabled
      ?"El backend debe entregar un vector puro o una matriz de densidad válida y el número de modos."
      :"Estado "+(Array.isArray(statevector)?"puro":"mixto")+" disponible · "+count+" modos · se calcularán correlaciones fermiónicas.";
  }
  function configureFullEngineControls(payload){
    const frames=Array.isArray(payload?.frames)?payload.frames:[];
    const statevector=payload?.statevector||frames[state.frame]?.statevector;
    const hasPure=Array.isArray(statevector)||frames.some(frame=>Array.isArray(frame.statevector));
    const hasH=Array.isArray(payload?.hamiltonian);
    const hasSpace=Array.isArray(payload?.nodes)&&payload.nodes.length>0;
    const n=Number(payload?.n_modes??payload?.mode_count);
    const validN=Number.isInteger(n)&&n>0;
    const set=(id,on)=>{if($(id))$(id).disabled=!on;};
    const isVacuum=payload?.stateKind==="vacuum";
    const modeAxes=state.axisX!=="basis_index"&&state.axisY!=="basis_index";
    set("runClosedSystemButton",hasPure&&hasH&&validN&&($("closedGraphType").value!=="mode"||modeAxes));
    const energyBasisReady=$("basisKindSelect").value!=="energy"||Array.isArray(payload?.one_body_hamiltonian||payload?.oneBodyHamiltonian);
    set("runBasisTransformButton",Array.isArray(payload?.statevector)&&hasH&&validN&&energyBasisReady);
    set("runGeometryButton",hasSpace&&!isVacuum);set("runTopologyButton",hasSpace&&!isVacuum);
    set("runQuantumGeometryButton",hasPure&&validN);
    set("runReconfigurationButton",frames.length>1);
    set("runInvariantComparisonButton",frames.length>1);
    set("runEquivalenceComparisonButton",frames.length>1);
    $("closedSystemStatus").textContent=hasPure&&hasH&&validN
      ?"Motor dinámico cerrado disponible · "+n+" modos · propagación y cambios de base."
      :"Se necesita un vector puro, Hamiltoniano completo y número de modos.";
    $("geometryEngineStatus").textContent=hasSpace
      ?"Estructura cargada · "+payload.nodes.length+" nodos · "+(payload.couplings||[]).length+" conexiones."
      :"Se necesita una estructura nodal de Laffita.";
  }
  function activeFrameData(data){const frame=data?.frames?.[state.frame];return frame?{...data,...frame}:data;}
  function currentLaffitaSpace(){
    const data=activeFrameData(state.data||{}),source=data.space||{};
    const declaredChains=JSON.parse($("laffitaChains").value.trim()||"[]");
    const declaredPolygons=JSON.parse($("laffitaPolygons").value.trim()||"[]");
    if(!Array.isArray(declaredChains)||!Array.isArray(declaredPolygons))throw new Error("Cadenas y polígonos deben ser arreglos JSON.");
    return {
      nodes:data.nodes||source.nodes||[],
      couplings:data.couplings||source.couplings||[],
      chains:[...(data.chains||source.chains||[]),...declaredChains],
      polygons:[...(data.polygons||data.geometryCycles||source.polygons||[]),...declaredPolygons],
      hyperedges:data.hyperedges||source.hyperedges||[],
      metadata:data.metadata||source.metadata||{}
    };
  }
  function sendEngineRequest(operation,payload,statusId,message){
    $(statusId).textContent=message;
    window.parent.postMessage({type:"QSV_LAFFITA_REQUEST",operation,payload},state.allowedOrigin);
  }
  function runClosedSystemEvolution(){
    const data=state.baseData||state.data;
    try{
      const initial=data.frames?.[state.frame]?.statevector||data.statevector;
      const n=Number(data.n_modes??data.mode_count);
      if(!Array.isArray(initial)||!Array.isArray(data.hamiltonian)||!Number.isInteger(n)||n<1)throw new Error("Faltan vector puro, Hamiltoniano o número de modos.");
      const graphType=$("closedGraphType").value;
      if(graphType==="mode"&&(state.axisX==="basis_index"||state.axisY==="basis_index"))throw new Error("El grafo de modos requiere dos observables físicos.");
      const times=JSON.parse($("closedSystemTimes").value);
      const textSamples=$("closedHamiltonianSamples").value.trim();
      const samples=textSamples?JSON.parse(textSamples):undefined;
      const interactionTerms=JSON.parse($("manyBodyInteractionTerms").value.trim()||"[]");
      const hyperedges=JSON.parse($("laffitaHyperedges").value.trim()||"[]");
      const hyperedgeSamples=JSON.parse($("laffitaHyperedgeSamples").value.trim()||"[]");
      const structuralEdges=JSON.parse($("laffitaStructuralEdges").value.trim()||"[]");
      if(!Array.isArray(interactionTerms)||!Array.isArray(hyperedges)||!Array.isArray(hyperedgeSamples)||!Array.isArray(structuralEdges))throw new Error("Conexiones, interacciones e hiperaristas deben ser arreglos JSON.");
      if(!Array.isArray(times)||!times.length)throw new Error("Los tiempos deben ser un arreglo JSON no vacío.");
      if(samples&&(!Array.isArray(samples)||samples.length<2||!samples.every(item=>item&&Number.isFinite(Number(item.time))&&Array.isArray(item.matrix))))throw new Error("Las muestras deben tener formato [{time,matrix},…].");
      if(graphType==="fock"&&(interactionTerms.length||hyperedges.length||structuralEdges.length))throw new Error("Las conexiones estructurales y las hiperaristas pertenecen al grafo de modos; selecciona esa representación.");
      const payload={n_modes:n,initial_state:initial,hamiltonian:data.hamiltonian,times,
        x_observable:state.axisX,y_observable:state.axisY,graph_type:graphType,
        mode_momenta:data.mode_momenta,mode_labels:data.mode_labels,units:data.units,
        observable_matrices:data.observable_matrices,structural_edges:structuralEdges,interaction_terms:interactionTerms,hyperedges,hyperedge_samples:hyperedgeSamples,
        ...(samples?{hamiltonian_samples:samples}:{})};
      $("runClosedSystemButton").disabled=true;
      sendEngineRequest("evolve",payload,"closedSystemStatus","Integrando evolución y generando frames geométricos…");
    }catch(error){$("closedSystemStatus").textContent="No se pudo iniciar: "+error.message;configureFullEngineControls(data);}
  }
  function runBasisTransform(){
    const data=state.baseData||state.data;
    try{
      const n=Number(data.n_modes??data.mode_count),initial=data.statevector,basisKind=$("basisKindSelect").value;
      if(!Array.isArray(initial)||!Array.isArray(data.hamiltonian)||!Number.isInteger(n)||n<1)throw new Error("Faltan vector inicial, Hamiltoniano o número de modos.");
      const oneBody=data.one_body_hamiltonian||data.oneBodyHamiltonian;
      if(basisKind==="energy"&&!Array.isArray(oneBody))throw new Error("La base de energía requiere one_body_hamiltonian; no se sustituye por el Hamiltoniano de Fock.");
      const structuralEdges=JSON.parse($("laffitaStructuralEdges").value.trim()||"[]");
      if(!Array.isArray(structuralEdges))throw new Error("Las conexiones estructurales deben ser un arreglo JSON.");
      const payload={n_modes:n,statevector:initial,hamiltonian:data.hamiltonian,basis_kind:basisKind,
        ...(basisKind==="energy"?{one_body_hamiltonian:oneBody}:{}),
        x_observable:state.axisX,y_observable:state.axisY,mode_momenta:data.mode_momenta,
        mode_labels:data.mode_labels,structural_edges:structuralEdges,units:data.units,observable_matrices:data.observable_matrices};
      $("runBasisTransformButton").disabled=true;
      sendEngineRequest("change-basis",payload,"closedSystemStatus","Transformando estado, Hamiltoniano, observables y representaciones…");
    }catch(error){$("closedSystemStatus").textContent="No se pudo transformar: "+error.message;configureFullEngineControls(data);}
  }
  function runGeometryAnalysis(){
    try{
      const metric=$("geometryMetricScales").value.trim(),correlation=$("correlationMetricScales").value.trim();
      const payload={space:currentLaffitaSpace(),...(metric?{metric_scales:JSON.parse(metric)}:{}),...(correlation?{correlation_metric_scales:JSON.parse(correlation)}:{})};
      sendEngineRequest("geometry",payload,"geometryEngineStatus","Calculando geometría euclidiana, amplitudes complejas, interferencia y métricas candidatas…");
    }catch(error){$("geometryEngineStatus").textContent="Error geométrico: "+error.message;}
  }
  function runTopologyAnalysis(){
    sendEngineRequest("topology",{space:currentLaffitaSpace(),max_cycles:1000},"geometryEngineStatus","Calculando componentes, ciclos, número ciclomático e invariantes de fase…");
  }
  function runQuantumGeometryAnalysis(){
    const data=state.baseData||state.data;
    try{
      const frames=(data.frames||[]).filter(frame=>Array.isArray(frame.statevector));
      const states=frames.length?frames.map(frame=>frame.statevector):(Array.isArray(data.statevector)?[data.statevector]:[]);
      if(!states.length)throw new Error("La geometría cuántica requiere al menos un vector puro.");
      sendEngineRequest("quantum-geometry",{n_modes:Number(data.n_modes??data.mode_count),states,hamiltonian:data.hamiltonian},"geometryEngineStatus","Calculando Fubini–Study, fase de Berry y espectros cuánticos…");
    }catch(error){$("geometryEngineStatus").textContent="Error cuántico: "+error.message;}
  }
  function runFrameReconfiguration(){
    const frames=state.data?.frames||[];if(frames.length<2)return;
    const toSpace=frame=>({nodes:frame.nodes||[],couplings:frame.couplings||[],chains:frame.chains||[],polygons:frame.polygons||[],hyperedges:frame.hyperedges||[],metadata:frame.metadata||{}});
    sendEngineRequest("reconfigure",{source:toSpace(frames[0]),target:toSpace(frames[frames.length-1])},"geometryEngineStatus","Calculando la reconfiguración algebraica entre primer y último frame…");
  }
  function runInvariantComparison(){
    const frames=state.data?.frames||[];if(frames.length<2)return;
    sendEngineRequest("compare-invariants",{snapshots:frames},"geometryEngineStatus","Comparando invariantes físicos, geométricos y topológicos entre frames…");
  }
  function runEquivalenceComparison(){
    const frames=state.data?.frames||[];
    if(frames.length<2){
      $("geometryEngineStatus").textContent="La clasificación requiere dos espacios comparables; genera primero una evolución o proporciona dos frames.";
      return;
    }
    const source=frames[0],target=frames[frames.length-1];
    const toSpace=frame=>({
      nodes:frame.nodes||[],couplings:frame.couplings||[],
      polygons:frame.polygons||frame.geometryCycles||[],
      hyperedges:frame.hyperedges||[],metadata:frame.metadata||{}
    });
    sendEngineRequest("equivalence",{
      source:toSpace(source),target:toSpace(target),
      source_physical:source.physical_invariants||{},
      target_physical:target.physical_invariants||{}
    },"geometryEngineStatus","Clasificando equivalencia topológica, geométrica y física por separado…");
  }
  function runManyBodyAnalysis(){
    const data=state.data;
    if(!data)return;
    try{
      const statevector=data.statevector||data.frames?.[state.frame]?.statevector;
      const densityMatrix=data.density_matrix||data.frames?.[state.frame]?.density_matrix;
      const nModes=Number(data.n_modes??data.mode_count??data.fermionic_mode_geometry?.mode_count);
      if((!Array.isArray(statevector)&&!Array.isArray(densityMatrix))||!Number.isFinite(nModes)||nModes<1)throw new Error("No hay vector puro ni matriz de densidad disponible.");
      const labelsText=$("manyBodyModeLabels").value.trim();
      const collectiveText=$("manyBodyCollectiveSets").value.trim()||"[]";
      const interactionText=$("manyBodyInteractionTerms").value.trim()||"[]";
      const hyperedgeText=$("laffitaHyperedges").value.trim()||"[]";
      const structuralEdgeText=$("laffitaStructuralEdges").value.trim()||"[]";
      const collectiveSets=JSON.parse(collectiveText);
      const interactionTerms=JSON.parse(interactionText);
      const hyperedges=JSON.parse(hyperedgeText);
      const structuralEdges=JSON.parse(structuralEdgeText);
      if(!Array.isArray(collectiveSets)||!Array.isArray(interactionTerms)||!Array.isArray(hyperedges)||!Array.isArray(structuralEdges))throw new Error("Conjuntos colectivos, conexiones, interacciones e hiperaristas deben ser arreglos JSON.");
      const partialKeys=$("manyBodyPartialKeys").value.split(",").map(value=>value.trim()).filter(Boolean);
      const modeLabels=partialKeys.length?(labelsText?JSON.parse(labelsText):data.mode_labels):undefined;
      if(partialKeys.length&&!Array.isArray(modeLabels))throw new Error("Las claves parciales requieren etiquetas completas de los modos.");
      const correlationOrder=Number($("manyBodyCorrelationOrder").value);
      const collectiveScale=Number($("manyBodyCollectiveScale").value);
      const entanglementTolerance=Number($("manyBodyEntanglementTolerance").value);
      if(!Number.isInteger(correlationOrder)||correlationOrder<1||correlationOrder>nModes)throw new Error("El orden de correlación debe estar entre 1 y el número de modos.");
      if(!Number.isFinite(collectiveScale)||collectiveScale<=0||!Number.isFinite(entanglementTolerance)||entanglementTolerance<0)throw new Error("Las escalas y tolerancias deben ser valores válidos.");
      if(Array.isArray(statevector)&&(state.axisX==="basis_index"||state.axisY==="basis_index"))throw new Error("Selecciona dos observables físicos de la base de modos; el índice de base no es un observable.");
      const payload={
        n_modes:nModes,
        ...(Array.isArray(statevector)?{statevector}:{density_matrix:densityMatrix}),
        hamiltonian:data.hamiltonian,
        ...(data.graph_type==="mode"?{mode_nodes:data.nodes,space:data.space,couplings:data.couplings,polygons:data.polygons}:{}),
        x_observable:state.axisX,y_observable:state.axisY,
        mode_momenta:data.mode_momenta,
        ...(modeLabels?{mode_labels:modeLabels}:{}),
        partial_keys:partialKeys,
        collective_sets:collectiveSets,
        interaction_terms:interactionTerms,
        structural_edges:structuralEdges,
        hyperedges,
        correlation_max_order:correlationOrder,
        collective_scale:collectiveScale,
        entanglement_tolerance:entanglementTolerance,
        parity_superselection:$("manyBodyParitySuperselection").checked,
        units:data.units
      };
      $("runManyBodyButton").disabled=true;
      $("manyBodyStatus").textContent="Calculando correlaciones CAR, densidades reducidas y geometría colectiva…";
      window.parent.postMessage({type:"QSV_LAFFITA_REQUEST",operation:"many-body",payload},state.allowedOrigin);
    }catch(error){
      $("manyBodyStatus").textContent="No se pudo iniciar: "+error.message;
      configureManyBodyControls(data);
    }
  }
  function runOpenSystemEvolution(){
    const data=state.data;
    if(!data)return;
    try{
      const statevector=data.statevector||data.frames?.[state.frame]?.statevector;
      const densityMatrix=data.density_matrix||data.frames?.[state.frame]?.density_matrix;
      const nModes=Number(data.n_modes??data.mode_count??data.fermionic_mode_geometry?.mode_count);
      if((!Array.isArray(statevector)&&!Array.isArray(densityMatrix))||!Array.isArray(data.hamiltonian)||!Number.isFinite(nModes)||nModes<1){
        throw new Error("No hay estado y Hamiltoniano completos.");
      }
      if(state.axisX==="basis_index"||state.axisY==="basis_index")throw new Error("Selecciona dos observables físicos de los modos para construir la geometría evolutiva.");
      const times=JSON.parse($("openSystemTimes").value);
      const jumps=JSON.parse($("openSystemJumps").value||"[]");
      const samplesText=$("openSystemHamiltonianSamples").value.trim();
      const hamiltonianSamples=samplesText?JSON.parse(samplesText):undefined;
      const interactionTerms=JSON.parse($("manyBodyInteractionTerms").value.trim()||"[]");
      const hyperedges=JSON.parse($("laffitaHyperedges").value.trim()||"[]");
      const hyperedgeSamples=JSON.parse($("laffitaHyperedgeSamples").value.trim()||"[]");
      const structuralEdges=JSON.parse($("laffitaStructuralEdges").value.trim()||"[]");
      if(!Array.isArray(times)||!times.length||!Array.isArray(jumps)||!Array.isArray(interactionTerms)||!Array.isArray(hyperedges)||!Array.isArray(hyperedgeSamples)||!Array.isArray(structuralEdges))throw new Error("Tiempos, saltos, conexiones, interacciones e hiperaristas deben ser arreglos JSON.");
      const payload={
        n_modes:nModes,
        ...(Array.isArray(statevector)?{statevector}:{density_matrix:densityMatrix}),
        hamiltonian:data.hamiltonian,
        times,jump_operators:jumps,
        ...(hamiltonianSamples?{hamiltonian_samples:hamiltonianSamples}:{}),
        x_observable:state.axisX,y_observable:state.axisY,
        mode_momenta:data.mode_momenta,
        mode_labels:data.mode_labels,
        observable_matrices:data.observable_matrices,
        structural_edges:structuralEdges,interaction_terms:interactionTerms,hyperedges,hyperedge_samples:hyperedgeSamples,
        units:data.units
      };
      $("runOpenSystemButton").disabled=true;
      $("openSystemStatus").textContent="Integrando la ecuación maestra de Lindblad…";
      window.parent.postMessage({type:"QSV_LAFFITA_REQUEST",operation:"evolve-open",payload},state.allowedOrigin);
    }catch(error){
      $("openSystemStatus").textContent="No se pudo iniciar: "+error.message;
      configureManyBodyControls(data);
    }
  }
  function applyPayload(payload,persist){
    if(!payload||typeof payload!=="object")throw new Error("Payload inválido: se requiere un objeto.");
    const qubits=Number(payload.n_qubits??payload.nQubits??payload.qubit_count??payload.n_modes??payload.mode_count);
    const isModeGraph=payload.graph_type==="mode"||payload.vertex_semantics==="independent_fermionic_field_modes";
    const sizeUnit=isModeGraph?"modos":"qubits";
    if(Number.isFinite(qubits)&&(qubits<1||qubits>8))throw new Error("El motor visual admite de 1 a 8 "+sizeUnit+"; recibido: "+qubits+".");
    if(Array.isArray(payload.nodes)&&payload.nodes.length>256)throw new Error("Un máximo de 256 nodos (8 modos/qubits) puede representarse en una sesión.");
    state.sessionId=persist?saveSession(payload):stableId(payload);
    const geometry=payload.fermionic_mode_geometry;
    const lattice=payload.fock_occupation_lattice;
    const defaultModeRepresentation=(geometry?.representations||[]).find(
      item=>item.id===(geometry?.default_representation||"mode")
    )||(geometry?.representations||[])[0];
    const displayPayload=lattice?.nodes?{
      ...payload,
      nodes:structuredClone(defaultModeRepresentation?.nodes||payload.nodes||[]),
      couplings:structuredClone(defaultModeRepresentation?.couplings||payload.couplings||[]),
      state_representations:(lattice.representations?.length?structuredClone(lattice.representations):[{
        id:"occupation",
        label:"Retículo auxiliar de configuraciones de Fock",
        nodes:structuredClone(lattice.nodes),
        couplings:structuredClone(lattice.couplings||[]),
        cycles:structuredClone(lattice.cycles||[])
      }]),
      fock_configuration_nodes:structuredClone(lattice.nodes),
      default_state_space:payload.default_state_space||(geometry?.default_representation?"mode:"+geometry.default_representation:"mode:mode"),
      coordinate_spaces:geometry?.coordinate_spaces||payload.coordinate_spaces||{},
      state_observable_spaces:[],
      basisLabel:"Grafo canónico de modos fermiónicos",
      graph_type:"mode",
      vertex_semantics:"independent_fermionic_field_modes",
      geometryCycles:defaultModeRepresentation?.cycles||payload.geometryCycles||[],
      geometryWarning:lattice.geometry_warning,
      mode_count:geometry?.mode_count||payload.n_qubits
    }:payload;
    if(!Array.isArray(displayPayload.nodes)) {
      state.data=null;state.baseData=null;renderDetails();
      setStatus("Sesión almacenada · falta adaptador de magnitudes visuales",true);
      $("dataNotice").textContent="Se conservó el resultado completo de Python. No se generaron nodos porque el backend todavía no entregó una representación visual con estados, momento, energía y amplitudes.";
      $("emptyState").hidden=false;draw();refreshSessionList();return;
    }
    state.data=structuredClone(displayPayload);state.baseData=structuredClone(displayPayload);state.selected=displayPayload.nodes[0]?.id??null;state.frame=0;configureStateSpaces(displayPayload);configureAxes(displayPayload,Boolean(persist));$("stateSelect").value=displayPayload.stateKind==="operator_transformed"?"operator_transformed":displayPayload.stateKind==="basis_transformed"?"basis_transformed":displayPayload.stateKind==="many_body"?"many_body":displayPayload.stateKind==="temporal"?"temporal":displayPayload.stateKind==="stationary"?"stationary":"ground";
    if((displayPayload.state_representations||[]).length||displayPayload.graph_type==="mode"||displayPayload.fermionic_mode_geometry?.representations?.length)applyStateSpace(displayPayload.default_state_space||"mode:mode");
    configureOperatorControls(displayPayload);
    configureManyBodyControls(displayPayload);
    configureFullEngineControls(displayPayload);
    $("presetSelect").value=payload.presetId||$("presetSelect").value;
    renderDetails();
    const modeGraph=displayPayload.graph_type==="mode"||displayPayload.vertex_semantics==="independent_fermionic_field_modes";
    const vertexLabel=displayPayload.vertex_semantics==="complete_fermionic_fock_configurations"?"configuraciones de Fock":modeGraph?"modos":"estados";
    const modeCountSuffix=Number.isFinite(qubits)&&!modeGraph?" · "+qubits+" modos":"";
    setStatus("Sesión "+state.sessionId+" · "+displayPayload.nodes.length+" "+vertexLabel+modeCountSuffix,true);
    draw();refreshSessionList();
  }
  function setVacuumState(){
    const modes=Array.from({length:6},(_,i)=>({id:"mode:"+i,label:String(i+1),amplitude:{real:0,imag:0},probability:0,o1:0,o2:0,observables:{vacuum_x:0,vacuum_y:0},metadata:{mode_index:i,vertex_semantics:"independent_fermionic_field_mode",occupation_probability:0,amplitude_phase_known:false}}));
    const p={schema_version:"qsv-vacuum/1.0",run_id:"vacuum-reference",available:true,stateKind:"vacuum",graph_type:"mode",vertex_semantics:"independent_fermionic_field_modes",n_modes:6,mode_count:6,nodes:modes,couplings:[],hyperedges:[],polygons:[],geometryCycles:[],basisLabel:"Vacío de Fock · seis modos independientes superpuestos en el origen",default_state_space:"mode:mode",state_representations:[],state_observable_spaces:[{id:"vacuum_x",label:"X · sin observable físico declarado",unit:"",available:true},{id:"vacuum_y",label:"Y · sin observable físico declarado",unit:"",available:true}],fermionic_mode_geometry:{mode_count:6,default_representation:"mode",representations:[{id:"mode",label:"Modos independientes · vacío de Fock",nodes:modes,couplings:[],cycles:[]}],physical_invariants:{particle_number_expectation:0}},physical_invariants:{state_norm:1,particle_number_expectation:0,energy_expectation:null}};
    applyPayload(p,false);state.axisX="vacuum_x";state.axisY="vacuum_y";$("axisXSelect").value="vacuum_x";$("axisYSelect").value="vacuum_y";state.selected=modes[0].id;$("emptyState").hidden=true;$("emptyState").querySelector("strong").textContent="Vacío de Fock · sin fermiones";$("emptyState").querySelector("span").textContent="Seis modos independientes coinciden en el origen; cada identificador se conserva por separado.";$("timeControls").hidden=true;$("dataNotice").textContent="Estado inicial: vacío de Fock, N=0. Seis vértices distintos superpuestos en el origen. X/Y sin observable físico declarado; Z=√Nᵢ=0.";$("visualTitle").textContent="Representación Fermiónica de Laffita · vacío de Fock";$("basisCaption").textContent="Seis modos independientes · sin fermiones ni perturbaciones";$("axisXLegend").textContent="X · sin observable (origen)";$("axisYLegend").textContent="Y · sin observable (origen)";$("axisZLegend").textContent="Z · √Nᵢ = 0";setStatus("Vacío de Fock · motor RFL inicializado",true);renderDetails();draw();
  }
  function setData(payload){applyPayload(payload,true);}
  function listSessions(){
    let ids=[];try{ids=JSON.parse(localStorage.getItem(STORE_PREFIX+"index")||"[]");}catch{return [];}
    if(!Array.isArray(ids))return [];
    return ids.map(id=>{let history=[];try{history=JSON.parse(localStorage.getItem(STORE_PREFIX+"run:"+id)||"[]");}catch{return null;}const latest=Array.isArray(history)?history[history.length-1]:history;return latest?{sessionId:id,revisions:Array.isArray(history)?history.length:1,savedAt:latest.savedAt,model:latest.model,status:latest.status}:null;}).filter(Boolean);
  }
  function refreshSessionList(){
    const select=$("sessionSelect");if(!select)return;
    const sessions=listSessions();select.innerHTML="";
    if(!sessions.length){const option=document.createElement("option");option.value="";option.textContent="No hay ejecuciones almacenadas";select.appendChild(option);}
    sessions.slice().reverse().forEach(item=>{const option=document.createElement("option");option.value=item.sessionId;option.textContent=item.sessionId+" · "+(item.status||"guardada")+" · rev "+item.revisions;select.appendChild(option);});
    if(state.sessionId)select.value=state.sessionId;
    $("loadSessionButton").disabled=!select.value;
    $("sessionHistoryStatus").textContent=sessions.length+" ejecución(es) · historial acumulativo · sin sobrescritura";
  }
  function loadSession(id){
    const history=JSON.parse(localStorage.getItem(STORE_PREFIX+"run:"+id)||"[]");
    const entry=Array.isArray(history)?history[history.length-1]:history;
    if(!entry?.payload)throw new Error("Sesión no encontrada: "+id);
    applyPayload(entry.payload,false);return entry;
  }
  function getSessionHistory(id){
    return JSON.parse(localStorage.getItem(STORE_PREFIX+"run:"+id)||"[]");
  }
  function playbackSource(){const physical=state.baseData?.frames;if(Array.isArray(physical)&&physical.length)return {kind:"physical",items:physical};const opt=state.baseData?.optimization_history;if(Array.isArray(opt)&&opt.length)return {kind:"optimization",items:opt};return {kind:null,items:[]};}
  function applyFrame(index){const source=playbackSource();if(!source.items.length)return;state.frame=Math.max(0,Math.min(source.items.length-1,index));const frame=source.items[state.frame];$("timeSlider").max=String(source.items.length-1);$("timeSlider").value=String(state.frame);if(source.kind==="physical"){state.data={...state.baseData,...frame,nodes:frame.nodes||state.baseData.nodes,geometryCycles:frame.polygons||frame.geometryCycles||state.baseData.geometryCycles||[],stateKind:"temporal"};$("timeOutput").textContent="Tiempo físico = "+fmt(frame.time);configureManyBodyControls(state.data);configureFullEngineControls(state.data);renderDetails();draw();}else{state.data=structuredClone(state.baseData);if(Number.isFinite(Number(frame.energy)))state.data.energy=Number(frame.energy);$("totalEnergy").textContent=Number.isFinite(Number(frame.energy))?Number(frame.energy).toPrecision(7):"—";$("timeOutput").textContent="Iteración VQE "+fmt(frame.iteration??state.frame+1)+" · no es tiempo físico";draw();}}
  function stop(){state.playing=false;clearInterval(state.timer);state.timer=null;$("playButton").textContent="Reproducir";}
  function stepPlayback(delta){const source=playbackSource();if(!source.items.length)return;stop();applyFrame(Math.max(0,Math.min(source.items.length-1,state.frame+delta)));}
  $("playButton").addEventListener("click",()=>{if(state.playing){stop();return;}const source=playbackSource();if(!source.items.length)return;if(state.frame>=source.items.length-1&&!$("repeatPlayback").checked)applyFrame(0);state.playing=true;$("playButton").textContent="Pausar";state.timer=setInterval(()=>{const s=playbackSource();if(state.frame>=s.items.length-1){if($("repeatPlayback").checked)applyFrame(0);else stop();}else applyFrame(state.frame+1);},550);});
  $("timeSlider").addEventListener("input",e=>{stop();applyFrame(Number(e.target.value));});$("firstFrameButton").addEventListener("click",()=>{stop();applyFrame(0);});$("previousFrameButton").addEventListener("click",()=>stepPlayback(-1));$("nextFrameButton").addEventListener("click",()=>stepPlayback(1));$("lastFrameButton").addEventListener("click",()=>{const s=playbackSource();stop();applyFrame(s.items.length-1);});$("resetFrameButton").addEventListener("click",()=>{stop();state.frame=0;const s=playbackSource();if(s.items.length)applyFrame(0);});
  $("refreshSessionsButton").addEventListener("click",refreshSessionList);
  $("sessionSelect").addEventListener("change",()=>{$("loadSessionButton").disabled=!$("sessionSelect").value;});
  $("loadSessionButton").addEventListener("click",()=>{const id=$("sessionSelect").value;if(!id)return;try{const entry=loadSession(id);setStatus("Ejecución recuperada · "+id+" · revisión "+entry.revision,true);}catch(err){setStatus("No se pudo cargar: "+err.message);}});
  
  $("stateSpaceSelect").addEventListener("change",e=>applyStateSpace(e.target.value));
  $("nodePaletteSelect").addEventListener("change",e=>{const next=e.target.value;if(["spectrum","pastel","contrast","warm","cool"].includes(next)){state.palette=next;draw();}});
  $("axisXSelect").addEventListener("change",e=>{state.axisX=e.target.value;$("axisXLegend").textContent="X · "+e.target.selectedOptions[0].textContent;configureManyBodyControls(state.data||{});configureFullEngineControls(state.data||{});draw();});
  $("axisYSelect").addEventListener("change",e=>{state.axisY=e.target.value;$("axisYLegend").textContent="Y · "+e.target.selectedOptions[0].textContent;configureManyBodyControls(state.data||{});configureFullEngineControls(state.data||{});draw();});
  $("levelsList").addEventListener("click",e=>{
    const button=e.target.closest("[data-level]");if(!button||!state.baseData)return;
    const item=state.baseData.stationaryStates?.[Number(button.dataset.level)];if(!item)return;
    stop();state.data={...state.baseData,...item,stateKind:"stationary",stationaryId:item.id,energy:item.energy??item.eigenenergy??state.baseData.energy};
    state.selected=state.data.nodes?.[0]?.id??null;$("stateSelect").value="stationary";renderDetails();draw();
  });
  $("stateSelect").addEventListener("change",e=>{
    const kind=e.target.value,base=state.baseData;if(!base)return;
    stop();
    if(kind==="ground"){state.data=structuredClone(base);state.data.stateKind="ground";state.selected=state.data.nodes[0]?.id??null;renderDetails();draw();return;}
    if(kind==="operator_transformed"){state.data=structuredClone(base);state.data.stateKind="operator_transformed";state.selected=state.data.nodes[0]?.id??null;renderDetails();draw();return;}
    if(kind==="stationary"){
      const item=base.stationaryStates?.[0];if(!item)return;
      state.data={...base,...item,stateKind:"stationary",stationaryId:item.id,energy:item.energy??item.eigenenergy??base.energy};
      state.selected=state.data.nodes?.[0]?.id??null;renderDetails();draw();return;
    }
    if(kind==="temporal"){if(base.frames?.length)applyFrame(0);}
  });
  $("presetSelect").addEventListener("change",()=>{state.data=null;state.baseData=null;state.selected=null;stop();draw();const p=catalog[hSelect.value].presets[presetSelect.value];setStatus(p.label+" · esperando resultado VQE");$("emptyState").hidden=false;$("emptyState").querySelector("span").textContent="Preset configurado ("+p.modes+" modos, "+p.particles+" partícula(s)). El resultado real debe llegar desde el backend.";$("totalEnergy").textContent="—";$("energyUnit").textContent="Esperando resultado VQE";});
  hSelect.addEventListener("change",()=>{presetSelect.innerHTML=Object.entries(catalog[hSelect.value].presets).map(([id,p])=>'<option value="'+id+'">'+escapeHtml(p.label)+'</option>').join("");presetSelect.dispatchEvent(new Event("change"));});
  canvas.addEventListener("pointerdown",e=>{state.drag={x:e.clientX,y:e.clientY};canvas.setPointerCapture(e.pointerId);});
  canvas.addEventListener("pointermove",e=>{if(!state.drag)return;const dx=e.clientX-state.drag.x,dy=e.clientY-state.drag.y;state.yaw+=dx*.008;state.pitch=Math.max(-1.2,Math.min(1.2,state.pitch+dy*.008));state.drag={x:e.clientX,y:e.clientY};draw();});
  canvas.addEventListener("pointerup",()=>state.drag=null);canvas.addEventListener("pointercancel",()=>state.drag=null);
  canvas.addEventListener("wheel",e=>{e.preventDefault();state.zoom=Math.max(.55,Math.min(2.4,state.zoom*(e.deltaY>0?.92:1.08)));draw();},{passive:false});
  canvas.addEventListener("click",e=>{if(!state.renderPoints?.size)return;const r=canvas.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top;let nearest=null,distance=22;for(const point of state.renderPoints.values()){const d=Math.hypot(point.x-x,point.y-y);if(d<distance){distance=d;nearest=point;}}if(!nearest)return;const stack=[...state.renderPoints.values()].filter(point=>Math.hypot(point.x-nearest.x,point.y-nearest.y)<2).map(point=>point.node.id);const current=stack.indexOf(state.selected);state.selected=stack[(current+1)%stack.length];renderDetails();draw();});
  $("basisKindSelect").addEventListener("change",()=>configureFullEngineControls(state.data||{}));
  $("closedGraphType").addEventListener("change",()=>configureFullEngineControls(state.data||{}));
  $("runClosedSystemButton").addEventListener("click",runClosedSystemEvolution);
  $("runBasisTransformButton").addEventListener("click",runBasisTransform);
  $("runGeometryButton").addEventListener("click",runGeometryAnalysis);
  $("runTopologyButton").addEventListener("click",runTopologyAnalysis);
  $("runQuantumGeometryButton").addEventListener("click",runQuantumGeometryAnalysis);
  $("runReconfigurationButton").addEventListener("click",runFrameReconfiguration);
  $("runInvariantComparisonButton").addEventListener("click",runInvariantComparison);
  $("runEquivalenceComparisonButton").addEventListener("click",runEquivalenceComparison);
  $("runManyBodyButton").addEventListener("click",runManyBodyAnalysis);
  $("runOpenSystemButton").addEventListener("click",runOpenSystemEvolution);
  $("operatorTypeSelect").addEventListener("change",()=>configureOperatorControls(state.data||{}));
  $("applyLaffitaOperatorButton").addEventListener("click",applyOperatorInLaffitaEngine);
  $("applyOperatorButton").addEventListener("click",()=>{
    const type=$("operatorTypeSelect").value,i=Number($("operatorModeI").value),j=Number($("operatorModeJ").value);
    const request={type};
    if(type==="create"||type==="annihilate")request.mode=i;
    else if(type==="transfer"){request.source_mode=i;request.target_mode=j;}
    else {request.first_mode=i;request.second_mode=j;}
    sendOperatorSequence([...(state.data?.operator_sequence||[]),request]);
  });
  $("resetOperatorButton").addEventListener("click",()=>sendOperatorSequence([]));
  window.addEventListener("message",e=>{
    if(state.allowedOrigin!=="*"&&e.origin!==state.allowedOrigin)return;
    if(e.data?.type==="QCOL_STATE_DATA"){try{setData(e.data.payload);}catch(err){setStatus("Error de datos: "+err.message);}}
    if(e.data?.type==="QSV_LAFFITA_RESULT"){
      if(e.data.result)$("engineResult").textContent=JSON.stringify(e.data.result,null,2);
      configureManyBodyControls(state.data||{});
      configureFullEngineControls(state.data||{});
      if(e.data.operation==="apply-operators"){
        $("applyLaffitaOperatorButton").disabled=false;
        $("operatorStatus").textContent=e.data.ok
          ?"Operador aplicado · reconfiguración y comparación de invariantes calculadas."
          :"Error del motor de operadores: "+(e.data.error||"fallo no especificado");
      }else if(e.data.operation==="evolve-open"){
        $("openSystemStatus").textContent=e.data.ok
          ?"Evolución abierta completada · matrices de densidad y geometría temporal cargadas."
          :"Error del motor Lindblad: "+(e.data.error||"fallo no especificado");
      }else if(e.data.operation==="many-body"){
        if(e.data.ok&&e.data.result&&Array.isArray(e.data.result.nodes)){
          try{setData(e.data.result);}catch(error){$("manyBodyStatus").textContent="El diagnóstico terminó, pero no se pudo actualizar el grafo: "+error.message;return;}
        }
        const confirmed=(e.data.result?.collective_overlaps||[]).filter(group=>group.entangled_across_declared_cut===true).length;
        $("manyBodyStatus").textContent=e.data.ok
          ?"Análisis actualizado · "+confirmed+" grupo(s) con entrelazamiento confirmado; solo estos nodos pulsan y comparten color."
          :"Error del motor: "+(e.data.error||"fallo no especificado");
      }else if(["evolve","change-basis"].includes(e.data.operation)){
        $("closedSystemStatus").textContent=e.data.ok
          ?"Operación completada · resultado y representación cargados."
          :"Error del motor: "+(e.data.error||"fallo no especificado");
      }else{
        $("geometryEngineStatus").textContent=e.data.ok
          ?"Diagnóstico completado · resultado disponible en el panel."
          :"Error del motor: "+(e.data.error||"fallo no especificado");
      }
    }
    if(e.data?.type==="QSV_OPERATOR_RESULT"){
      if(e.data.error){$("operatorStatus").textContent="Error: "+e.data.error;$("applyOperatorButton").disabled=false;return;}
      try{setData(e.data.payload);}catch(err){$("operatorStatus").textContent="Error al cargar transformación: "+err.message;$("applyOperatorButton").disabled=false;}
    }
  });
  window.QuantumStateVisualizer={setData,setAllowedOrigin(origin){state.allowedOrigin=origin;},getCatalog:()=>catalog,listSessions,loadSession,getSessionHistory};
  window.parent!==window&&window.parent.postMessage({type:"QSV_READY"},state.allowedOrigin);
  const printReportButton=$("printReportButton");
  if(printReportButton)printReportButton.addEventListener("click",()=>{draw();window.print();});
  refreshSessionList();$("presetSelect").dispatchEvent(new Event("change"));resize();setVacuumState();window.addEventListener("resize",resize);
})();