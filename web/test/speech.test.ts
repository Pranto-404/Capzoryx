import {expect,it} from 'vitest';
import {renderToStaticMarkup} from 'react-dom/server';
import {createElement} from 'react';
import {forSpeech,pickVoice,sentences} from '../src/speech';
import {Markdown} from '../src/Markdown';

it('turns marks, commas and the taka sign into words a voice can say',()=>{
  expect(forSpeech('**Cash** is -৳2,02,000.00 on 4 Jan (12%).')).toBe('Cash is minus 202000 taka on 4 Jan (12 percent).');
  expect(forSpeech('আপনার কাছে ৳১,৫০,০০০ আছে')).toBe('আপনার কাছে ১৫০০০০ টাকা আছে');
  expect(sentences('## Plan\n- Call Karim.\n- Wait two days. Then pay.\n---')).toEqual(['Plan','Call Karim.','Wait two days.','Then pay.']);
});
it('uses an online voice only when it is allowed',()=>{
  const voices=[{lang:'en-US',name:'Microsoft David',localService:true},{lang:'en-US',name:'Microsoft Aria Online (Natural)',localService:false},{lang:'bn-IN',name:'Google বাংলা',localService:false},{lang:'bn-BD',name:'Microsoft Nabanita Online (Natural)',localService:false}];
  expect(pickVoice(voices,'hello',false)?.name).toBe('Microsoft David');
  expect(pickVoice(voices,'hello',true)?.name).toContain('Aria');
  expect(pickVoice(voices,'নগদ',false)).toBeNull();
  expect(pickVoice(voices,'নগদ',true)?.lang).toBe('bn-BD');
});
it('formats headings and lists and never lets HTML in',()=>{
  const html=renderToStaticMarkup(createElement(Markdown,{text:'Short **answer**.\n\n## Steps\n1. Call\n2. Wait\n- dot\n<img src=x onerror=alert(1)>'}));
  expect(html).toBe('<div class="chat-text"><p>Short <strong>answer</strong>.</p><h4>Steps</h4><ol><li>Call</li><li>Wait</li></ol><ul><li>dot</li></ul><p>&lt;img src=x onerror=alert(1)&gt;</p></div>');
});
