const {test}=require('node:test'),assert=require('node:assert/strict'),crypto=require('node:crypto'),fs=require('node:fs'),vm=require('node:vm');
function host(){
 const data=[
  [['ID SLAB'],['SCGR12'],[],['SCGR13']],
  [['QUY ĐỔI','ĐIỂM','CENTER&SURFACE','EDGES','CORNERS'],['NM-MT','8,5','9','8,5','8']],
  [['LOẠI INSERT','TÊN CẦU THỦ','TÊN DÒNG + NĂM'],['Retro','Test é','2026']]
 ];
 const key=crypto.randomBytes(32).toString('hex');
 const settings=new Map([['SCM_PAIR',crypto.randomBytes(32).toString('hex')],['SCM_SHEET','fixture']]);
 const jobs=[],calls=[],logs=[];
 let signed,ts;
 const run=vm.createContext({
  console:{log:(...args)=>logs.push(args.join(' '))},
  LockService:{getScriptLock:()=>({tryLock:()=>true,releaseLock:()=>{}})},
  ScriptApp:{getProjectTriggers:()=>jobs,newTrigger:n=>({timeBased:()=>({everyMinutes:i=>({create:()=>{assert.equal(i,5);jobs.push({getHandlerFunction:()=>n})}})})})},
  PropertiesService:{getScriptProperties:()=>({getProperty:k=>settings.get(k),setProperty:(k,v)=>settings.set(k,v),deleteProperty:k=>settings.delete(k)})},
  Sheets:{Spreadsheets:{Values:{batchGet:(id,opts)=>{
   assert.equal(id,'fixture');
   assert.equal(opts.ranges.join(','),"'GRADE RESULT'!A2:A,'GRADE RESULT'!D2:H,'GRADE RESULT'!K2:M");
   return {valueRanges:data.map(values=>({values}))}
  }}}},
  Utilities:{Charset:{UTF_8:'utf-8'},computeHmacSha256Signature:(msg,k)=>Array.from(crypto.createHmac('sha256',k).update(msg).digest(),b=>b>127?b-256:b)},
  UrlFetchApp:{fetch:(url,options)=>{
   const op=url.split('/').pop();calls.push(op);
   assert.equal(options.followRedirects,false);
   const body=JSON.parse(options.payload);
   if(op==='pair')assert.equal(body.token,settings.get('SCM_PAIR'));
   else{
    assert.equal(op,'sync');
    signed=body.rows;ts=body.ts;
    assert.equal(options.headers['X-SCM-Signature'],crypto.createHmac('sha256',key).update(options.payload).digest('hex'))
   }
   return {getResponseCode:()=>200,getContentText:()=>JSON.stringify(op==='pair'?{key}:{ok:true})}
  }}
 });
 vm.runInContext(fs.readFileSync(__dirname+'/../apps-script/SCM.gs','utf8'),run);
 return {run,data,settings,jobs,calls,getRows:()=>signed,getTime:()=>ts,logs}
}
test('Pairs once, signs UTF-8, reads approved columns only, preserves original row numbers, installs once',()=>{
 const {run,settings,jobs,calls,getRows,getTime,logs}=host();
 run.caiDat();run.caiDat();
 assert.equal(settings.has('SCM_PAIR'),false);
 assert.equal(jobs.length,1);
 assert.deepEqual(calls,['pair','sync','sync']);
 assert(Math.abs(Date.now()/1000-getTime())<4);
 assert.deepEqual(getRows(),[[3,'SCGR12','NM-MT','8,5','9','8,5','8','','Retro','Test é','2026'],[5,'SCGR13','','','','','','','','','']]);
 assert(!logs.join('').includes(settings.get('SCM_KEY')))
});
test('Refuses to send if source headers change',()=>{
 const {run,data,calls}=host();
 data[1][0][4]='PRIVATE';
 assert.throws(()=>run.caiDat(),/tiêu đề/);
 assert.equal(calls.length,0)
});
