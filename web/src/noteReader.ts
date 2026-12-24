import rules from './noteRules.json';

/** The browser's copy of api/app/note_reader.py. The word lists and patterns come from that file
 *  (scripts/build_note_rules.py), so a note reads the same offline and on the server. */
export type Read={type:'in'|'out'|'due'|'owed';amount:number;days:number|null;sure:boolean};
type Table=Record<string,number>;
type Item=string|{value:number;money:boolean};
const small=rules.small as Table,hundreds=rules.hundreds as Table,scales=rules.scales as Table,fractions=rules.fractions as Table,half=rules.half as Table;
const has=(table:Table,word:string)=>Object.prototype.hasOwnProperty.call(table,word);
const money=new Set(rules.money),days=new Set(rules.days),counts=new Set(rules.counts);
const digit=(word:string)=>word[0]>='0'&&word[0]<='9';
const round=(value:number)=>Math.round(value*100)/100;

/** "আঠার পঞ্চাশ টাকা": two numbers that cannot stand together, so part of the amount is missing. */
const unclear=(all:string[])=>all.some((a,i)=>{
  const b=all[i+1],after=all[i+2];
  return b!==undefined&&after!==undefined&&has(small,a)&&has(small,b)&&!(small[a]>=20&&small[a]%10===0&&small[b]<10)
    &&(money.has(after)||has(scales,after)||has(hundreds,after));
});

function numbers(tokens:string[]):Item[]{
  const out:Item[]=[];
  let i=0;
  while(i<tokens.length){
    const start=i;
    let total=0,current=0,fraction=0,more=0,scaled=false,digits=false,last='';
    while(i<tokens.length){
      const word=tokens[i],next=tokens[i+1];
      if(i>start&&next!==undefined&&days.has(next)&&(digit(word)||has(small,word)))break;
      if(word==='at'&&!(next!==undefined&&(has(scales,next)||money.has(next))))break;
      if(digit(word)){
        if(last==='digit'||last==='small')break;
        current+=Number(word.replaceAll(',',''));digits=true;last='digit';
      }else if(has(small,word)){
        if(last==='digit'||last==='small'&&!(current>=20&&current%10===0&&small[word]<10))break;
        current+=small[word];last='small';
      }else if(has(hundreds,word)){
        if(last==='digit'||last==='small')break;
        current+=hundreds[word]+more*100;more=0;scaled=true;last='hundred';
      }else if(has(fractions,word)&&(!last||last==='scale')){fraction=fractions[word];last='part';}
      else if(has(half,word)&&(!last||last==='scale')){more=half[word];last='part';}
      else if(has(scales,word)&&last&&last!=='scale'&&(last!=='hundred'||scales[word]>100)){
        const base=(fraction||current||(more?1:0))+more,scale=scales[word];
        if(scale===100)current=base*100;else{total+=base*scale;current=0;}
        fraction=0;more=0;scaled=true;last='scale';
      }else if(!(word==='and'&&last==='scale'&&next!==undefined&&(digit(next)||has(small,next))))break;
      i+=1;
    }
    if(i===start){out.push(tokens[i]);i+=1;continue;}
    const isMoney=i<tokens.length&&money.has(tokens[i])||digits&&start>0&&money.has(tokens[start-1]);
    if(!(digits||scaled||isMoney||start+1<i)&&!(i<tokens.length&&(days.has(tokens[i])||counts.has(tokens[i]))))out.push(...tokens.slice(start,i));
    else out.push({value:round(total+current),money:isMoney||scaled});
  }
  return out;
}

const words=new RegExp(rules.words,'g'),notAmounts=new RegExp(rules.not_amounts,'g');
const each=new RegExp(rules.each),totalOf=new RegExp(rules.total),fixed=new RegExp(rules.fixed),counted=new RegExp(rules.counted);
const patterns=(rules.rules as [string,string][]).map(([label,pattern])=>[label,new RegExp(pattern)] as const);

/** One payment and which way it went, or null when the note is not that clear. */
export function readNote(text:string):Read|null{
  if(text.length<4||text.length>300||text.includes('?'))return null;
  const plain=text.normalize('NFC').replace(/[০-৯]/g,c=>String(c.charCodeAt(0)-0x9e6)).toLowerCase()
    .replace(notAmounts,' ').replaceAll('৳',' taka ').replaceAll('/-',' taka ');
  const found:string[]=plain.match(words)||[];
  if(unclear(found))return null;
  const items=numbers(found),said:string[]=[];
  let amounts:{value:number;money:boolean}[]=[],things:number[]=[],wait:number|null=null;
  items.forEach((item,i)=>{
    const before=items[i-1],after=items[i+1];
    if(typeof item==='string'){
      const number=i>0&&typeof before!=='string'?before:null;
      if(days.has(item)&&number||counts.has(item)&&number&&!number.money)return;
      if(money.has(item)&&['er','এর','r'].includes(said[said.length-1])){said.push(item);return;}
      if(money.has(item)&&(number||i+1<items.length&&typeof after!=='string'))return;
      said.push(item);
    }else if(typeof after==='string'&&days.has(after)){wait=Math.trunc(item.value);said.push('^');}
    else if(typeof after==='string'&&counts.has(after)&&!item.money){things.push(item.value);said.push('@');}
    else{amounts.push(item);said.push('#');}
  });
  let line=` ${said.join(' ')} `;
  if(each.test(line)&&amounts.length){
    const total=totalOf.exec(line);
    if(total)amounts=[amounts[line.slice(0,total.index+total[0].length).split('#').length-2]];
    else{
      if(!things.length&&amounts.length===2&&!amounts[0].money){things=[amounts[0].value];amounts=amounts.slice(1);}
      if(things.length!==1||amounts.length!==1||!Number.isInteger(things[0]))return null;
      amounts=[{value:round(things[0]*amounts[0].value),money:true}];
    }
  }else if(amounts.length===2){
    const correction=fixed.exec(line);
    if(correction)line=line.slice(0,correction.index)+' # '+line.slice(correction.index+correction[0].length);
    else if(amounts[0].money||amounts[0].value>=100||amounts[1].value<100||!counted.test(line))return null;
    amounts=amounts.slice(1);
  }
  if(amounts.length!==1||amounts[0].value<=0)return null;
  for(const [label,pattern] of patterns){
    if(!pattern.test(line))continue;
    if(label==='skip')return null;
    if(label==='in_unless_to'&&(/ (?:ke|re|কে|রে) /.test(line)||/ (?!আজকে |কালকে |গতকালকে )\S+(?:কে|রে) /.test(line)))return null;
    const sure=label!=='in_unless_to'&&label!=='they_gave';
    return {type:(sure?label:'in') as Read['type'],amount:amounts[0].value,days:wait,sure};
  }
  return null;
}
