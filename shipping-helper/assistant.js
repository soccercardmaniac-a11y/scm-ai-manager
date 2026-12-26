(() => {
  'use strict';
  const url = location.href;
  const match = /^https:\/\/scmgroup\.mysapo\.net\/admin\/orders\/([1-9]\d*)#scm-ship-spx(-direct)?$/.exec(url);
  if (!match || window !== window.top || document.querySelector('#scm-ship-helper')) return;
  const {clean, vnd, best, unavailable} = scmDiscount;
  const host = document.createElement('div');
  host.id = 'scm-ship-helper';
  const ui = host.attachShadow({mode:'closed'});
  // Static markup only. No page data is inserted into markup.
  ui.innerHTML = `
    <style>
    :host{all:initial;position:fixed;z-index:2147483646;left:12px;bottom:12px;max-width:calc(100vw - 24px);width:307px}
    aside{font:14px/1.45 system-ui,sans-serif;color:#152e4f;background:#fff;border:1px solid #b4c4d7;
          border-radius:15px;box-shadow:0 8px 42px #172e5230;padding:16px;max-height:80vh;overflow:auto}
    header, label{display:flex;align-items:center;gap:8px}header{justify-content:space-between}
    select,button,input{font:inherit;border-radius:8px;padding:6px 10px;border:1px solid #b4c4d7}
    button{background:white;cursor:pointer;color:#16345a}button:disabled{opacity:.6;cursor:default}
    select{display:block;background:#fff;color:#123459;width:100%;margin-top:5px}.channel{display:block}
    input[type=number]{min-width:0;width:97px}input[type=checkbox]{margin:0;flex:none}
    label{margin:11px 0}#prepare{display:block;background:#075acb;color:white;width:100%;font-weight:600;border:none;padding:9px}
    p{margin:9px 0}#hint{background:#eaf5ff;color:#154578;padding:10px;border-radius:9px}
    small{font-size:12px;color:#47617d}
    </style>
    <aside><header><b>SCM · Chuẩn bị SPX</b><button type="button" id="hide" aria-label="Thu gọn">−</button></header>
    <div id="body">
    <label class="channel">Kênh vận chuyển
    <select id="channel"><option value="sapo">SPX qua Sapo Express</option><option value="direct">SPX trực tiếp</option></select></label>
    <label>Khối lượng cả bì <input type="number" id="grams" min="1" step="1" placeholder="VD 250" required> g</label>
    <label><input type="checkbox" id="checked"> Đơn đã thanh toán đủ. Đã kiểm tra hàng, người nhận, số điện thoại và địa chỉ. Điền COD 0đ nếu ô trống.</label>
    <button type="button" id="prepare">Chuẩn bị phiếu và tìm mã</button>
    <p id="hint" role="status">Chỉ hỗ trợ điền nháp. Kiểm tra COD bằng 0đ và cước sau giảm trước khi tự gửi.</p>
    <small>Hãy kiểm tra cả kích thước, kho lấy hàng và dịch vụ. Tiện ích không tự tạo vận đơn.</small>
    </div></aside>`;
  document.body.append(host);
  const $ = sel => ui.querySelector(sel);
  const run = $('#prepare');
  const say = value => { $('#hint').textContent = value; };
  const channel = $('#channel');
  channel.value = match[2] ? 'direct' : 'sapo';
  channel.onchange = () => {
    $('#checked').checked = false;
    say('Đã đổi kênh hỗ trợ. Đối chiếu lại kênh trên Sapo và kiểm tra phiếu trước khi tiếp tục.');
  };
  const active = () => location.href === url && host.isConnected;
  function stop() {
    host.remove();
    clearInterval(timer);
    window.removeEventListener('popstate',stop);
    window.removeEventListener('hashchange',stop);
  }
  const timer = setInterval(() => {if (!active()) stop();},500);
  window.addEventListener('popstate',stop);
  window.addEventListener('hashchange',stop);
  $('#hide').onclick = () => {
    const hidden = $('#body').hidden = !$('#body').hidden;
    $('#hide').textContent = hidden ? '+' : '−';
    $('#hide').setAttribute('aria-label',hidden ? 'Mở trợ lý' : 'Thu gọn');
  };
  const txt = el => clean(el?.innerText || el?.getAttribute('aria-label'));
  const visible = el => el?.isConnected && el.getClientRects().length > 0 &&
    getComputedStyle(el).visibility === 'visible' && !el.closest('[hidden],[aria-hidden=true],[inert]');
  const enabled = el => visible(el) && !el.matches(':disabled') &&
    !el.closest('[aria-disabled=true],fieldset[disabled],a[href],[role=link],summary') &&
    !el.hasAttribute('formaction') && !el.hasAttribute('formmethod');
  const list = (scope,sel) => [...scope.querySelectorAll(sel)].filter(visible);
  const one = arr => arr.length===1 ? arr[0] : null;
  const exact = (scope,re,sel='h1,h2,h3,h4,h5,h6,[role=heading],span,p,strong,div,label') =>
    list(scope,sel).filter(el => re.test(txt(el)) && ![...el.children].some(c => re.test(txt(c))));
  function draft() {
    const heading = one(exact(document,/^đẩy qua đối tác vận chuyển$/));
    for (let el=heading?.parentElement; el && el!==document.body; el=el.parentElement) {
      if (el.matches('main,#root,#app')) break;
      const text = txt(el);
      if (text.includes('vận chuyển tích hợp') && text.includes('khối lượng') &&
          text.includes('tiền thu hộ cod') && !text.includes('yêu cầu đóng gói')) return el;
    }
    return null;
  }
  const localButton = (scope,re) => one(list(scope,'button[type=button]').filter(el => enabled(el) && re.test(txt(el))));
  const clickSafe = el => {
    if (!active() || !enabled(el) || !el.matches('button[type=button],input[type=radio],[role=radio]') ||
        el.closest('button:not([type=button]),[type=submit]') || el.querySelector('button,input,a[href]')) return false;
    el.click();
    return true;
  };
  async function waitFor(fn, ms=3500) {
    const end = Date.now()+ms;
    do {
      if (!active()) return null;
      const value = fn();
      if (value) return value;
      await new Promise(resolve=>setTimeout(resolve,100));
    } while(Date.now()<end);
    return null;
  }
  function input(scope, pattern) {
    const fields = list(scope,'input:not([type]),input[type=text],input[type=number],input[type=tel]');
    const matches = fields.filter(f => {
      const labels = [f.getAttribute('aria-label'), ...Array.from(f.labels||[]).map(txt)];
      for (const id of (f.getAttribute('aria-labelledby')||'').split(/\s+/)) {
        const tag = id && document.getElementById(id);
        if(tag && scope.contains(tag)) labels.push(txt(tag));
      }
      for(let n=f.parentElement, i=0; i<4 && n && n!==scope; i++,n=n.parentElement) {
        if (list(n,'input').length!==1) break;
        labels.push(txt(n));
      }
      return labels.map(clean).some(label => pattern.test(label));
    });
    return one(matches);
  }
  const weightField = scope => input(scope,/^khối lượng(?: gói hàng)?[ *:()\[\]]*(?:kg|g|gram|gam)?[ *:()\[\]]*$/);
  const codField = scope => input(scope,/^tiền thu hộ cod[ *:()\[\]]*(?:vnd|vnđ|đ|₫)?[ *:()\[\]]*$/);
  function checkCod(scope) {
    const f = codField(scope);
    return !!f && f.validity.valid && /^0\s*(?:vnd|vnđ|đ|₫)?$/.test(clean(f.value));
  }
  function unit(f, scope) {
    const descriptions=[f.getAttribute('aria-label'),...Array.from(f.labels||[]).map(txt)];
    for(let n=f.parentElement, i=0; i<4 && n && n!==scope; i++,n=n.parentElement) {
      if(list(n,'input').length!==1) break;
      descriptions.push(txt(n));
    }
    const units = new Set(descriptions.flatMap(t=>[...clean(t).matchAll(/\b(kg|g|gram|gam)\b/g)].map(m=>m[1]==='kg'?1000:1)));
    return one([...units]);
  }
  const checked = el => el?.checked || el?.getAttribute('aria-checked')==='true';
  const radios='input[type=radio],[role=radio]';
  const spxLabel=/\bspx express\b/;
  const sapoLabel=/\bsapo express\b/;
  const directLabel=/(?:\bspx express\b[\s()·\-–:]*|^)(?:kết nối )?(?:trực tiếp|direct)(?:$|[\s()·\-–:])|(?:^|\s)(?:kết nối )?trực tiếp (?:với |qua )?spx express\b/;
  const invalidLabel=/tự liên hệ|không (?:qua|phải|kết nối|hỗ trợ|khả dụng)|chưa kết nối|đã ngắt|mã giảm giá|mã ưu đãi|voucher/;
  function carrier(scope,el) {
    const labels=[el.closest('label'),...Array.from(el.labels||[]),el.matches('[role=radio]')?el:null,
      ...String(el.getAttribute('aria-labelledby')||'').split(/\s+/).map(id=>id && document.getElementById(id))];
    const parts=[...new Set(labels.filter(n=>n && scope.contains(n) && visible(n)).map(txt))];
    parts.push(clean(el.getAttribute('aria-label')));
    if(!parts.some(t=>spxLabel.test(t)))return null;
    // A bare SPX radio is ambiguous. Accept a channel only on its own
    // label or an unambiguous local service grouping, never the whole form.
    for(let n=el.parentElement;n && n!==scope && scope.contains(n);n=n.parentElement){
      if(n.matches('form,dialog,[role=dialog]') || /tiền thu hộ cod|khối lượng/.test(txt(n)))break;
      if(list(n,radios).length===1 && !n.querySelector('button,input:not([type=radio])'))parts.push(txt(n));
      const heading=one(list(n,':scope > legend,:scope > h3,:scope > h4,:scope > h5,:scope > [role=heading]'));
      if(heading && n.matches('fieldset,section,[role=group],[role=radiogroup]'))parts.push(txt(heading));
    }
    const sapo=parts.some(t=>sapoLabel.test(t)),direct=parts.some(t=>directLabel.test(t));
    if(parts.some(t=>invalidLabel.test(t)) || sapo===direct)return 'unclear';
    return direct?'direct':'sapo';
  }
  function spx(scope,mode) {
    const choices=list(scope,radios).map(el=>({el,kind:carrier(scope,el)})).filter(c=>c.kind);
    if(choices.some(c=>checked(c.el) && c.kind!==mode))return null;
    const choice=one(choices.filter(c=>c.kind===mode));
    return choice && enabled(choice.el)?choice.el:null;
  }
  function confirmed(grams,mode) {
    const scope = draft();
    if(!active() || channel.value!==mode || !scope || !checkCod(scope) || !checked(spx(scope,mode))) return null;
    const f = weightField(scope), scale = f && unit(f,scope);
    if (!scale || Number(f.value)!==grams/scale) return null;
    return scope;
  }
  function voucherArea(scope) {
    const controls=localButton(scope,/^(chọn|xem) (mã giảm giá|mã ưu đãi|voucher)( vận chuyển)?$/);
    const id=controls?.getAttribute('aria-controls');
    const panel=id && document.getElementById(id);
    if (panel && visible(panel) && panel.matches('[role=dialog],[role=listbox],dialog') &&
        /mã giảm giá|voucher|mã ưu đãi/.test(txt(panel)) && !panel.contains(scope)) return panel;
    return one(list(scope,'fieldset,[role=group],[role=dialog],dialog,[role=radiogroup],[role=listbox],section')
      .filter(el=>/mã giảm giá|voucher|mã ưu đãi/.test(txt(el)) && !txt(el).includes('tiền thu hộ cod') &&
      el.querySelector('[role=radio],input[type=radio],button[type=button]') && /giảm |tiết kiệm /.test(txt(el))));
  }
  function findDiscount(scope, area, mode) {
    if(!scope || (mode==='direct'?sapoLabel:directLabel).test(txt(area)))return null;
    const baseLabel=/^(?:phí vận chuyển|cước vận chuyển) (?:gốc|trước giảm(?: giá)?|trước ưu đãi)\s*:?\s*\d/;
    const bases=exact(scope,baseLabel,'div,span,p,li,tr').filter(n=>!area.contains(n)).map(txt)
      .map(t=>vnd(t.slice(t.search(/\d/))));
    const base=one(bases);
    if(bases.length && !base)return null;
    if (area.matches('[aria-busy=true]') || area.querySelector('[aria-busy=true]') ||
        /đang tải|xem (thêm|tất cả)|tải thêm/.test(txt(area))) return null;
    const items=list(area,'input[type=radio],[role=radio],button[type=button]').filter(el=>
      !el.matches('button') || /^(chọn|áp dụng)$/.test(txt(el)));
    const rows=[];
    for(const control of items) {
      let box = control.closest('label,li,[role=radio],[role=option],article') || control.parentElement;
      if(!area.contains(box) || box===area || !/giảm |tiết kiệm /.test(txt(box))) {
        if(!control.matches('button') || !/^áp dụng$/.test(txt(control)) || box!==area) return null;
        continue;
      }
      const text=txt(box);
      if (checked(control) || /đã (chọn|áp dụng)/.test(text)) return null;
      const eligible = /đủ điều kiện|có thể (áp dụng|sử dụng)|khả dụng|hợp lệ/.test(text) && !unavailable(text);
      rows.push({text,control,eligible,disabled:!enabled(control)});
    }
    if (!rows.length || list(area,'a[href],[role=option],li,article,label').some(box=>
      /(?:giảm|tiết kiệm) (?:ngay )?\d/.test(txt(box)) && !rows.some(r=>box.contains(r.control)))) return null;
    const win=best(rows,base);
    return win && {...win,base};
  }
  async function prepare(grams,mode) {
    let scope = draft();
    if (!scope) {
      const opener = localButton(document,/^đẩy vận chuyển$/);
      if (!opener || !exact(document,/^yêu cầu đóng gói$/,'button,span,a,div').length ||
          exact(document,/^đẩy qua đối tác vận chuyển$/).length || !clickSafe(opener)) {
        return say('Mở bản nháp Đẩy vận chuyển trong đơn chưa giao, sau đó thử lại.');
      }
      scope = await waitFor(draft);
    }
    const cod = scope && codField(scope), weight = scope && weightField(scope);
    // An empty editable COD in a prepaid draft may be filled only after explicit staff opt-in.
    // Do not override placeholder amounts, invalid numeric input, an old default or a controlled rerender.
    if (cod && active() && enabled(cod) && !cod.readOnly && !cod.validity.badInput &&
        !cod.matches('[aria-readonly=true],[aria-invalid=true]') && cod.value === '' &&
        !/[1-9]/.test(cod.placeholder) && (!cod.defaultValue || cod.defaultValue === '0') &&
        !(Number(cod.min)>0) && $('#checked').checked && weight && weight !== cod) {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
      setter.call(cod,'0');
      cod.dispatchEvent(new Event('input',{bubbles:true}));
      if (active() && scope.contains(cod) && checkCod(scope)) cod.dispatchEvent(new Event('change',{bubbles:true}));
      await new Promise(resolve=>setTimeout(resolve,180));
      scope = active() && draft();
    }
    if (!scope || !checkCod(scope)) return say('Chưa xác nhận được COD bằng 0đ. Kiểm tra phiếu và COD trước khi tiếp tục.');
    const field=weightField(scope), scale=field && unit(field,scope);
    if (!scale || field===codField(scope) || !enabled(field) || field.readOnly || !active() || (scale===1000 && field.type!=='number' && grams%1000))
      return say('Không xác định được ô khối lượng và đơn vị. Điền tay và kiểm tra lại toàn bộ phiếu.');
    if (Number(field.value)!==grams/scale) {
      const setter=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
      setter.call(field,String(grams/scale));
      field.dispatchEvent(new Event('input',{bubbles:true}));
      if (active() && scope.contains(field)) field.dispatchEvent(new Event('change',{bubbles:true}));
    }
    const radio=await waitFor(()=> {
      const d=draft(), f=d && weightField(d), s=f && unit(f,d);
      return s && Number(f.value)===grams/s && f.validity.valid && checkCod(d) && channel.value===mode && spx(d,mode);
    });
    if (!radio || (!checked(radio) && !clickSafe(radio)) || !await waitFor(()=>confirmed(grams,mode))) {
      return say('Chưa xác nhận được '+(mode==='direct'?'SPX trực tiếp':'SPX qua Sapo Express')+'. Kiểm tra cân nặng, COD và kênh trên Sapo. Chưa áp mã.');
    }
    // Let any repricing triggered by the input settle. Never accept a stale control.
    await new Promise(resolve=>setTimeout(resolve,650));
    scope=confirmed(grams,mode);
    if (!scope) return say('Thông tin phiếu đã đổi. Vui lòng kiểm tra lại trước khi chọn mã.');
    if (!voucherArea(scope)) {
      const openCodes=localButton(scope,/^(chọn|xem) (mã giảm giá|mã ưu đãi|voucher)( vận chuyển)?$/);
      if (openCodes && openCodes.getAttribute('aria-expanded')!=='true') clickSafe(openCodes);
    }
    const getArea=()=>{const d=confirmed(grams,mode);return d && voucherArea(d);};
    const area=await waitFor(getArea,1600);
    const winner=area && findDiscount(confirmed(grams,mode),area,mode);
    if (!winner) return say('Kiểm tra mã giảm giá tại Sapo. Chưa thể so sánh chắc chắn các mã khả dụng, hoặc phiếu đã có mã.');
    await new Promise(resolve=>setTimeout(resolve,350));
    const next=getArea()===area && findDiscount(confirmed(grams,mode),area,mode);
    if (!next || winner.base!==next.base || winner.value!==next.value || winner.row.control!==next.row.control ||
       winner.row.text!==next.row.text || !clickSafe(next.row.control))
      return say('Danh sách mã đã thay đổi hoặc không rõ nút chọn. Hãy kiểm tra trên Sapo.');
    const control=winner.row.control;
    if (!control.matches('button') && checked(control) && getArea()===area &&
        area.matches('dialog,[role=dialog]') && !area.querySelector('input[type=text],input[type=number]')) {
      const apply=localButton(area,/^áp dụng$/);
      if(apply && !apply.closest('li,article,label,[role=option]') && enabled(control)) clickSafe(apply);
    }
    if(!confirmed(grams,mode))return say('Phiếu đã thay đổi. Kiểm tra kênh, mã và cước trên Sapo.');
    const net=winner.base===null?'':' Cước dự kiến sau giảm '+(winner.base-winner.value).toLocaleString('vi-VN')+'đ (chưa tính phụ phí).';
    say('Đã chọn mã dự kiến giảm '+winner.value.toLocaleString('vi-VN')+'đ.'+net+' Kiểm tra mã đã áp dụng, tổng cước và COD 0đ trên Sapo trước khi tự gửi.');
  }
  run.addEventListener('click',async e=>{
    if(!e.isTrusted || !active() || run.disabled) return;
    const grams=$('#grams').valueAsNumber;
    if(!Number.isSafeInteger(grams) || grams<=0 || !$('#checked').checked)
      return say('Nhập số gam cả kiện, xác nhận đã thanh toán đủ và kiểm tra người nhận.');
    const mode=channel.value;
    if(!['direct','sapo'].includes(mode))return;
    run.disabled=channel.disabled=true;
    $('#grams').disabled=$('#checked').disabled=true;
    say('Đang kiểm tra bản nháp. Không thao tác trên phiếu trong lúc này.');
    try { await prepare(grams,mode); }
    catch { say('Không đọc được phiếu. Vui lòng kiểm tra trực tiếp trên Sapo.'); }
    finally { run.disabled=channel.disabled=$('#grams').disabled=$('#checked').disabled=false; }
  });
})();
