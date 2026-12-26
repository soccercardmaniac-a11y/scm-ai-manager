function caiDat() {
  dongBo();
  const tasks = ScriptApp.getProjectTriggers().filter(t => t.getHandlerFunction() === 'dongBo');
  if (!tasks.length) ScriptApp.newTrigger('dongBo').timeBased().everyMinutes(5).create();
  tasks.slice(1).forEach(t => ScriptApp.deleteTrigger(t));
  console.log('Đã bật đồng bộ SCM mỗi 5 phút.');
}

function dongBo() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) throw Error('Đang có lượt đồng bộ khác.');
  try {
    const props = PropertiesService.getScriptProperties();
    const id = props.getProperty('SCM_SHEET');
    if (!id) throw Error('Thiếu mã bảng tính.');
    const ranges = ['A2:A','D2:H','K2:M'].map(r => "'GRADE RESULT'!" + r);
    const groups = Sheets.Spreadsheets.Values.batchGet(id, {ranges, valueRenderOption:'FORMATTED_VALUE'}).valueRanges.map(r => r.values || []);
    const read = (i) => groups.flatMap((g,j) => Array.from({length:[1,5,3][j]}, (_,k) => String((g[i] || [])[k] || '').trim()));
    const fields = ['ID SLAB','QUY ĐỔI','ĐIỂM','CENTER&SURFACE','EDGES','CORNERS','LOẠI INSERT','TÊN CẦU THỦ','TÊN DÒNG + NĂM'];
    const head = read(0);
    if (groups.length !== 3 || fields.some((v,k) => head[k].normalize('NFC').toUpperCase().replace(/\s+/g,' ') !== v)) throw Error('Cần kiểm tra lại tiêu đề GRADE RESULT.');
    const rows = [];
    for (let i=1; i<groups[0].length; ++i) {
      const v = read(i);
      if (!v[0]) continue;
      v.splice(6,0,'');
      rows.push([i+2,...v]);
    }
    if (!rows.length || rows.length>12000) throw Error('Cần kiểm tra số dòng.');
    let key = props.getProperty('SCM_KEY');
    if (!key) {
      const token = props.getProperty('SCM_PAIR');
      if (!/^[a-f0-9]{64}$/.test(token || '')) throw Error('Cần mã kết nối từ quản lý Grading.');
      key = gui_('pair', JSON.stringify({token}), {}).key;
      if (!/^[a-f0-9]{64}$/.test(key || '')) throw Error('Chưa thể kết nối.');
      props.setProperty('SCM_KEY', key);
      props.deleteProperty('SCM_PAIR');
    }
    const payload = JSON.stringify({ts:Math.floor(Date.now()/1000),rows});
    const mac = Utilities.computeHmacSha256Signature(payload,key,Utilities.Charset.UTF_8);
    const signature = mac.map(n => (n & 255).toString(16).padStart(2,'0')).join('');
    const res = gui_('sync', payload, {'X-SCM-Signature':signature});
    if (!res.ok) throw Error('SCM chưa nhận dữ liệu.');
    console.log('Tra cứu được %s mã, thêm %s, chờ duyệt %s, bỏ qua %s dòng.',res.count,res.added,res.pending,res.skipped);
  } finally { lock.releaseLock(); }
}

function gui_(path,payload,headers) {
  const url = 'https://scm-ai-manager.onrender.com/scm/grading/' + path;
  const ret = UrlFetchApp.fetch(url,{method:'post',contentType:'application/json; charset=utf-8',payload,headers,followRedirects:false,muteHttpExceptions:true});
  if (ret.getResponseCode() !== 200) throw Error('SCM ' + path + ' HTTP ' + ret.getResponseCode());
  return JSON.parse(ret.getContentText());
}
