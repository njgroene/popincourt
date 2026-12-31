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

// One repeat in centimetres, measured up from its foot. A stroke is a rectangle
// (optionally tapered) or an ellipse. Angles are in degrees from the horizontal.
function displays() {
  type Display = { width: number; height: number; rows: number; shapes: number[][] };
  const stock: Display[] = [], foot: Display[] = [];
  let shapes: number[][] = [], width: number;
  // A short repeat keeps small, closely packed goods cheap to draw. Pavement
  // displays cover the joinery and disappear at closing.
  const begin = (w: number, height: number, rows = 1, list = stock) => {
    width = w;
    shapes = [];
    list.push({ width, height, rows, shapes });
  };
  const pavement = (w: number, h: number) => begin(w,h,1,foot);
  const rect = (x: number, y: number, w: number, h: number, colour: number, angle = 0, taper = 0) => {
    const a = angle * Math.PI / 180;
    shapes.push([x, y, w / 2, h / 2, Math.cos(a), Math.sin(a), colour, taper]);
  };
  const oval = (x: number, y: number, w: number, h: number, c: number, a = 0) => rect(x,y,w,h,c,a,-2);
  const shelf = (y: number) => { rect(width/2,y-2,width,4,13); rect(width/2,y-1,width,1,14); };
  const paper = 3, ink = 4, gold = 16, red = 6, accent = 28, second = 29;
  const colours = [accent,9,25,0,red,14,second,7,18,3];

  // Florist: sprays in zinc pails on steps, a second rank on the pavement.
  const bunch = (x: number, y: number, c: number) => {
    for (let j=-2; j<=2; j++) {
      oval(x+j*6,y+41-j*j*2,9,38,j%2 ? 27 : 8,-j*19);
      oval(x+j*8,y+60-j*j*2,10,10,j%2 ? 7 : c);
      oval(x+j*8,y+61-j*j*2,4,4,gold);
    }
    rect(x,y+14,24,28,c===accent ? 26 : 9,0,.2);
    rect(x,y+28,31,4,11);
  };
  begin(96,154);
  rect(48,26,96,52,13); rect(24,70,48,36,14);
  bunch(24,88,10); bunch(72,52,accent);
  pavement(96,82);
  bunch(24,0,accent); rect(72,8,38,16,13); bunch(72,16,25);

  begin(60,70,2); // books: uneven spines and a tilted box of second-hand books
  for (const y of [5,40]) {
    for (let i=0; i<14; i++) {
      const h=20+(i*3+y)%6, x=2+4*i;
      rect(x,y+h/2,3.8,h,colours[(i*7+y)%10],i===13 ? -18 : 0);
      if (i%2) rect(x,y+h-5,3,2,paper);
    }
    shelf(y);
  }
  pavement(84,58);
  rect(42,14,76,28,13);
  for (let i=0; i<4; i++) rect(13+19*i,39,17,25,[9,7,3,17][i],8-i*4);
  rect(42,27,76,16,14,0,.04); rect(42,34,80,3,13);

  begin(108,158); // butcher: legs hanging by the shank, veined cuts on marble
  rect(54,154,108,4,15);
  for (const [x,y,a] of [[27,96,-12],[80,91,10]]) {
    rect(x,y+51,2,24,ink); oval(x,y+43,7,7,3); rect(x,y+23,12,42,1,a,-.5);
    oval(x,y,36,50,6,a); oval(x-2,y-2,30,39,7,a); oval(x-1,y-2,24,30,1,a); oval(x,y,6,7,3);
  }
  rect(54,22,108,44,11); rect(54,43,108,4,10);
  for (let i=0; i<4; i++) { oval(i*27+13,51,26,14,red,12); oval(i*27+12,52,16,6,7,12); }

  begin(96,44,3); // cheese wheels in piles and wedges on boards
  shelf(5);
  for (const [x,y,w,c] of [[20,11,38,17],[20,23,34,16],[75,11,36,16]]) {
    rect(x,y,w,12,c); oval(x,y+6,w,6,c===17 ? 16 : 25);
  }
  for (const y of [8,14,20]) { rect(48,y,12,6,3); oval(48,y+3,12,3,10); }
  rect(75,24,10,27,25,-90,.94);
  for (const x of [72,79]) oval(x,24,3,3,17);

  begin(54,45,3); // silver fish on beds of ice
  for (let i=0; i<4; i++) rect(i*13.5+6.75,22.5,13.5,45,i%2 ? 10 : 9);
  rect(27,12,54,18,10); rect(27,4,54,6,18);
  rect(45,25,16,11,2,90,.92); oval(22,22,38,16,21,10);
  oval(22,20,36,12,11,10); oval(11,23,3,3,ink); rect(22,29,7,7,2,20,-.9);

  // Fruit boxes with a slatted front and a little price ticket.
  const crate = (x: number,y: number,c: number) => {
    rect(x,y+14,50,28,13);
    for (let j=0; j<3; j++) for (let i=0; i<5; i++) oval(x-19+9*i+j%2*2,y+9+j*8,8,8,c);
    rect(x,y+4,48,8,14); rect(x,y+4,18,2,13); rect(x+11,y+21,10,6,paper,-8);
  };
  begin(104,156); // greengrocer: steps behind the pavement stall
  rect(52,60,104,120,13);
  crate(26,120,23); crate(78,120,17);
  pavement(104,124);
  for (let i=0; i<8; i++) crate(26+i%2*52,Math.floor(i/2)*30,[6,23,17,27,25,6,8,17][i]);

  begin(60,40,4); // wine bottles, capsules and labels
  shelf(5);
  for (let i=0; i<5; i++) {
    const x=6+i*12, c=i%3 ? 0 : 24;
    rect(x,14,8,18,c); oval(x,23,8,7,c); rect(x,29,3,12,c);
    rect(x,33,3,4,i%2 ? 6 : 16); rect(x,15,7,9,i%3 ? paper : gold);
  }

  begin(72,76,2); // ribboned ballotins and raised trays of truffles
  for (const y of [5,43]) {
    shelf(y);
    for (const x of [18,54]) {
      for (let j=0; j<3; j++) {
        const w=22-j*4;
        rect(x,y+3+j*6,w,6,[24,13,1][j]); rect(x,y+5+j*6,w,1.5,gold);
      }
      rect(x,y+9,3,18,25);
      for (const a of [-30,30]) oval(x+a*.1,y+20,8,3,16,a);
    }
  }
  rect(36,18,4,26,14); rect(36,30,68,3,14);
  for (let i=0; i<11; i++) oval(6+i*6,33,5,5,i%2 ? 13 : 24);

  begin(48,32,5); // tabac: packets in dark pigeonholes
  for (let j=0; j<2; j++) {
    const y=4+j*16;
    for (let i=0; i<6; i++) rect(4+i*8,y+5,7,10,[3,13,1,12][(i+j*2)%4]);
    shelf(y);
  }

  begin(96,56,3); // newsagent: illustrated covers on wire racks
  for (const y of [42,14]) {
    for (let i=0; i<4; i++) {
      const x=12+i*24, c=colours[(i+y)%10];
      rect(x,y,21,28,10); rect(x,y+10,21,7,c); oval(x,y,14,12,colours[(i*3+y)%10]);
    }
    rect(48,y-9,96,2,15);
  }

  begin(140,184); // hairdresser: tall pier glass, hydraulic chair and footrest
  oval(70,92,90,180,13); oval(70,92,84,174,9); rect(58,125,8,69,10,-29);
  shelf(86);
  for (const x of [14,118,129]) { rect(x,96,8,20,accent); rect(x,108,4,5,15); }
  rect(70,25,9,42,15); oval(70,5,56,9,15);
  rect(70,49,60,16,ink); rect(70,75,56,50,1,0,.12);
  for (const x of [37,103]) rect(x,63,9,23,ink);

  begin(72,40,3); // optician: round, wide and oval frames on slim stands
  shelf(5);
  for (const [x,h,c] of [[12,5,1],[36,7,4],[60,4,21]]) {
    rect(x,12,2,14,15); rect(x,6,13,2,15); rect(x,21,17,2,c);
    for (const a of [x-4.6,x+4.6]) { oval(a,20,8,h+1,c); oval(a,20,5.5,h-1.5,9); }
  }

  begin(160,155); // two headless dress forms on stands
  for (const [x,c] of [[40,accent],[120,second]]) {
    rect(x,51,3,98,13); rect(x,3,38,6,15); rect(x,137,12,19,14); oval(x,148,8,6,13);
    rect(x,109,33,40,c,0,.31); oval(x,127,45,13,c);
    for (const side of [-1,1]) rect(x+side*24,115,12,x===40 ? 25 : 39,c,side*16);
    rect(x,x===40 ? 63 : 75,x===40 ? 43 : 35,x===40 ? 54 : 31,c,0,x===40 ? -.45 : -.2);
    rect(x,90,28,5,x===40 ? 16 : 4); rect(x,125,10,15,3,0,.99);
    if (x===120) {
      rect(x,96,2,48,4);
      for (let j=0; j<4; j++) oval(x+4,80+j*10,3,3,16);
    }
  }

  begin(80,144); // boots and low shoes in profile, in pairs of colours
  for (const y of [5,42,79,116]) {
    shelf(y);
    for (const x of [20,60]) {
      const boot=y>50, c=y===42 || y===79 && x===60 ? 6 : x===20 ? 13 : 4;
      rect(x-7,y+(boot ? 10 : 6),12,boot ? 16 : 8,c,0,.1); oval(x+1,y+5,25,7,c,-7);
      oval(x-2,y+7,15,7,c,-23);
      rect(x,y+1,28,2,14); rect(x-1,y+9,5,1.5,10,-15);
    }
  }

  begin(72,44,3); // jeweller: velvet busts and gold chains on stepped blocks
  shelf(5);
  for (const [x,y] of [[18,5],[54,12]]) {
    rect(x,(5+y)/2,28,y-3,14); rect(x,y+10,15,18,4,0,.32); oval(x,y+18,20,5,4); rect(x,y+21,9,8,4);
    for (const side of [-1,1]) rect(x+side*3.4,y+15,1.5,14,25,-side*24);
    oval(x,y+9,4,5,16); oval(x-1,y+10,1.5,2,10);
  }

  begin(64,86,2); // laundry: steel rims, dark portholes, highlights
  rect(32,42.5,60,85,10); rect(32,74,56,15,21); rect(48,74,13,6,25);
  oval(32,37,44,44,15); oval(32,37,35,35,2); oval(25,41,8,16,9,-35);

  begin(100,160); // bank: recessed cash machine, measured from the pavement
  rect(50,76,50,152,15); rect(50,74,43,147,11); rect(50,131,32,27,ink); rect(50,131,28,22,21);
  rect(50,111,36,7,4); rect(50,109,24,2,22); rect(50,100,41,5,15); rect(50,152,54,6,2);

  begin(72,42,4); // estate agent: landscape A4 cards on wires
  for (const x of [18,54]) {
    rect(x,21,1,42,11);
    rect(x,21,30,21,10); rect(x,24,26,12,9); rect(x-4,22,13,7,14);
    rect(x-4,27,10,5,x===18 ? 2 : 6,0,-.8); rect(x,14,23,1,4);
  }

  begin(72,40,3); // tablets and phones on their angled feet
  shelf(5);
  for (const x of [12,36,60]) {
    const w=x===36 ? 18 : 8, h=x===36 ? 25 : 17;
    rect(x,7,w+3,4,15); rect(x,8+h/2,w,h,4); rect(x,9+h/2,w-2,h-5,x===36 ? accent : 18);
    rect(x-1,10+h/2,2,h*.45,9,-28); oval(x,10,1.5,1.5,10);
  }

  begin(60,36,3); // grocer: tins above the fruit boxes
  shelf(5);
  for (let i=0; i<6; i++) for (let j=0; j<2; j++) {
    rect(i*10+5,11+j*12,9,12,colours[(i+2*j)%10]); rect(i*10+5,12+j*12,9,4,3);
  }
  pavement(104,60);
  for (let i=0; i<4; i++) crate(26+i%2*52,Math.floor(i/2)*30,[17,8,6,23][i]);

  begin(200,114); // cycle: diamonds of the frame, cranks, swept bars
  for (const x of [46,154]) {
    oval(x,34,68,68,4); oval(x,34,61,61,12); oval(x,34,8,8,4);
  }
  rect(63,57,4,58,accent,-36); rect(73,32,54,4,accent,-5);
  rect(89,57,5,66,accent,18); rect(106,79,54,5,accent);
  rect(118,54,5,64,accent,-36); rect(142,66,4,70,ink,20);
  rect(79,92,24,6,ink); rect(134,100,27,5,4); oval(99,30,17,17,15); oval(99,30,9,9,11);

  begin(72,80,2); // toys: wooden trains beneath villages of painted blocks
  for (const y of [5,45]) shelf(y);
  for (let i=0; i<4; i++) {
    const x=9+i*18;
    rect(x,11,15,5,6);
    rect(x-3,17,7,8,i===3 ? 2 : 16);
    if (i===3) rect(x+4,17,3,10,4);
    for (const a of [x-5,x+5]) oval(a,7,4,4,4);
    for (let j=0; j<2+i%2; j++) rect(x,48+j*6,6,6,colours[(i+j*3)%10]);
    rect(x,60+i%2*6,6,6,18,0,-1);
    oval(x+7,49,7,7,21);
  }

  begin(240,165); // interiors: a floor lamp beside the settee
  rect(212,70,3,132,13); oval(212,4,36,7,13); rect(212,140,38,40,25,0,-.3);
  for (const x of [32,158]) rect(x,14,7,28,13);
  rect(95,56,160,58,21); rect(95,32,170,24,8);
  for (const x of [14,176]) rect(x,46,18,47,0);
  rect(63,61,38,37,accent,12); rect(126,60,34,34,3,-8);

  begin(66,40,3); // perfume: faceted stoppers and atomisers on a stepped tray
  rect(33,18,62,32,24); shelf(5);
  for (let i=0; i<4; i++) {
    const x=9+i*16, y=i===0 || i===3 ? 5 : 14, c=i===1 ? 16 : i===2 ? 7 : 22;
    if (y>5) rect(x,9.5,16,9,14);
    oval(x,y+5,11,10,c); rect(x,y+4,10,7,c); rect(x,y+5,5,4,3);
    rect(x,y+10,3,4,13); rect(x,y+13,6,3,16,0,.3);
  }
  if (stock.length !== fronts.length) throw Error('A trade has no display');
  return stock.concat(foot);
}

// A small lookup table, not a raster of the shop. Bin the strokes in an 8 by 8
// grid so a fragment need only try the handful above it, from front to back.
export function tradeTable(device: pc.GraphicsDevice) {
  const stock = displays();
  const bins: number[][] = [];
  for (const { shapes, width, height } of stock) {
    const bins0 = bins.length;
    for (let i=0; i<64; i++) bins.push([]);
    for (const s of shapes.reverse()) {
      const [x,y,w,h,c,t,,k] = s;
      const r = w * (k === -2 ? 1 : 1+Math.abs(k));
      const dx = Math.abs(c)*r + Math.abs(t)*h, dy = Math.abs(t)*r + Math.abs(c)*h;
      const cell = (v: number, size: number) => Math.min(7, Math.max(0, Math.floor(v*8/size)));
      for (let j=cell(y-dy,height); j<=cell(y+dy,height); j++) for (let i=cell(x-dx,width); i<=cell(x+dx,width); i++)
        bins[bins0+j*8+i].push(...s);
    }
  }
  const width = 3 + Math.max(...bins.map(b => b.length/4));
  const data = new Float32Array(width*bins.length*4);
  // Only the first bin of each shop needs the two texels describing its frame.
  fronts.forEach((front,i) => data.set(front,i*64*width*4));
  bins.forEach((b,i) => data.set([b.length/8,0,0,0,...b],i*width*4+8));
  // The spare channels beside its stroke count give the repeat size and number of tiers.
  stock.forEach(({ width: w, height, rows },i) => data.set([w,height,rows],i*64*width*4+9));
  return new pc.Texture(device, { name: 'trade drawings', width, height: bins.length, format: pc.PIXELFORMAT_RGBA32F,
    mipmaps: false, minFilter: pc.FILTER_NEAREST, magFilter: pc.FILTER_NEAREST, levels: [data] });
}

export const tradeShader = /* glsl */ `
uniform highp sampler2D uStock;

// A tag on a rolled-down shutter: the shops the City's reports say have their shutters tagged (wallspans.py
// shutter_tags; the hours texture's blue, set into gShutterTag for the place being drawn), so that it goes up with
// the shutter. An invented scrawl of two waves and a loop, in one spray colour by lot. x from the bay's middle.
float gShutterTag = 0.0;
vec3 shutterTag(vec3 col, float x, float v, float width, float seed) {
    if (gShutterTag < 0.5) return col;
    float gs = mod(seed, 3.0);
    float tx = x - (gs - 1.0) * 0.18, ty = v - 1.05 - 0.10 * gs;
    float tagL = min(0.85, width * 0.5 - 0.25);
    // a word of loops at speed: a wave whose crests make the letters, a slanted stem through it, a ring at its head
    float yc = 0.17 * sin(tx * (8.0 + gs * 2.3) + seed) + 0.07 * sin(tx * 21.0 + gs * 5.0);
    float d = min(abs(ty - yc - 0.08 * tx), abs(length(vec2(tx + tagL * 0.75, ty - 0.18)) - 0.13));
    d = min(d, abs(ty + 0.30 + 0.04 * sin(tx * 3.0 + seed)) + step(tagL * 0.8, abs(tx + 0.1)));   // the flourish under it
    float aa = max(fwidth(tx), 0.004);
    float ink = (1.0 - smoothstep(0.042 - aa, 0.042 + aa, d)) * step(abs(tx), tagL);
    vec3 spray = gs < 1.0 ? vec3(0.130, 0.130, 0.150) : gs < 2.0 ? vec3(0.850, 0.230, 0.580) : vec3(0.380, 0.660, 0.920);
    return mix(col, spray, ink * 0.92 * min(uGraffiti, 1.0));
}

vec3 exhibit(int row, vec2 p, float seed, vec3 room, float run) {
    // A continuous shelf runs behind the jambs. Else centre as many complete
    // groups as fit, down to a single piece in the narrowest bay.
    vec3 size = texelFetch(uStock,ivec2(2,row),0).yzw;
    if (p.y<0.0 || p.y>=size.y*size.z) return room;
    float halfRun = 0.5*size.x*max(1.0,floor(run/size.x));
    if (run!=0.0 && abs(p.x)>=halfRun) return room;
    p.x += halfRun;
    p = mod(p,size.xy);
    ivec2 cell = min(ivec2(8.0*p/size.xy),ivec2(7));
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
            return c*(0.78+0.22*smoothstep(0.0,1.88,d*min(b.z,b.w))+0.07*q.y);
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
    if (foot>=0 && !door && !shut && v>0.0 && v<(id==6 ? 1.24 : id==1 ? 0.82 : 0.60)) {
        vec3 goods = exhibit((${fronts.length}+foot)*64,100.0*vec2(u,v),seed,vec3(-1.0),100.0*w);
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
        return shutterTag(steel*(0.80+0.15*smoothstep(0.0,0.26,fract(v*9.0))), x-width*0.5, v, width, sh*7.0+float(id)*3.0);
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
    // Small goods sit higher, on a counter. The cash machine is set from street level.
    bool counter = id==8 || id==12 || id==15 || id==19 || id==20 || id==22 || id==24;
    float bed = id==17 ? 0.0 : counter ? 0.64 : sill;
    float dx = mod(index+sh,2.0)==0.0 ? u : -u;
    bool oneForm = id==13 && w-2.0*post<1.52;
    if (oneForm) dx += mod(sh,2.0)==0.0 ? -0.40 : 0.40;
    if (id==23 && w<2.1) dx -= 0.25;
    if (id==6 && v<1.78) room *= 0.52;
    if (id==17 && index>0.0) return mix(PAINT[9],ink,0.22+v*0.12);
    // A zero run repeats freely, a positive run fits whole groups, a negative one takes just one.
    bool single = id==11 || id==13 || id==17 || id==21 || id==23;
    float run = id==16 ? 100.0*(w-2.0*post) : single ? -1.0 : 0.0;
    vec3 c = oneForm && abs(u)>=0.40 ? room : exhibit(row,100.0*vec2(dx,v-bed),seed,room,run);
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
