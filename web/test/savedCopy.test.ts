import {beforeEach,describe,expect,it,vi} from 'vitest';

class Box{
  clear(){for(const k of Object.keys(this))delete (this as Record<string,unknown>)[k];}
  getItem(k:string){return (this as Record<string,unknown>)[k] as string??null;}
  setItem(k:string,v:string){(this as Record<string,unknown>)[k]=v;}
  removeItem(k:string){delete (this as Record<string,unknown>)[k];}
}
for(const name of ['getItem','setItem','removeItem','clear'] as const)Object.defineProperty(Box.prototype,name,{enumerable:false});
const tab=new Box(),device=new Box();
const A={user_id:'a',business_id:'shop'},B={user_id:'b',business_id:'shop'};

async function load(){
  vi.resetModules();vi.stubGlobal('sessionStorage',tab);vi.stubGlobal('localStorage',device);
  vi.stubGlobal('window',{sessionStorage:tab,localStorage:device,matchMedia:()=>({matches:false})});vi.stubGlobal('navigator',{userAgent:''});
  return import('../src/offlineCache');
}
beforeEach(()=>{tab.clear();device.clear();});

describe('the books kept for a refresh',()=>{
  it('stay with the open tab on the website',async()=>{
    const c=await load();c.cacheScope(A);c.remember('/workspace',{cash:1});c.keepSession(A as never);
    expect(c.recall('/workspace')?.data).toEqual({cash:1});
    expect(Object.keys(device)).toEqual([]);
    expect((await load()).savedSession()?.user_id).toBe('a');
  });
  it('never keep an answer that belonged to another account',async()=>{
    let c=await load();c.cacheScope(A,false);c.remember('/workspace',{cash:2});
    expect(c.recall('/workspace')).toBeNull();
    c.cacheScope(B);expect(c.recall('/workspace')).toBeNull();
    c.cacheScope(A);expect(c.recall('/workspace')).toBeNull();
    c=await load();c.cacheScope(A,false);c.remember('/workspace',{cash:3});c.cacheScope(A);
    expect(c.recall('/workspace')?.data).toEqual({cash:3});
  });
  it('are gone after signing out',async()=>{
    const c=await load();c.cacheScope(A);c.remember('/workspace',{cash:1});c.keepSession(A as never);c.forgetAll();
    expect(Object.keys(tab)).toEqual([]);expect(c.savedSession()).toBeNull();
  });
});
