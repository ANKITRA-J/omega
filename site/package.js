// Concept illustration. The archived physical layout is a separate, unmodified figure.
(() => {
  const svg = document.getElementById("package");
  const ink = "#242524", orange = "#fa511c";
  const seq = (n, draw) => Array.from({length:n}, (_,i) => draw(i)).join("");
  const stops = colors => colors.map((c,i) =>
    `<stop offset="${i/(colors.length-1)}" stop-color="${c}"/>`).join("");
  const gradient = (id, colors, x=1, y=0) =>
    `<linearGradient id="${id}" x2="${x}" y2="${y}">${stops(colors)}</linearGradient>`;
  const polygon = (points, fill, extra="") =>
    `<polygon points="${points.join(" ")}" fill="${fill}" ${extra}/>`;
  const line = (points, color, width=1, extra="") =>
    `<polyline points="${points.join(" ")}" fill="none" stroke="${color}" stroke-width="${width}" ${extra}/>`;
  const dot = (p,r,fill) => `<circle cx="${p[0]}" cy="${p[1]}" r="${r}" fill="${fill}"/>`;
  const round = x => Math.round(100*x)/100;
  // Cabinet projection, with z above the board. All four banks share a lead profile.
  const proj = (x,y,z=0) => [round(360+.968*x-.687*y), round(254+.407*x+.555*y-z)];
  function xy(side,t,r,h=0){
    return [proj(t,-r,h),proj(r,t,h),proj(-t,r,h),proj(-r,-t,h)][side];
  }
  function outline(d,z,k=7){
    return [[-d+k,-d],[d-k,-d],[d,-d+k],[d,d-k],[d-k,d],[-d+k,d],[-d,d-k],[-d,-d+k]]
      .map(([x,y])=>proj(x,y,z));
  }
  function edge(from,to,shade){
    return seq(8,i => polygon([from[i], from[(i+1)%8], to[(i+1)%8], to[i]],shade[i] || ink));
  }
  const spec = `<defs>
    ${gradient("face",["#40413f","#2d2e2d","#212221"],.62,1)}
    ${gradient("west",["#242422","#343432","#1a1a19","#161615"])}
    ${gradient("east",["#131413","#30302e","#201f1e"])}
    ${gradient("silver",["#6a6864","#c9c8c3","#fffefa","#90908d","#f2f2ef"])}
    ${gradient("bend",["#777875","#fbfaf4","#dadbd9","#525351"],0,1)}
    ${gradient("lead",["#262727","#757575","#dadbd6","#fbfaf6","#7c7c77"],.12,1)}
    <radialGradient id="well"><stop stop-color="#232421"/><stop offset=".88" stop-color="#242623"/><stop offset="1" stop-color="#121311"/></radialGradient>
    <radialGradient id="fade"><stop offset=".56" stop-color="white"/><stop offset="1" stop-color="white" stop-opacity="0"/></radialGradient>
    <mask id="edges"><rect width="720" height="480" fill="url(#fade)"/></mask>
    <filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="13"/></filter>
    <filter id="near" x="-35%" y="-35%" width="170%" height="170%"><feGaussianBlur stdDeviation="3"/></filter>
    <filter id="grain" x="0" y="0" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency=".82" numOctaves="3" seed="15" stitchTiles="stitch"/>
      <feColorMatrix type="saturate" values="0"/>
    </filter>
    <clipPath id="cap">${polygon(outline(135,43),"white")}</clipPath>
  </defs>`;
  const count=20, step=12.4;
  const centre = i => (i-(count-1)/2)*step;
  const route = (side,i) => {
    const t=centre(i), a=(i*7+side*13)%19;
    const on = [[2,8,9,15],[5,16],[4,12,13],[6,13,17]][side].includes(i);
    const offset=t<0?-1:1;
    const length=187+(9.5-Math.abs(i-9.5))*6;
    const turn = 20+Math.abs(i-9.5)*3;
    const end = length+turn+(a*17)%73;
    const path=[[t,164],[t,length],[t+turn*offset,length+turn],[t+turn*offset,end]];
    const points=path.map(([u,v])=>xy(side,u,v));
    const color=on ? orange : "#b8b9b4";
    return line(points,color,on?1.65:.85)+dot(points[3],on?4.4:2.9,color)+dot(points[3],on?2.1:1.55,"#faf9f6");
  };
  const pin = (side,i) => {
    const t=centre(i);
    const section=[[140,21],[152,21],[155,20],[157,17],[160,5],[162,3],[174,3]];
    const metals=["url(#silver)","#f8faf7","#b3b5b3","url(#lead)","url(#bend)","url(#silver)"];
    const p=(j,x,drop=0) => xy(side,t+x,section[j][0],section[j][1]-drop);
    const face = j => polygon([p(j,-3.35),p(j,3.35),p(j+1,3.35),p(j+1,-3.35)],metals[j]);
    const rim = j => polygon([p(j,3.35),p(j+1,3.35),p(j+1,3.35,2.9),p(j,3.35,2.9)],"#373836");
    return polygon([p(0,-3.35),p(6,-3.35,2.9),p(6,3.35,2.9),p(0,3.35)],"#333432")+
      seq(6,rim)+polygon([p(6,3.35),p(6,-3.35),p(6,-3.35,2.9),p(6,3.35,2.9)],"#41423f")+
      seq(6,face)+line(section.map((_,j)=>p(j,-3.12)),"#fcfcf8",.65,'opacity=".68"');
  };
  const bank = s => seq(count, i => pin(s,[0,1].includes(s)?i:count-1-i));
  const chassis = [
    [outline(139,5),outline(144,16)],
    [outline(144,16),outline(144,19)],
    [outline(144,19),outline(144,20)],
    [outline(144,20),outline(144,25)],
    [outline(144,25),outline(139,40)],
    [outline(139,40),outline(135,43)]
  ];
  const rim = ["#232322","#1d1d1b","#121311","#232421","url(#west)","#444541","#292b29","#4c4e4a"];
  const body = seq(chassis.length, i => edge(...chassis[i],
    i===5?["#646762","#575953","#282928","#333531","#515350","#757670","#797977","#898b87"]:
    i===2?Array(8).fill("#080909"):i===4?rim:[ink,ink,"url(#east)","#151613","url(#west)","#474744",ink,ink]
  ));
  const top=outline(135,43);
  const face = polygon(top,"url(#face)")+line([...top,top[0]],"#676864",.85)+
    '<g clip-path="url(#cap)" opacity=".135"><rect x="110" y="62" width="500" height="298" filter="url(#grain)"/></g>';
  const print = `<g transform="matrix(.968 .407 -.687 .555 360 211)">
    ${[[-109,-109],[109,-109],[109,109],[-109,109]].map(([x,y]) =>
      dot([x,y+1],8,"#50504d")+dot([x,y],8,"url(#well)")).join("")}
    ${dot([-109,109],5.5,orange)}
    <use href="#omega" x="-49" y="-78" height="98" width="98" fill="#eeede7"/>
    <text text-anchor="middle" y="53" x="3" fill="#eeede7" style="font:600 23px Helvetica,Arial,sans-serif;letter-spacing:6px">OMEGA</text>
    <text text-anchor="middle" y="79" x="1" fill="#c2c2bc" style="font:13px Menlo,Consolas,monospace;letter-spacing:1.6px">SG13CMOS5L</text>
  </g>`;
  svg.innerHTML = spec+
    '<g mask="url(#edges)">'+seq(4,s=>seq(count,i=>route(s,i)))+'</g>'+
    '<g filter="url(#blur)" opacity=".37">'+polygon(outline(158,-11),"#29231b")+'</g>'+
    '<g filter="url(#near)" opacity=".5">'+polygon(outline(145,0),"#181819")+
      seq(4,s=>seq(count,i=>line([xy(s,centre(i),141),xy(s,centre(i),176)],"#34312d",6.5)))+'</g>'+
    bank(0)+bank(3)+body+face+bank(1)+bank(2)+print;
})();
