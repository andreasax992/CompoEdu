const fs=require('fs');
const html=fs.readFileSync(process.argv[2]||'legacy/compoedu_v0_1.html','utf8');
const js=html.match(/<script>([\s\S]*)<\/script>/)[1];
// Cortamos antes del cableado DOM y extraemos solo la lógica pura
const start=js.indexOf('function scaleFor');
const end=js.indexOf('function renderScore');
const pure=js.slice(start,end)+js.slice(js.indexOf('function xmlEscape'),js.indexOf('function download'));
const base={level:'1.º de Grado Elemental',term:'x',language:'Castellano',voices:'Una voz',meter:'4/4',key:'Do mayor',tempo:'100',bars:'8',range:'Do4–Sol4',form:'Libre',rhythms:'',intervals:'',direction:'Ascendente y descendente',extra:'',lyrics:'',prompt:'t'};
let cur={...base,mode:'both'};
const sandbox=new Function('values','module',pure+';module.exports={scaleFor,makeComposition,musicXML,xmlEscape}');
const mod={};sandbox(()=>cur,mod);
const {makeComposition,musicXML}=mod.exports;

function run(over){cur={...base,mode:'both',...over};const c=makeComposition();return c}
const out={};

// 1. Tipo de nota y compases compuestos
for(const m of ['2/4','3/4','4/4','6/8','9/8','12/8','custom']){
  const c=run({meter:m});
  const x=musicXML(c);
  const bt=(x.match(/<beats>(\d+)<\/beats><beat-type>(\d+)/)||[]);
  const dur=[...x.matchAll(/<measure number="1">([\s\S]*?)<\/measure>/g)][0][1];
  const sum=[...dur.matchAll(/<duration>(\d+)<\/duration>/g)].reduce((a,b)=>a+ +b[1],0);
  // Con divisions=1, una negra=1. Capacidad real del compás en negras:
  const num=+bt[1],den=+bt[2];const cap=num*4/den;
  out['meter '+m]={xmlTime:`${bt[1]}/${bt[2]}`,notasPorCompas:c.beats,sumaDurXML:sum,capacidadRealEnNegras:cap,coincide:sum===cap};
}
// 2. Restricción rítmica ignorada
const r=run({rhythms:'solo blancas',extra:'no usar la nota Do'});
out.rhythmConstraint={duracionesUsadas:[...new Set(r.notes.map(n=>n.dur))],hayNotasDo:r.notes.some(n=>n.name==='C')};
// 3. Ámbito
const rg=run({range:'Do4–Sol4',key:'Do mayor'});
const midis=rg.notes.map(n=>n.midi);out.ambito={pedido:'Do4–Sol4 (60–67)',min:Math.min(...midis),max:Math.max(...midis)};
const rg2=run({range:'Do4–Sol4',key:'Sib mayor'});const m2=rg2.notes.map(n=>n.midi);out.ambitoSib={min:Math.min(...m2),max:Math.max(...m2)};
// 4. Tonalidad y nombres de nota
const fa=run({key:'Fa mayor'});out.faMayor={nombres:[...new Set(fa.notes.map(n=>n.name))].join(''),midi:[...new Set(fa.notes.map(n=>n.midi))].sort((a,b)=>a-b)};
const sib=run({key:'Sib mayor'});out.sibMayor={midi:[...new Set(sib.notes.map(n=>n.midi))].sort((a,b)=>a-b)};
// 5. Escala menor y alteración
const lm=run({key:'La menor'});out.laMenorMidi=[...new Set(lm.notes.map(n=>n.midi))].sort((a,b)=>a-b);
// 6. Ortografía enarmónica en XML (todo sostenidos, sin respetar tonalidad)
const xs=musicXML(sib);out.sibXmlAlteraciones=[...new Set([...xs.matchAll(/<step>(\w)<\/step>(<alter>(-?\d)<\/alter>)?/g)].map(m=>m[1]+(m[3]?(m[3]>0?'#':'b'):'')))];
// 7. Tonalidades 'Personalizada'
const pz=run({key:'Personalizada'});out.personalizada={fifths:(musicXML(pz).match(/<fifths>(-?\d+)/)||[])[1],midiBase:pz.notes[0].midi};
// 8. Compases >32
const b64=run({bars:'64'});out.bars64={pedidos:64,generados:b64.bars};
// 9. Dirección melódica / 'solo ascendente'
const asc=run({direction:'Solo ascendente'});out.ascendente=asc.notes.slice(0,16).map(n=>n.midi).join(',');
// 10. Letra: se separa por espacios, nunca se silabifica ni se asigna
const ly=run({lyrics:'El camino es largo\nlas notas bailan'});out.letra={palabras:ly.words.length,notasConLyricEnXML:/<lyric>/.test(musicXML(ly))};
// 11. Modo (music/lyrics) cambia algo?
const a=run({mode:'both'}),b=run({mode:'music'}),c2=run({mode:'lyrics'});
out.modos={iguales:JSON.stringify(a.notes)===JSON.stringify(b.notes)&&JSON.stringify(b.notes)===JSON.stringify(c2.notes)};
// 12. Primera y última nota, tempo escapado
out.finalYTonica={ultimaNota:a.notes.at(-1).midi,tonica:60};
// 13. XML bien formado
try{const {execSync}=require('child_process');fs.writeFileSync(require('os').tmpdir()+'/compoedu_audit.xml',musicXML(a));out.xmlBienFormado=execSync('python3 -c "import xml.dom.minidom,sys;xml.dom.minidom.parse(\'/tmp/compoedu_audit.xml\');print(\'ok\')"').toString().trim()}catch(e){out.xmlBienFormado='ERROR '+e.message}
console.log(JSON.stringify(out,null,1));
