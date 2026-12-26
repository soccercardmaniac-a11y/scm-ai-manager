// Only in the extension's isolated world. No order data or network calls.
const scmDiscount = (() => {
  const clean = value => String(value || '').normalize('NFC').toLowerCase().replace(/\s+/g,' ').trim();
  const amount = /(?:[1-9]\d{0,2}(?:\.\d{3})+|[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d{0,2}(?: \d{3})+|[1-9]\d*|0)\s*(?:vnđ|vnd|₫|đ)/;
  const vnd = s => {
    const t = clean(s).replace(/^₫\s*([\d., ]+)$/,'$1₫');
    if (!new RegExp('^'+amount.source+'$').test(t)) return null;
    const value = Number(t.replace(/\D/g,''));
    return Number.isSafeInteger(value) ? value : null;
  };
  const rate = /^([1-9]\d?|100)\s*%$/;
  const reduction = new RegExp('(?:^| )(?:giảm|tiết kiệm) (?:ngay )?(?:(?:phí vận chuyển|phí ship|cước) )?('
    +amount.source+'|(?:[1-9]\\d?|100)\\s*%)(?=$|[ ,;·])','g');
  const maximum = new RegExp('(?:^| )tối đa ('+amount.source+')(?=$|[ ,;·])','g');
  const unavailable = s => /không (?:còn |thể |được )?(?:đủ|áp dụng|khả dụng|sử dụng|hợp lệ|dùng)|chưa (?:đủ|đến|khả dụng|áp dụng|có hiệu lực)|hết (?:hạn|lượt|mã)|tạm dừng|đã dùng|vô hiệu/.test(clean(s));
  function saving(text, base) {
    const t = clean(text);
    if (unavailable(t) || /giảm (?:đến|từ|tối đa)|hoàn tiền|tối thiểu giảm|lên đến|[+\/]|[–-]\s*\d+\s*%|mỗi \d| hoặc |\bmax\b/.test(t)) return null;
    const discounts = [...t.matchAll(reduction)], caps = [...t.matchAll(maximum)];
    if (discounts.length !== 1 || caps.length > 1 || (t.includes('tối đa') && !caps.length)) return null;
    const d = discounts[0][1], pct = rate.exec(d), hasBase = Number.isSafeInteger(base) && base > 0;
    if ((t.match(/%/g) || []).length !== Number(!!pct)) return null;
    if (pct && !hasBase) return null;
    const raw = pct ? base * Number(pct[1]) / 100 : vnd(d);
    const cap = caps.length ? vnd(caps[0][1]) : Infinity;
    if (caps.length && (caps[0].index < discounts[0].index || !pct || !cap)) return null;
    const value = Math.min(raw,cap,hasBase ? base : Infinity);
    return value > 0 && Number.isSafeInteger(value) ? value : null;
  }
  // An unknown eligible alternative could be better. Don't silently claim the maximum.
  function best(rows, base) {
    let winner = null;
    for (const row of rows) {
      if (row.disabled || unavailable(row.text)) continue;
      const value = saving(row.text, base);
      if (!row.eligible || value === null) return null;
      if (!winner || value > winner.value) winner = {row, value};
    }
    return winner;
  }
  // Only compare local SPX pickup offers. A quoted shipping price is not the
  // order value, so never use it to resolve a goods-value condition.
  const dropoff = /gửi (?:hàng )?(?:(?:tại|ở|đến|tới|qua) )?(?:điểm|bưu cục|bưu điện|cửa hàng)|(?:điểm dịch vụ|bưu cục|drop[ -]?off)/;
  const cash = '(?:'+amount.source+'|₫\\s*[\\d., ]+?)';
  const rule = new RegExp('^(giảm(?: ngay)?(?: (?:phí vận chuyển|phí ship|cước))?|tiết kiệm|đồng giá)\\s+((?:[1-9]\\d?|100)\\s*%|'+cash+')(?=$|[ ,;·()])');
  const minRule = new RegExp('^(?:(?:cho |áp dụng (?:cho )?)?(?:(?:đơn(?: hàng)?|cước(?: vận chuyển)?|phí (?:ship|vận chuyển)) )?(?:từ|tối thiểu))\\s*:?\\s*('+cash+')(?=$|[ ,;·()])');
  const capRule = new RegExp('^(?:giảm )?tối đa\\s*:?\\s*('+cash+')(?=$|[ ,;·()])');
  function pickupSaving(description,base){
    const label=clean(description).replace(/[–—]/g,'-');
    if(unavailable(label)||dropoff.test(label))return 0;
    const benefit=label.match(rule);
    if(!benefit)return null;
    const flat=benefit[1]==='đồng giá', pct=rate.exec(benefit[2]);
    if(flat&&pct)return null;
    const value=pct?base*Number(pct[1])/100:vnd(benefit[2]);
    if(!value||!Number.isSafeInteger(value))return null;
    let rest=label.slice(benefit[0].length),min=null,cap=null;
    while(rest){
      rest=rest.replace(/^[ ,;·()]+|^ - /,'').replace(/^- /,'');
      if(!rest||/^(?:gói [a-z0-9_-]+|khả dụng|đủ điều kiện)$/.test(rest))break;
      const minimum=rest.match(minRule),maximum=rest.match(capRule);
      if(minimum&&min===null){
        min=vnd(minimum[1]);if(min===null)return null;
        rest=rest.slice(minimum[0].length);
      }else if(maximum&&cap===null&&pct){
        cap=vnd(maximum[1]);if(!cap)return null;
        rest=rest.slice(maximum[0].length);
      }else return null;
    }
    if(min!==null&&base<min)return 0;
    return flat?Math.max(0,base-value):Math.min(value,cap??base,base);
  }
  function pickupOffers(rows,base){
    if(!Number.isSafeInteger(base)||base<=0||base>50000000||!Array.isArray(rows)||rows.length>250)return null;
    const seen=new Set(),out=[];
    for(const [index,row] of rows.entries()){
      if(row.disabled||unavailable(row.text))continue;
      // SPX campaign codes may contain a space and a trailing percentage.
      // Keep case and spaces. Only a spaced dash separates the description.
      const parts=String(row.text||'').trim().match(/^([\p{L}\p{N}._%: -]{1,90}?) +[-–—] +(.+)$/u);
      if(!parts||seen.has(clean(parts[1])))return null;
      const code=parts[1],discount=pickupSaving(parts[2],base);
      seen.add(clean(code));
      if(discount===null)return null;
      if(discount>0)out.push({index,code,discount,total:base-discount});
    }
    return out.sort((a,b)=>a.total-b.total||a.index-b.index);
  }
  return {clean, vnd, best, saving, unavailable, pickupOffers};
})();
if (typeof module === 'object' && module.exports) module.exports = scmDiscount;
