const test=require('node:test');
const assert=require('node:assert/strict');
const {fgcPosition,fgcLocal,fgcShift,fgcTime}=require('../fgc.js');
const stops=[['A',0,0],['B',600,660],['C',1800,1800]];
test('progress interpolates between actual stop times',()=>{
  assert.equal(fgcPosition(stops,300).progress,.25);
  assert.match(fgcPosition(stops,300).label,/Approaching B/);
  assert.equal(fgcPosition(stops,630).progress,.5);
  assert.match(fgcPosition(stops,630).label,/At B/);
  assert.equal(fgcPosition(stops,1230).progress,.75);
  assert.equal(fgcPosition(stops,1800).progress,1);
  assert.equal(fgcPosition(stops,-1).progress,0);
});
test('Madrid service dates and overnight GTFS times',()=>{
  assert.equal(fgcLocal(new Date('2026-12-06T23:15:00Z')).date,'2026-12-07');
  assert.equal(fgcLocal(new Date('2026-07-06T22:15:00Z')).date,'2026-07-07');
  assert.equal(fgcShift('2026-12-31',1),'2027-01-01');
  assert.equal(fgcTime(25*3600+5*60),'01:05');
});
