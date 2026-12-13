import {afterEach,beforeEach,expect,test,vi} from 'vitest';

const calls:string[]=[];let ok=true;
beforeEach(()=>{
  const kept=new Map<string,string>();calls.length=0;ok=true;vi.resetModules();vi.useFakeTimers();
  vi.stubGlobal('localStorage',{getItem:(k:string)=>kept.get(k)??null,setItem:(k:string,v:string)=>kept.set(k,v),removeItem:(k:string)=>kept.delete(k)});
  vi.stubGlobal('navigator',{onLine:true});
  vi.doMock('../src/apiBase',()=>({apiFetch:async(path:string)=>{calls.push(path);return {ok,path} as unknown as Response;}}));
  vi.doMock('../src/Workspace',()=>({default:()=>null}));
});
afterEach(()=>{vi.useRealTimers();vi.unstubAllGlobals();});

test('a first visit asks for nothing early',async()=>{
  const {warmUp,takeEarly}=await import('../src/warm');
  warmUp();expect(calls).toEqual([]);expect(await takeEarly('/session')).toBeNull();
});
test('a returning person gets each early answer once',async()=>{
  const {warmUp,takeEarly,noteSignedIn}=await import('../src/warm');
  noteSignedIn(true);warmUp();
  expect(calls).toEqual(['/api/session','/api/payroll/me','/api/workspace']);
  expect(await takeEarly('/workspace')).not.toBeNull();expect(await takeEarly('/workspace')).toBeNull();
});
test('signing out drops answers meant for the person who left',async()=>{
  const {warmUp,takeEarly,noteSignedIn,wasSignedIn}=await import('../src/warm');
  noteSignedIn(true);warmUp();noteSignedIn(false);
  expect(wasSignedIn()).toBe(false);expect(await takeEarly('/workspace')).toBeNull();
});
test('another person signing in never gets the answers asked for before',async()=>{
  const {warmUp,takeEarly,noteSignedIn,dropEarly}=await import('../src/warm');
  noteSignedIn(true);warmUp();dropEarly();expect(await takeEarly('/workspace')).toBeNull();
});
test('a refused early answer is asked again in the normal way',async()=>{
  const {warmUp,takeEarly,noteSignedIn}=await import('../src/warm');
  ok=false;noteSignedIn(true);warmUp();expect(await takeEarly('/session')).toBeNull();
});
