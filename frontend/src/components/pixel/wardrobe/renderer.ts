import type { Layer, Look } from "./model";
type Palette = string[] | Record<string,string>;
// All layers use the same 48 × 56 drawing grid. The mirror line falls between columns 23 and 24.
const W=48,H=56;
export function surface(w=W,h=H){
  const c=document.createElement('canvas');
  c.width=w;c.height=h;return c;
}
const mix=(a:string,b:string,t:number)=>'#'+[1,3,5].map(i=>Math.round(parseInt(a.slice(i,i+2),16)*(1-t)+parseInt(b.slice(i,i+2),16)*t).toString(16).padStart(2,'0')).join('');
const tones=(base:string,ink='#261a3a',light='#fff9dc')=>[mix(ink,base,.19),mix(ink,base,.41),mix(ink,base,.66),mix(ink,base,.84),base,mix(base,light,.48),mix(base,light,.84)];
export function sprite(s:Look,only:Layer|'all'='all'){
  const c=surface(),ctx=c.getContext('2d')!;
  const skin=[mix('#51233b',s.skin,.25),mix('#993c52',s.skin,.38),mix('#c66a70',s.skin,.42),mix('#e99486',s.skin,.62),s.skin,mix(s.skin,'#fff4e2',.48),mix(s.skin,'#fff7ee',.85)];
  const hair=tones(s.hair,'#1f182f','#fffbfa'),coat=tones(s.coat),boots=tones(s.boot,'#28162a','#ffe6b4');
  const cloak=tones(s.cape),trim=tones(s.trim),acc=tones(s.charm),metal=tones(s.metal);
  hair[4]=mix(s.hair,'#ffeff4',.08);
  hair[5]=mix(s.hair,'#fffaff',.3);
  hair[6]=mix(s.hair,'#fffaff',.63);
  // Restrained cool reflections for straight hair, including when recolored.
  if(s.style===8){
    hair[4]=s.hair;
    hair[5]=mix(s.hair,'#bbc9ff',.13);
    hair[6]=mix(s.hair,'#dbe2ff',.24);
  }
  const cloth=['#6b5368','#8c7787','#afa2b2','#c9c3d1','#e7e3e7','#fff8eb','#fffef4'];
  const common: Record<string,string>={a:skin[0],b:skin[1],j:skin[2],s:skin[3],k:skin[4],l:skin[5],n:skin[6],
    x:'#453044',p:boots[0],q:boots[1],r:boots[2],t:boots[3],u:boots[4],v:boots[5],
    g:'#95552e',G:'#e7a34b',Y:'#ffe499',W:'#fffdf1',i:cloth[1],m:cloth[3],w:cloth[4],e:cloth[5],
    A:acc[1],B:acc[3],C:acc[4],D:acc[5],E:metal[1],F:metal[3],J:metal[4],K:metal[6],
    L:trim[1],M:trim[3],N:trim[4],O:trim[5]};
  function stamp(x:number,y:number,rows:string,pal:Palette,flip=false){
    rows.split('/').forEach((row,j)=>{
      for(let i=0;i<row.length;i++){
        const ch=row[i],color=Array.isArray(pal) ? pal[Number(ch)] ?? common[ch] : pal[ch] ?? common[ch];
        if(!color)continue;
        ctx.fillStyle=color;
        ctx.fillRect(flip?47-x-i:x+i,y+j,1,1);
      }
    });
  }
  // Right-align each half to keep short rows easy to read.
  function pair(y:number,rows:string,pal:Palette,side=0){
    rows.split('/').forEach((line,j)=>{
      const start=24-line.length;
      if(side!==2)stamp(start,y+j,line,pal);
      if(side!==1)stamp(start,y+j,line,pal,true);
    });
  }
  const both=(x:number,y:number,rows:string,pal:Palette)=>{stamp(x,y,rows,pal);stamp(x,y,rows,pal,true)};
  const show=(key:Layer)=>only==='all'||only===key;
  function body(){
    pair(24,'bjj/bjs/bsk/ibsk/imi',skin);
    pair(26,'bj...../bks..../blks..../blks..../bskj..../bkka...../blkb...../bskj....../blks....../bksb......./blks......../bkkj........./.bbb.........',skin);
    pair(39,'bjssb./bskkb./bslkb./bslkb./bslkb./bslkb./bskkb./bjska./bskka./bskkj./bskkj./abbba.',skin);
    // Base layer includes a sleeveless top and shorts.
    pair(26,'imjss/iwibjs/iweiii/iweeee/imeeee/iweeee/iweeem/iweeww/iweeee/imeeee/111111/imwwww/iweeee/iweeew/iweeim/iiiii.',cloth);
    pair(8,'bjjjb/bssssk/bkllkkk/bklnlkk/bkllkkkk/bskkkkkk/bskkkkkk/bskkkkkk/bskkkkkk/jbskkkkkk/bjslkkkkk/bjskkkkkk/bjskkkkkk/bsskkkkk/bskkkkk/bjskkk/bjjss/bbbb',skin);
    // Iris, lid and cheek pixels are independent from the hair.
    const blush=mix(skin[4],'#ef7891',.42);
    const eyeInk={
      d:mix('#301d33',s.eye,.17),a:mix('#452034',s.eye,.48),
      p:mix('#28162e',s.eye,.42),r:s.eye,h:mix(s.eye,'#ffb8bd',.44),
      f:mix(s.eye,'#fff6d7',.62),w:mix(skin[5],'#fff5ee',.69),
      t:mix(skin[4],s.eye,.24),b:blush,c:mix(blush,skin[4],.55),
      o:mix(skin[4],'#80394d',.48),q:mix(skin[4],'#a02c51',.69)
    };
    // Four pixels across, from the tip of the outer lash toward the nose.
    const eyeStyles=[
      ['aada/aWpt/wprw/.hh.','ttt'],
      ['ad../dWda/wprw/.rh.','oo.'],
      ['aada/aWpt/wprw/.hf.','tt.'],
      ['..../..../a..t/.dd.','.tt'],
      ['..../.aa./d..a/....','tt.'],
      ['..../adda/wprw/.hh.','ttt'],
      ['aada/aWpt/wprw/.hf.','ttt'],
      ['.da./aWpw/wprw/.ah.','.t.']
    ];
    const mood=s.face;
    for(let side=1;side<=2;side++){
      const [shape,brow]=eyeStyles[mood===2&&side===1?4:mood];
      pair(16,brow+'..',eyeInk,side);
      pair(17,shape.split('/').map(row=>row+'..').join('/'),eyeInk,side);
    }
    pair(21,mood===6?'boct..':'bbc...',eyeInk);
    stamp(23,22,['o.','oo','ob','t.','qq/bb','o.','oo','qo/ob'][mood],eyeInk);
  }
  function backHair(){
    switch(s.style){
      case 8:
        // Long panels behind the ears and sleeves, curving out above the wrists.
        pair(12,[
          '1322222222','1332222222','1332111111','1232111111',
          '1232111111','1232111111','1232111111','1232111111',
          '1232211111','1232211111','1232211111','1332211111',
          '1332211111','1332211111','1332211111','1332211111',
          '12332211111','12332211111','12332111111','12332111111',
          '12332111111','12322111111','123210......','13321.......',
          '1321.........','1321..........','121...........','01............'
        ].join('/'),hair);
        break;
      case 0: // high swept ponytail
        stamp(20,2,'....011110/...13555420/..1354444320/.13443222330/0123310012320/..010....13320/..........14330/..........134420/...........134320/............14320/............134320/.............14320/.............14320/.............143310/.............134420/..............14320/..............143310/..............134420/..............134320/..............1233310/..............01243210/...............12443210/...............12344320/................124420/.................1320/..................120/.................010',hair);
        stamp(23,6,'..gGYG/.gGYGGg/gYGgg',hair);break;
      case 1:pair(13,'1233333333/1233333333/1222333333/1222222222/1222222222/1222222222/1222222222/1222222222/1222222222/1222222222/1232222222/01222111../01110.....',hair);break;
      case 2:pair(15,'122222222/122222222/122222222/122222222/122222222/012222222/0122111./01101..',hair);break;
      case 3:case 5:
        pair(12,'1222222222/1322222222/1322222222/1322222222/1432222222/1432222222/1432222222/1432222222/1432222222/1432222222/1432222222/1432222222/1432222222/1432222222/1432222222/1433222222/13433222222/13432222222/14432222222/14323222222/14323222222/14323222222/12322122222/1221122222/120122221/0..0110',hair);break;
      case 4:
        both(7,10,'...00100/..1455420/.14544430/.14322320/13432..1/1432.../1432.../1432.../14332../134432./.14432./.14332./.143220/13432../14332../14332../134320./.143320/..13320/..1320./.120.../.0.....',hair);
        both(12,11,'gGY/gYG/.gg',hair);break;
      case 6:
        both(14,4,'.01110/1355540/1543442/1432332/1233321/.12221',hair);break;
    }
  }
  function frontHair(){
    if(s.style===7)return;
    if(s.style===8){
      // The center of the bangs just grazes the brows. Keep eye rows 17–20 clear.
      pair(5,[
        '1221','123332','1234344','13443444','145334444',
        '156443444','1344342356','1343243244','1332143123',
        '1232132122','1232122111','12321..011','1231......',
        '1.31......','1.31......','1.31......','1231......',
        '1231......','1231......','1231......','1231......',
        '1231......','132.......','132.......','131........',
        '131........','121........','12.........','11..........'
      ].join('/'),hair);
      stamp(26,11,'4..43/3..22',hair);
      if(show('face')){
        // The ears and brows are partly in shadow behind the side locks.
        both(15,18,'0/1/0',[mix(hair[1],skin[2],.26),mix(hair[1],skin[2],.5)]);
        both(19,16,'01',[mix(hair[1],skin[3],.34),mix(hair[1],skin[3],.52)]);
      }
      return;
    }
    pair(5,'12212/12344323/134444333/1344444443/1344554444/13456655443/14554554444/14444444443/14334343333',hair);
    stamp(16,9,'..4554.34/456654.44/5544.3445/44..3444',hair);
    // The fringe patterns share a cap and ear anchors.
    const left=[
      '14334443443/14334432434/14344321434/143421.1343/13421...132/1421.....12/131.......1/131...../132...../132...../.12...../.01.....',
      '14434443444/14434443444/14334443443/14323332332/14311.11.1./143......../143......../143......../143......../1432......./13432....../.1231....../..01.......',
      '02334344433/1433443443/134432343/01232132/.121..1./.12...../.1......',
      '14334444332/1434443321/144433210./144321..../14321...../1431....../143......./143......./1432....../1432....../1432....../1432....../1432....../1432....../1432....../13432...../.1342...../..121.....',
      '14344443444/14434443443/14334332332/143321.121./1431...01../132......../132......../132......../.132......./..12......./..01.......',
      '14334444443/14444444332/1434443321/14443321../143321..../1321....../132......./132......./1321....../.132....../..12....../...1......',
      '14334443344/14444321.43/144321...32/14321....12/1431......1/143......../143......../132......../132......../.12......../.01........'
    ];
    // Align the outer edge across narrower bangs.
    const fringe=(pattern:string,side:number)=>pair(13,pattern.split('/').map(row=>row.padEnd(11,'.')).join('/'),hair,side);
    fringe(left[s.style],1);
    fringe([left[4],left[1],left[0].split('/').slice(0,7).join('/'),left[3],left[4],left[6],left[6]][s.style],2);
    if(s.style===2){
      stamp(15,5,'.....10....01/..0..130..1410/..123443214321/.134444443332/01434444443332',hair);
      both(11,12,'...23/.0133/12343/.1234/..123',hair);
    }
    if(s.style===5)stamp(30,21,'..132/.1432/14432/14320/12432/.1421/14231/13421/.1421/14321/12431/.121/.gYG/.132/.120/.01',hair);
    if(s.style===6)both(13,8,'..gGY/.gYGg/.gg.',hair);
  }

  function outfit(){
    const v=s.outfit;
    if(!v)return;
    // Footwear and legwear
    pair(38,'pqrrqp/prrrqp/prrrp./prrrp./prrrp./puuup./prtrp./prtrp./prtrp./pqqqp./prutrp./puutrp./pppppp.',boots);
    pair(44,'gGGGg.',boots);
    const sleeve=[
      '', '1432.../15432.../14432.../15432..../14532..../13432...../14432...../gGYG....../prrt......',
      'iwwi.../iWeei.../iweem.../imemi.../gGYg..../pqrp...../prup...../prup....../pqrp......',
      '1432.../15432.../14332.../145432.../144332.../145432..../144432..../144332...../134432...../gYGGg....../.gg........',
      'purt.../pvuut.../puutr.../gGGg..../1232..../1342...../1332...../gYGg....../pqtp......',
      '1443.../15654.../15543.../14432..../iwwi..../ieem...../iwem...../imeem...../giimg.....',
      '1432.../14532.../14432.../14332..../13232..../13432...../13332...../gYGGg....../14432....../12321......',
      'ipuw.../iwwmi.../iwwmi.../14432..../13432..../gGGg...../prtp...../prup....../pqrp......'
    ];
    pair(26,sleeve[v],coat);
    const pieces=[
      '',
      '14..../145iw./154im1/1344i1/134431/135441/13444Y/134431/pqqqqg/prttrY/pqqqqg/134441/13444Y/134431/134431/1344431/1344432/1233332/.11111.',
      '.i..../iwi.w./ieeimm/1iemee/142imi/13412g/134443/134443/1ggggg/prrtqg/134343/1343443/1443443/14534443/14534443/gYGGYGGG/ieewweew/..imimm',
      '14..../145g../1345gi/14345g/143445/144453/143453/143453/1ggggg/12GGYG/134353/1344353/1344353/13444353/13444353/13444353/13444353/13444353/13444353/13444353/gGGGGGYG/.1222211',
      'pr.../puti../prrti1/134rtp/1344rt/13444r/134443/134443/pqqqqg/prtttY/123332/134432/1344332/1344332/1233321/.1111.',
      '1i.../14i.../154iee/154imm/14443Y/134443/143443/134443/iwwwww/ieeewg/134343/1443443/1453443/14534443/14534443/14534443/144343443/immimimmi/ieeweewee/.iimimi.',
      '14..../145i../1345i1/1443i1/144431/134431/134431/134431/1ggggY/1GYYGG/134431/134431/134431/1344431/1344431/1344431/1gGGGGg/1222221',
      'im..../iwe.../miwmm./iwemei/immemm/iwmewm/immmmm/iwwmww/pqqqqg/prurtY/123332/134343/134343/134343/1gGGGg/123221'
    ];
    pair(26,pieces[v],coat);
    if(v===1)pair(43,'1233331/1111111',coat);
    if([1,4,7].includes(v))stamp(17,34,'pggp/prup/pqtp/.pp.',boots);
    if(v===3||v===6)stamp(21,33,'....gG/.gGYG/..GG/...g/...G',coat);
    if(v===7)both(15,26,'..gGGg/.gYwemg/gwewmmg/immmmi/.gggg',coat);
    if(v===2||v===5)stamp(21,28,'5...5/34G43/.2Y2./.2.2.',coat);
  }
  function capeBack(){
    const v=s.mantle;
    if(!v)return;
    // Each row grows out from the spine. Fold positions shift with the flare.
    const ends=[0,43,36,47,45,44,41,48];
    for(let y=26;y<=ends[v];y++){
      const d=y-26,bottom=ends[v]-y;
      const w=8+Math.floor(d*(v===3?.27:v===2?.54:.43));
      for(let x=0;x<w;x++){
        const hem=v===4?Math.abs((x%6)-3):v===7?Math.floor(x/4):Math.floor((16-x)/7);
        if(bottom<hem||(v===5&&x<d*.42)||(v===4&&x>=15))continue;
        const edge=w-1-x;
        let shade=edge===0?'0':edge===1?'4':edge===2?'3':x<6?'1':(x+Math.floor(d*.24))%4===0?'1':'2';
        if(bottom===hem)shade='0';
        else if(bottom===hem+1||edge===1)shade='N';
        if(v===6&&bottom<3)shade=['i','m','e'][bottom];
        both(23-x,y,shade,cloak);
      }
    }
  }
  function capeFront(){
    const v=s.mantle;
    if(!v)return;
    pair(25,'1443.../154432../14544321./134443221/123221..../.1........',cloak);
    if(v===2||v===3||v===6){
      pair(26,'144432../14544321./134443222/1344321../14432...../13432...../14432...../1N32....../.1........',cloak);
      if(v===6)pair(31,'ieem....../iemem...../imeee...../.imi......',cloth);
    }
    if(v===4)pair(25,'14432../1544432./13454432./132443321/132.132.../12...1..../1.........',cloak);
    if(v===5||v===7)pair(27,'14543MLL./1343MN.../134MN..../14MN....../13MN....../14MN....../13MN...../13MN...../12MN...../.1MN.....',cloak);
    stamp(22,27,'.YG./GYGg/.Gg.',cloak);
  }
  function accessory(){
    switch(s.extra){
      case 1:
        stamp(25,27,'..012210/...134420/....1444321/.....12344421/.......1245431/........012331/...........01',acc);
        pair(24,'122111/1544332/1445443/1234441/.11211',acc);stamp(26,26,'FJ/KE',metal);break;
      case 2:
        stamp(19,26,'01......10/1432..2341/1443JK3441/1321FJ1231/01.2..2.10/..14..41../..12..21..',acc);break;
      case 3:
        both(17,16,'.EEEE./E....E/E....E/E....E/E....E/.EEEE.',metal);
        stamp(23,18,'BB',metal);break;
      case 4:
        stamp(17,6,'.....J..J/..J..K..K..J/..FJKJFFJKJF/..FJCJKKJCJF/..EFFFFFFFFE',metal);break;
      case 5:
        both(17,26,'E.../.J../..F./...J/...E',metal);
        stamp(22,30,'.FF./F54F/F32F/.FE.',acc);break;
      case 6:
        stamp(27,10,'..A..A./.A5AA4A/A54K344A/.A4J44A/.A3A32A/..A.AA./...J/...F',acc);break;
      case 7:
        both(11,7,'..F./.FKF/FKKF/FKKFF/EFKKF/.EFFF/..EEE',metal);
        both(14,12,'EJ../JCF./.FEE',metal);break;
    }
  }
  if(show('mantle'))capeBack();
  if(show('style'))backHair();
  if(show('face'))body();
  if(show('outfit'))outfit();
  if(show('mantle'))capeFront();
  if(show('style'))frontHair();
  if(show('extra'))accessory();
  return c;
}


export const scenes=['晴野','暮霞','星夜','素色','透明'];
// Paint the scenery on a finer pixel grid than the figure.
function landscape(index:number){
  const c=surface(144,168),g=c.getContext('2d')!;
  if(index===4)return c;
  if(index===3){g.fillStyle='#add2c5';g.fillRect(0,0,144,168);return c}
  let seed=953;
  function rnd(n:number){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return Math.floor(seed/4294967296*n)}
  const rect=(color:string,x:number,y:number,w=1,h=1)=>{g.fillStyle=color;g.fillRect(Math.floor(x),Math.floor(y),w,h)};
  const [sky,haze,cloud,lit,far,middle,near,tree,shade,lawn,grass,trail,bloom]=[
    ['#87c8ce','#fff3d4','#e4f5e5','#fffde8','#a3c5c1','#74aaa2','#538e83','#336f68','#245559','#9ab870','#669958','#efcf91','#ffed96'],
    ['#af90ad','#ffdc93','#ffbd99','#fff1bf','#d18b80','#af706e','#925667','#664356','#4b3949','#d69557','#ad694b','#ffdb91','#fff8ce'],
    ['#1e284f','#8398be','#5b69a1','#fff4cb','#586397','#414974','#353b64','#253052','#1b203d','#495787','#344266','#8d88aa','#9ffaea']
  ][index];
  for(let y=0;y<168;y++)rect(mix(sky,haze,Math.min(1,Math.floor(y/5)*5/107)),0,y,144);
  if(index===2)for(let i=0;i<90;i++){
    const x=rnd(144),y=rnd(85);rect(i%3?cloud:lit,x,y);
    if(i%14===0){rect(lit,x-1,y,3);rect(lit,x,y-1,1,3)}
  }
  const disk=(x:number,y:number,r:number,color:string)=>{
    for(let i=-r;i<=r;i++){const w=Math.round(Math.sqrt(r*r-i*i));rect(color,x-w,y+i,2*w+1)}
  };
  disk(110,29,15,mix(sky,lit,.44));disk(110,29,12,lit);
  for(const [x,y,w] of [[-9,33,56],[80,53,43],[118,41,35],[6,65,41],[63,21,18],[-6,14,18]]){
    const color=index===2?far:lit;
    for(let i=0;i<w;i+=4){
      const h=Math.round(3+Math.sin(i/w*Math.PI)*(w*.2+rnd(5))+rnd(3));
      rect(color,x+i,y-h,6,h);rect(cloud,x+i,y-Math.floor(.42*h),6,Math.floor(.42*h));
    }
    rect(color,x-4,y,w+10,2);rect(color,x+w-4,y+4,13);
  }
  for(const [x,y] of [[24,40],[33,36],[41,39]]){
    rect(near,x,y,2);rect(near,x+2,y+1,2);rect(near,x+4,y,2);
  }
  function pine(x:number,y:number,h:number,a:string,b:string){
    rect(b,x-1,y-h,2,h);
    for(let i=2;i<h-2;i++){
      const w=Math.max(1,Math.floor(i*.24)-Math.floor(((h-i)%6)/2));
      rect(b,x-w,y-h+i,2*w+1);rect(a,x-w,y-h+i,w+rnd(2));
    }
  }
  for(let x=0;x<144;x++){
    const y=99-Math.max(39-Math.abs(x-23)*.93,33-Math.abs(x-115)*.91,18-Math.abs(x-71)*.79)+rnd(3);
    rect(far,x,y,1,130);
    if(y<73)rect(cloud,x,y,1,2+rnd(5));
    const m=93+Math.sin(x*.073+3)*7+rnd(3);
    rect(middle,x,m,1,90);
    const n=106+Math.sin(x*.081-2)*7+rnd(3);
    rect(near,x,n,1,70);
    if(x%4===0)pine(x,n+3,rnd(12)+7,near,near);
  }
  for(const x of [8,137,32,22,127,116,5,16,139,144,-3]){
    const h=Math.floor(Math.abs(72-x)*.85)-rnd(17);
    pine(x,128,h,x%2?tree:near,x%2?shade:tree);
  }
  for(let x=0;x<144;x++){
    const y=132+Math.sin(x*.07+3)*3+rnd(3);
    rect(grass,x,y-3,1,58);rect(lawn,x,y,1,50);
  }
  for(let y=133;y<168;y++){
    const half=Math.floor((y-130)*1.38);
    rect(trail,70-half+rnd(4),y,2*half+rnd(5));
  }
  for(let i=0;i<440;i++){
    const x=rnd(144),y=135+rnd(33);
    if(Math.abs(72-x)<(y-129)*1.32){
      if(rnd(6)===1)rect(mix(lawn,trail,.5),x,y,3+rnd(5));continue;
    }
    rect(i%3?grass:mix(lawn,lit,.43),x,y,1+rnd(4),1+rnd(2));
    if(i%8===0){
      rect(grass,x,y-4,1,4);rect(i%16?bloom:lit,x-1,y-4,3);
      rect(bloom,x,y-5,1,3);rect(lit,x,y-4);
    }
  }
  for(let i=0;i<21;i++)rect(lit,rnd(144),rnd(46)+84,1,1);
  return c;
}
const lands: HTMLCanvasElement[]=[];
export function compose(s:Look,shadow=true){
  const c=surface(144,168),ctx=c.getContext('2d')!;
  ctx.imageSmoothingEnabled=false;
  ctx.drawImage(lands[s.bg] ??= landscape(s.bg),0,0);
  if(shadow&&s.bg!==4){
    ctx.fillStyle='#2b163843';
    ctx.fillRect(48,151,48,6);ctx.fillRect(55,149,34,2);ctx.fillRect(56,157,32,2);
  }
  ctx.drawImage(sprite(s),0,0,144,168);
  return c;
}
