// Only in the extension's isolated world. No order data or network calls.
const scmDiscount = (() => {
  const clean = value => String(value || '').normalize('NFC').toLowerCase().replace(/\s+/g,' ').trim();
  const amount = /(?:[1-9]\d{0,2}(?:\.\d{3})+|[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d{0,2}(?: \d{3})+|[1-9]\d*|0)\s*(?:vnđ|vnd|₫|đ)/;
  const vnd = s => {
    const t = clean(s);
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
  return {clean, vnd, best, saving, unavailable};
})();
if (typeof module === 'object' && module.exports) module.exports = scmDiscount;
