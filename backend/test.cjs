const {test} = require('node:test');
const assert = require('node:assert/strict');
const {app,pool} = require('./dist/index.js');
test('API returns health, greeting, PostgreSQL rows and validates browser events', async t=>{
  const server=app.listen(0,'127.0.0.1');
  await new Promise((ok,fail)=>server.once('listening',ok).once('error',fail));
  t.after(async()=>{await new Promise(ok=>server.close(ok)); await pool.end()});
  const base='http://127.0.0.1:'+server.address().port+'/api/';
  const get=async path=>{const r=await fetch(base+path);assert.equal(r.status,200);return r.json()};
  assert.equal((await get('health')).status,'OK');
  assert.equal((await get('message')).text,'Hello from the backend!');
  assert.deepEqual((await get('data')).map(r=>r.id),[1,2,3]);
  for(const [event,status] of [['load_ok',204],['bad',400]]){
    const r=await fetch(base+'client-event',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({event})});assert.equal(r.status,status)
  }
});
