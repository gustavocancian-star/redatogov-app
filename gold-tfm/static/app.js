/* Gold TFM - interface. Conversa com app.py via /api/data, /api/news, /api/alerts, /api/backtest e /api/calendar. */
(function () {
  'use strict';

  var LWC = window.LightweightCharts;
  var $ = function (id) { return document.getElementById(id); };

  // ---------------------------------------------------------------- estado
  var LS_KEY = 'goldtfm.settings.v1';
  var DEFAULTS = {
    src: 'mt5', tf: '15m', h: 24, k: 0.25, sm: 1, rr: 1.5, sp: 0.35, side: 'auto',
    spot: true, bands: true, past: false, plan: false,
    liq: true, traps: true, struct: true, zones: false, scen: true, newsl: true, vol: true, ema: true, divs: true,
    tzsrv: true, simple: false, tab: 'scen', nfilter: 'rel', nhist: false, sound: true, ainfo: false,
    bal: 0, riskPct: 1, contract: 100
  };
  var LAYERS = ['bands', 'past', 'plan', 'liq', 'traps', 'struct', 'zones', 'scen', 'newsl', 'vol', 'ema', 'divs', 'tzsrv'];
  var TABS = ['scen', 'news', 'alerts', 'model', 'scalp', 'mt5'];
  var TF_NEXT = { '1m': '5m', '5m': '15m', '15m': '1h', '1h': '4h', '4h': '1d' };
  var TF_SHORT = { '1m': 'M1', '5m': 'M5', '15m': 'M15', '1h': 'H1', '4h': 'H4', '1d': 'D1' };
  var NFILTERS = ['rel', 'alto', 'all'];
  var SOURCES = ['mt5', 'yahoo'];      // a corretora e a fonte; a referencia externa so por escolha
  var SIDES = ['auto', 'long', 'short'];
  var TF_LABEL = { '1m': '1 min', '5m': '5 min', '15m': '15 min', '1h': '1 hora', '4h': '4 horas', '1d': '1 dia' };
  var TF_SEC = { '1m': 60, '5m': 300, '15m': 900, '1h': 3600, '4h': 14400, '1d': 86400 };
  // padrao claro, o mesmo dos graficos do MetaTrader 5: fundo branco, candles azuis (alta) e pretos (baixa) com
  // pavio e borda da mesma cor, sem grade, textos escuros. Medias com cores que nao se confundem com os candles.
  var EMA_COLORS = { ema20: '#ff8c00', ema50: '#228b22', ema200: '#c71585' };
  var LIMITS = { k: [0, 5], sm: [0.3, 10], rr: [0.5, 5], sp: [0, 5], bal: [0, 1e9], riskPct: [0.1, 10], contract: [1, 1000] };
  var CANDLE_UP = '#005ae6', CANDLE_DOWN = '#000000', CHART_BG = '#ffffff', AXIS = '#1f2329', INK = '#16191d';
  var VOL = 'rgba(0,0,0,.11)', ASK = 'rgba(205,85,85,.85)', LAST = '#6e6e6e';
  var UP = '#005ae6', DOWN = '#c81e32', FC = '#3d4652', MUTED = '#5f6672', WARN = '#b86e00';
  var GOLD = '#b8860b', MAG = '#aa28a0', CYAN = '#0082a0', VIOLET = '#6e46c8', GREY = '#969696', PALE = '#5a5a5a';
  var FONT = 'Inter, -apple-system, "Segoe UI", Roboto, sans-serif';
  var NEWS_CODE = { fed: 'FED', inflation: 'INFLAÇÃO', jobs: 'EMPREGO', geo: 'GEOPOLÍTICA', trade: 'TARIFAS', cb_gold: 'BANCOS CENTRAIS',
    etf: 'ETF', dollar: 'DÓLAR', yields: 'JUROS', risk: 'RISCO', demand: 'DEMANDA' };

  function loadSettings() {
    try {
      var raw = JSON.parse(localStorage.getItem(LS_KEY) || '{}');
      var out = {};
      Object.keys(DEFAULTS).forEach(function (key) {
        out[key] = typeof raw[key] === typeof DEFAULTS[key] ? raw[key] : DEFAULTS[key];
      });
      if (!TF_LABEL[out.tf]) out.tf = DEFAULTS.tf;
      if (SOURCES.indexOf(out.src) < 0) out.src = DEFAULTS.src;
      if (SIDES.indexOf(out.side) < 0) out.side = DEFAULTS.side;
      if ([12, 24, 48, 96].indexOf(out.h) < 0) out.h = DEFAULTS.h;
      if (TABS.indexOf(out.tab) < 0) out.tab = DEFAULTS.tab;
      if (NFILTERS.indexOf(out.nfilter) < 0) out.nfilter = DEFAULTS.nfilter;
      Object.keys(LIMITS).forEach(function (key) {
        if (!isFinite(out[key]) || out[key] < LIMITS[key][0] || out[key] > LIMITS[key][1]) out[key] = DEFAULTS[key];
      });
      return out;
    } catch (e) { return Object.assign({}, DEFAULTS); }
  }
  function saveSettings() {
    try { localStorage.setItem(LS_KEY, JSON.stringify(S)); } catch (e) { /* armazenamento indisponivel */ }
  }

  var S = loadSettings();
  var state = {
    data: null, rows: [], seq: 0, timer: null, viewKey: null, fcByTime: {}, priceLines: [], scaleExtra: null,
    calendar: [], calendarAt: 0, future: [],
    news: null, alerts: [], alertSeq: 0, alertsLoaded: false, unread: 0, radar: null, newsSig: null, alertSig: null,
    offsetH: null, srcId: null, suspended: null, askLine: null, quoteBusy: false, lastGood: 0
  };
  var bt = { key: null, data: null, error: null, running: false, at: 0, retryAt: 0 };

  // ------------------------------------------------------------ formatacao
  var nf2 = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  function num(v) { return typeof v === 'number' && isFinite(v); }
  function fmt(v) { return num(v) ? nf2.format(v) : '—'; }
  function fmtN(v, d) {
    return num(v) ? new Intl.NumberFormat('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d }).format(v) : '—';
  }
  function signed(v, d) {
    if (!num(v)) return '—';
    d = d === undefined ? 2 : d;
    if (parseFloat(Math.abs(v).toFixed(d)) === 0) v = 0;      // evita "−0,00"
    return (v > 0 ? '+' : v < 0 ? '−' : '') + fmtN(Math.abs(v), d);
  }
  function pct(v, d) { return num(v) ? fmtN(v * 100, d || 0) + '%' : '—'; }
  function usd(v) { return num(v) ? 'US$ ' + fmtN(v, 2) : '—'; }
  function trimNum(v, d) { return num(v) ? String(parseFloat(v.toFixed(d))).replace('.', ',') : '—'; }
  function fmtTime(t, tf) {
    var d = new Date(t * 1000);
    if (tf === '1d') {
      return d.toLocaleDateString('pt-BR', { weekday: 'short', day: '2-digit', month: '2-digit', timeZone: 'UTC' });
    }
    return d.toLocaleString('pt-BR', { weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  }
  function fmtDate(t, tf) {
    var opts = { day: '2-digit', month: '2-digit', year: '2-digit' };
    if (tf === '1d') opts.timeZone = 'UTC';
    return new Date(t * 1000).toLocaleDateString('pt-BR', opts);
  }
  function fmtClock(t) { return new Date(t * 1000).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }); }
  function fmtAge(sec) {
    if (!num(sec)) return '';
    if (sec < 90) return Math.max(1, Math.round(sec)) + ' s';
    if (sec < 5400) return Math.round(sec / 60) + ' min';
    return Math.round(sec / 3600) + ' h';
  }
  function horizonLabel(d) {
    var n = d.horizon, tf = d.tf;
    if (tf === '15m') return n % 4 === 0 ? (n / 4) + ' h' : (n * 15) + ' min';
    if (tf === '1h') return n + ' h';
    if (tf === '4h') return (n * 4) + ' h';
    return n + ' dias úteis';
  }
  /* O grafico trabalha em UTC: desloca os horarios para o relogio da corretora (igual ao grafico do
     MetaTrader 5) ou para o fuso local do navegador. */
  function shift(t, tf) {
    if (tf === '1d') return t;
    if (S.tzsrv && state.srcId === 'mt5' && num(state.offsetH)) return t + Math.round(state.offsetH * 3600);
    return t - new Date(t * 1000).getTimezoneOffset() * 60;
  }
  function serverClock(t) {             // "18:20" no relogio do servidor da corretora
    var d = new Date((t + Math.round(state.offsetH * 3600)) * 1000);
    return ('0' + d.getUTCHours()).slice(-2) + ':' + ('0' + d.getUTCMinutes()).slice(-2);
  }
  function setText(id, text, cls) {
    var el = $(id);
    el.textContent = text;
    if (cls !== undefined) el.className = cls;
  }

  // ------------------------------------------------- desenho sobre o grafico
  /* Primitive do Lightweight Charts: faixas de quantis e as zonas do plano (entrada, alvo, stop, prazo). */
  function Overlay() { this.o = null; this.chart = null; this.series = null; this.requestUpdate = null; }
  Overlay.prototype.attached = function (p) { this.chart = p.chart; this.series = p.series; this.requestUpdate = p.requestUpdate; };
  Overlay.prototype.detached = function () { this.chart = this.series = this.requestUpdate = null; };
  Overlay.prototype.set = function (o) { this.o = o; if (this.requestUpdate) this.requestUpdate(); };
  Overlay.prototype.updateAllViews = function () {};
  Overlay.prototype.paneViews = function () {
    var self = this;
    return [{
      zOrder: function () { return 'bottom'; },
      renderer: function () { return { draw: function (target) { self.draw(target, 'bottom'); } }; }
    }, {
      zOrder: function () { return 'top'; },
      renderer: function () { return { draw: function (target) { self.draw(target, 'top'); } }; }
    }];
  };
  Overlay.prototype.draw = function (target, pass) {
    var o = this.o, chart = this.chart, series = this.series;
    if (!o || !chart || !series) return;
    var ts = chart.timeScale();
    var X = function (t) { return ts.timeToCoordinate(t); };
    var Y = function (p) { return series.priceToCoordinate(p); };
    target.useMediaCoordinateSpace(function (scope) {
      var ctx = scope.context, H = scope.mediaSize.height, W = scope.mediaSize.width;
      var x0 = X(o.now.t), y0 = Y(o.now.p);
      if (x0 === null || y0 === null) return;
      ctx.save();
      try { drawAnalysis(ctx, pass, o, ts, Y, x0, W, H); } catch (e) { /* um desenho com erro nao pode apagar o grafico */ }
      if (pass !== 'bottom') { ctx.restore(); return; }

      // linha "agora"
      ctx.strokeStyle = 'rgba(0,0,0,.22)';
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 4]);
      ctx.beginPath(); ctx.moveTo(x0 + 0.5, 0); ctx.lineTo(x0 + 0.5, H); ctx.stroke();
      ctx.setLineDash([]);

      if (o.fc && o.showBands) {
        var band = function (lo, hi, alpha) {
          var top = [[x0, y0]], bot = [[x0, y0]];
          for (var i = 0; i < o.fc.times.length; i++) {
            var x = X(o.fc.times[i]), yh = Y(o.fc.q[i][hi]), yl = Y(o.fc.q[i][lo]);
            if (x === null || yh === null || yl === null) continue;
            top.push([x, yh]); bot.push([x, yl]);
          }
          if (top.length < 2) return;
          ctx.beginPath();
          ctx.moveTo(top[0][0], top[0][1]);
          for (var a = 1; a < top.length; a++) ctx.lineTo(top[a][0], top[a][1]);
          for (var b = bot.length - 1; b >= 0; b--) ctx.lineTo(bot[b][0], bot[b][1]);
          ctx.closePath();
          ctx.fillStyle = rgba(FC, alpha);
          ctx.fill();
        };
        band(0, 8, 0.08);  // 10%-90%
        band(2, 6, 0.13);  // 30%-70%
      }

      var p = o.plan;
      if (p) {
        var x1 = X(p.entryT), x2 = X(p.exitT), ye = Y(p.entry), yt = Y(p.target), ys = Y(p.stop);
        if (x1 !== null && x2 !== null && ye !== null && yt !== null && ys !== null) {
          var a1 = p.tradable ? 1 : 0.5;
          var w = Math.max(x2 - x1, 2);
          var hline = function (y, color, dash) {
            ctx.strokeStyle = color;
            ctx.setLineDash(dash || []);
            ctx.beginPath(); ctx.moveTo(x1, Math.round(y) + 0.5); ctx.lineTo(x1 + w, Math.round(y) + 0.5); ctx.stroke();
            ctx.setLineDash([]);
          };
          ctx.fillStyle = rgba(UP, 0.1 * a1);
          ctx.fillRect(x1, Math.min(ye, yt), w, Math.abs(ye - yt));
          ctx.fillStyle = rgba(DOWN, 0.09 * a1);
          ctx.fillRect(x1, Math.min(ye, ys), w, Math.abs(ye - ys));
          ctx.lineWidth = 1;
          hline(yt, rgba(UP, 0.9 * a1));
          hline(ys, rgba(DOWN, 0.9 * a1));
          hline(ye, rgba(INK, 0.7 * a1), [4, 3]);
          // borda direita: saida por tempo
          ctx.strokeStyle = rgba(INK, 0.4 * a1);
          ctx.setLineDash([2, 3]);
          ctx.beginPath(); ctx.moveTo(Math.round(x1 + w) + 0.5, Math.min(yt, ys)); ctx.lineTo(Math.round(x1 + w) + 0.5, Math.max(yt, ys)); ctx.stroke();
          ctx.setLineDash([]);

          if (w >= 110) {  // rotulos so quando cabem
            var long = p.dir === 'long';
            ctx.font = '600 11px Inter, -apple-system, "Segoe UI", Roboto, sans-serif';
            ctx.textAlign = 'left';
            ctx.fillStyle = rgba(UP, a1);
            ctx.textBaseline = long ? 'top' : 'bottom';
            ctx.fillText('Alvo ' + fmt(p.target) + '  (+' + trimNum(p.rr, 2) + 'R)', x1 + 6, yt + (long ? 4 : -4));
            ctx.fillStyle = rgba(DOWN, a1);
            ctx.textBaseline = long ? 'bottom' : 'top';
            ctx.fillText('Stop ' + fmt(p.stop) + '  (−1R)', x1 + 6, ys + (long ? -4 : 4));
            ctx.fillStyle = rgba(MUTED, 0.9 * a1);
            ctx.textAlign = 'right';
            ctx.textBaseline = long ? 'bottom' : 'top';
            ctx.font = '500 10.5px Inter, -apple-system, "Segoe UI", Roboto, sans-serif';
            ctx.fillText('prazo', x1 + w - 5, ys + (long ? -4 : 4));
          }
        }
      }
      ctx.restore();
    });
  };

  // --------------------------------- desenhos da analise (liquidez, armadilhas, cenarios, noticias)
  function rgba(hex, a) {
    var n = parseInt(hex.slice(1), 16);
    return 'rgba(' + (n >> 16) + ',' + ((n >> 8) & 255) + ',' + (n & 255) + ',' + a + ')';
  }

  /* Horario real (UTC) -> coordenada x, inclusive entre barras e no futuro. */
  function makeXT(ts, tf, x0) {
    var rows = state.rows, n = rows.length, tLast = rows[n - 1].time, fut = state.future || [];
    var bs = ts.options().barSpacing || 6, step = TF_SEC[tf];
    return function (t) {
      if (!num(t)) return null;
      var s = shift(t, tf), lo, hi, mid, x;
      if (s > tLast) {
        if (fut.length && s >= fut[0]) {
          lo = 0; hi = fut.length - 1;
          while (lo < hi) { mid = (lo + hi + 1) >> 1; if (fut[mid] <= s) lo = mid; else hi = mid - 1; }
          x = ts.timeToCoordinate(fut[lo]);
          if (x !== null) return x + (lo === fut.length - 1 ? (s - fut[lo]) / step : Math.min(1, (s - fut[lo]) / step)) * bs;
        }
        return x0 + (s - tLast) / step * bs;
      }
      if (s <= rows[0].time) return ts.timeToCoordinate(rows[0].time);
      lo = 0; hi = n - 1;
      while (lo < hi) { mid = (lo + hi + 1) >> 1; if (rows[mid].time <= s) lo = mid; else hi = mid - 1; }
      x = ts.timeToCoordinate(rows[lo].time);
      return x === null ? null : x + Math.min(1, (s - rows[lo].time) / step) * bs;
    };
  }

  function drawAnalysis(ctx, pass, o, ts, Y, x0, W, H) {
    var an = o.an, L = o.layers || {};
    if (!state.rows.length) return;
    var XT = makeXT(ts, o.tf, x0), bs = ts.options().barSpacing || 6, top = pass === 'top';
    var lg = $('legend');
    var boxes = [[0, 0, lg.offsetLeft + lg.offsetWidth + 6, lg.offsetTop + lg.offsetHeight + 3]];   // nao escrever sobre a legenda

    function line(x1, y1, x2, y2) {
      ctx.beginPath();
      if (y1 === y2) { y1 = y2 = Math.round(y1) + 0.5; }
      ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
    }
    /* Rotulo com fundo; desvia de outros rotulos e desiste se nao houver lugar. */
    function place(text, x, y, color, align, base, bold) {
      ctx.font = (bold ? '650 ' : '550 ') + '10.5px ' + FONT;
      var w = ctx.measureText(text).width + 8, h = 15;
      var left = align === 'right' ? x - w : (align === 'center' ? x - w / 2 : x);
      var tp = base === 'bottom' ? y - h : (base === 'middle' ? y - h / 2 : y);
      var dir = base === 'bottom' ? -1 : 1, k, i, hit;
      left = Math.max(2, Math.min(W - w - 2, left));
      for (k = 0; k < 4; k++) {
        hit = false;
        for (i = 0; i < boxes.length; i++) {
          if (left < boxes[i][2] && left + w > boxes[i][0] && tp < boxes[i][3] && tp + h > boxes[i][1]) { hit = true; break; }
        }
        if (!hit) break;
        tp += dir * (h + 1);
      }
      if (hit || tp < 0 || tp + h > H) return;
      boxes.push([left, tp, left + w, tp + h]);
      ctx.fillStyle = 'rgba(255,255,255,.9)';
      ctx.fillRect(left, tp, w, h);
      ctx.fillStyle = color;
      ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
      ctx.fillText(text, left + 4, tp + h / 2 + 0.5);
    }
    /* Rotulo na borda direita; se o preco estiver fora da tela, prende na borda com uma seta. */
    function edge(text, y, color) {
      if (y < 9) { place(text + ' ↑', W - 6, 2, color, 'right', 'top', true); return; }
      if (y > H - 9) { place(text + ' ↓', W - 6, H - 2, color, 'right', 'bottom', true); return; }
      place(text, W - 6, y - 2, color, 'right', 'bottom', true);
    }
    ctx.lineWidth = 1;

    // 1. regioes de incerteza (janela em torno de indicador ou noticia de alto impacto)
    if (L.newsl && o.sc) {
      (o.sc.uncertainty || []).forEach(function (r) {
        var x1 = XT(r.from), x2 = XT(r.to);
        if (x1 === null || x2 === null || x2 < 0 || x1 > W) return;
        var w = Math.max(x2 - x1, 4);
        if (!top) {
          ctx.save();
          ctx.beginPath(); ctx.rect(x1, 0, w, H); ctx.clip();
          ctx.fillStyle = 'rgba(0,0,0,.035)'; ctx.fillRect(x1, 0, w, H);
          ctx.strokeStyle = 'rgba(0,0,0,.14)';
          ctx.beginPath();
          for (var k = x1 - H; k < x1 + w; k += 8) { ctx.moveTo(k, H); ctx.lineTo(k + H, 0); }
          ctx.stroke();
          ctx.restore();
        } else {
          place('incerteza', x1 + 3, H - 3, MUTED, 'left', 'bottom', false);
        }
      });
    }
    if (!an) { if (top) drawNews(); return; }

    // 2. order blocks e FVG
    if (L.zones) {
      an.order_blocks.map(function (z) { return [z, 'OB']; }).concat(an.fvgs.map(function (z) { return [z, 'FVG']; })).forEach(function (it) {
        var z = it[0], x1 = XT(z.t), yh = Y(z.hi), yl = Y(z.lo);
        if (x1 === null || yh === null || yl === null) return;
        var col = z.dir === 'bull' ? UP : DOWN;
        var ty = Math.min(yh, yl), h = Math.max(Math.abs(yh - yl), 2);
        if (!top) { ctx.fillStyle = rgba(col, it[1] === 'OB' ? 0.13 : 0.08); ctx.fillRect(x1, ty, W - x1, h); return; }
        ctx.strokeStyle = rgba(col, 0.55);
        ctx.setLineDash(it[1] === 'FVG' ? [3, 3] : []);
        ctx.strokeRect(Math.round(x1) + 0.5, Math.round(ty) + 0.5, Math.round(W - x1), Math.round(h));
        ctx.setLineDash([]);
        place(it[1] + (z.dir === 'bull' ? ' demanda' : ' oferta'), x1 + 4, ty + 2, col, 'left', 'top', false);
      });
    }

    // 3. regioes de liquidez (onde ficam os stops)
    if (L.liq && top) {
      an.levels.above.concat(an.levels.below).forEach(function (l) {
        var y = Y(l.price), x1 = XT(l.t0);
        if (y === null || x1 === null || y < -20 || y > H + 20) return;
        ctx.strokeStyle = rgba(GOLD, 0.8);
        ctx.setLineDash([5, 4]); line(Math.max(x1, 0), y, W, y); ctx.setLineDash([]);
        place('liquidez · ' + l.label + (l.touches > 1 ? ' ×' + l.touches : '') + '  ' + fmt(l.price), W - 6, y - 2, GOLD, 'right', 'bottom', false);
      });
    }

    // 4. estrutura: BOS e CHOCH
    if (L.struct && top) {
      an.events.slice(-5).forEach(function (e) {
        var x1 = XT(e.swing_t), x2 = XT(e.t), y = Y(e.level);
        if (x1 === null || x2 === null || y === null) return;
        var up = e.dir === 'up', choch = e.type === 'CHOCH';
        ctx.strokeStyle = rgba(PALE, e.provisional ? 0.35 : 0.75);
        ctx.setLineDash([1, 3]); line(x1, y, x2, y); ctx.setLineDash([]);
        place(e.type + (up ? ' ▲' : ' ▼') + (e.provisional ? ' ?' : ''), (x1 + x2) / 2, up ? y - 3 : y + 3,
          choch ? INK : PALE, 'center', up ? 'bottom' : 'top', choch);
      });
    }

    // 4b. divergencias de RSI: liga os dois topos (ou fundos) em que o indicador nao acompanhou o preco
    if (L.divs && top && an.indicators) {
      (an.indicators.divergences || []).forEach(function (dv) {
        var x1 = XT(dv.t1), x2 = XT(dv.t2), y1 = Y(dv.p1), y2 = Y(dv.p2);
        if (x1 === null || x2 === null || y1 === null || y2 === null) return;
        var bear = dv.type === 'bear', col = bear ? DOWN : UP;
        ctx.strokeStyle = rgba(col, 0.9);
        ctx.lineWidth = 1.5; line(x1, y1, x2, y2); ctx.lineWidth = 1;
        place('div. RSI ' + (bear ? '▼' : '▲'), x2 + 5, bear ? y2 - 3 : y2 + 3, col, 'left', bear ? 'bottom' : 'top', false);
      });
    }

    // 5. armadilhas: nivel capturado, regiao de entrada precipitada, ponto de reversao, confirmacao e direcao
    if (L.traps) {
      an.traps.forEach(function (tr) {
        var bull = tr.side === 'bull_trap';
        var dead = tr.state === 'invalidated' || tr.state === 'failed', forming = tr.state === 'forming';
        var col = dead ? GREY : (bull ? MAG : CYAN);
        var xs = XT(tr.t_start), xr = XT(tr.t_reclaim), xe = XT(tr.t_extreme);
        var yl = Y(tr.level), yx = Y(tr.extreme), yc = Y(tr.confirm);
        if (xs === null || xr === null || xe === null || yl === null || yx === null) return;
        var half = Math.max(3, bs / 2);
        var bx = xs - half, bw = Math.max(xr - xs, 0) + 2 * half, by = Math.min(yl, yx), bh = Math.max(Math.abs(yl - yx), 2);
        if (!top) {
          ctx.fillStyle = rgba(col, dead ? 0.08 : (forming ? 0.13 : 0.26));
          ctx.fillRect(bx, by, bw, bh);
          return;
        }
        var xl = XT(tr.t_level);
        if (xl !== null && xl < bx) {                       // a liquidez que foi capturada
          ctx.strokeStyle = rgba(GOLD, dead ? 0.3 : 0.75);
          ctx.setLineDash([5, 4]); line(xl, yl, bx, yl); ctx.setLineDash([]);
        }
        ctx.strokeStyle = rgba(col, dead ? 0.5 : 0.95);     // regiao de entrada precipitada
        ctx.setLineDash(forming || dead ? [4, 3] : []);
        ctx.strokeRect(Math.round(bx) + 0.5, Math.round(by) + 0.5, Math.round(bw), Math.round(bh));
        ctx.setLineDash([]);
        ctx.fillStyle = rgba(col, dead ? 0.5 : 1);          // ponto de reversao
        ctx.beginPath(); ctx.arc(xe, yx, 3.5, 0, Math.PI * 2); ctx.fill();
        if (!dead && yc !== null) {
          var xc = tr.t_confirm ? XT(tr.t_confirm) : x0;
          if (xc !== null) {
            ctx.setLineDash(forming ? [3, 3] : []);         // nivel de confirmacao
            line(xr, yc, Math.max(xc, xr + half), yc);
            ctx.setLineDash([]);
            if (forming) {
              place('confirma em ' + fmt(tr.confirm), Math.max(xc, xr + half) + 4, yc, col, 'left', 'middle', false);
            } else if (num(tr.target)) {                   // direcao provavel do proximo movimento
              var yt = Y(tr.target);
              if (yt !== null) {
                var xa = xc + Math.max(46, 7 * bs), ya = yc + Math.max(-70, Math.min(70, yt - yc));
                ctx.setLineDash([4, 3]); line(xc, yc, xa, ya); ctx.setLineDash([]);
                var ang = Math.atan2(ya - yc, xa - xc);
                ctx.beginPath();
                ctx.moveTo(xa, ya);
                ctx.lineTo(xa - 8 * Math.cos(ang - 0.42), ya - 8 * Math.sin(ang - 0.42));
                ctx.lineTo(xa - 8 * Math.cos(ang + 0.42), ya - 8 * Math.sin(ang + 0.42));
                ctx.closePath(); ctx.fill();
                place((tr.hit_target ? 'alvo atingido ' : 'alvo provável ') + fmt(tr.target), xa + 5, ya, col, 'left', 'middle', false);
              }
            }
          }
        }
        var name = (bull ? 'Bull trap ' : 'Bear trap ') + (forming ? 'em formação' : dead ? 'invalidada' : 'confirmada') +
          (num(tr.score) && !dead ? ' · ' + tr.score : '');
        place(name, bx, bull ? by - 3 : by + bh + 3, col, 'left', bull ? 'bottom' : 'top', !forming && !dead);
      });
    }

    // 6. cenarios: regiao de entrada, stop tecnico e alvo
    if (L.scen && o.sc) {
      o.sc.scenarios.forEach(function (s) {
        if (s.id === 'wait' || !s.entry || !num(s.stop)) return;
        var buy = s.id === 'buy', col = buy ? UP : DOWN;
        var a = s.prevails ? 1 : (s.blocked ? 0.4 : 0.7);
        var yh = Y(s.entry.hi), ylo = Y(s.entry.lo), ys = Y(s.stop), yt = Y(s.target);
        if (yh === null || ylo === null) return;
        var ty = Math.min(yh, ylo), h = Math.max(Math.abs(yh - ylo), 3);
        if (!top) { ctx.fillStyle = rgba(col, 0.18 * a); ctx.fillRect(x0, ty, W - x0, h); return; }
        ctx.strokeStyle = rgba(col, 0.85 * a);
        line(x0, ty, W, ty); line(x0, ty + h, W, ty + h);
        place((buy ? 'Possível compra' : 'Possível venda') + ' · ' + s.state_label, x0 + 6, buy ? ty + h + 3 : ty - 3,
          rgba(col, Math.max(a, 0.75)), 'left', buy ? 'top' : 'bottom', true);
        if (ys !== null) {
          ctx.setLineDash([2, 3]); line(x0, ys, W, ys); ctx.setLineDash([]);
          edge('SL ' + (buy ? 'compra ' : 'venda ') + fmt(s.stop), ys, rgba(col, Math.max(a, 0.75)));
        }
        if (yt !== null && num(s.target)) {
          ctx.setLineDash([7, 4]); line(x0, yt, W, yt); ctx.setLineDash([]);
          edge('TP ' + (buy ? 'compra ' : 'venda ') + fmt(s.target) + ' · R:R ' + trimNum(s.rr, 1), yt, rgba(col, Math.max(a, 0.75)));
        }
      });
    }

    if (top) drawNews();

    // 7. noticias de alto impacto e indicadores dos EUA
    function drawNews() {
      if (!L.newsl) return;
      (o.news || []).forEach(function (it) {
        var x = XT(it.published);
        if (x === null || x < 0 || x > W) return;
        ctx.strokeStyle = rgba(VIOLET, 0.55);
        ctx.setLineDash([2, 4]); line(x, 16, x, H); ctx.setLineDash([]);
        ctx.fillStyle = VIOLET;
        ctx.beginPath(); ctx.moveTo(x - 5, 4); ctx.lineTo(x + 5, 4); ctx.lineTo(x, 13); ctx.closePath(); ctx.fill();
        place(NEWS_CODE[it.category] || 'NOTÍCIA', x + 7, 2, VIOLET, 'left', 'top', true);
      });
      (o.events || []).forEach(function (ev) {
        var x = XT(ev.time);
        if (x === null || x < 0 || x > W) return;
        ctx.strokeStyle = rgba(WARN, 0.7);
        ctx.setLineDash([4, 3]); line(x, 16, x, H); ctx.setLineDash([]);
        place(eventShortName(ev.title), x + 4, 2, WARN, 'left', 'top', true);
      });
    }
  }

  // ----------------------------------------------------------------- grafico
  var chart, candles, medLine, loLine, hiLine, volSeries, overlay, emaSeries = {};

  function initChart() {
    chart = LWC.createChart($('chart'), {
      autoSize: true,
      layout: {
        background: { type: LWC.ColorType.Solid, color: CHART_BG },
        textColor: AXIS, fontSize: 11,
        fontFamily: 'Inter, -apple-system, "Segoe UI", Roboto, sans-serif'
      },
      grid: { vertLines: { visible: false, color: '#ebebeb' }, horzLines: { visible: false, color: '#ebebeb' } },
      crosshair: {
        mode: LWC.CrosshairMode.Normal,
        vertLine: { color: '#9aa0a6', labelBackgroundColor: '#3c4043' },
        horzLine: { color: '#9aa0a6', labelBackgroundColor: '#3c4043' }
      },
      rightPriceScale: { borderColor: '#d0d4da', scaleMargins: { top: 0.14, bottom: 0.08 } },
      timeScale: { borderColor: '#d0d4da', timeVisible: true, secondsVisible: false, rightOffset: 3 },
      localization: { locale: 'pt-BR', priceFormatter: function (p) { return nf2.format(p); } }
    });
    candles = chart.addCandlestickSeries({
      // corpo, borda e pavio na mesma cor: azul nas altas, preto nas baixas
      upColor: CANDLE_UP, downColor: CANDLE_DOWN, borderUpColor: CANDLE_UP, borderDownColor: CANDLE_DOWN,
      wickUpColor: CANDLE_UP, wickDownColor: CANDLE_DOWN,
      priceLineColor: LAST, priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
      // mantem alvo e stop dentro da escala enquanto a regiao do plano esta visivel
      autoscaleInfoProvider: function (original) {
        var res = original();
        var ex = state.scaleExtra;
        if (res !== null && res.priceRange && ex) {
          var lr = chart.timeScale().getVisibleLogicalRange();
          if (lr && lr.to >= state.rows.length - 1) {
            res.priceRange.minValue = Math.min(res.priceRange.minValue, ex.min);
            res.priceRange.maxValue = Math.max(res.priceRange.maxValue, ex.max);
          }
        }
        return res;
      }
    });
    var bandOpts = {
      color: rgba(FC, 0.45), lineWidth: 1, lineStyle: LWC.LineStyle.Dotted,
      priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false
    };
    loLine = chart.addLineSeries(bandOpts);
    hiLine = chart.addLineSeries(bandOpts);
    medLine = chart.addLineSeries({ color: FC, lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerRadius: 3 });
    ['ema200', 'ema50', 'ema20'].forEach(function (key) {
      emaSeries[key] = chart.addLineSeries({
        color: EMA_COLORS[key], lineWidth: key === 'ema200' ? 2 : 1, priceLineVisible: false, lastValueVisible: false,
        crosshairMarkerVisible: false
      });
    });
    volSeries = chart.addHistogramSeries({
      priceScaleId: 'vol', priceFormat: { type: 'volume' }, priceLineVisible: false, lastValueVisible: false
    });
    chart.priceScale('vol').applyOptions({ scaleMargins: { top: 0.87, bottom: 0 }, visible: false });
    overlay = new Overlay();
    candles.attachPrimitive(overlay);
    chart.subscribeCrosshairMove(onCrosshair);
  }

  function ascending(rows) {
    // o grafico exige horarios estritamente crescentes (protege contra troca de horario de verao)
    var out = [], last = -Infinity;
    for (var i = 0; i < rows.length; i++) {
      if (rows[i].time > last) { out.push(rows[i]); last = rows[i].time; }
    }
    return out;
  }

  function clearPriceLines() {
    state.priceLines.forEach(function (pl) { try { candles.removePriceLine(pl); } catch (e) { /* ja removida */ } });
    state.priceLines = [];
    state.askLine = null;
  }
  function addPriceLine(opts) { state.priceLines.push(candles.createPriceLine(opts)); }

  function eventShortName(title) {
    var rules = [[/Non-Farm/i, 'Payroll'], [/CPI/, 'CPI'], [/PPI/, 'PPI'], [/PCE/, 'PCE'], [/Federal Funds|FOMC Statement/i, 'Fed'],
      [/FOMC/, 'FOMC'], [/GDP/, 'PIB'], [/Retail Sales/i, 'Varejo'], [/ISM/, 'ISM'], [/Unemployment Rate/i, 'Desemprego'],
      [/Fed Chair/i, 'Fed']];
    for (var i = 0; i < rules.length; i++) if (rules[i][0].test(title)) return rules[i][1];
    return String(title).split(' ')[0].slice(0, 9);
  }

  function render() {
    var d = state.data;
    if (!d) return;
    var tf = d.tf;
    state.srcId = (d.source || {}).id || null;
    state.offsetH = d.mt5 && num(d.mt5.utc_offset_h) ? d.mt5.utc_offset_h : null;
    var rows = ascending(d.candles.map(function (c) {
      return { time: shift(c.time, tf), open: c.open, high: c.high, low: c.low, close: c.close, volume: c.volume || 0 };
    }));
    candles.setData(rows);
    state.rows = rows;
    var hasVol = rows.some(function (r) { return r.volume > 0; });
    volSeries.setData(S.vol && hasVol ? rows.map(function (r) {
      return { time: r.time, value: r.volume, color: VOL };
    }) : []);
    var lastRow = rows[rows.length - 1];
    var nowSec = Date.now() / 1000;
    var fc = d.forecast, ov = {
      now: { t: lastRow.time, p: d.last }, fc: null, plan: null, showBands: S.bands, tf: tf,
      an: d.analysis || null, sc: d.scenario || null,
      layers: { liq: S.liq, traps: S.traps, struct: S.struct, zones: S.zones, scen: S.scen, newsl: S.newsl, divs: S.divs },
      news: [], events: []
    };
    var marks = [];
    state.fcByTime = {};
    state.scaleExtra = null;
    state.future = [];

    if (fc) {
      var times = fc.times.map(function (t) { return shift(t, tf); });
      var keep = [];
      var prev = lastRow.time;
      for (var i = 0; i < times.length; i++) {
        if (times[i] > prev) { keep.push(i); prev = times[i]; }
      }
      var ft = keep.map(function (i) { return times[i]; });
      var fq = keep.map(function (i) { return fc.q[i]; });
      if (!ft.length) fc = null;
    }
    if (fc) {
      var start = [{ time: lastRow.time, value: d.last }];
      medLine.setData(start.concat(ft.map(function (t, i) { return { time: t, value: fq[i][4] }; })));
      loLine.setData(start.concat(ft.map(function (t, i) { return { time: t, value: fq[i][0] }; })));
      hiLine.setData(start.concat(ft.map(function (t, i) { return { time: t, value: fq[i][8] }; })));
      ft.forEach(function (t, i) { state.fcByTime[t] = fq[i]; });
      ov.fc = { times: ft, q: fq };
      state.future = ft;
    } else {
      medLine.setData([]); loLine.setData([]); hiLine.setData([]);
    }
    loLine.applyOptions({ visible: S.bands });
    hiLine.applyOptions({ visible: S.bands });

    // medias exponenciais (mesma formula do MetaTrader 5)
    var ser = S.ema && d.analysis && d.analysis.indicators ? d.analysis.indicators.series : null;
    Object.keys(emaSeries).forEach(function (key) {
      var vals = ser && ser[key] && ser[key].length === d.candles.length ? ser[key] : null;
      emaSeries[key].setData(vals ? ascending(d.candles.map(function (c, i) {
        return { time: shift(c.time, tf), value: vals[i] };
      }).filter(function (pt) { return num(pt.value); })) : []);
    });

    // noticias de alto impacto e indicadores dos EUA que cabem no trecho desenhado
    var firstT = d.candles[0].time;
    var lastT = fc ? fc.times[fc.times.length - 1] : d.candles[d.candles.length - 1].time + 15 * TF_SEC[tf];
    if (state.news && state.news.news) {
      ov.news = state.news.news.items.filter(function (it) {
        return it.relevance === 'alto' && it.confirmed && it.stance !== 'relato' && it.published >= firstT;
      });
    }
    if (tf !== '1d') {
      ov.events = state.calendar.filter(function (ev) {
        return ev.impact === 'alto' && ev.time >= nowSec - 2 * 3600 && ev.time <= lastT;
      });
    }

    // plano do modelo (camada opcional): seta de entrada, zonas no overlay, rotulos no eixo de precos
    clearPriceLines();
    var plan = fc && S.plan ? d.plan : null;
    var ext = [];
    if (plan) {
      var long = plan.dir === 'long';
      var xT = shift(plan.exit_time, tf);
      var lastFc = ov.fc.times[ov.fc.times.length - 1];
      ov.plan = {
        entryT: lastRow.time, exitT: Math.min(xT, lastFc), entry: plan.entry, target: plan.target, stop: plan.stop,
        dir: plan.dir, tradable: plan.tradable, rr: plan.rr
      };
      var mc = plan.tradable ? (long ? UP : DOWN) : MUTED;
      marks.push({ time: lastRow.time, position: long ? 'belowBar' : 'aboveBar', color: mc, shape: long ? 'arrowUp' : 'arrowDown' });
      var axis = { lineVisible: false, axisLabelVisible: true, lineWidth: 1 };
      addPriceLine(Object.assign({ price: plan.target, color: UP, title: 'Alvo' }, axis));
      addPriceLine(Object.assign({ price: plan.stop, color: DOWN, title: 'Stop' }, axis));
      ext.push(plan.stop, plan.target);
    }
    marks.sort(function (a, b) { return a.time - b.time; });
    medLine.setMarkers(marks);

    // mantem na escala os precos dos cenarios que estao perto (ate 5 ATR); os distantes ficam so com o rotulo na borda
    if (S.scen && d.scenario && num(d.atr)) {
      d.scenario.scenarios.forEach(function (sc) {
        if (sc.id === 'wait' || !sc.entry || !num(sc.stop)) return;
        [sc.entry.lo, sc.entry.hi, sc.stop, sc.target].forEach(function (px) {
          if (num(px) && Math.abs(px - d.last) <= 5 * d.atr) ext.push(px);
        });
      });
    }
    if (ext.length) state.scaleExtra = { min: Math.min.apply(null, ext), max: Math.max.apply(null, ext) };

    if (d.quote && num(d.quote.ask)) {       // preco de compra (ask) da corretora; o candle mostra o de venda (bid)
      state.askLine = candles.createPriceLine({
        price: d.quote.ask, color: ASK, lineWidth: 1, lineStyle: LWC.LineStyle.Dotted,
        axisLabelVisible: true, title: 'Ask'
      });
      state.priceLines.push(state.askLine);
    }
    if (S.liq && d.levels) {
      var drawn = d.analysis ? d.analysis.levels.above.concat(d.analysis.levels.below) : [];
      [['PDH', d.levels.PDH], ['PDL', d.levels.PDL]].forEach(function (lv) {
        var dup = drawn.some(function (l) { return Math.abs(l.price - lv[1]) < 0.05; });   // ja desenhado como liquidez
        if (num(lv[1]) && !dup) {
          addPriceLine({ price: lv[1], color: rgba(GOLD, 0.8), lineWidth: 1, lineStyle: LWC.LineStyle.Dotted, axisLabelVisible: true, title: lv[0] });
        }
      });
    }

    renderPastMarkers();
    overlay.set(ov);

    var viewKey = sourceKey(d) + '|' + tf + '|' + d.horizon + '|' + (fc ? 1 : 0) + '|' + (S.tzsrv ? 1 : 0);
    if (state.viewKey !== viewKey) {
      state.viewKey = viewKey;
      var n = rows.length, extra = Math.max(fc ? fc.times.length : 0, 14);   // espaco a direita para os cenarios
      var fit = Math.floor(($('chart').clientWidth || 900) / 5.5) - extra - 3;  // barras que cabem com largura legivel
      var back = Math.max(36, Math.min(160, extra * 4, fit));
      chart.timeScale().setVisibleLogicalRange({ from: n - back, to: n + extra + 3 });
    }
    legendDefault();
  }

  function btMatches() {
    var d = state.data;
    return !!(bt.data && d && bt.data.tf === d.tf && bt.data.source === (d.source || {}).id && bt.data.horizon === d.horizon);
  }

  function renderPastMarkers() {
    var d = state.data, rows = state.rows, marks = [];
    if (S.past && btMatches() && rows.length) {
      var first = rows[0].time, last = rows[rows.length - 1].time;
      bt.data.trades.forEach(function (t) {
        var e = shift(t.entry_time, d.tf), x = shift(t.exit_time, d.tf), long = t.dir === 'long';
        if (e < first || x > last) return;
        marks.push({ time: e, position: long ? 'belowBar' : 'aboveBar', color: long ? UP : DOWN, shape: long ? 'arrowUp' : 'arrowDown', size: 0.9 });
        marks.push({ time: x, position: long ? 'aboveBar' : 'belowBar', color: t.r > 0 ? UP : DOWN, shape: 'circle', size: 0.7, text: signed(t.r, 1) + 'R' });
      });
      marks.sort(function (a, b) { return a.time - b.time; });
    }
    candles.setMarkers(marks);
  }

  // ----------------------------------------------------------------- legenda
  function legendHtml(parts) { $('legend').innerHTML = parts.join(''); }
  function legendCandle(c, label) {
    var cls = c.close >= c.open ? 'up' : 'down';
    // como no MetaTrader 5: valores em texto escuro; so a variacao da barra leva a cor da direcao
    legendHtml([
      '<span><b>' + label + '</b></span>',
      '<span>A <b>' + fmt(c.open) + '</b></span>',
      '<span>Máx <b>' + fmt(c.high) + '</b></span>',
      '<span>Mín <b>' + fmt(c.low) + '</b></span>',
      '<span>F <b>' + fmt(c.close) + '</b></span>',
      '<span class="' + cls + '">' + signed(c.close - c.open) + '</span>'
    ]);
  }
  function legendDefault() {
    var d = state.data;
    if (!d || !d.candles.length) { legendHtml([]); return; }
    legendCandle(d.candles[d.candles.length - 1], 'Ouro · ' + TF_LABEL[d.tf]);
  }
  function onCrosshair(param) {
    var d = state.data;
    if (!d || !param || param.time === undefined || !param.seriesData) { legendDefault(); return; }
    var c = param.seriesData.get(candles);
    if (c && c.open !== undefined) { legendCandle(c, 'Ouro · ' + TF_LABEL[d.tf]); return; }
    var q = state.fcByTime[param.time];
    if (q) {
      legendHtml([
        '<span><b class="fc">Previsão</b></span>',
        '<span>Mediana <b>' + fmt(q[4]) + '</b></span>',
        '<span>Faixa 80% <b>' + fmt(q[0]) + ' – ' + fmt(q[8]) + '</b></span>',
        '<span>Faixa 40% <b>' + fmt(q[2]) + ' – ' + fmt(q[6]) + '</b></span>'
      ]);
      return;
    }
    legendDefault();
  }

  // ------------------------------------------------------------------ paineis
  function sourceKey(d) {
    var s = (d && d.source) || {};
    return (s.id || 'yahoo') + ':' + (s.symbol || '');
  }

  function renderHeader() {
    var d = state.data, feed = d.feed || {}, mt5 = d.source && d.source.id === 'mt5';
    setText('instrument', mt5 ? d.source.symbol + ' · ' + String(d.source.broker || 'corretora').split(' ').slice(0, 2).join(' ') : d.instrument);
    $('instrument').title = d.instrument;
    var ref = d.levels && num(d.levels.PDC) ? d.levels.PDC : d.prev_close;
    setText('st-atr', fmt(d.atr));
    setText('st-pdh', d.levels ? fmt(d.levels.PDH) : '—');
    setText('st-pdl', d.levels ? fmt(d.levels.PDL) : '—');
    var lbl = $('st-basis-lbl');
    if (mt5) {
      lbl.textContent = 'Spread';
    } else {
      var prov = feed.basis_source === 'provisório';
      lbl.textContent = 'Basis';
      setText('st-basis', num(d.basis) ? (prov ? '≈ ' : '') + signed(d.basis) : '—');
      lbl.title = 'Diferença entre o futuro GC e o spot, descontada dos preços.' +
        (prov ? ' Valor provisório: fica preciso depois de uns 10 minutos com o painel aberto.' : '') +
        (feed.basis_source === 'salvo' ? ' Usando o valor medido na última sessão.' : '');
    }
    var day = d.day;
    setText('st-day', day ? fmt(day.high) + ' / ' + fmt(day.low) : '—');
    if (day) $('st-day').title = 'Máxima e mínima do pregão de hoje. Amplitude: ' + fmt(day.high - day.low) + '.';
    renderSource();
    renderQuote(ref);

    var pmod = $('pill-model');
    if (d.model.error) { pmod.className = 'pill bad'; pmod.lastElementChild.textContent = 'Erro no modelo'; }
    else if (d.model.ready) { pmod.className = 'pill ok'; pmod.lastElementChild.textContent = 'TimesFM 2.5 pronto'; }
    else { pmod.className = 'pill wait'; pmod.lastElementChild.textContent = 'Carregando modelo…'; }
    pmod.title = d.model.error || d.model.id;
  }

  /* Tudo o que muda a cada tick: preco, compra/venda, spread, idade do ultimo preco e aviso de dados parados. */
  function renderQuote(refPrice) {
    var d = state.data, feed = d.feed || {}, q = d.quote, mt5 = d.source && d.source.id === 'mt5';
    var ref = num(refPrice) ? refPrice : (d.levels && num(d.levels.PDC) ? d.levels.PDC : d.prev_close);
    setText('price', fmt(d.last));
    var chg = d.last - ref;
    setText('chg', signed(chg) + '  (' + signed(ref ? chg / ref * 100 : 0) + '%)', 'quote-chg ' + (chg > 0 ? 'up' : chg < 0 ? 'down' : ''));
    var ba = clear($('bidask'));
    ba.hidden = !(mt5 && q && num(q.bid) && num(q.ask));
    if (!ba.hidden) {
      ba.appendChild(document.createTextNode('Venda (bid) '));
      ba.appendChild(el('b', '', fmt(q.bid)));
      ba.appendChild(document.createTextNode(' · Compra (ask) '));
      ba.appendChild(el('b', '', fmt(q.ask)));
    }
    if (mt5) {
      var tk = d.ticks;
      setText('st-basis', q && num(q.spread) ? fmt(q.spread) : (d.mt5 && num(d.mt5.spread) ? fmt(d.mt5.spread) : '—'));
      $('st-basis-lbl').title = 'Diferença entre o preço de compra e o de venda na corretora, agora.' +
        (tk ? ' Nos últimos 5 minutos: média ' + fmtN(tk.spread_avg, 2) + ', máximo ' + fmt(tk.spread_max) + ', em ' + tk.ticks + ' ticks.' : '');
    }

    // estado do mercado e idade do ultimo preco
    var pm = $('pill-market'), txt, cls, tip;
    var age = fmtAge(feed.delay_s);
    if (mt5 && feed.phase === 'sem_ticks') {
      txt = 'Sem preços há ' + age; cls = 'pill bad'; tip = feed.text;
    } else if (mt5 && feed.phase === 'sem_servidor') {
      txt = 'Sem servidor da corretora'; cls = 'pill bad'; tip = feed.text;
    } else if (!d.market_open) {
      txt = 'Mercado fechado'; cls = 'pill';
      tip = 'O ouro negocia de domingo 18h a sexta 17h (horário de Nova York), com pausa diária das 17h às 18h.';
    } else if (feed.live) {
      txt = 'Ao vivo'; cls = 'pill ok';
      tip = 'Último preço recebido há ' + age + '.';
    } else if (num(feed.delay_s) && feed.delay_s > 3 * 3600) {
      txt = 'Sem cotações há ' + age; cls = 'pill';
      tip = 'O mercado deveria estar aberto, mas não chegam preços novos (feriado?).';
    } else {
      txt = num(feed.delay_s) ? 'Atraso de ' + age : 'Mercado aberto'; cls = 'pill late';
      tip = 'As cotações do Yahoo chegam com cerca de 10 minutos de atraso. Com o MetaTrader 5 aberto os preços são os da corretora, ao vivo.';
    }
    if (d.source && d.source.id === 'yahoo' && feed.live) {
      tip += ' Os candles do Yahoo têm cerca de 10 minutos de atraso; o candle em formação é completado com o preço spot ao vivo.';
    }
    pm.className = cls;
    pm.lastElementChild.textContent = txt;
    pm.title = tip;

    // dados parados: nada de apresentar informacao antiga como se fosse atual
    var sb = $('stale-banner'), card = document.querySelector('.chart-card');
    if (mt5 && feed.stale) {
      sb.hidden = false;
      sb.textContent = feed.text + ' Análise em tempo real suspensa. Os candles mostrados são os últimos recebidos' +
        (q && num(q.time) ? ' (' + fmtClockS(q.time) + ').' : '.');
      card.classList.add('stale');
    } else {
      sb.hidden = true;
      card.classList.remove('stale');
    }
    var up = new Date().toLocaleTimeString('pt-BR');
    if (mt5 && num(state.offsetH)) {
      up += ' · corretora ' + serverClock(Date.now() / 1000) + ' (UTC' + (state.offsetH >= 0 ? '+' : '−') + trimNum(Math.abs(state.offsetH), 1) + ')';
    }
    setText('updated', up);
  }

  function renderSource() {
    var d = state.data, s = d.source || { id: 'yahoo' }, m = d.mt5 || {};
    var pill = $('pill-src'), mt5 = s.id === 'mt5';
    var broker = String(s.broker || '').split(' ')[0] || 'Corretora';
    var bad = mt5 && d.feed && d.feed.stale;
    pill.className = 'pill' + (mt5 ? (bad ? ' bad' : ' ok') : ' late');
    pill.lastElementChild.textContent = mt5 ? broker + ' · ' + s.symbol + (s.demo ? ' (demo)' : m.account_mode === 'real' ? ' (real)' : '')
      : 'Referência externa · GC=F';
    var off = num(m.utc_offset_h) ? 'UTC' + (m.utc_offset_h >= 0 ? '+' : '−') + fmtN(Math.abs(m.utc_offset_h), 0) : '?';
    pill.title = mt5
      ? 'Cotações da corretora via MetaTrader 5 (somente leitura, nenhuma ordem é enviada). Servidor: ' +
        (m.server || '?') + '. Fuso do servidor: ' + off + ' (' + (m.offset_source || '?') + ').'
      : 'Futuro de ouro da COMEX via Yahoo Finance, escolhido por você. NÃO são os preços da sua corretora. MetaTrader 5: ' +
        (m.status || 'não verificado') + '.';
    var wrap = $('spot-wrap');
    $('spot').disabled = mt5;
    wrap.className = 'chk' + (mt5 ? ' disabled' : '');
    wrap.title = mt5 ? 'Os preços da corretora já são spot: não há basis a descontar.'
      : 'Desconta o basis do futuro para aproximar o XAUUSD da corretora';
    setText('src-note', 'Dados: ' + (mt5 ? (s.broker || 'corretora') + ' via MetaTrader 5 (' + s.symbol + ')'
      : 'Yahoo Finance (GC=F)' + (d.feed && d.feed.live ? ' + spot ao vivo' : '')) + ' · Modelo: TimesFM 2.5, Google Research');

    // spread real da corretora, quando o MetaTrader 5 informa
    var hint = $('sp-hint');
    if (mt5 && num(m.spread) && m.spread > 0 && Math.abs(m.spread - S.sp) >= 0.01) {
      hint.hidden = false;
      hint.textContent = 'Spread agora na corretora: ' + fmt(m.spread) + '. ';
      var b = document.createElement('button');
      b.type = 'button';
      b.textContent = 'usar este valor';
      b.addEventListener('click', function () { S.sp = Math.min(LIMITS.sp[1], m.spread); changed(true); });
      hint.appendChild(b);
    } else {
      hint.hidden = true;
    }
  }

  function upcomingHighImpact(fromSec, toSec) {
    var now = Date.now() / 1000;
    return state.calendar.filter(function (ev) {
      return ev.impact === 'alto' && ev.time >= now + fromSec && ev.time <= now + toSec;
    })[0] || null;
  }

  function renderSignal() {
    var d = state.data, p = d.forecast ? d.plan : null, badge = $('sig-dir'), card = $('card-signal');
    var ids = ['sig-entry', 'sig-target', 'sig-stop', 'sig-exit-t', 'sig-rr', 'sig-be', 'sig-cost'];
    var subs = ['sig-entry-t', 'sig-target-d', 'sig-stop-d', 'sig-rr-sub', 'sig-cost-sub'];
    if (!p) {
      badge.className = 'badge';
      card.className = 'card';
      badge.textContent = d.model.ready ? 'SEM VIÉS' : 'AGUARDANDO';
      setText('sig-sub', '');
      ids.forEach(function (id) { $(id).textContent = '—'; });
      subs.forEach(function (id) { setText(id, ''); });
      $('sig-rr').className = '';
      setText('sig-note', d.model.ready
        ? 'A mediana prevista termina no mesmo preço de agora: o modelo não aponta direção. Escolha Compra ou Venda para avaliar um plano seu.'
        : (d.model.error ? 'O modelo não carregou: ' + d.model.error
          : 'O modelo está sendo carregado. Na primeira execução ele é baixado (cerca de 900 MB).'), 'note');
      return;
    }
    var long = p.dir === 'long', sgn = long ? 1 : -1;
    var active = p.tradable;
    badge.className = 'badge ' + (active ? p.dir : '');
    card.className = 'card ' + (active ? p.dir : '');
    var drift = 'mediana ' + signed(p.drift) + ' em ' + horizonLabel(d) + ' (' + fmtN(p.drift_atr, 2) + '× ATR)';
    if (p.manual) {
      // direcao escolhida pelo usuario: e uma operacao dele, avaliada pelo painel
      badge.textContent = long ? 'COMPRA' : 'VENDA';
      setText('sig-sub', 'sua escolha · ' + (p.agrees === true ? 'o modelo aponta para o mesmo lado'
        : p.agrees === false ? 'o modelo aponta para o lado contrário' : 'o modelo está neutro'));
    } else {
      // direcao do modelo: e um vies estatistico, nao uma ordem
      badge.textContent = active ? (long ? 'VIÉS DE ALTA' : 'VIÉS DE BAIXA') : 'SEM VIÉS';
      setText('sig-sub', active ? drift : 'movimento previsto pequeno · ' + drift);
    }
    setText('sig-entry', fmt(p.entry));
    setText('sig-entry-t', 'agora, a mercado');
    setText('sig-target', fmt(p.target));
    setText('sig-target-d', signed(sgn * p.reward) + ' · ' + trimNum(p.rr, 2) + '× o risco');
    setText('sig-stop', fmt(p.stop));
    setText('sig-stop-d', signed(-sgn * p.risk) + ' · ' + trimNum(d.params.sm, 2) + '× ATR');
    setText('sig-exit-t', fmtTime(p.exit_time, d.tf));
    setText('sig-rr', '1 : ' + trimNum(p.rr, 2), p.rr >= 1.5 ? 'good' : (p.rr < 1 ? 'bad' : ''));
    setText('sig-rr-sub', p.rr >= 1.5 ? 'favorável' : (p.rr < 1 ? 'desfavorável' : 'equilibrado'));
    setText('sig-be', pct(p.breakeven));
    setText('sig-cost', fmtN(p.spread_r, 2) + 'R');
    setText('sig-cost-sub', pct(p.spread_r, 1) + ' do risco');

    var notes = [], warn = false;
    if (!p.manual && !active) {
      notes.push('O movimento previsto é menor que o filtro (' + trimNum(d.params.k, 2) + '× ATR): o modelo não indica direção agora. O desenho esmaecido mostra como ficaria o plano na direção para onde a mediana pende.');
    }
    if (p.target_zone === 'fora') {
      notes.push('O alvo está fora da faixa de 80% prevista para este prazo: é ambicioso para o horizonte escolhido.');
    }
    if (p.spread_r >= 0.1) {
      notes.push('O spread consome ' + pct(p.spread_r) + ' do risco: com stop tão curto, o custo pesa muito.');
      warn = true;
    }
    var ev = upcomingHighImpact(-300, 3600);
    if (ev) {
      notes.push('Indicador de alto impacto às ' + fmtClock(ev.time) + ' (' + eventName(ev.title) + '): evite entrar perto do horário.');
      warn = true;
    }
    if (btMatches() && bt.key === btKey() && bt.data.summary.n >= 10) {
      var s = bt.data.summary;
      notes.push('No histórico: acerto de ' + pct(s.win_rate) + ' (precisa de ' + pct(p.breakeven) + '), resultado médio ' +
        signed(s.avg_r, 2) + 'R por operação' + (s.verdict === 'zero' ? ', sem evidência de vantagem.'
          : s.verdict === 'neg' ? ', negativo de forma consistente.' : s.verdict === 'few' ? ' (poucas operações).' : '.'));
    }
    setText('sig-note', notes.join(' '), 'note' + (warn ? ' warn' : ''));
  }

  function renderRisk() {
    var d = state.data, p = d && d.forecast ? d.plan : null;
    var rows = ['rk-lots', 'rk-loss', 'rk-gain'];
    if (!p) {
      rows.forEach(function (id) { setText(id, '—', ''); });
      setText('rk-note', 'O cálculo aparece quando houver um plano.');
      return;
    }
    if (!(S.bal > 0)) {
      rows.forEach(function (id) { setText(id, '—', ''); });
      setText('rk-note', 'Informe o saldo para calcular o lote que arrisca só ' + trimNum(S.riskPct, 2) + '% por operação.');
      return;
    }
    var budget = S.bal * S.riskPct / 100;
    var lossPerLot = (p.risk + S.sp) * S.contract;          // perda por lote se o stop for atingido, com spread
    var lots = Math.floor(budget / lossPerLot * 100 + 1e-9) / 100;
    if (lots < 0.01) {
      var minLoss = 0.01 * lossPerLot;
      setText('rk-lots', 'abaixo de 0,01', 'bad');
      setText('rk-loss', usd(minLoss) + ' com 0,01', 'bad');
      setText('rk-gain', '—', '');
      setText('rk-note', 'Com este stop, o lote mínimo (0,01) arrisca ' + pct(minLoss / S.bal, 1) + ' do saldo, acima do seu limite de ' +
        trimNum(S.riskPct, 2) + '%. Use um stop menor, um período menor, ou não opere.');
      return;
    }
    var loss = lots * lossPerLot, gain = lots * Math.max(0, p.reward - S.sp) * S.contract;
    setText('rk-lots', fmtN(lots, 2), '');
    setText('rk-loss', '−' + usd(loss) + '  (' + pct(loss / S.bal, 1) + ')', 'bad');
    setText('rk-gain', '+' + usd(gain), 'good');
    setText('rk-note', 'Com ' + fmtN(lots, 2) + ' lote, cada US$ 1 de movimento do ouro vale ' + usd(lots * S.contract) +
      '. Valores já com o spread de ' + fmt(S.sp) + '.');
  }

  function renderForecast() {
    var d = state.data, fc = d.forecast;
    setText('fc-h', d.horizon + ' barras de ' + TF_LABEL[d.tf]);
    if (!fc || !fc.q.length) {
      ['fc-med', 'fc-80', 'fc-40', 'fc-end'].forEach(function (id) { setText(id, '—'); });
      return;
    }
    var q = fc.q[fc.q.length - 1];
    setText('fc-med', fmt(q[4]) + '  (' + signed(q[4] - d.last) + ')');
    setText('fc-80', fmt(q[0]) + ' – ' + fmt(q[8]));
    setText('fc-40', fmt(q[2]) + ' – ' + fmt(q[6]));
    setText('fc-end', fmtTime(fc.times[fc.times.length - 1], d.tf));
  }

  // ---------------------------------------------------------------- backtest
  function btKey() { return query() + '|' + sourceKey(state.data); }

  function renderBacktest() {
    var status = $('bt-status'), out = $('bt-out'), d = state.data;
    var fresh = bt.data && bt.key === btKey();
    status.innerHTML = '';
    if (bt.running) {
      var sp = document.createElement('span');
      sp.className = 'spinner';
      status.appendChild(sp);
      status.appendChild(document.createTextNode(bt.data ? 'Recalculando com os novos parâmetros…'
        : 'Testando este plano em centenas de janelas passadas. Na primeira vez leva até 1 minuto.'));
      status.hidden = false;
    } else if (bt.error && !fresh) {
      status.textContent = 'Não foi possível calcular o histórico: ' + bt.error;
      status.hidden = false;
    } else if (!bt.data) {
      status.textContent = d && d.model.ready ? 'Preparando…' : 'Aguardando o modelo…';
      status.hidden = false;
    } else {
      status.hidden = true;
    }
    if (!bt.data) { out.hidden = true; return; }
    out.hidden = false;
    out.style.opacity = fresh ? '1' : '0.5';
    var r = bt.data, s = r.summary, c = r.calibration, dir = r.direction, p = r.params;
    var manual = p.side !== 'auto';
    setText('bt-n', r.windows + ' · ' + fmtDate(r.from, r.tf) + ' a ' + fmtDate(r.to, r.tf));
    setText('bt-trades', s.n + (s.n ? ' · ' + s.targets + ' alvo, ' + s.stops + ' stop' + (s.timeouts ? ', ' + s.timeouts + ' prazo' : '') : ''));
    var be = num(s.spread_r) ? (1 + s.spread_r) / (1 + p.rr) : null;
    setText('bt-win', s.n ? pct(s.win_rate) + (be !== null ? '  (precisa de ' + pct(be) + ')' : '') : '—',
      s.n && be !== null ? (s.win_rate >= be ? '' : 'bad') : '');
    var avg = $('bt-avg');
    avg.className = s.verdict === 'pos' ? 'good' : s.verdict === 'neg' ? 'bad' : '';
    avg.textContent = s.n ? signed(s.avg_r, 2) + ' R' : '—';
    if (s.n && num(s.ci_lo)) {
      var sm = document.createElement('small');
      sm.textContent = 'entre ' + signed(s.ci_lo, 2) + ' e ' + signed(s.ci_hi, 2) + ' (95%)';
      avg.appendChild(sm);
    }
    setText('bt-total', s.n ? signed(s.total_r, 1) + ' R' : '—', '');
    var de = $('bt-dir');
    de.textContent = dir.n ? pct(dir.acc) + ' de ' + dir.n : '—';
    if (dir.n && num(dir.ci_lo)) {
      var sm2 = document.createElement('small');
      sm2.textContent = 'entre ' + pct(dir.ci_lo) + ' e ' + pct(dir.ci_hi) + ' (95%)';
      de.appendChild(sm2);
    }
    setText('bt-coin', num(r.reference.coin) ? signed(r.reference.coin, 2) + ' R' : '—');
    setText('bt-cov', pct(c.coverage80));

    var notes = [], cls = 'note verdict';
    if (!s.n) {
      notes.push('Nenhuma janela passou do filtro: o modelo raramente prevê um movimento desse tamanho. Diminua o filtro para ver o histórico da direção do modelo.');
    } else if (s.verdict === 'few') {
      notes.push('Só ' + s.n + (s.n === 1 ? ' operação passou' : ' operações passaram') + ' do filtro neste histórico: é pouco para qualquer conclusão.');
    } else if (s.verdict === 'neg') {
      cls += ' neg';
      notes.push('Este plano perdeu dinheiro no histórico de forma consistente (todo o intervalo de confiança está abaixo de zero).');
    } else if (s.verdict === 'pos') {
      cls += ' pos';
      notes.push('Resultado positivo neste histórico. Amostras assim enganam com facilidade: antes de usar dinheiro real, acompanhe em conta demo por algumas semanas e veja se se repete.');
    } else {
      notes.push('O resultado médio não se distingue de zero (o intervalo de confiança inclui o zero): este plano não mostrou vantagem no histórico.');
    }
    if (!manual && dir.n && num(dir.ci_lo)) {
      if (dir.ci_lo <= 0.5 && dir.ci_hi >= 0.5) {
        notes.push('A direção do modelo acertou ' + pct(dir.acc) + ' das vezes, o que não se distingue de cara ou coroa.');
      } else if (dir.ci_hi < 0.5) {
        notes.push('A direção do modelo acertou só ' + pct(dir.acc) + ' das vezes, pior que cara ou coroa neste histórico.');
      } else {
        notes.push('A direção do modelo acertou ' + pct(dir.acc) + ' das vezes, acima de cara ou coroa neste histórico.');
      }
    }
    if (manual) {
      notes.push('Com a direção fixa, este é o resultado de ' + (p.side === 'long' ? 'comprar' : 'vender') + ' em todas as janelas, sem usar a previsão: ele reflete a tendência que o ouro teve no período, não uma capacidade de prever.');
    }
    if (Math.abs(c.coverage80 - 0.8) > 0.08) {
      notes.push(c.coverage80 < 0.8 ? 'As faixas ficaram estreitas demais neste período.' : 'As faixas ficaram largas demais neste período.');
    }
    setText('bt-note', notes.join(' '), cls);
  }

  function maybeRunBacktest() {
    var d = state.data;
    if (!d || !d.model.ready || !d.forecast || bt.running) return;
    var key = btKey(), now = Date.now();
    if (bt.key === key && bt.data && now - bt.at < 30 * 60 * 1000) return;   // ja temos, e recente
    if (bt.key === key && bt.error && now < bt.retryAt) return;              // falhou ha pouco
    bt.running = true;
    renderBacktest();
    getJson('/api/backtest?' + query()).then(function (res) {
      bt.data = res; bt.error = null; bt.at = Date.now();
    }).catch(function (e) {
      bt.error = e.message; bt.retryAt = Date.now() + 60000;
    }).then(function () {
      bt.key = key;
      bt.running = false;
      renderBacktest();
      if (state.data) { renderPastMarkers(); renderSignal(); }
      if (btKey() !== key) maybeRunBacktest();   // parametros mudaram enquanto calculava
    });
  }

  // ------------------------------------------------------------------ agenda
  var EVENT_NAMES = [
    [/^Non-Farm Employment Change$/i, 'Payroll (empregos)'], [/^ADP Non-Farm/i, 'Empregos ADP'],
    [/^Unemployment Rate$/i, 'Taxa de desemprego'], [/^Average Hourly Earnings/i, 'Salário médio por hora'],
    [/^Unemployment Claims$/i, 'Pedidos de seguro-desemprego'], [/^JOLTS/i, 'Vagas em aberto (JOLTS)'],
    [/^Core CPI m\/m$/i, 'Núcleo da inflação (CPI) no mês'], [/^CPI m\/m$/i, 'Inflação ao consumidor (CPI) no mês'], [/^CPI y\/y$/i, 'Inflação ao consumidor (CPI) em 12 meses'],
    [/^Core PPI m\/m$/i, 'Núcleo da inflação ao produtor (PPI)'], [/^PPI m\/m$/i, 'Inflação ao produtor (PPI) no mês'],
    [/^Core PCE Price Index/i, 'Núcleo do PCE (inflação do Fed)'],
    [/^Federal Funds Rate$/i, 'Decisão de juros do Fed'], [/^FOMC Statement$/i, 'Comunicado do Fed'],
    [/^FOMC Press Conference$/i, 'Coletiva do Fed'], [/^FOMC Meeting Minutes$/i, 'Ata do Fed'], [/^FOMC Economic Projections$/i, 'Projeções do Fed'],
    [/^Fed Chair .* (Speaks|Testifies)$/i, 'Fala do presidente do Fed'],
    [/^Core Retail Sales/i, 'Núcleo das vendas no varejo'], [/^Retail Sales/i, 'Vendas no varejo'],
    [/^ISM Manufacturing PMI$/i, 'ISM da indústria'], [/^ISM Services PMI$/i, 'ISM de serviços'],
    [/^Advance GDP q\/q$/i, 'PIB (1ª estimativa)'], [/^Prelim GDP q\/q$/i, 'PIB (2ª estimativa)'], [/^Final GDP q\/q$/i, 'PIB (final)'],
    [/UoM Consumer Sentiment/i, 'Confiança do consumidor (Michigan)'], [/^CB Consumer Confidence$/i, 'Confiança do consumidor'],
    [/^Bank Holiday$/i, 'Feriado nos EUA']
  ];
  function eventName(title) {
    for (var i = 0; i < EVENT_NAMES.length; i++) if (EVENT_NAMES[i][0].test(title)) return EVENT_NAMES[i][1];
    var m = /^FOMC Member (\S+) Speaks$/i.exec(title);
    return m ? 'Fala de ' + m[1] + ' (Fed)' : title;
  }

  function renderCalendar() {
    var now = Date.now() / 1000, list = $('cal-list');
    var evs = state.calendar.filter(function (e) { return e.time > now - 3 * 3600; }).slice(0, 8);
    $('card-cal').hidden = evs.length === 0;
    list.innerHTML = '';
    evs.forEach(function (e) {
      var li = document.createElement('li');
      var mins = (e.time - now) / 60;
      li.className = e.impact + (mins < -5 ? ' past' : '') + (mins >= -5 && mins <= 60 ? ' soon' : '');
      var dot = document.createElement('i');
      dot.title = 'Impacto ' + (e.impact === 'alto' ? 'alto' : 'médio');
      var what = document.createElement('span');
      what.className = 'what';
      what.textContent = eventName(e.title);
      what.title = e.title + (e.forecast ? ' · previsão ' + e.forecast : '') + (e.previous ? ' · anterior ' + e.previous : '');
      var when = document.createElement('span');
      when.className = 'when';
      var dt = new Date(e.time * 1000);
      var sameDay = dt.toDateString() === new Date().toDateString();
      when.textContent = (sameDay ? 'hoje' : dt.toLocaleDateString('pt-BR', { weekday: 'short', day: '2-digit', month: '2-digit' })) + ' ' + fmtClock(e.time) +
        (mins >= 0 && mins <= 90 ? ' · em ' + Math.max(1, Math.round(mins)) + ' min' : '');
      li.appendChild(dot); li.appendChild(what); li.appendChild(when);
      list.appendChild(li);
    });
    // aviso em destaque na janela de 15 min antes ate 15 min depois
    var near = state.calendar.filter(function (e) { return e.impact === 'alto' && e.time - now <= 900 && now - e.time <= 900; })[0];
    var nb = $('news-banner');
    if (near) {
      var m2 = Math.round((near.time - now) / 60);
      nb.hidden = false;
      nb.textContent = eventName(near.title) + (m2 > 0 ? ' em ' + m2 + ' min' : m2 === 0 ? ' agora' : ' saiu há ' + (-m2) + ' min') +
        ' (' + fmtClock(near.time) + '). Perto de indicadores de alto impacto o spread abre e o stop pode escorregar: evite abrir posição.';
    } else {
      nb.hidden = true;
    }
  }

  function loadCalendar() {
    if (Date.now() - state.calendarAt < 30 * 60 * 1000) return;
    state.calendarAt = Date.now();
    getJson('/api/calendar').then(function (res) {
      state.calendar = Array.isArray(res.events) ? res.events : [];
      renderCalendar();
      if (state.data) { render(); renderSignal(); }
    }).catch(function () { state.calendarAt = Date.now() - 25 * 60 * 1000; });   // tenta de novo em 5 min
  }

  function banner(text, isError) {
    var b = $('banner');
    if (!text) { b.hidden = true; return; }
    b.hidden = false;
    b.className = 'banner' + (isError ? ' error' : '');
    b.textContent = text;
  }

  // ------------------------------------------------------- painel de cenarios
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); return node; }
  function cap(t) { t = String(t || ''); return t.charAt(0).toUpperCase() + t.slice(1); }
  function dirClass(d) { return d > 0 ? 'up' : d < 0 ? 'down' : ''; }
  function labelled(tag, label, text) {       // <p><b>Rotulo:</b> texto</p>
    var p = el(tag);
    p.appendChild(el('b', '', label + ' '));
    p.appendChild(document.createTextNode(text));
    return p;
  }
  function kvRow(dl, name, value, sub) {
    var row = el('div');
    row.appendChild(el('dt', '', name));
    row.appendChild(el('dd', '', value));
    row.appendChild(el('dd', 'sub', sub || ''));
    dl.appendChild(row);
  }
  function checkList(items, cls) {
    var ul = el('ul', 'checks');
    items.forEach(function (t) { ul.appendChild(el('li', cls, t)); });
    return ul;
  }

  function renderScenario() {
    var d = state.data, sc = d && d.scenario, an = d && d.analysis;
    setText('sum-tf', d ? TF_LABEL[d.tf] : '');
    var badge = $('sum-stance');
    if (!sc || !an) {
      badge.className = 'badge'; badge.textContent = '—';
      setText('sum-headline', d ? 'Dados insuficientes para a análise de estrutura neste período.' : 'Carregando a análise…');
      ['sum-trend', 'sum-dir', 'sum-mtf', 'sum-conf'].forEach(function (id) { setText(id, '—'); });
      ['sc-buy', 'sc-sell', 'sc-wait', 'dims', 'levels-box', 'sum-meter'].forEach(function (id) { clear($(id)); });
      $('sum-blockers').hidden = true;
      return;
    }
    var sm = sc.summary, st = sm.stance;
    badge.className = 'badge ' + (st === 'buy' ? 'long' : st === 'sell' ? 'short' : 'wait');
    badge.textContent = st === 'buy' ? 'COMPRADOR' : st === 'sell' ? 'VENDEDOR' : 'AGUARDAR';
    setText('sum-headline', sm.headline);
    var bl = clear($('sum-blockers'));
    bl.hidden = !sc.blockers.length;
    sc.blockers.forEach(function (b) { bl.appendChild(el('li', '', b.text)); });

    setText('sum-trend', cap(sm.trend.detail), 'wrap ' + dirClass(sm.trend.dir));
    var dd = $('sum-dir');
    dd.className = 'wrap ' + dirClass(sm.direction.dir);
    dd.textContent = cap(sm.direction.label);
    dd.appendChild(el('small', '', sm.direction.why));
    var mt = clear($('sum-mtf'));
    (d.mtf || []).forEach(function (m) {
      var up = m.dir === 'up', dn = m.dir === 'down', main = m.tf === d.tf, conf = m.tf === TF_NEXT[d.tf];
      var chip = el('span', 'tfchip ' + (up ? 'up' : dn ? 'down' : '') + (main ? ' cur' : '') + (conf ? ' conf' : ''),
        TF_SHORT[m.tf] + ' ' + (up ? '▲' : dn ? '▼' : '—'));
      chip.title = TF_LABEL[m.tf] + (m.role ? ' (' + m.role + ')' : '') + ': estrutura em ' + (up ? 'alta' : dn ? 'baixa' : 'aberto') +
        (main ? '. Período principal desta análise.' : conf ? '. Tempo maior usado na confirmação.' : '.');
      mt.appendChild(chip);
    });
    if (!mt.firstChild) mt.textContent = '—';
    var day = d.day, rngDay = day ? day.high - day.low : null;
    setText('sum-vol', 'ATR(14) ' + fmt(d.atr) + (num(rngDay) ? ' · dia ' + fmt(rngDay) +
      (d.atr > 0 && d.tf === '1d' ? '' : '') : ''), 'wrap');
    var dvg = $('sum-diverge');
    dvg.hidden = !sc.divergence;
    dvg.textContent = sc.divergence ? sc.divergence.text : '';
    var cf = sm.confidence, side = st !== 'wait' ? st : cf.side;
    setText('sum-conf', cf.points + ' de ' + cf.max + ' confirmações · ' + (cf.level === 'nenhuma' ? 'sem gatilho' : cf.level) +
      (st === 'wait' && side ? (side === 'buy' ? ' · lado comprador' : ' · lado vendedor') : ''), 'wrap');
    var meter = clear($('sum-meter'));
    meter.className = 'meter ' + (side === 'sell' ? 'sell' : 'buy');
    for (var i = 0; i < cf.max; i++) meter.appendChild(el('i', i < cf.points ? 'on' : ''));
    setText('sum-conf-note', cf.text);

    sc.scenarios.forEach(function (s) {
      var old = $('sc-' + s.id).querySelector('details');
      var wasOpen = !!(old && old.open);
      var box = clear($('sc-' + s.id));
      box.className = 'card scen ' + s.id + (s.prevails ? ' prevails' : ' faded');
      var head = el('div', 'scen-head');
      head.appendChild(el('h3', '', s.title));
      if (s.prevails) head.appendChild(el('span', 'chip on', 'prevalece agora'));
      if (s.id !== 'wait') {
        var cls = s.blocked ? 'bad' : s.state === 'ativo' ? 'ok' : s.state === 'sem_gatilho' ? '' : 'warn';
        head.appendChild(el('span', 'chip ' + cls, s.state_label));
        var pts = el('span', 'chip', s.points + '/' + s.max);
        pts.title = 'Confirmações a favor deste lado';
        head.appendChild(pts);
      }
      box.appendChild(head);
      if (s.id === 'wait') {
        box.appendChild(checkList(s.reasons, 'dot'));
        if (s.watch.length) {
          box.appendChild(labelled('p', 'O que observar:', ''));
          var ul = el('ul', 'plain');
          s.watch.forEach(function (w) { ul.appendChild(el('li', '', w)); });
          box.appendChild(ul);
        }
        return;
      }
      if (s.setup) box.appendChild(labelled('p', 'Setup:', s.setup + '.'));
      box.appendChild(labelled('p', 'Gatilho:', s.trigger));
      if (s.entry && num(s.stop)) {
        var dl = el('dl', 'kv');
        kvRow(dl, 'Região de entrada', fmt(s.entry.lo) + ' – ' + fmt(s.entry.hi), 'referência ' + fmt(s.entry_ref));
        kvRow(dl, 'Stop técnico', fmt(s.stop), 'risco de ' + fmt(s.risk) + ' por onça');
        kvRow(dl, 'Alvo estimado', fmt(s.target), s.target_label || '');
        kvRow(dl, 'Risco : retorno', '1 : ' + trimNum(s.rr, 2), num(s.cost_r) ? 'spread = ' + pct(s.cost_r, 1) + ' do risco' : '');
        box.appendChild(dl);
      }
      if (s.invalid) box.appendChild(labelled('p', 'Invalidação:', s.invalid));
      if (s.confirm.length) box.appendChild(checkList(s.confirm, 'ok'));
      if (s.against.length) box.appendChild(checkList(s.against, 'no'));
      if (s.notes.length) box.appendChild(checkList(s.notes, 'dot'));
      if (s.missing.length) {
        var det = el('details', 'mini');
        det.open = wasOpen;
        det.appendChild(el('summary', '', 'O que falta (' + s.missing.length + ')'));
        det.appendChild(checkList(s.missing, 'miss'));
        box.appendChild(det);
      }
    });

    var dims = clear($('dims'));
    sc.dimensions.forEach(function (dm) {
      var row = el('div', 'dim'), head = el('div', 'dim-head');
      head.appendChild(el('span', 'arrow ' + (dm.dir > 0 ? 'up' : dm.dir < 0 ? 'down' : 'flat'), dm.dir > 0 ? '▲' : dm.dir < 0 ? '▼' : '—'));
      head.appendChild(el('b', '', dm.title));
      head.appendChild(el('span', 'lab', dm.label));
      row.appendChild(head);
      var ul = el('ul');
      dm.items.forEach(function (it) { ul.appendChild(el('li', dirClass(it.sign), it.text)); });
      row.appendChild(ul);
      dims.appendChild(row);
    });

    var tb = el('table', 'lv');
    function section(title, list, fmtRow) {
      var tr = el('tr'), th = el('th', '', title);
      th.colSpan = 3; tr.appendChild(th); tb.appendChild(tr);
      if (!list.length) {
        tr = el('tr'); var td = el('td', 'empty', 'nenhuma mapeada perto do preço'); td.colSpan = 3; tr.appendChild(td); tb.appendChild(tr);
        return;
      }
      list.forEach(function (x) {
        var r = fmtRow(x), row = el('tr');
        row.appendChild(el('td', '', r[0])); row.appendChild(el('td', 'num', r[1])); row.appendChild(el('td', 'far', r[2]));
        tb.appendChild(row);
      });
    }
    function liq(l) { return [l.label + (l.touches > 1 ? ' ×' + l.touches : ''), fmt(l.price), signed(l.price - d.last, 2)]; }
    function sr(z) { return [z.touches + (z.touches === 1 ? ' toque' : ' toques'), fmt(z.price), signed(z.price - d.last, 2)]; }
    section('Liquidez acima (stops de quem vendeu)', an.levels.above, liq);
    section('Liquidez abaixo (stops de quem comprou)', an.levels.below, liq);
    section('Resistências', an.sr.res, sr);
    section('Suportes', an.sr.sup, sr);
    clear($('levels-box')).appendChild(tb);
    var vol = an.volume || {};
    $('levels-box').appendChild(el('p', 'note small', vol.available
      ? 'Volume da última barra fechada: ' + (num(vol.rvol_last_closed) ? trimNum(vol.rvol_last_closed, 1) + '× o normal para o horário' : 'sem base de comparação') +
        (d.source && d.source.id === 'mt5' ? ' (volume em ticks da corretora).' : ' (contratos do futuro GC).')
      : 'Esta fonte não informa volume utilizável: as armadilhas são avaliadas só pelo preço.'));
  }

  function renderScenarioSuspended(message) {
    var badge = $('sum-stance');
    badge.className = 'badge bad'; badge.textContent = 'SUSPENSA';
    setText('sum-headline', 'Análise em tempo real suspensa: ' + message);
    ['sum-trend', 'sum-dir', 'sum-mtf', 'sum-conf', 'sum-vol'].forEach(function (id) { setText(id, '—'); });
    ['sc-buy', 'sc-sell', 'sc-wait', 'dims', 'levels-box', 'sum-meter', 'ind-rows'].forEach(function (id) { clear($(id)); });
    $('sum-blockers').hidden = true;
    $('sum-diverge').hidden = true;
    setText('sum-conf-note', 'Os cenários voltam sozinhos quando os preços da corretora voltarem.');
  }

  // ------------------------------------------------------------ indicadores
  function renderIndicators() {
    var d = state.data, ind = d && d.analysis ? d.analysis.indicators : null, dl = clear($('ind-rows'));
    setText('ind-tf', d ? TF_LABEL[d.tf] + ' · última barra fechada' : '');
    function row(name, value, cls, sub) {
      var r = el('div'), dd = el('dd', cls || '', value);
      r.appendChild(el('dt', '', name));
      if (sub) dd.appendChild(el('small', '', sub));
      r.appendChild(dd);
      dl.appendChild(r);
    }
    if (!ind) { row('Indicadores', 'sem dados suficientes'); return; }
    [['EMA 20', 'ema20'], ['EMA 50', 'ema50'], ['EMA 200', 'ema200']].forEach(function (e) {
      var v = ind[e[1]], above = ind.above[e[1]];
      row(e[0], num(v) ? fmt(v) : '—', above === true ? 'up' : above === false ? 'down' : '',
        above === true ? 'preço acima' : above === false ? 'preço abaixo' : 'poucas barras');
    });
    row('Alinhamento das médias', ind.ema_order === 'misturadas' ? 'sem alinhamento' : 'para ' + ind.ema_order,
      ind.ema_order === 'alta' ? 'up' : ind.ema_order === 'baixa' ? 'down' : '');
    row('RSI 14', num(ind.rsi) ? fmtN(ind.rsi, 1) : '—', ind.rsi_state === 'sobrecomprado' ? 'down' : ind.rsi_state === 'sobrevendido' ? 'up' : '',
      ind.rsi_state === 'neutro' ? 'entre 30 e 70' : ind.rsi_state);
    row('ATR 14', num(ind.atr) ? fmt(ind.atr) : '—', '', num(ind.atr_pct) ? fmtN(ind.atr_pct, 2) + '% do preço' : '');
    var dv = ind.divergences || [];
    if (!dv.length) row('Divergências de RSI', 'nenhuma recente');
    dv.slice().reverse().forEach(function (x) {
      row('Divergência de ' + (x.type === 'bear' ? 'baixa' : 'alta'), fmt(x.p1) + ' → ' + fmt(x.p2), x.type === 'bear' ? 'down' : 'up',
        'RSI ' + fmtN(x.r1, 0) + ' → ' + fmtN(x.r2, 0) + ' · há ' + x.age + ' barras');
    });
  }

  // ------------------------------------------------------------ aba MT5
  var PHASE = {
    ao_vivo: ['AO VIVO', 'long'], mercado_fechado: ['MERCADO FECHADO', ''], sem_ticks: ['SEM PREÇOS', 'bad'],
    sem_servidor: ['SEM SERVIDOR', 'bad'], desconectado: ['DESCONECTADO', 'bad'], sem_pacote: ['NÃO INSTALADO', 'bad']
  };

  function renderMt5Tab() {
    var d = state.data, sus = state.suspended;
    var m = sus ? (sus.payload.mt5 || {}) : (d ? d.mt5 || {} : {});
    var badge = $('conn-badge'), dl = clear($('conn-rows'));
    function row(name, value, sub) {
      if (value === null || value === undefined || value === '') return;
      var r = el('div'), dd = el('dd', 'wrap', String(value));
      r.appendChild(el('dt', '', name));
      if (sub) dd.appendChild(el('small', '', sub));
      r.appendChild(dd);
      dl.appendChild(r);
    }
    var usingYahoo = !sus && d && d.source && d.source.id !== 'mt5';
    var phase = sus ? (sus.payload.health || {}).phase : (d && d.feed ? d.feed.phase : null);
    if (usingYahoo) {
      badge.className = 'badge wait'; badge.textContent = 'REFERÊNCIA EXTERNA';
      setText('conn-text', 'Você escolheu a referência externa (Yahoo): não são os preços da sua corretora. MetaTrader 5: ' + (m.status || 'não verificado') + '.');
    } else {
      var ph = PHASE[phase] || ['—', ''];
      badge.className = 'badge ' + ph[1]; badge.textContent = ph[0];
      setText('conn-text', sus ? (sus.payload.health || {}).text || sus.payload.error : (d && d.feed ? d.feed.text : 'Verificando…'));
    }
    var t = m.terminal || {}, sp = m.spec || {};
    row('Terminal', t.name, num(t.build) ? 'versão (build) ' + t.build : '');
    row('Corretora', m.company, m.server ? 'servidor ' + m.server : '');
    row('Conta', m.account_mode ? 'conta ' + m.account_mode : null,
      m.account_mode === 'real' ? 'o painel só lê cotações; para estudo, uma conta demo basta' : '');
    row('Ouro na corretora', m.symbol, m.description || '');
    if (num(sp.digits)) row('Especificação', sp.digits + ' casas decimais', (num(sp.contract_size) ? 'contrato de ' + sp.contract_size + ' oz por lote' : '') +
      (num(sp.volume_min) ? ' · lote mínimo ' + String(sp.volume_min).replace('.', ',') : ''));
    var q = d && !sus ? d.quote : null, tk = d && !sus ? d.ticks : null;
    if (q && num(q.bid)) row('Cotação', fmt(q.bid) + ' / ' + fmt(q.ask), 'venda (bid) / compra (ask) · spread ' + fmt(q.spread));
    if (tk) row('Últimos 5 minutos', tk.ticks + ' ticks', 'spread médio ' + fmtN(tk.spread_avg, 2) + ' · máximo ' + fmt(tk.spread_max));
    if (num(m.utc_offset_h)) row('Relógio do servidor', 'UTC' + (m.utc_offset_h >= 0 ? '+' : '−') + trimNum(Math.abs(m.utc_offset_h), 1),
      'detectado por: ' + (m.offset_source || '?') + ' · agora ' + serverClockOf(m.utc_offset_h));
    if (num(m.last_tick_utc)) row('Último preço recebido', fmtClockS(m.last_tick_utc), 'há ' + fmtAge(Math.max(0, Date.now() / 1000 - m.last_tick_utc)));
    if (t.trade_allowed !== undefined && t.trade_allowed !== null) {
      row('Botão Algo Trading', t.trade_allowed ? 'ligado' : 'desligado', t.trade_allowed
        ? 'não é necessário para o painel; recomendo desligar no MetaTrader 5' : 'correto: o painel não negocia');
    }
    var v = d && !sus ? d.validation : null;
    setText('conn-valid', v ? 'Validação: ' + v.text + ' A referência serve só para conferir; nunca substitui o preço da corretora.' : '');
    var roles = clear($('roles')), map = d ? d.roles || {} : {};
    Object.keys(TF_SHORT).forEach(function (tf) {
      if (!map[tf]) return;
      var main = d && tf === d.tf, conf = d && tf === TF_NEXT[d.tf];
      var li = el('li', main ? 'main' : conf ? 'conf' : '');
      li.appendChild(el('b', '', TF_SHORT[tf]));
      li.appendChild(el('span', '', map[tf]));
      li.appendChild(el('span', 'tag', main ? 'principal' : conf ? 'confirmação' : ''));
      roles.appendChild(li);
    });
  }
  function serverClockOf(off) {
    var dt = new Date(Date.now() + Math.round(off * 3600) * 1000);
    return ('0' + dt.getUTCHours()).slice(-2) + ':' + ('0' + dt.getUTCMinutes()).slice(-2);
  }

  // ------------------------------------------------------------- noticias
  function fmtClockS(t) { return new Date(t * 1000).toLocaleTimeString('pt-BR'); }
  function whenText(t) {
    var now = Date.now() / 1000, dt = new Date(t * 1000), today = new Date();
    var y = new Date(today.getTime() - 86400000);
    var day = dt.toDateString() === today.toDateString() ? 'hoje'
      : dt.toDateString() === y.toDateString() ? 'ontem'
        : dt.toLocaleDateString('pt-BR', { weekday: 'short', day: '2-digit', month: '2-digit' });
    return day + ' ' + fmtClock(t) + ' (há ' + fmtAge(Math.max(1, now - t)) + ')';
  }
  function reactionText(it) {
    var r = it.reaction || {}, mv = signed(r.move, 2);
    if (r.state === 'a_favor') return 'Preço desde a publicação: ' + mv + ' em ' + r.minutes + ' min (' + trimNum(Math.abs(r.z), 1) + '× o normal): andou no sentido esperado.';
    if (r.state === 'contra') return 'Preço desde a publicação: ' + mv + ' em ' + r.minutes + ' min: andou no sentido CONTRÁRIO ao esperado. O mercado pode estar lendo de outra forma.';
    if (r.state === 'sem_reacao') return 'Preço praticamente parado desde a publicação (' + mv + ').' + (it.not_priced ? ' Alto impacto ainda não refletido no preço.' : '');
    if (r.state === 'moveu') return 'Preço andou ' + mv + ' desde a publicação (' + trimNum(Math.abs(r.z), 1) + '× o normal).';
    if (r.state === 'sem_dados') return 'Ainda sem cotação posterior à publicação para medir a reação.';
    return '';
  }

  function newsCard(it) {
    var box = el('article', 'news-item' + (it.relevance === 'alto' ? ' alto' : ''));
    var chips = el('div', 'chips');
    var rel = { alto: 'alta', 'médio': 'média', baixo: 'baixa' }[it.relevance] || it.relevance;
    chips.appendChild(el('span', 'chip ' + (it.relevance === 'alto' ? 'hi' : it.relevance === 'médio' ? 'warn' : ''), 'Relevância ' + rel));
    chips.appendChild(el('span', 'chip ' + (it.impact === 'positivo' ? 'pos' : it.impact === 'negativo' ? 'neg' : ''),
      (it.impact === 'positivo' ? '▲ positivo' : it.impact === 'negativo' ? '▼ negativo' : '◆ incerto') + ' para o ouro'));
    chips.appendChild(el('span', 'chip ' + (it.confirmed ? '' : 'warn'), it.stance_label));
    if (it.fresh) chips.appendChild(el('span', 'chip new', 'nova'));
    box.appendChild(chips);
    var a = el('a', 'title', it.title);
    if (/^https?:\/\//.test(it.link || '')) { a.href = it.link; a.target = '_blank'; a.rel = 'noopener noreferrer'; }
    box.appendChild(a);
    box.appendChild(el('div', 'meta', it.source + (it.n_sources > 1 ? ' + ' + (it.n_sources - 1) + (it.n_sources === 2 ? ' veículo' : ' veículos') : '') +
      ' · publicada ' + whenText(it.published)));
    var why = el('p', 'why');
    why.appendChild(el('b', '', it.label + '. '));
    why.appendChild(document.createTextNode(it.why));
    box.appendChild(why);
    box.appendChild(labelled('p', 'Possível consequência:', it.effect)).className = 'fx';
    (it.notes || []).forEach(function (n) { box.appendChild(el('p', 'nt', n)); });
    var rt = reactionText(it);
    if (rt) box.appendChild(el('p', 'react' + (it.not_priced || (it.reaction || {}).state === 'contra' ? ' flag' : ''), rt));
    if (it.chart && it.chart.text) {
      box.appendChild(labelled('p', 'Relação com o gráfico:', it.chart.text)).className =
        'rel' + (it.chart.state === 'diverge' ? ' diverge-n' : it.chart.state === 'a_favor' ? ' ok' : '');
    }
    return box;
  }

  function renderNewsPanel() {
    var nd = state.news, pill = $('pill-radar');
    if (!nd) return;
    var n = nd.news, radar = nd.radar || {}, now = Date.now() / 1000, st = $('radar-status');
    var stale = n.ready && now - n.last_run > 2.5 * n.period_s;
    if (!radar.enabled) {
      st.textContent = 'O monitor automático está desligado neste programa (radar_enabled em config.json).';
      pill.className = 'pill bad'; pill.lastElementChild.textContent = 'Notícias desligadas';
    } else if (!n.ready) {
      st.textContent = 'Primeira verificação das fontes em andamento…';
      pill.className = 'pill wait'; pill.lastElementChild.textContent = 'Notícias: verificando';
    } else {
      var left = Math.max(0, n.next_run - now);
      st.textContent = 'Última verificação às ' + fmtClockS(n.last_run) + ' · próxima em ' +
        (left >= 60 ? Math.floor(left / 60) + ' min ' : '') + Math.round(left % 60) + ' s · ' +
        n.sources_ok + ' de ' + n.sources_total + ' fontes responderam' + (radar.news_error ? ' · erro: ' + radar.news_error : '') + '.';
      var bad = n.sources_ok === 0 || stale;
      pill.className = 'pill ' + (bad ? 'bad' : n.sources_ok < n.sources_total ? 'late' : 'ok');
      pill.lastElementChild.textContent = bad ? 'Notícias sem resposta' : 'Notícias há ' + fmtAge(Math.max(1, now - n.last_run));
      pill.title = 'Monitor de notícias: verifica ' + n.sources_total + ' fontes a cada ' + Math.round(n.period_s / 60) +
        ' minutos, com o gráfico aberto ou não. ' + n.sources_ok + ' responderam na última verificação.';
    }

    var mc = clear($('macro'));
    ((nd.macro || {}).items || []).forEach(function (r) {
      var box = el('div', r.abrupt ? 'abrupt' : '');
      box.appendChild(el('span', '', r.name));
      box.appendChild(el('b', '', num(r.last) ? fmtN(r.last, r.id === 'us10y' ? 3 : 2) + (r.id === 'us10y' ? '%' : '') : '—'));
      var txt, cls = '';
      if (!num(r.last)) txt = r.error ? 'sem resposta' : 'aguardando';
      else if (r.stale) txt = 'parado desde ' + fmtClock(r.time);
      else if (num(r.chg30)) {
        txt = signed(r.chg30, r.kind === 'pct' ? 2 : 1) + (r.kind === 'pct' ? '%' : ' pb') + ' em 30 min' + (r.abrupt ? ' · brusco' : '');
        cls = r.gold_effect > 0 ? 'up' : r.gold_effect < 0 ? 'down' : '';
      } else txt = 'sem base de comparação';
      box.appendChild(el('small', cls, txt));
      box.title = r.name + (r.id === 'gold' ? '' : ': quando sobe forte, costuma pesar no ouro; quando cai forte, costuma ajudar.') +
        ' Fonte: Yahoo Finance (' + r.symbol + '), barras de 5 minutos.';
      mc.appendChild(box);
    });

    var bal = n.balance || {};
    setText('news-balance', n.ready ? 'Saldo das notícias das últimas ' + bal.window_h + ' h: ' + bal.label +
      ((bal.themes || []).length ? ' — ' + bal.themes.slice(0, 3).map(function (t) { return (t.sign > 0 ? '▲ ' : '▼ ') + t.label; }).join('; ') : '') +
      '. Serve de contexto: nunca gera entrada sozinho.' : '');

    var srcs = clear($('news-sources'));
    (n.sources || []).forEach(function (sr) {
      var li = el('li', sr.ok === false ? 'bad' : '');
      li.appendChild(el('span', '', sr.name));
      li.appendChild(el('span', '', sr.ok === false ? 'sem resposta (' + sr.error + ')' : sr.ok ? sr.kept + ' de ' + sr.items + ' aproveitadas' : 'aguardando'));
      srcs.appendChild(li);
    });
    var dr = n.dropped || {};
    setText('news-dropped', n.ready ? 'Descartadas na última verificação: ' + (dr.antiga || 0) + ' com mais de 36 h, ' + (dr.veiculo || 0) +
      ' de veículos fora da lista confiável, ' + (dr.irrelevante || 0) + ' sem relação direta com o ouro, ' + (dr.sem_data || 0) +
      ' sem data e ' + (dr.futuro || 0) + ' com data no futuro.' : '');

    var sig = n.last_run + '|' + n.count + '|' + S.nfilter + '|' + S.nhist + '|' + ((nd.chart_read || {}).text || '') + '|' + Math.floor(now / 60);
    if (sig === state.newsSig) return;
    state.newsSig = sig;
    var items = (n.items || []).filter(function (it) {
      return S.nfilter === 'all' || it.relevance === 'alto' || (S.nfilter === 'rel' && it.relevance === 'médio');
    });
    var list = clear($('news-list'));
    if (!items.length) {
      list.appendChild(el('div', 'empty-box', n.ready ? 'Nenhuma notícia neste filtro ' + (n.history ? 'nos últimos 7 dias.' : 'nas últimas 36 horas.')
        : 'Aguardando a primeira verificação…'));
    }
    items.slice(0, n.history ? 200 : 60).forEach(function (it) { list.appendChild(newsCard(it)); });
    setText('news-shown', n.ready ? items.length + ' de ' + n.count : '');
    var fresh = (n.items || []).filter(function (it) { return it.fresh && it.relevance !== 'baixo'; }).length;
    var cnt = $('news-count');
    cnt.hidden = !fresh; cnt.textContent = fresh;
  }

  function loadNews() {
    getJson('/api/news?tf=' + encodeURIComponent(S.tf) + '&src=' + S.src + (S.nhist ? '&history=1' : '')).then(function (res) {
      var had = state.news && state.news.news ? state.news.news.last_run : null;
      state.news = res;
      renderNewsPanel();
      if (state.data && res.news.last_run !== had) render();        // marca as noticias novas no grafico
    }).catch(function () { /* o proximo ciclo tenta de novo */ });
  }

  // --------------------------------------------------------------- alertas
  var audio = null;
  function beep() {
    try {
      var AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      audio = audio || new AC();
      var osc = audio.createOscillator(), gain = audio.createGain(), t = audio.currentTime;
      osc.type = 'sine'; osc.frequency.value = 880;
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(0.12, t + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.35);
      osc.connect(gain); gain.connect(audio.destination);
      osc.start(t); osc.stop(t + 0.4);
    } catch (e) { /* som bloqueado pelo navegador */ }
  }

  function toast(a) {
    var box = $('toasts'), t = el('div', 'toast');
    // no celular, um aviso por vez e por menos tempo: a tela e pequena e o grafico nao pode ficar coberto
    var compacto = !!(window.matchMedia && window.matchMedia('(max-width: 560px)').matches);
    t.appendChild(el('b', '', a.title));
    t.appendChild(el('span', '', a.text));
    t.addEventListener('click', function () { selectTab('alerts'); if (t.parentNode) box.removeChild(t); });
    box.appendChild(t);
    while (box.children.length > (compacto ? 1 : 4)) box.removeChild(box.firstChild);
    setTimeout(function () { if (t.parentNode) box.removeChild(t); }, compacto ? 8000 : 15000);
  }

  function announce(a) {
    toast(a);
    if (S.sound) beep();
    if ('Notification' in window && Notification.permission === 'granted') {
      try {
        var n = new Notification('Gold TFM · ' + a.title, { body: a.text, tag: 'goldtfm-' + a.seq });
        n.onclick = function () { window.focus(); selectTab('alerts'); n.close(); };
      } catch (e) { /* notificacao indisponivel */ }
    }
    if (S.tab !== 'alerts') state.unread += 1;
  }

  function renderNotifState() {
    var btn = $('notif-btn'), note = $('notif-note');
    if (!('Notification' in window)) {
      btn.disabled = true; btn.textContent = 'Notificações indisponíveis';
      note.textContent = 'Este navegador não oferece notificações. Os alertas aparecem aqui e no canto da tela.';
    } else if (Notification.permission === 'granted') {
      btn.disabled = true; btn.textContent = 'Notificações ativadas';
      note.textContent = 'Você será avisado pelo sistema enquanto esta página estiver aberta em alguma aba.';
    } else if (Notification.permission === 'denied') {
      btn.disabled = true; btn.textContent = 'Notificações bloqueadas';
      note.textContent = 'O navegador bloqueou as notificações desta página. Libere-as no cadeado ao lado do endereço para receber avisos do sistema.';
    } else {
      btn.disabled = false; btn.textContent = 'Ativar notificações';
      note.textContent = 'Sem as notificações do navegador, os alertas aparecem só nesta página (lista e aviso no canto da tela).';
    }
  }

  function renderAlertsPanel() {
    var r = state.radar || {}, st = $('alerts-status'), now = Date.now() / 1000;
    if (!state.alertsLoaded) st.textContent = 'Aguardando…';
    else if (!r.enabled) st.textContent = 'O monitor está desligado neste programa (radar_enabled em config.json): não há alertas automáticos.';
    else {
      var tfs = (r.alert_tfs || []).map(function (t) { return TF_SHORT[t] || t; }).join(', ');
      var srcTxt = r.src === 'mt5' ? 'MetaTrader 5' : 'referência externa';
      var bad = r.src === 'mt5' && r.phase && r.phase !== 'ao_vivo' && r.phase !== 'mercado_fechado';
      if (bad) st.textContent = 'Rotina de mercado ligada, mas sem preços confiáveis do MetaTrader 5: alertas técnicos suspensos até a conexão voltar. Notícias e agenda continuam.';
      else if (r.tech_error) st.textContent = 'Rotina de mercado ligada, mas a última checagem falhou: ' + r.tech_error + '. Nova tentativa em segundos.';
      else if (r.last_tech && now - r.last_tech < 240) st.textContent = 'Rotina de mercado (' + srcTxt + '): ' + tfs + ' verificados às ' + fmtClockS(r.last_tech) +
        '. Rotina de notícias: a cada 5 minutos, independente.';
      else st.textContent = 'Rotinas ligadas (' + srcTxt + '). Checagens técnicas pausadas com o mercado fechado; notícias e agenda continuam.';
    }
    var cnt = $('alerts-count');
    cnt.hidden = !state.unread; cnt.textContent = state.unread;
    var sig = state.alertSeq + '|' + state.alerts.length + '|' + S.ainfo + '|' + Math.floor(now / 60);
    if (sig === state.alertSig) return;
    state.alertSig = sig;
    var rows = state.alerts.filter(function (a) { return a.severity !== 'info' || S.ainfo; }).slice().reverse();
    var list = clear($('alerts-list'));
    if (!rows.length) list.appendChild(el('div', 'empty-box', 'Nenhum alerta desde que o programa foi aberto.'));
    rows.slice(0, 80).forEach(function (a) {
      var box = el('article', 'alert-item ' + a.severity), head = el('div', 'ah');
      head.appendChild(el('b', '', a.title));
      head.appendChild(el('span', '', whenText(a.time)));
      box.appendChild(head);
      box.appendChild(el('p', '', a.text));
      if (/^https?:\/\//.test(a.link || '')) {
        var link = el('a', '', 'abrir a notícia');
        link.href = a.link; link.target = '_blank'; link.rel = 'noopener noreferrer';
        box.appendChild(link);
      }
      list.appendChild(box);
    });
  }

  function loadAlerts() {
    getJson('/api/alerts?since=' + state.alertSeq).then(function (res) {
      if (res.seq < state.alertSeq) {             // o programa foi reiniciado: recomeca a lista
        state.alerts = []; state.alertSeq = 0; state.alertsLoaded = false; state.alertSig = null;
        loadAlerts();
        return;
      }
      var now = Date.now() / 1000, rows = res.alerts || [];
      var primeira = !state.alertsLoaded;
      state.alertsLoaded = true;
      state.alertSeq = res.seq;
      state.radar = res.radar;
      var recentes = [];
      rows.forEach(function (a) {
        state.alerts.push(a);
        // o que aconteceu com a pagina fechada entra so na lista, sem avalanche de avisos
        if ((a.severity !== 'info' || S.ainfo) && now - a.time <= 300) recentes.push(a);
      });
      if (primeira && recentes.length > 1) {          // ao abrir a pagina, so o mais recente aparece; o resto fica na aba
        if (S.tab !== 'alerts') state.unread += recentes.length - 1;
        recentes = recentes.slice(-1);
      }
      recentes.forEach(announce);
      if (state.alerts.length > 200) state.alerts = state.alerts.slice(-200);
      renderAlertsPanel();
    }).catch(function () { /* o proximo ciclo tenta de novo */ });
  }

  // ------------------------------------------------------------------- celular (Tailscale)
  function loadCelular() {
    // direto, sem getJson: o status traz o erro do modelo (quando houver), e o endereco nao depende dele
    fetch('/api/status', { cache: 'no-store' }).then(function (res) { return res.json(); }).then(function (r) {
      var url = r && r.celular;
      $('cel-on').hidden = !url;
      if (url) { $('cel-url').textContent = url; $('cel-url').href = url; }
    }).catch(function () { /* sem o endereco, o cartao so mostra o passo a passo */ });
  }

  // ------------------------------------------------------------------- scalp de US$ 8
  var scalp = { busy: false, at: 0, lab: null, labBusy: false };

  function horaLocal(hUtc) { var d = new Date(); d.setUTCHours(hUtc, 0, 0, 0); return d.getHours(); }
  function porLote(v, contrato) { return num(v) ? v * (contrato || 100) * 0.01 : null; }      // US$ com 0,01 lote
  function usdS(v) { return num(v) ? (v < 0 ? '−' : v > 0 ? '+' : '') + 'US$ ' + fmtN(Math.abs(v), 2) : '—'; }

  function loadScalp(force) {
    if (scalp.busy || (!force && Date.now() - scalp.at < 55000)) return;
    scalp.busy = true;
    // direto, sem getJson: sem o MT5 a resposta traz o motivo e, mesmo assim, o relatorio do robo
    fetch('/api/scalp', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (d) {
      scalp.at = Date.now();
      renderScalp(d);
    }).catch(function () {
      renderScalp({ agora: { ok: false, motivo: 'o servidor local não respondeu (o Gold TFM está aberto?)' }, robo: [] });
    }).then(function () { scalp.busy = false; });
  }

  function scalpRow(dl, label, value, sub, cls) {
    var div = el('div'), dd = el('dd', cls || '', value);
    div.appendChild(el('dt', '', label));
    if (sub) dd.appendChild(el('small', '', sub));
    div.appendChild(dd);
    dl.appendChild(div);
  }

  function renderScalp(d) {
    var ag = (d && d.agora) || {}, rows = clear($('sc-rows')), hours = clear($('sc-hours'));
    var badge = $('sc-badge'), contrato = d && d.contrato;
    if (d && d.error && !d.agora) ag = { ok: false, motivo: d.error };
    if (!ag.ok) {
      badge.className = 'badge wait'; badge.textContent = 'SEM DADOS';
      $('sc-head').textContent = ag.motivo || 'Sem os candles da corretora.';
      $('sc-hours-note').textContent = 'Esta aba só usa os preços do seu MetaTrader 5; nenhuma outra fonte os substitui.';
      clear($('sc-rand').tBodies[0]);
    } else {
      var agoraH = null;
      ag.por_hora.forEach(function (h) { if (h.hora_utc === ag.hora_utc) agoraH = h; });
      var med = agoraH && agoraH.mediana;
      badge.className = 'badge ' + (!num(med) ? 'wait' : med <= 15 ? 'long' : med <= 30 ? '' : 'wait');
      badge.textContent = !num(med) ? 'PARADO' : med <= 15 ? 'RÁPIDO' : med <= 30 ? 'NORMAL' : 'LENTO';
      $('sc-head').textContent = num(med) ? 'Nesta hora, o ouro costuma andar US$ 8 em cerca de ' + med + ' min.'
        : 'Nesta hora o ouro quase não anda US$ 8 (ou o mercado está fechado).';
      scalpRow(rows, 'Andar US$ 8 nesta hora (mediana)', num(med) ? med + ' min' : 'mais de 4 h',
               agoraH && num(agoraH.em_60) ? 'em até 1 hora: ' + pct(agoraH.em_60) + ' das vezes' : '');
      scalpRow(rows, 'Movimento por minuto (últimos 30)', usd(ag.amplitude_30),
               num(ag.amplitude_tipica) ? 'típico desta hora: ' + usd(ag.amplitude_tipica) : '');
      scalpRow(rows, 'Spread agora', usd(ag.spread), num(ag.custo_pct) ? fmtN(ag.custo_pct, 1) + '% do alvo de US$ 8, pago em toda operação' : '',
               num(ag.custo_pct) && ag.custo_pct > 6 ? 'down' : '');
      var lista = ag.por_hora.map(function (h) { return { h: h, local: horaLocal(h.hora_utc) }; });
      lista.sort(function (a, b) { return a.local - b.local; });
      lista.forEach(function (x) {
        var m = x.h.mediana, cell = el('div', !num(m) ? 'slow' : m <= 15 ? 'fast' : m <= 30 ? 'mid' : 'slow');
        if (x.h.hora_utc === ag.hora_utc) cell.className += ' now';
        cell.appendChild(el('b', '', x.local + 'h'));
        cell.appendChild(el('span', '', num(m) ? m + "'" : '—'));
        cell.title = 'Das ' + x.local + 'h às ' + ((x.local + 1) % 24) + 'h: ' + (num(m) ? 'mediana de ' + m + ' min' : 'raramente anda US$ 8') +
          (num(x.h.em_60) ? '; em até 1 hora ' + pct(x.h.em_60) + ' das vezes' : '');
        hours.appendChild(cell);
      });
      $('sc-hours-note').textContent = 'Minutos (mediana) para o preço andar US$ 8 para cima ou para baixo, em cada hora do dia (horário deste aparelho), nos últimos ' +
        ag.dias + ' dias. Verde: rápido. Laranja: lento ou mercado parado.';
      var tb = clear($('sc-rand').tBodies[0]);
      (ag.sorteio || []).forEach(function (r) {
        var tr = el('tr'), m = porLote(r.media, contrato);
        tr.appendChild(el('td', '', '8 / ' + fmtN(r.stop, 0)));
        tr.appendChild(el('td', 'num', pct(r.acerto)));
        tr.appendChild(el('td', 'num ' + (m < 0 ? 'down' : m > 0 ? 'up' : ''), usdS(m)));
        tr.appendChild(el('td', 'num', num(r.minutos) ? r.minutos + ' min' : '—'));
        tb.appendChild(tr);
      });
      var algumPositivo = (ag.sorteio || []).some(function (r) { return num(r.media) && r.media > 0; });
      $('sc-rand-note').textContent = 'Compra ou venda sorteada, em qualquer minuto dos últimos ' + ag.dias + ' dias, com o spread de cada candle (resultado com 0,01 lote). ' +
        (algumPositivo
          ? 'Um resultado positivo ao acaso vem do jeito que o preço andou nestes dias, não de vantagem: muda de um mês para outro. Com o tempo, entrar ao acaso perde o custo do spread.'
          : 'Com stop maior a taxa de acerto sobe, mas o resultado médio continua negativo: é o custo do spread. Uma regra só dá lucro se superar isso.');
    }
    renderRobo(d || {});
    $('sc-updated').textContent = 'Atualizado às ' + new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) +
      (d && d.symbol ? ' · ' + d.symbol + ' (MetaTrader 5)' : '');
  }

  function renderRobo(d) {
    var box = clear($('robo-list')), reps = d.robo || [];
    var demos = reps.filter(function (r) { return r.modo === 'demo'; }).length;
    $('robo-empty').hidden = reps.length > 0;
    if (!reps.length && d.pasta_robo) {
      $('robo-empty').textContent = 'Ainda não há relatório do robô (procurado em ' + d.pasta_robo + '). Quando ele operar no Testador de Estratégia ou numa conta demo, o resultado aparece aqui sozinho.';
    }
    if (demos > 1) {
      box.appendChild(el('p', 'note', 'Há ' + demos + ' testes na demo, um para cada combinação de ajustes. Quanto mais combinações você testar, maior a chance de uma delas passar só por sorte.'));
    }
    reps.forEach(function (r) {
      var div = el('div', 'robo-rep'), dl = el('dl', 'rows'), testador = r.modo === 'testador';
      var aMao = r.motivos ? r.motivos['a mao'] : 0;
      div.appendChild(el('h3', '', (testador ? 'Testador de Estratégia' : 'Conta demo') + ' · ' + r.regra));
      if (num(r.alvo) && num(r.stop)) scalpRow(dl, 'Alvo e stop', usd(r.alvo) + ' e ' + usd(r.stop));
      if (r.contas > 1) scalpRow(dl, 'Contas demo somadas', String(r.contas), 'todas com os mesmos ajustes');
      scalpRow(dl, 'Período', (r.de || '').slice(0, 16) + ' → ' + (r.ate || '').slice(0, 16));
      scalpRow(dl, 'Operações', String(r.n), r.motivos ? r.motivos.alvo + ' no alvo, ' + r.motivos.stop + ' no stop, ' +
               r.motivos['a mercado'] + ' a mercado' + (aMao ? ', ' + aMao + (aMao === 1 ? ' fechada' : ' fechadas') + ' à mão' : '') : '');
      scalpRow(dl, 'Acerto', pct(r.acerto));
      scalpRow(dl, 'Resultado médio', usdS(r.media), 'na moeda da conta, com o lote usado', r.media < 0 ? 'down' : r.media > 0 ? 'up' : '');
      scalpRow(dl, 'Resultado total', usdS(r.total), num(r.fl) ? 'fator de lucro ' + fmtN(r.fl, 2) + ' · t = ' + fmtN(r.t, 1) : 't = ' + fmtN(r.t, 1),
               r.total < 0 ? 'down' : r.total > 0 ? 'up' : '');
      div.appendChild(dl);
      if (r.texto) div.appendChild(el('p', 'note verdict ' + (r.veredito === 'passou' ? 'pos' : r.veredito === 'nao_aprovado' ? 'neg' : ''), r.texto));
      if (aMao) div.appendChild(el('p', 'note small', 'O que você fecha à mão entra no resultado, mas não é decisão do robô. Para julgar a regra, deixe-o trabalhar sozinho.'));
      if (demos > 1 && !testador && r.ajustes) div.appendChild(el('p', 'note small', 'Ajustes: ' + r.ajustes));
      if (testador) div.appendChild(el('p', 'note small', 'No testador, confira se a modelagem foi "Todos os ticks baseados em ticks reais". Cada teste novo substitui este relatório.'));
      box.appendChild(div);
    });
  }

  function runLab() {
    if (scalp.labBusy) return;
    scalp.labBusy = true;
    var btn = $('lab-run'), sum = $('lab-sum');
    btn.disabled = true; btn.textContent = 'Testando…';
    getJson('/api/scalp/lab').then(function (d) {
      scalp.lab = d;
      renderLab(d);
    }).catch(function (e) {
      sum.hidden = false; sum.className = 'note verdict neg'; sum.textContent = 'Não deu para rodar: ' + e.message;
      $('lab-tbl').hidden = true;
    }).then(function () { scalp.labBusy = false; btn.disabled = false; btn.textContent = 'Rodar o laboratório de novo'; });
  }

  function renderLab(d) {
    var sum = $('lab-sum'), tbl = $('lab-tbl'), tb = clear(tbl.tBodies[0]);
    sum.hidden = false;
    if (!d.ok) { sum.className = 'note verdict neg'; sum.textContent = d.motivo || 'Sem dados.'; tbl.hidden = true; return; }
    var per = new Date(d.de * 1000).toLocaleDateString('pt-BR') + ' a ' + new Date(d.ate * 1000).toLocaleDateString('pt-BR');
    sum.className = 'note verdict ' + (d.candidatas ? 'pos' : 'neg');
    sum.textContent = (d.candidatas === 1 ? '1 combinação passou nos critérios' :
                       d.candidatas ? d.candidatas + ' combinações passaram nos critérios' : 'Nenhuma combinação passou nos critérios') +
      ' de ' + per + ' (' + d.dias + ' dias, ' + d.symbol + '). Entradas sorteadas com stop de US$ 8 dariam ' +
      usdS(porLote(d.aleatorio && d.aleatorio['8'] && d.aleatorio['8'].media, d.contrato)) + ' por operação.' +
      (d.candidatas ? ' Candidata não é aprovada: teste na demo antes.' : '');
    var desc = {};
    (d.regras || []).forEach(function (r) { desc[r.id] = r.descricao; });
    d.linhas.forEach(function (x, i) {
      if (!i || d.linhas[i - 1].regra !== x.regra) {           // uma linha de titulo por regra
        var g = el('tr', 'grp'), td = el('td', '', x.nome);
        td.colSpan = 5;
        if (x.regra === d.padrao_regra) td.appendChild(el('i', '', 'padrão do robô'));
        if (desc[x.regra]) td.appendChild(el('small', '', desc[x.regra]));
        g.appendChild(td);
        tb.appendChild(g);
      }
      var tr = el('tr', x.robo ? 'robo' : ''), m = porLote(x.media, d.contrato);
      tr.appendChild(el('td', '', fmtN(x.stop, 0) + (x.robo ? ' ★' : '')));
      tr.appendChild(el('td', 'num', String(x.n)));
      tr.appendChild(el('td', 'num', pct(x.acerto)));
      tr.appendChild(el('td', 'num ' + (m < 0 ? 'down' : m > 0 ? 'up' : ''), usdS(m)));
      var v = el('td', 'ver' + (x.veredito === 'candidata' ? ' cand' : ''),
                 x.veredito === 'candidata' ? 'Candidata' : x.veredito === 'poucos' ? 'Poucos dados' : 'Sem vantagem');
      if (x.curto) v.appendChild(el('small', '', x.curto));
      v.title = x.texto;
      tr.appendChild(v);
      tb.appendChild(tr);
    });
    tbl.hidden = false;
  }

  // ------------------------------------------------------------------- abas
  function selectTab(name) {
    if (TABS.indexOf(name) < 0) name = 'scen';
    S.tab = name;
    saveSettings();
    Array.prototype.forEach.call($('tabs').children, function (b) {
      b.setAttribute('aria-selected', String(b.getAttribute('data-tab') === name));
    });
    TABS.forEach(function (t) { $('pane-' + t).hidden = t !== name; });
    if (name === 'alerts') { state.unread = 0; renderAlertsPanel(); }
    if (name === 'mt5') loadCelular();
    if (name === 'scalp') loadScalp(true);
  }

  // -------------------------------------------------------------------- dados
  function query() {
    return 'src=' + S.src + '&tf=' + encodeURIComponent(S.tf) + '&h=' + S.h + '&k=' + S.k + '&sm=' + S.sm +
      '&rr=' + S.rr + '&sp=' + S.sp + '&side=' + S.side + '&spot=' + (S.spot ? 1 : 0);
  }

  function getJson(url) {
    return fetch(url, { cache: 'no-store' }).catch(function () {
      throw new Error('o servidor local não respondeu (o app.py está rodando?)');
    }).then(function (r) {
      return r.json().catch(function () { throw new Error('resposta inválida do servidor (HTTP ' + r.status + ')'); })
        .then(function (j) {
          if (!r.ok || j.error) {
            var err = new Error(j.error || 'HTTP ' + r.status);
            err.payload = j;
            throw err;
          }
          return j;
        });
    });
  }

  function schedule(ms) {
    clearTimeout(state.timer);
    state.timer = setTimeout(function () { loadData(false); }, ms);
  }

  var OFF_STEPS = {
    sem_pacote: ['No Windows, rode o INSTALAR.bat de novo: ele instala o pacote oficial MetaTrader5.',
      'O MetaTrader 5 só existe para Windows. Em outro sistema, use a referência externa.'],
    desconectado: ['Abra o MetaTrader 5 da sua corretora.',
      'Faça login na conta (uma conta demo basta) e espere as cotações aparecerem na Observação do Mercado.',
      'Confira se o ouro (XAUUSD ou GOLD) aparece na Observação do Mercado.',
      'Deixe o MetaTrader 5 aberto (pode minimizar): o painel conecta sozinho em poucos segundos.']
  };

  function showOffline(payload, message) {
    var h = payload.health || {}, phase = h.phase === 'sem_pacote' ? 'sem_pacote' : 'desconectado';
    var first = !state.suspended;
    state.suspended = { since: first ? Date.now() / 1000 : state.suspended.since, payload: payload };
    document.body.classList.add('suspended');
    $('price').title = 'Último preço recebido antes da desconexão: não é o preço de agora.';
    $('offline').hidden = false;
    setText('off-title', phase === 'sem_pacote' ? 'Integração com o MetaTrader 5 não instalada' : 'MetaTrader 5 não conectado');
    setText('off-text', message);
    var ol = clear($('off-steps'));
    OFF_STEPS[phase].forEach(function (t) { ol.appendChild(el('li', '', t)); });
    var sb = $('stale-banner');
    sb.hidden = false;
    sb.textContent = (state.data ? 'Sem conexão com o MetaTrader 5 desde ' + fmtClockS(state.suspended.since) +
      '. O que está na tela é anterior a isso.' : 'Sem conexão com o MetaTrader 5.') + ' Análise em tempo real suspensa.';
    document.querySelector('.chart-card').classList.add('stale');
    var pill = $('pill-src');
    pill.className = 'pill bad';
    pill.lastElementChild.textContent = phase === 'sem_pacote' ? 'MT5 não instalado' : 'MT5 desconectado';
    pill.title = message;
    var pm = $('pill-market');
    pm.className = 'pill bad'; pm.lastElementChild.textContent = 'Análise suspensa'; pm.title = message;
    renderScenarioSuspended(message);
    renderMt5Tab();
  }

  function hideOffline() {
    if (!state.suspended) return;
    state.suspended = null;
    document.body.classList.remove('suspended');
    $('price').title = 'Último preço recebido (com o MetaTrader 5, o preço de venda — bid — da corretora, o mesmo do gráfico dela)';
    $('offline').hidden = true;
  }

  function loadData(showSpinner) {
    if (document.hidden && state.data) { schedule(15000); return; }
    var my = ++state.seq;
    if (showSpinner) $('chart-loading').hidden = false;
    loadCalendar();
    getJson('/api/data?' + query()).then(function (d) {
      if (my !== state.seq) return;
      state.data = d;
      state.lastGood = Date.now();
      hideOffline();
      $('chart-loading').hidden = true;
      render(); renderHeader(); renderScenario(); renderIndicators(); renderSignal(); renderRisk(); renderForecast();
      renderCalendar(); renderBacktest(); renderMt5Tab();
      banner(d.model.error ? 'O modelo não carregou: ' + d.model.error
        : (d.warnings || []).filter(function (w) { return !(d.feed && d.feed.stale && w.indexOf(d.feed.text) === 0); }).join(' '), !!d.model.error);
      schedule(d.model.ready || d.model.error ? (d.refresh_s || 30) * 1000 : 3000);
      maybeRunBacktest();
    }).catch(function (e) {
      if (my !== state.seq) return;
      $('chart-loading').hidden = true;
      if (e.payload && e.payload.suspended) {       // a corretora nao esta disponivel: explica e tenta de novo sozinho
        banner('', false);
        showOffline(e.payload, e.message);
        schedule(3000);
        return;
      }
      banner('Não foi possível atualizar os dados: ' + String(e.message).replace(/[.\s]+$/, '') +
        '. Nova tentativa em 10 s.', true);
      schedule(10000);
    });
  }

  /* Cotacao a cada segundo (so com o MetaTrader 5): atualiza o candle em formacao sem refazer a analise. */
  function pollQuote() {
    var d = state.data;
    if (!d || document.hidden || state.suspended || state.quoteBusy || !d.source || d.source.id !== 'mt5' || S.src !== 'mt5') return;
    var tf = d.tf;
    state.quoteBusy = true;
    getJson('/api/quote?src=mt5&tf=' + encodeURIComponent(tf)).then(function (q) {
      state.quoteBusy = false;
      if (state.data !== d || d.tf !== S.tf || q.source !== 'mt5' || !state.rows.length) return;
      var rows = state.rows, last = rows[rows.length - 1], t = shift(q.bar.time, tf);
      if (t < last.time) return;                     // resposta atrasada
      var row = { time: t, open: q.bar.open, high: q.bar.high, low: q.bar.low, close: q.bar.close, volume: q.bar.volume };
      if (t > last.time) { rows.push(row); schedule(400); }       // comecou uma barra nova: refaz a analise em seguida
      else rows[rows.length - 1] = row;
      candles.update({ time: row.time, open: row.open, high: row.high, low: row.low, close: row.close });
      if (S.vol && row.volume > 0) {
        volSeries.update({ time: t, value: row.volume, color: VOL });
      }
      d.last = row.close;
      var raw = { time: q.bar.time, open: row.open, high: row.high, low: row.low, close: row.close, volume: row.volume };
      if (d.candles[d.candles.length - 1].time === q.bar.time) d.candles[d.candles.length - 1] = raw;
      else if (d.candles[d.candles.length - 1].time < q.bar.time) d.candles.push(raw);
      d.quote = { bid: q.bid, ask: q.ask, spread: q.spread, mid: q.mid, time: q.time };
      d.feed = Object.assign({}, d.feed, { delay_s: q.age_s, live: q.live, phase: q.health.phase, text: q.health.text, stale: !q.health.usable });
      if (state.askLine && num(q.ask)) state.askLine.applyOptions({ price: q.ask });
      if (overlay.o) { overlay.o.now = { t: rows[rows.length - 1].time, p: row.close }; overlay.set(overlay.o); }
      renderQuote();
      renderSource();
      legendDefault();
    }).catch(function (e) {
      state.quoteBusy = false;
      if (e.payload && e.payload.suspended) loadData(false);     // a conexao caiu: mostra o aviso ja
    });
  }

  // ---------------------------------------------------------------- controles
  function pressed(groupId, value) {
    Array.prototype.forEach.call($(groupId).children, function (btn) {
      btn.setAttribute('aria-pressed', String(btn.getAttribute('data-v') === value));
    });
  }

  function syncControls() {
    pressed('tf', S.tf);
    pressed('side', S.side);
    pressed('nfilter', S.nfilter);
    LAYERS.concat(['sound', 'ainfo', 'simple', 'nhist']).forEach(function (id) { $(id).checked = !!S[id]; });
    document.body.classList.toggle('simple', !!S.simple);
    $('src').value = S.src;
    $('h').value = String(S.h);
    ['k', 'sm', 'rr', 'sp', 'riskPct', 'contract'].forEach(function (id) { $(id).value = S[id]; });
    $('bal').value = S.bal > 0 ? S.bal : '';
    $('spot').checked = !!S.spot;
  }

  function changed(refetch) {
    saveSettings();
    syncControls();
    if (refetch) {
      renderBacktest();
      loadData(true);
      state.newsSig = null;
      loadNews();                 // a relacao de cada noticia com o grafico depende do periodo e da fonte
    } else {
      render();
    }
  }

  function postJson(url) {
    return fetch(url, { method: 'POST', cache: 'no-store', headers: { 'X-Requested-With': 'goldtfm' } }).catch(function () {
      throw new Error('o servidor local não respondeu');
    }).then(function (r) {
      return r.json().catch(function () { throw new Error('resposta inválida do servidor (HTTP ' + r.status + ')'); })
        .then(function (j) { if (!r.ok || j.error) throw new Error(j.error || 'HTTP ' + r.status); return j; });
    });
  }

  function segGroup(id, key, allowed) {
    $(id).addEventListener('click', function (ev) {
      var v = ev.target && ev.target.getAttribute && ev.target.getAttribute('data-v');
      if (!v || v === S[key] || allowed.indexOf(v) < 0) return;
      S[key] = v;
      changed(true);
    });
  }

  function numericInput(id, onChange) {
    $(id).addEventListener('change', function () {
      var v = parseFloat(String($(id).value).replace(',', '.'));
      var lim = LIMITS[id];
      S[id] = isFinite(v) ? Math.min(lim[1], Math.max(lim[0], v)) : DEFAULTS[id];
      onChange();
    });
  }

  function bindControls() {
    segGroup('tf', 'tf', Object.keys(TF_LABEL));
    segGroup('side', 'side', SIDES);
    $('h').addEventListener('change', function () { S.h = parseInt($('h').value, 10) || DEFAULTS.h; changed(true); });
    $('src').addEventListener('change', function () {
      S.src = SOURCES.indexOf($('src').value) >= 0 ? $('src').value : DEFAULTS.src;
      changed(true);
    });
    ['k', 'sm', 'rr', 'sp'].forEach(function (id) { numericInput(id, function () { changed(true); }); });
    ['bal', 'riskPct', 'contract'].forEach(function (id) {
      numericInput(id, function () { saveSettings(); syncControls(); renderRisk(); });
    });
    $('spot').addEventListener('change', function () { S.spot = $('spot').checked; changed(true); });
    LAYERS.forEach(function (id) {
      $(id).addEventListener('change', function () { S[id] = $(id).checked; changed(false); });
    });
    // menu de camadas
    var menu = $('layers-menu'), lbtn = $('layers-btn');
    function closeMenu() { menu.hidden = true; lbtn.setAttribute('aria-expanded', 'false'); }
    lbtn.addEventListener('click', function (ev) {
      ev.stopPropagation();
      menu.hidden = !menu.hidden;
      lbtn.setAttribute('aria-expanded', String(!menu.hidden));
    });
    menu.addEventListener('click', function (ev) { ev.stopPropagation(); });
    document.addEventListener('click', closeMenu);
    document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') closeMenu(); });
    // abas, filtro de noticias e alertas
    $('tabs').addEventListener('click', function (ev) {
      var b = ev.target.closest ? ev.target.closest('button[data-tab]') : null;
      if (b) selectTab(b.getAttribute('data-tab'));
    });
    $('nfilter').addEventListener('click', function (ev) {
      var v = ev.target && ev.target.getAttribute && ev.target.getAttribute('data-v');
      if (!v || NFILTERS.indexOf(v) < 0) return;
      S.nfilter = v; saveSettings(); syncControls(); renderNewsPanel();
    });
    ['sound', 'ainfo'].forEach(function (id) {
      $(id).addEventListener('change', function () { S[id] = $(id).checked; saveSettings(); renderAlertsPanel(); });
    });
    $('notif-btn').addEventListener('click', function () {
      if (!('Notification' in window)) return;
      try {
        var res = Notification.requestPermission(renderNotifState);
        if (res && res.then) res.then(renderNotifState, renderNotifState);
      } catch (e) { renderNotifState(); }
      if (S.sound) beep();
    });
    $('simple').addEventListener('change', function () { S.simple = $('simple').checked; saveSettings(); syncControls(); });
    $('nhist').addEventListener('change', function () {
      S.nhist = $('nhist').checked; saveSettings(); state.newsSig = null; loadNews();
    });
    // tela de "MetaTrader 5 nao conectado"
    $('off-yahoo').addEventListener('click', function () { S.src = 'yahoo'; hideOffline(); changed(true); });
    $('off-mt5tab').addEventListener('click', function () { selectTab('mt5'); });
    $('cel-copy').addEventListener('click', function () {
      var url = $('cel-url').textContent, btn = $('cel-copy');
      var ok = function () { btn.textContent = 'Copiado'; setTimeout(function () { btn.textContent = 'Copiar'; }, 2000); };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(ok).catch(function () { window.prompt('Copie o endereço:', url); });
      } else {
        window.prompt('Copie o endereço:', url);
      }
    });
    // aba MT5: copiar arquivos e diagnostico (as marcacoes ficam so no painel)
    $('mt5-install').addEventListener('click', function () {
      var out = $('mt5-install-out');
      out.textContent = 'Copiando…';
      postJson('/api/mt5/install').then(function (r) { out.textContent = r.text; })
        .catch(function (e) { out.textContent = 'Não foi possível copiar: ' + e.message; });
    });
    $('lab-run').addEventListener('click', runLab);
    $('diag-run').addEventListener('click', function () {
      var pre = $('diag-out'), btn = $('diag-run');
      pre.hidden = false; pre.textContent = 'Rodando o diagnóstico (até 30 segundos)…'; btn.disabled = true;
      getJson('/api/diagnostic').then(function (r) { pre.textContent = r.text; })
        .catch(function (e) { pre.textContent = 'Não foi possível rodar o diagnóstico: ' + e.message; })
        .then(function () { btn.disabled = false; });
    });
    $('refresh').addEventListener('click', function () { loadData(true); });
    document.addEventListener('visibilitychange', function () { if (!document.hidden) loadData(false); });
    setInterval(function () { if (!document.hidden) renderCalendar(); }, 60000);   // contagem regressiva da agenda
    setInterval(pollQuote, 1000);                                                  // rotina de mercado: cotacao a cada tick
    setInterval(function () { if (!document.hidden && S.tab === 'scalp') loadScalp(false); }, 15000);   // aba Scalp aberta: a cada minuto
    setInterval(loadNews, 30000);                                                  // painel de noticias (o servidor verifica a cada 5 min)
    setInterval(loadAlerts, 5000);                                                 // alertas novos, mesmo com a aba em segundo plano
    setInterval(function () { if (!document.hidden && state.news) renderNewsPanel(); }, 10000);   // contagem da proxima verificacao
  }

  // --------------------------------------------------------------------- inicio
  if (!LWC) {
    banner('A biblioteca do gráfico não carregou (static/lightweight-charts.js).', true);
    $('chart-loading').hidden = true;
    return;
  }
  initChart();
  syncControls();
  bindControls();
  selectTab(S.tab);
  renderNotifState();
  renderMt5Tab();
  loadData(true);
  loadNews();
  loadAlerts();
})();
