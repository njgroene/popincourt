// Devantures. Each row, in pipeline/trades.py order, gives the three paints, lining,
// back wall, preferred width of a display in metres and closure (dark, roller, grille).
// All fascias take pale letters. The stock is drawn by the shader from vector tables.
import * as pc from 'playcanvas';

const fronts = [
  // Florist, books, butcher, cheese
  [0,27,21,23,15,2.1,1], [1,0,2,16,13,2.1,0], [1,6,26,10,12,2.1,1], [27,13,21,25,11,2.4,1],
  // Fish, produce, wine, chocolate
  [2,21,18,10,9,2.5,1], [0,26,27,25,15,2.1,1], [1,0,24,16,13,1.9,2], [24,13,1,16,7,2.2,0],
  // Tabac, press, hair, optician
  [6,1,4,10,15,2.2,1], [2,0,21,10,15,2.1,1], [13,24,15,7,12,1.6,0], [4,21,2,10,12,1.9,0],
  // Clothes, shoes, jewellery, laundry
  [2,24,4,14,3,2.8,0], [13,26,4,14,12,2.0,0], [0,24,4,16,15,2.3,2], [18,21,2,10,22,2.5,0],
  // Bank, estate agent, electronics, grocer
  [2,15,0,11,11,3.8,1], [1,2,21,3,15,2.1,0], [15,18,4,9,11,2.0,2], [0,6,21,10,3,2.2,1],
  // Cycles, toys, interiors, perfume
  [21,2,26,17,12,2.5,2], [6,18,0,25,3,2.3,0], [27,13,15,14,12,2.9,0], [1,24,4,7,3,2.1,0],
];

// One repeat, 100 by 100, measured up from its foot. A stroke is a rectangle
// (optionally tapered) or an ellipse. Angles are in degrees from the horizontal.
function displays() {
  const stock: number[][][] = [];
  const foot: number[][][] = [];
  let shapes: number[][] = [];
  // Draw subsequent strokes in front of the glass, where they can cover the
  // joinery, disappear at closing and take a different wash from the interior.
  const pavement = () => { shapes = []; foot.push(shapes); };
  const begin = () => { shapes = []; stock.push(shapes); };
  const rect = (x: number, y: number, w: number, h: number, colour: number, angle = 0, taper = 0) => {
    const a = angle * Math.PI / 180;
    shapes.push([x, y, w / 2, h / 2, Math.cos(a), Math.sin(a), colour, taper]);
  };
  const oval = (x: number, y: number, w: number, h: number, c: number, a = 0) => rect(x,y,w,h,c,a,-2);
  const shelf = (y: number) => { rect(50,y,100,4,13); rect(50,y+1,100,1,14); };
  const paper = 3, ink = 4, gold = 16, red = 6, accent = 28, second = 29;
  const colours = [accent,9,25,0,red,14,second,7,18,3];

  begin(); // florist: sprays, wrapped bunches, zinc pails out in front
  for (const [x,y,s] of [[22,32,1],[72,27,1.15],[48,0,.92],[12,0,.64],[87,0,.7]]) {
    if (x===48) pavement();
    for (let j=-2; j<=2; j++) {
      oval(x+j*6*s,y+(38-j*j*3)*s,11*s,36*s,j%2 ? 27 : 8,-j*24);
      oval(x+j*7*s,y+(49-j*j*2)*s,10*s,11*s,[25,7,accent,10,17][(j+2+x)%5]);
      oval(x+j*7*s+1,y+(50-j*j*2)*s,4*s,4*s,16);
    }
    rect(x,y+13*s,21*s,26*s,x===48 ? 26 : 9,0,.22);
    rect(x,y+25*s,27*s,4*s,11);
  }

  begin(); // books: uneven spines, stacks, the tilted box of second-hand books
  for (let j=0; j<4; j++) {
    const y = 9+21*j;
    for (let i=0; i<14; i++) {
      const h = 12+(i*3+j*5)%8, x = 5+6.6*i;
      rect(x,y+h/2,6,h,colours[(i*7+j)%10],i===13 ? -17 : 0);
      if (i%2) rect(x,y+h-3,4,1.6,paper);
    }
    shelf(y);
  }
  pavement();
  for (let i=0; i<4; i++) rect(20+19*i,19,17,24,[9,7,3,17][i],8-i*4);
  rect(50,8,90,16,14,0,.04); rect(50,14,94,3,13);

  begin(); // butcher: legs hanging by the shank, veined cuts on marble
  rect(50,85,100,3,15);
  for (const [x,y,a] of [[21,57,-12],[49,52,10],[79,60,-6]]) {
    rect(x,77,2,16,ink); oval(x,70,7,7,3); rect(x,y+7,9,21,1,a,-.5);
    oval(x,y,21,26,6,a); oval(x-2,y-2,17,19,7,a); oval(x-1,y-2,13,14,1,a); oval(x,y,4,5,3);
  }
  rect(50,11,100,22,11); rect(50,21,100,3,10);
  for (let i=0; i<5; i++) { oval(i*20+10,29,20,12,red,12); oval(i*20+9,30,12,5,7,12); }
  begin(); // cheese wheels in piles and wedges on boards
  for (const y of [16,54]) {
    shelf(y);
    for (const [x,h,w,c] of [[20,9,36,17],[20,20,32,16],[47,7,18,3],[47,15,16,10],[76,9,34,16]]) {
      rect(x,y+h,w,9,c); oval(x,y+h+4,w,6,c===17 ? 16 : 25);
    }
    rect(76,y+20,17,24,25,-90,.94);
    for (const x of [70,77]) oval(x,y+20,3,3,17);
  }
  begin(); // fish on beds of ice
  for (let j=0; j<4; j++) for (let i=0; i<8; i++) rect(i*13+5,10+j*19,12,18,(i+j)%2 ? 10 : 9);
  for (const y of [16,47]) {
    rect(50,y,100,12,10); rect(50,y-6,100,4,18);
    for (const x of [21,71]) {
      rect(x+18,y+12,16,14,2,90,.92); oval(x,y+9,35,16,21,10);
      oval(x,y+7,33,12,11,10); oval(x-10,y+10,4,4,ink); rect(x,y+15,7,7,2,20,-.9);
    }
  }
  begin(); // greengrocer: slatted crates, the top row stepped back
  const crate = (x: number,y: number,c: number) => {
    rect(x,y+8,48,20,13);
    for (let i=0; i<5; i++) for (let j=0; j<2; j++) oval(x-18+9*i+j*2,y+12+j*8,10,10,c);
    rect(x,y+2,46,9,14); rect(x,y+3,18,2,13); rect(x+11,y+17,10,6,paper,-8);
  };
  pavement();
  for (let i=0; i<6; i++) crate(25+i%2*50,4+Math.floor(i/2)*24,[6,23,17,27,25,6][i]);

  begin(); // wine bottles, capsules and labels
  for (const y of [8,36,64]) {
    for (let i=0; i<7; i++) {
      const x=8+i*14, c=i%3 ? 0 : 24;
      rect(x,y+11,10,17,c); oval(x,y+18,10,7,c); rect(x,y+22,4,10,c);
      rect(x,y+25,4,4,i%2 ? 6 : 16); rect(x,y+11,9,8,i%3 ? paper : gold);
    }
    shelf(y);
  }
  begin(); // truffles under stacked ballotins tied in ribbons
  for (const y of [14,50]) {
    shelf(y);
    if (y===14) {
      for (let i=0; i<10; i++) {
        const x=i*10+5;
        oval(x,y+7,10,10,i%2 ? 13 : 24); oval(x-1,y+9,4,3,14);
        if (i<9) oval(x+5,y+15,10,10,i%3 ? 13 : 1);
      }
      continue;
    }
    for (const x of [24,76]) {
      for (let j=0; j<3; j++) {
        rect(x,y+6+j*8,38-j*8,8,[24,13,1][j]); rect(x,y+9+j*8,38-j*8,2,gold);
      }
      rect(x,y+14,4,24,25);
      for (const a of [-30,30]) oval(x+a*.18,y+29,14,6,16,a);
    }
  }
  begin(); // tabac: plain red carotte, packets in dark pigeonholes
  for (let j=0; j<5; j++) {
    for (let i=0; i<9; i++) rect(6+i*11,16+j*15,9,12,[3,13,1,12][(i+j)%4]);
    shelf(9+j*15);
  }

  begin(); // newsagent: overlapping illustrated covers on wire racks
  for (let j=3; j>=0; j--) {
    const y=16+j*18;
    for (let i=0; i<5; i++) {
      const x=10+i*20, c=colours[(i+j*3)%10];
      rect(x,y,19,25,10); rect(x,y+9,19,6,c); oval(x,y,12,10,colours[(i*3+j)%10]);
    }
    rect(50,y-6,100,2,15);
  }
  begin(); // hairdresser: tall pier glass, hydraulic chair and footrest
  oval(50,61,64,69,13); oval(50,61,59,64,9); rect(42,69,6,35,10,-29);
  shelf(39);
  for (const x of [10,85,92]) { rect(x,46,6,12,accent); rect(x,53,3,4,15); }
  rect(50,15,6,22,15); oval(50,5,45,6,15);
  rect(50,27,43,12,ink); rect(50,37,43,24,1,0,.12);
  for (const x of [24,76]) rect(x,32,7,14,ink);
  begin(); // optician: round, wide and oval frames
  for (const [y,w,h,c] of [[21,33,22,1],[50,32,30,4],[79,36,19,21]]) {
    rect(50,y+4,92,3,c);
    for (const x of [31,69]) { oval(x,y,w,h,c); oval(x,y,w-6,h-6,9); rect(x-5,y+1,4,h*.45,10,-30); }
  }
  begin(); // two headless dress forms on stands
  for (const [x,c] of [[26,accent],[73,second]]) {
    rect(x,32,2,52,13); rect(x,6,24,3,15); rect(x,77,8,15,14); oval(x,86,5,5,13);
    rect(x,63,21,23,c,0,.31); oval(x,73,28,8,c);
    for (const side of [-1,1]) rect(x+side*15,66,8,x===26 ? 15 : 23,c,side*16);
    rect(x,x===26 ? 37 : 44,x===26 ? 27 : 22,x===26 ? 32 : 20,c,0,x===26 ? -.45 : -.2);
    rect(x,52,17,3,x===26 ? 16 : 4); rect(x,71,6,9,3,0,.99);
    if (x===73) {
      rect(x,55,1,29,4);
      for (let j=0; j<4; j++) oval(x+2,46+j*6,1.6,1.6,16);
    }
  }
  begin(); // boots and low shoes in profile
  for (const y of [12,39,66]) {
    shelf(y);
    for (const x of [24,74]) {
      const c=y===39 ? 6 : x===24 ? 13 : 4;
      rect(x-9,y+(y===66 ? 16 : 10),16,y===66 ? 24 : 12,c); oval(x+2,y+8,32,10,c,-7);
      rect(x+1,y+4,36,3,14); rect(x-1,y+12,6,2,10,-15);
    }
  }
  begin(); // jeweller: velvet busts and gold chains
  for (const [x,y] of [[25,15],[74,28]]) {
    rect(x,y,40,6,14); rect(x,y+22,27,40,4,0,.32); oval(x,y+42,37,11,4); rect(x,y+48,17,19,4);
    for (const side of [-1,1]) rect(x+side*6,y+35,2,29,25,-side*24);
    oval(x,y+21,7,9,16); oval(x-1,y+22,3,4,10);
  }
  begin(); // laundry: steel rims, dark portholes, highlights
  for (const y of [25,70]) for (const x of [25,75]) {
    rect(x,y,49,44,10); rect(x,y+16,46,8,21); rect(x+12,y+16,10,4,25);
    oval(x,y-4,33,32,15); oval(x,y-4,26,25,2); oval(x-5,y,6,12,9,-35);
  }
  begin(); // bank: recessed cash machine
  rect(50,40,49,80,15); rect(50,36,40,71,11); rect(50,54,28,22,ink); rect(50,54,23,17,21);
  rect(50,37,33,6,4); rect(50,35,21,2,22); rect(50,28,37,4,15); rect(50,78,52,6,2);
  begin(); // estate agent: cards on wires, photographs over fine rules
  for (const x of [18,50,82]) {
    rect(x,50,1,100,11);
    for (const y of [24,50,76]) {
      rect(x,y,28,22,10); rect(x,y+3,24,12,9); rect(x-4,y+1,13,7,14);
      rect(x-4,y+6,10,5,(x+y)%3 ? 2 : 6,0,-.8); rect(x,y-7,22,1,4);
    }
  }
  begin(); // phones on their angled feet
  for (const y of [14,51]) {
    shelf(y);
    for (const x of [17,50,83]) {
      rect(x,y+16,19,30,4); rect(x,y+17,15,23,x===50 ? accent : 18);
      rect(x-2,y+19,4,14,9,-28); oval(x,y+4,3,2,10);
    }
  }
  begin(); // grocer: tins above the fruit boxes
  for (const y of [31,51,71]) {
    shelf(y);
    for (let i=0; i<7; i++) {
      rect(i*14+8,y+10,12,15,colours[(i+2*y)%10]); rect(i*14+8,y+12,12,4,3);
    }
  }
  pavement();
  crate(25,4,17); crate(75,4,8);

  begin(); // cycle: diamonds of the frame, cranks, swept bars
  for (const x of [22,78]) {
    oval(x,32,41,43,4); oval(x,32,36,38,12); oval(x,32,5,5,4);
  }
  rect(33,46,3,36,accent,-36); rect(36,31,29,3,accent,-6);
  rect(46,45,4,40,accent,17); rect(54,58,27,4,accent);
  rect(58,43,4,35,accent,-33); rect(72,49,3,39,ink,18);
  rect(39,65,15,4,ink); rect(72,67,15,3,4); oval(51,30,10,10,15); oval(51,30,5,5,11);
  begin(); // toys: wooden train and stacks of blocks
  for (const [x,y,c] of [[18,50,18],[39,50,16],[28,70,6],[76,50,0],[76,70,17]]) rect(x,y,19,19,c);
  rect(76,84,12,12,18,0,-1); oval(50,74,20,20,21);
  rect(50,21,84,13,6); rect(22,33,21,14,2); rect(70,30,26,9,16); rect(80,37,6,13,4);
  for (const x of [16,34,66,84]) { oval(x,12,13,13,4); oval(x,12,6,6,16); }
  begin(); // interiors: a floor lamp beside the settee
  rect(80,40,2,65,13); oval(80,8,20,4,13); rect(80,73,27,22,25,0,-.3);
  for (const x of [15,56]) rect(x,12,4,14,13);
  rect(36,37,53,34,21); rect(36,23,60,14,8);
  for (const x of [9,63]) rect(x,32,9,26,0);
  rect(24,41,17,18,accent,12); rect(48,40,16,16,3,-8);
  begin(); // perfume: faceted stoppers and atomisers
  for (const y of [15,52]) {
    shelf(y);
    for (const x of [17,50,83]) {
      const c=x===50 ? 16 : y===15 ? 7 : 22;
      oval(x,y+12,25,20,c); rect(x,y+10,24,14,c); rect(x,y+12,12,9,3);
      rect(x,y+23,6,7,13); rect(x,y+29,13,6,16,0,.3);
    }
  }
  if (stock.length !== fronts.length) throw Error('A trade has no display');
  return stock.concat(foot);
}

// A small lookup table, not a raster of the shop. Bin the strokes in an 8 by 8
// grid so a fragment need only try the handful above it, from front to back.
export function tradeTable(device: pc.GraphicsDevice) {
  const stock = displays();
  const bins: number[][] = [];
  for (const shapes of stock) {
    const bins0 = bins.length;
    for (let i=0; i<64; i++) bins.push([]);
    for (const s of shapes.reverse()) {
      const [x,y,w,h,c,t,,k] = s;
      const r = w * (k === -2 ? 1 : 1+Math.abs(k));
      const dx = Math.abs(c)*r + Math.abs(t)*h, dy = Math.abs(t)*r + Math.abs(c)*h;
      const cell = (v: number) => Math.min(7, Math.max(0, Math.floor(v*.08)));
      for (let j=cell(y-dy); j<=cell(y+dy); j++) for (let i=cell(x-dx); i<=cell(x+dx); i++)
        bins[bins0+j*8+i].push(...s);
    }
  }
  const width = 3 + Math.max(...bins.map(b => b.length/4));
  const data = new Float32Array(width*bins.length*4);
  // Only the first bin of each shop needs the two texels describing its frame.
  fronts.forEach((front,i) => data.set(front,i*64*width*4));
  bins.forEach((b,i) => data.set([b.length/8,0,0,0,...b],i*width*4+8));
  return new pc.Texture(device, { name: 'trade drawings', width, height: bins.length, format: pc.PIXELFORMAT_RGBA32F,
    mipmaps: false, minFilter: pc.FILTER_NEAREST, magFilter: pc.FILTER_NEAREST, levels: [data] });
}

export const tradeShader = /* glsl */ `
uniform highp sampler2D uStock;

vec3 exhibit(int row, vec2 p, float seed, vec3 room) {
    ivec2 cell = clamp(ivec2(p*0.08),ivec2(0),ivec2(7));
    row += cell.x+8*cell.y;
    int end = 3+2*int(texelFetch(uStock,ivec2(2,row),0).x);
    for (int i=3; i<end; i+=2) {
        vec4 b = texelFetch(uStock,ivec2(i,row),0);
        vec4 a = texelFetch(uStock,ivec2(i+1,row),0);
        vec2 q = mat2(a.x,-a.y,a.y,a.x)*(p-b.xy)/b.zw;
        float d = a.w == -2.0 ? 1.0-length(q) : min(1.0-abs(q.y),1.0+a.w*q.y-abs(q.x));
        if (d>=0.0) {
            vec3 c = a.z<28.0 ? PAINT[int(a.z)] : clothPaint(seed+(a.z-28.0)*5.0);
            if (a.z>=28.0 && c.r>0.88 && c.g>0.80) c = PAINT[2];
            return c*(0.78+0.22*smoothstep(0.0,0.94,d*min(b.z,b.w))+0.07*q.y);
        }
    }
    return room;
}

// One fit-out for all trades. A panelled front with brass rules, a bowed head
// in coloured enamel, or a slim metal frame and a sliding pair of doors.
vec3 tradeFront(int id, float era, float sh, float x, float width, float v, float corner, bool shut,
                float px, out bool pane, out float light) {
    int row = (id-1)*64;
    vec4 paints = texelFetch(uStock,ivec2(0,row),0);
    vec4 spec = texelFetch(uStock,ivec2(1,row),0);
    float lot = mod(sh+floor(sh/6.0)*3.0+era*5.0+float(id),6.0);
    // 3:2:1 on older houses, 1:2:3 from period five onwards.
    int style = era<5.0 ? (lot<3.0 ? 0 : lot<5.0 ? 1 : 2) : (lot<1.0 ? 0 : lot<3.0 ? 1 : 2);
    vec3 body = PAINT[int(paints[style])], trim = PAINT[int(paints.w)], ink = PAINT[4];
    pane = false; light = 0.0;
    float edge = min(x,width-x);
    if (v>2.89) {
        float e = min(edge,0.33-abs(v-3.23));
        if (style==0 && abs(e-0.071)<0.018 || style==1 && v<2.96) return trim;
        return e<0.03 ? body*0.61 : body;
    }
    bool slide = style==2 || id==20;
    float dw = min(width*0.39,slide ? 1.69 : 1.12);
    float side = corner>0.5 ? corner-1.0 : style==1 && width>5.1 ? 0.5 : mod(sh,2.0);
    float left = side*(width-dw);
    bool door = x>=left && x<left+dw;
    float start = door ? left : x<left ? 0.0 : left+dw;
    float span = door ? dw : x<left ? left : width-start;
    float count = door ? 1.0 : max(1.0,floor(span/(spec.y*(style==2 ? 1.15 : 1.0))+0.42));
    float w = span/count, i = min(count-1.0,floor((x-start)/w));
    float u = x-start-w*(i+0.5), jamb = w*0.5-abs(u);
    float index = i+(side==0.5 && start>0.0 ? count : 0.0);
    float seed = sh+3.0*index+era;
    int foot = id==1 ? 0 : id==2 ? 1 : id==6 ? 2 : id==20 ? 3 : -1;
    if (foot>=0 && !door && !shut && v>0.0 && v<(id==6 ? 1.88 : id==1 ? 1.24 : 0.86)) {
        vec2 at = vec2(0.5+u/w,v/2.48);
        vec3 goods = exhibit((${fronts.length}+foot)*64,100.0*at,seed,vec3(-1.0));
        if (goods.r>=0.0) {
            pane = true; light = 0.33+0.21*v;
            return goods;
        }
    }
    float sill = door ? 0.055 : style==0 ? 0.42 : 0.21;
    float top = 2.82 - (style==1 ? min(0.32,w*0.13)*pow(2.0*abs(u)/w,4.0) : 0.0);
    float post = style==2 ? 0.045 : 0.096;
    float e = min(min(jamb-post,v-sill),top-v);
    if (e<0.0) {
        if (e> -0.028) return ink;
        if (style!=2 && abs(e+0.055)<0.016) return trim;
        if (id==3 && v<sill) return facing(4.0,PAINT[11],vec2(x,v),px);
        if (id==5 && v<sill) return facing(3.0,PAINT[9],vec2(x,v),px);
        if (style==0 && v<sill && abs(min(jamb,min(v,sill-v))-0.11)<0.018) return body*0.55;
        return v<0.06 ? ink : body;
    }
    if (shut && spec.z==1.0) {
        vec3 steel = mix(PAINT[11],body,0.32);
        return steel*(0.80+0.15*smoothstep(0.0,0.26,fract(v*9.0)));
    }
    pane = true;
    if (style==0 && v>2.49) {
        if (v<2.55 || fract((u/w+0.5)*ceil(w*2.0))<0.068) return body;
        return shut ? PAINT[15] : mix(PAINT[9],trim,0.28);
    }
    if (door) {
        if (id==9 && abs(u)/(dw*0.34)+abs(v-1.54)/0.67<1.0) {
            light = 0.94;
            return vec3(0.91,0.12,0.13);
        }
        if (slide && abs(u)<0.03 || abs(v-2.21)<0.047 || abs(v-0.84)<0.041) return body;
        if (abs((slide ? abs(u) : u) - (slide ? 0.08 : w*0.27))<0.029 && abs(v-1.15)<0.32) return trim;
        if (!slide && v<0.82) return body*0.86;
        light = shut ? 0.0 : 0.31;
        return mix(PAINT[15],PAINT[9],shut ? 0.15 : 0.20+0.16*v+0.14*step(u,0.24*v-0.38));
    }
    float spot = 1.0-smoothstep(0.16,1.14,length(vec2(u*1.78/w,(v-1.45)*0.63)));
    vec3 room = PAINT[int(spec.x)]*(0.65+0.35*spot);
    if (jamb<post+0.12 || v<sill+0.12) room *= 0.77;
    vec2 p = vec2(u/(w-2.0*post), (v-sill)/(2.46-sill));
    p.x = p.x*(mod(index+sh,2.0)==0.0 ? 1.0 : -1.0)+0.5;
    // In a single narrow bay show one complete figure or pair of shoes. Larger
    // windows alternate a single focal piece with a full group.
    bool single = w<1.84 || (w<2.8 && mod(index+sh,2.0)==0.0);
    if (single && (id==8 || id==13 || id==14 || id==15))
        p.x = p.x*0.5+0.5*mod(sh,2.0);
    if (id==21 || id==17) {
        float size = min(w-2.0*post,2.12);
        p = vec2(0.5+u/size,(v-sill)/size);
    }
    if (id==6 && v<1.78) room *= 0.52;
    if (id==17 && index>0.0) return mix(PAINT[9],ink,0.22+v*0.12);
    vec3 c = p.y>1.0 || abs(p.x-0.5)>0.5 ? room : exhibit(row,100.0*p,seed,room);
    if (v>2.33 && abs(u)<0.15) {
        if (v>2.42) c = abs(u)<0.017 ? ink : room;
        else c = v>2.38 ? ink : shut ? PAINT[15] : PAINT[25];
    }
    light = shut ? 0.0 : 0.32+0.68*spot;

    c = mix(c,vec3(0.74,0.83,0.93),fract((x-0.38*v)*0.58)<0.09 ? 0.20 : 0.04);
    if (shut) {
        c = mix(c*0.45,vec3(0.26,0.32,0.46),0.38);
        vec2 grid = abs(fract(vec2(x+v,x-v)/0.28)-0.5);
        if (spec.z==2.0 && min(grid.x,grid.y)<0.074) c = mix(c,ink,0.68);
    }
    return c;
}
`;
