import {expect,it} from 'vitest';
import {RESERVE,planA,planWith,project,realistic} from '../src/world/journeyData';

it('shows that only the three steps together keep the sample shop above its limit',()=>{
  expect(project(planWith([false,false,false]))).toEqual(project(realistic));
  expect(project(planWith([true,true,true]))).toEqual(project(planA));
  for(let n=0;n<7;n++){
    const on=[1,2,4].map(b=>!!(n&b)),balances=project(planWith(on));
    expect([on,balances.some(v=>v<RESERVE)]).toEqual([on,!(on[1]&&on[2])]);
  }
  expect(Math.min(...project(planA))).toBe(118_000);
});
