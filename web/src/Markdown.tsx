import type {ReactNode} from 'react';

/** The few marks a research answer uses: ## headings, lists and **bold**. Everything else stays plain text, so no HTML can come in. */
function inline(text:string):ReactNode[]{
  return text.split(/(\*\*[^*\n]+\*\*)/).map((part,i)=>/^\*\*[^*]+\*\*$/.test(part)?<strong key={i}>{part.slice(2,-2)}</strong>:part.replace(/\*\*/g,''));
}
const BULLET=/^\s*[-*•]\s+/,NUMBER=/^\s*[\d০-৯]{1,2}[.)]\s+/,HEADING=/^#{1,4}\s+/;

export function Markdown({text}:{text:string}){
  const blocks:ReactNode[]=[];
  let list:string[]=[],numbered=false,para:string[]=[];
  function flush(){
    if(list.length){const items=list.map((v,i)=><li key={i}>{inline(v)}</li>);blocks.push(numbered?<ol key={blocks.length}>{items}</ol>:<ul key={blocks.length}>{items}</ul>);list=[];}
    if(para.length){blocks.push(<p key={blocks.length}>{inline(para.join('\n'))}</p>);para=[];}
  }
  for(const line of text.split('\n')){
    const mark=NUMBER.test(line)?NUMBER:BULLET.test(line)?BULLET:null;
    if(mark){
      if(para.length||(list.length&&numbered!==(mark===NUMBER)))flush();
      numbered=mark===NUMBER;list.push(line.replace(mark,''));
    }else if(HEADING.test(line)){flush();blocks.push(<h4 key={blocks.length}>{inline(line.replace(HEADING,''))}</h4>);}
    else if(!line.trim())flush();
    else if(list.length&&/^\s{2,}/.test(line))list[list.length-1]+=' '+line.trim();
    else{if(list.length)flush();para.push(line);}
  }
  flush();
  return <div className="chat-text">{blocks}</div>;
}
