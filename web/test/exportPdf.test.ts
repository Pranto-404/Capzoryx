import {expect,test} from 'vitest';
import {fitLines,needsDrawing} from '../src/exportPdf';
import {slug} from '../src/recordParser';

const measure=(text:string)=>Array.from(text).length;

test('Bangla text in the PDF is drawn, Latin text is typed',()=>{
  expect(needsDrawing('রহিম স্টোর')).toBe(true);
  expect(needsDrawing('Rahim স্টোর')).toBe(true);
  expect(needsDrawing('Dhaka Packaging')).toBe(false);
});
test('long notes are broken into lines and nothing is lost before the last line',()=>{
  const text='দোকান ভাড়া আর বিদ্যুৎ বিলের টাকা একসাথে দেওয়া হয়েছে';
  const lines=fitLines(text,20,measure,9);
  expect(lines.join(' ')).toBe(text);
  expect(lines.every(line=>measure(line)<=20)).toBe(true);
  const short=fitLines(text,20,measure,2);
  expect(short).toHaveLength(2);
  expect(short[1].endsWith('…')).toBe(true);
});
test('supplier names keep the letters of every language',()=>{
  expect(slug('Dhaka Packaging Ltd.')).toBe('dhaka-packaging-ltd');
  expect(slug('রহিম স্টোর')).toBe('রহিম-স্টোর');
  expect(slug('রহিম স্টোর')).not.toBe(slug('করিম ট্রেডার্স'));
  expect(slug('করিম ট্রেডার্স (মিরপুর)')).toBe('করিম-ট্রেডার্স-মিরপুর');
  expect(slug(' -- ')).toBe('');
  expect(Array.from(slug('শাহজালাল এন্টারপ্রাইজ '.repeat(5))).length).toBeLessThanOrEqual(60);
});
