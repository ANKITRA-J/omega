(() => {
  "use strict";
  const VIEWS = [
    {label:"Filled layout", scope:"ASIC Layout", img:"../reports/final-layout.png", dir:"https://github.com/ANKITRA-J/omega/tree/main/reports",
     caption:"The 8 × 4 tile layout contains four 256 × 16 instruction memories and one 512 × 32 trace memory. The archived layout passed all ten prechecks with zero DRC or antenna violations. View GDS opens a separate hosted build.",
     hash:"286e3fffec01d62eebb9618dd778efe97d9571cd191c4df54f8bf408762ebd97"},
    {label:"Concurrent RTL", scope:"RTL Sim", img:"../reports/competition/concurrent.svg", dir:"https://github.com/ANKITRA-J/omega/tree/main/reports/competition",
     caption:"In the RTL simulation, the guard released P7 at sample 2,197 and raised IRQ (trace 0x2c100575, PC 4). The SPI and I²C outputs matched the control on every cycle.",
     hash:"d7f86e9c12ed08c9542442720b404d4e311c0bb01b871a9065bcb7401be9c8b4"},
    {label:"CAN receive", scope:"Arty 60 MHz", img:"../docs/figures/can.svg", dir:"https://github.com/ANKITRA-J/omega/tree/main/reports/board_60mhz",
     caption:"Omega sent 16 acknowledgments over the JA3 → BCM9 → JB3 copper loop at 500 kbit/s. Each began four clocks into the slot and lasted 120 clocks. All 23 negative cases stayed silent.",
     hash:"cc39b3d0b783bd1667e368641ee1e1d674957deabd80f40af2f0891e0198e6df"},
    {label:"USB interrupt IN", scope:"Arty 60 MHz", img:"../docs/figures/usb.svg", dir:"https://github.com/ANKITRA-J/omega/tree/main/reports/board_60mhz",
     caption:"The FPGA host sent 72 polls. Omega returned DATA0, DATA1 or NAK after 141–143 clocks on 28 polls and stayed silent on the other 44.",
     hash:"6fd68887f348b6446bcbeb4e0d921d96224408078089cf189f7d99b73da20372"},
    {label:"Ethernet ARP", scope:"Arty 60 MHz", img:"../docs/figures/arp.svg", dir:"https://github.com/ANKITRA-J/omega/tree/main/reports/board_60mhz",
     caption:"At 10 Mb/s, Omega replied to six of 23 requests from an FPGA peer. Each reply took 3,456 clocks and passed the frame checksum. The wrapper performed the Manchester XOR.",
     hash:"7957a67cce381878083cc0a56f3ab2cb3c72b1daa467351ad61265e96273b9e9"},
    {label:"UART to SPI", scope:"Arty 60 MHz", img:"../docs/figures/uart.svg", dir:"https://github.com/ANKITRA-J/omega/tree/main/reports/board_60mhz",
     caption:"Across 30 trials, the highest accepted request was 1.260 Mbaud. The first rejection was at 1.275 Mbaud. The wire rate was not independently measured.",
     hash:"be50e5979a79f3676a54fc10435ce2ad47ede3fd653410020d556ca8c05a2e56"},
    {label:"Concurrent veto", scope:"Arty 60 MHz", img:"../docs/figures/veto.svg", dir:"https://github.com/ANKITRA-J/omega/tree/main/reports/board_60mhz",
     caption:"E3 attempted an illegal P7 drive in six of 18 trials. The guard blocked every attempt at I²C count 82 while SPI and I²C peers ran on the FPGA. Trace 0x2c180613 identifies E3 at PC 6.",
     hash:"c884a3a6b692cddd5cfabf12349df2e6afa834517c511b048e64cc24d577a171"},
    {label:"Feed latency", scope:"RTL Sim", img:"../reports/feed_bench/latency.svg", dir:"https://github.com/ANKITRA-J/omega/tree/main/reports/feed_bench",
     caption:"Of 5,120 synthetic quotes, 1,024 triggered a response. Each took exactly 305 clocks (5.083 µs). Drive and enable signals matched the control across 13.76 million cycles. Only the fault interrupt changed.",
     hash:"50aa7d8519e6f450d31db8c8667f7f438a491087f01ee71b4fa73f7aef768644"},
    {label:"SPI delay sweep", scope:"SDF Gate", img:"../reports/tt_mux_timing/mux_budget.svg", dir:"https://github.com/ANKITRA-J/omega/tree/main/reports/tt_mux_timing",
     caption:"The last passing SPI mode 0 round trips were 7.682 ns slow, 9.410 ns typical and 10.464 ns fast. The sweep models external delay before fabrication.",
     hash:"f46c7880a131afc6798105b72343c1d3125125b1b8ed8cb39b584c42e8ea5543"}
  ];

  // Offline 16-bit Omega ISA encoder/disassembler mirroring spec/interval.yaml & tools/omega.py
  const OPS = {sys:0,pin:1,out:2,in:3,imm:4,count:5,loop:6,jmp:7,if:8,wait:9,put:10,get:11,delay:12,tick:13,reg:14,codec:15};
  const OP_NAMES = Object.fromEntries(Object.entries(OPS).map(([k,v])=>[v,k]));
  const SYS = {halt:0,nop:1,anchor:2,swap:3,clear:4,mark:5,period:6,reject:7,ret:8,invert:9,unpack:10,pack:11};
  const SYS_NAMES = Object.fromEntries(Object.entries(SYS).map(([k,v])=>[v,k]));
  const PINS = ["low","high","z","od1"];
  const TOKENS = ["data","interval","start","end","anomaly","fault","cmd","sync"];
  const CODECS = ["crc","nrzi","manchester","pwm","unstuff","stuff","sample","reset"];
  const REGS = ["store","load","save","readreg"];
  const REG_A = ["","adapt","scale","call","late","after"];

  function parseVal(s, top, low=0){
    if(!/^(0x[0-9a-f]+|0b[01]+|0o[0-7]+|\d+)$/i.test(s)) throw new Error("invalid integer: " + s);
    const n = Number(s);
    if(Number.isNaN(n) || n < low || n > top) throw new Error(s + " outside " + low + ".." + top);
    return n;
  }
  function need(a,n,op){ if(a.length !== n) throw new Error(op + " requires " + n + " argument(s)"); }
  function encode(line){
    const parts = line.split("#")[0].trim().toLowerCase().split(/\s+/).filter(Boolean);
    if(!parts.length) throw new Error("enter an instruction");
    let [op, ...a] = parts;
    if(Object.hasOwn(SYS,op)){ need(a,0,op); return SYS[op]; }
    if(REGS.includes(op)){ need(a,1,op); return 0xe000 | (REGS.indexOf(op)<<3) | parseVal(a[0],7); }
    if(op==="adapt"||op==="scale"){ need(a,1,op); return (op==="adapt"?0xe100:0xe200) | parseVal(a[0],op==="adapt"?6:12); }
    if(op==="call"||op==="late"){ need(a,1,op); return (op==="call"?0xe300:0xe400) | parseVal(a[0],255); }
    if(op==="after"){ need(a,1,op); return 0xe500 | parseVal(a[0],255); }
    if(op==="word"){ need(a,1,op); return parseVal(a[0],65535); }
    if(op==="seek"){ return encode("wait " + a.join(" ")) | 64; }
    if(!(Object.hasOwn(OPS,op)) || op==="sys" || op==="reg") throw new Error("unknown instruction: " + op);
    const base = OPS[op]<<12;
    if(op==="pin"||op==="in"||op==="out"){
      let delay = 1;
      if(a.length && a[a.length-1].startsWith("@")) delay = parseVal(a.pop().slice(1),64,1);
      need(a, op==="out"?3:2, op);
      const pin = parseVal(a[0], op==="in"?15:13);
      let mode;
      if(op==="pin"){ mode = PINS.indexOf(a[1]); if(mode<0) throw new Error("bad pin mode: " + a[1]); }
      else {
        const ord = ["lsb","msb"].indexOf(a[1]); if(ord<0) throw new Error("bad bit order: " + a[1]);
        mode = ord;
        if(op==="out"){
          const drv = ["pp","od"].indexOf(a[2]); if(drv<0) throw new Error("bad drive: " + a[2]);
          mode += 2*drv;
        }
      }
      return base | (pin<<8) | (mode<<6) | (delay-1);
    }
    if(["imm","count","loop","jmp"].includes(op)){
      need(a,1,op);
      return base | parseVal(a[0],255, op==="count"?1:0);
    }
    if(op==="if"||op==="wait"){
      need(a,3,op);
      return base | (parseVal(a[0],15)<<8) | (parseVal(a[1],1)<<7) |
        (op==="if" ? parseVal(a[2],127) : parseVal(a[2],16,1));
    }
    if(op==="put"){
      need(a,3,op);
      const tok = TOKENS.indexOf(a[1]); if(tok<0) throw new Error("bad token: " + a[1]);
      const dir = ["rx","tx"].indexOf(a[2]); if(dir<0) throw new Error("bad queue: " + a[2]);
      return base | (parseVal(a[0],3)<<10) | (tok<<7) | (dir<<6);
    }
    if(op==="get"){ need(a,0,op); return base; }
    if(op==="delay"){ need(a,1,op); return base | (parseVal(a[0],4096,1)-1); }
    if(op==="tick"){ need(a,1,op); return base | (a[0]==="p" ? 0 : parseVal(a[0],4095,1)); }
    if(op==="codec"){
      need(a,2,op);
      const c = CODECS.indexOf(a[0]); if(c<0) throw new Error("bad codec: " + a[0]);
      return base | (c<<8) | parseVal(a[1],15);
    }
    throw new Error("unsupported: " + op);
  }
  function disassemble(raw){
    const word = parseVal(raw.trim(),65535);
    const op = OP_NAMES[word>>12];
    const a=(word>>8)&15, b=(word>>6)&3, c=word&255;
    let s = "word 0x" + word.toString(16).padStart(4,"0");
    if(!(word>>12)) s = SYS_NAMES[word] || s;
    else if(op==="pin"||op==="out"||op==="in"){
      let tags = op==="pin" ? PINS[b] : ((b&1)?"msb":"lsb");
      if(op==="out") tags += (b&2) ? " od" : " pp";
      s = `${op} ${a} ${tags} @${(word&63)+1}`;
    } else if(["imm","count","jmp","loop"].includes(op)) s = `${op} ${c}`;
    else if(op==="wait" && (c&64)) s = `seek ${a} ${c>>7} ${c&63}`;
    else if(op==="if"||op==="wait") s = `${op} ${a} ${c>>7} ${c&127}`;
    else if(op==="put") s = `put ${a>>2} ${TOKENS[(word>>7)&7]} ${(b&1)?"tx":"rx"}`;
    else if(op==="get") s = "get";
    else if(op==="delay"||op==="tick") s = `${op} ` + (word===0xd000 ? "p" : String((word&4095)+(op==="delay"?1:0)));
    else if(op==="reg"){
      if(a===0) s = `${REGS[(word>>3)&3]} ${word&7}`;
      else if(a<=5) s = `${REG_A[a]} ${c}`;
    } else if(op==="codec" && a<8) s = `codec ${CODECS[a]} ${c}`;
    try { if(encode(s) === word) return {word, text:s}; } catch(_) {}
    return {word, text:"word 0x" + word.toString(16).padStart(4,"0")};
  }
  const byId = id => document.getElementById(id);
  const all = selector => Array.from(document.querySelectorAll(selector));
  // Keep repository documents local on disk and use readable source pages on the web.
  for(const a of all("a[data-file]")) {
    a.href = (location.protocol === "file:" ? "../" : "https://github.com/ANKITRA-J/omega/blob/main/") + a.dataset.file;
  }
  const menu = byId("menu"), nav = byId("nav");
  function toggleMenu(open) {
    menu.setAttribute("aria-expanded", String(open));
    nav.classList.toggle("shown",open);
  }
  menu.onclick = () => toggleMenu(!nav.classList.contains("shown"));
  document.addEventListener("click", event => {
    if (!menu.contains(event.target)) toggleMenu(false);
  });
  document.addEventListener("keydown", event => {
    if(event.key==="Escape" && nav.classList.contains("shown")) {
      toggleMenu(false);
      menu.focus();
    }
  });
  const anchors=all("#nav a");
  function updateNav(){
    const pageEnd=window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 4;
    let chosen=anchors[0];
    for(const link of anchors.slice(1)){
      if(pageEnd || byId(link.hash.slice(1)).getBoundingClientRect().top<=100) chosen=link;
    }
    if(!chosen.hasAttribute("aria-current")){
      anchors.forEach(a=>a.removeAttribute("aria-current"));
      chosen.setAttribute("aria-current","location");
    }
  }
  window.addEventListener("scroll", updateNav, {passive:true});
  updateNav();
  byId("swap").onclick=()=>{
    const layout=byId("floorplan");
    layout.hidden=!layout.hidden;
    byId("package").toggleAttribute("hidden",!layout.hidden);
    byId("swap").querySelector("span").textContent=layout.hidden?"Show layout":"Show package";
    byId("study-title").textContent=layout.hidden?"Fig. 01   /   Package concept":"Fig. 02   /   Filled layout";
    layout.closest(".study").classList.add("swap");
  };

  // Tab order follows the board experiments, simulations and physical checks.
  const figures=[6,5,2,3,4,1,7,8,0].map(i=>VIEWS[i]);
  const tabs=byId("tabs"), panel=byId("figure"), lightbox=byId("lightbox");
  const small=matchMedia("(max-width:900px)");
  function orient(){tabs.setAttribute("aria-orientation",small.matches?"horizontal":"vertical")}
  small.addEventListener("change",orient);
  orient();
  let current=0;
  function centerTab() {
    const tab=tabs.children[current];
    if(small.matches && tab) tabs.scrollLeft=tab.offsetLeft-tabs.children[0].offsetLeft-(tabs.clientWidth-tab.clientWidth)/2;
  }
  function show(i,focus=false){
    current=(i+figures.length)%figures.length;
    const v=figures[current];
    for(const [j,button] of Array.from(tabs.children).entries()) {
      button.setAttribute("aria-selected", String(j===current));
      button.tabIndex=j===current?0:-1;
    }
    const tab=tabs.children[current];
    if(focus) tab.focus({preventScroll:true});
    centerTab();
    panel.setAttribute("aria-labelledby",tab.id);
    byId("v-img").src=v.img;
    byId("v-img").alt=v.label;
    byId("v-count").textContent=[current+1,figures.length].map(n=>String(n).padStart(2,"0")).join(" / ");
    byId("v-scope").textContent=v.scope;
    byId("v-caption").textContent=v.caption;
    byId("v-link").href=v.img;
    byId("v-dir").href=v.dir;
    byId("v-hash").textContent=v.hash;
  }
  figures.forEach((v,i)=>{
    const button=document.createElement("button");
    button.id="tab-"+i;
    button.setAttribute("role","tab");
    button.setAttribute("aria-controls","figure");
    const idx=document.createElement("span");
    idx.textContent=String(i+1).padStart(2,"0");
    button.append(idx,v.label);
    button.onclick=()=>show(i);
    tabs.append(button);
  });
  tabs.onkeydown = event=>{
    const action={Home:0,End:figures.length-1,ArrowLeft:current-1,ArrowRight:current+1};
    if(!small.matches) Object.assign(action,{ArrowUp:current-1,ArrowDown:current+1});
    if(Object.hasOwn(action,event.key)) { event.preventDefault();show(action[event.key],true); }
  };
  byId("prev").onclick=()=>show(current-1);
  byId("next-fig").onclick=()=>show(current+1);
  show(0);
  new ResizeObserver(centerTab).observe(tabs);
  function zoom(on){
    const area=lightbox.querySelector(".canvas");
    area.classList.toggle("enlarged",on);
    byId("zoom-toggle").textContent=on?"Fit image":"Zoom in";
    area.scrollTo(0,0);
  }
  byId("preview").onclick=byId("zoom").onclick=()=>{
    byId("zoom-title").textContent=figures[current].label;
    byId("large").src=figures[current].img;
    byId("large").alt=figures[current].label;
    zoom(false);
    lightbox.showModal();
  };
  byId("large").onclick=byId("zoom-toggle").onclick=()=>zoom(!lightbox.querySelector(".enlarged"));
  byId("close").onclick=()=>lightbox.close();
  lightbox.onclick=e=>{if(e.target===lightbox) lightbox.close()};

  const assembly=byId("asm-in"), word=byId("hex-in"), bits=byId("bits");
  const examples=all("[data-asm]");
  function edit(source){
    const other=source===assembly?word:assembly;
    source.removeAttribute("aria-invalid");
    other.removeAttribute("aria-invalid");
    byId("status").textContent="";
    bits.replaceChildren();
    examples.forEach(b=>b.setAttribute("aria-pressed","false"));
    try{
      const value=source===assembly?encode(assembly.value):parseVal(word.value.trim(),65535);
      const binary=value.toString(2).padStart(16,"0");
      const canonical=disassemble(String(value)).text;
      other.value=source===assembly?"0x"+value.toString(16).padStart(4,"0"):canonical;
      examples.forEach(b=>b.setAttribute("aria-pressed",String(encode(b.dataset.asm)===value)));
      bits.setAttribute("aria-label","Binary "+binary);
      const op=OP_NAMES[value>>12];
      const groups=[[op,0,4],["A",4,8],["B",8,10],["C",10,16]];
      for(const [name,a,b] of groups){
        const field=document.createElement("div");
        field.innerHTML=`<div class="bit-label">${name} <span>[${15-a}:${16-b}]</span></div>
          <div class="binary ${a===0?"op":""}">${[...binary.slice(a,b)].map(d=>'<span class="'+(d==="1"?"one":"")+'">'+d+'</span>').join("")}</div>`;
        bits.append(field);
      }
    }catch(error){
      source.setAttribute("aria-invalid","true");
      other.value="";
      bits.removeAttribute("aria-label");
      byId("status").textContent=error.message;
    }
  }
  assembly.oninput=()=>edit(assembly);
  word.oninput=()=>edit(word);
  examples.forEach(button=>{
    button.onclick=()=>{assembly.value=button.dataset.asm;edit(assembly)};
  });
  edit(assembly);
  const filters=all("[data-filter]");
  filters.forEach(button=>{
    button.onclick=()=>{
      filters.forEach(b=>b.setAttribute("aria-pressed",String(b===button)));
      const filter=button.dataset.filter;
      for(const row of all("#runs details")) row.hidden=filter!=="all" && row.dataset.kind!==filter;
    };
  });
})();
