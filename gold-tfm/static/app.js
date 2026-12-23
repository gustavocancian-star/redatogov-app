/* Gold TFM - interface. Conversa com app.py via /api/data, /api/news, /api/alerts, /api/backtest, /api/calendar e /api/saude.
   O desenho das marcacoes da IA no grafico fica em marcas.js (camada separada da analise e do painel). */
(function () {
  'use strict';

  var LWC = window.LightweightCharts, M = window.GoldMarcas, A = window.GoldAssistente;
  var $ = function (id) { return document.getElementById(id); };

  // ---------------------------------------------------------------- estado
  var LS_KEY = 'goldtfm.settings.v3', LS_ANTES = 'goldtfm.settings.v1';
  var DEFAULTS = {
    src: 'mt5', tf: '15m', h: 24, k: 0.25, sm: 1, rr: 1.5, sp: 0.35, side: 'auto', spot: true,
    mode: 'limpo', off: '', hide: false, open: true, secs: 'marcas',        // off e secs: listas separadas por virgula
    vol: true, bands: true, past: false, plan: false,
    tzsrv: true, tab: 'resumo', nfilter: 'rel', nhist: false, ainfo: false,
    bal: 0, riskPct: 1, contract: 100
  };
  // da versao 2 valem as escolhas de mercado e de risco; o que aparece no grafico recomeca no modo Limpo
  var HERDA = ['src', 'tf', 'h', 'k', 'sm', 'rr', 'sp', 'side', 'spot', 'tzsrv', 'nfilter', 'nhist', 'ainfo', 'bal', 'riskPct', 'contract'];
  var LAYERS = ['vol', 'bands', 'plan', 'past', 'tzsrv'];
  var MODES = { limpo: 1, analise: 2, completo: 3 };
  var TABS = ['resumo', 'scen', 'news', 'alerts', 'model', 'scalp', 'mt5'];
  var TF_NEXT = { '1m': '5m', '5m': '15m', '15m': '1h', '1h': '4h', '4h': '1d' };
  var TF_SHORT = { '1m': 'M1', '5m': 'M5', '15m': 'M15', '1h': 'H1', '4h': 'H4', '1d': 'D1' };
  var NFILTERS = ['rel', 'alto', 'all'];
  var SOURCES = ['mt5', 'yahoo'];      // a corretora e a fonte; a referencia externa so por escolha
  var SIDES = ['auto', 'long', 'short'];
  var TF_LABEL = { '1m': '1 min', '5m': '5 min', '15m': '15 min', '1h': '1 hora', '4h': '4 horas', '1d': '1 dia' };
  var TF_SEC = { '1m': 60, '5m': 300, '15m': 900, '1h': 3600, '4h': 14400, '1d': 86400 };
  // padrao claro, o mesmo dos graficos do MetaTrader 5: fundo branco, candles azuis (alta) e pretos (baixa) com
  // pavio e borda da mesma cor, sem grade, textos escuros. As cores das marcacoes vem do servidor (visual.py).
  var LIMITS = { k: [0, 5], sm: [0.3, 10], rr: [0.5, 5], sp: [0, 5], bal: [0, 1e9], riskPct: [0.1, 10], contract: [1, 1000] };
  var CANDLE_UP = '#005ae6', CANDLE_DOWN = '#000000', CHART_BG = '#ffffff', AXIS = '#1f2329', INK = '#16191d';
  var VOL = 'rgba(0,0,0,.09)', ASK = '#7b838f', LAST = '#6e6e6e', FC = '#3d4652', MUTED = '#5f6672';
  var BUY = '#0b6b73', SELL = '#9a5200';                 // plano do modelo (opcional): os mesmos textos de compra e venda da paleta
  var TITULO = document.title;
  var FONT = 'Inter, -apple-system, "Segoe UI", Roboto, sans-serif';

  function loadSettings() {
    try {
      var raw = JSON.parse(localStorage.getItem(LS_KEY) || 'null');
      if (!raw) {
        var antes = JSON.parse(localStorage.getItem(LS_ANTES) || '{}');
        raw = {};
        HERDA.forEach(function (key) { raw[key] = antes[key]; });
      }
      var out = {};
      Object.keys(DEFAULTS).forEach(function (key) {
        out[key] = typeof raw[key] === typeof DEFAULTS[key] ? raw[key] : DEFAULTS[key];
      });
      if (!TF_LABEL[out.tf]) out.tf = DEFAULTS.tf;
      if (!MODES[out.mode]) out.mode = DEFAULTS.mode;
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
    calendar: [], calendarNext: 0, calendarErr: '', future: [],
    news: null, alerts: [], alertSeq: 0, alertRev: null, alertsBusy: false, alertsLoaded: false, unread: 0, radar: null, newsSig: null, alertSig: null,
    offsetH: null, srcId: null, suspended: null, askLine: null, quoteBusy: false, lastGood: 0, vivoEm: 0, mudo: null,
    marks: [], spec: null, emas: {}, ver: 0, cena: null, cenaKey: '', sel: null, over: null, toque: false, saude: null,
    desenho: { ms: 0, erro: null }, teste: { at: 0, ok: null }
  };
  function lista(texto) {                 // 'liq,zona' -> { liq: true, zona: true }
    var out = {};
    String(texto || '').split(',').forEach(function (x) { if (x) out[x] = true; });
    return out;
  }
  function alterna(chave, id) {           // liga ou desliga um item de uma lista guardada nas preferencias
    var m = lista(S[chave]);
    if (m[id]) delete m[id]; else m[id] = true;
    S[chave] = Object.keys(m).join(',');
    saveSettings();
  }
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
  /* Primitive do Lightweight Charts. Atras dos candles: previsao, plano, tracos e faixas das marcacoes.
     Na frente: so etiquetas e setas, que marcas.js coloca fora dos candles. */
  function Overlay() { this.o = null; this.chart = null; this.series = null; this.requestUpdate = null; }
  Overlay.prototype.attached = function (p) { this.chart = p.chart; this.series = p.series; this.requestUpdate = p.requestUpdate; };
  Overlay.prototype.detached = function () { this.chart = this.series = this.requestUpdate = null; };
  Overlay.prototype.set = function (o) { this.o = o; if (this.requestUpdate) this.requestUpdate(); };
  Overlay.prototype.updateAllViews = function () {};
  Overlay.prototype.paneViews = function () {
    var self = this;
    return [['bottom', 'fundo'], ['normal', 'frente']].map(function (v) {
      return {
        zOrder: function () { return v[0]; },
        renderer: function () { return { draw: function (target) { self.draw(target, v[1]); } }; }
      };
    });
  };
  Overlay.prototype.hitTest = function (x, y) {        // cursor de clique em cima de uma marcacao
    var id = M.acha(state.cena, x, y);
    return id ? { externalId: id, zOrder: 'top', cursorStyle: 'pointer' } : null;
  };
  Overlay.prototype.draw = function (target, passe) {
    var o = this.o, chart = this.chart, series = this.series;
    if (!o || !chart || !series) return;
    var ts = chart.timeScale();
    var X = function (t) { return ts.timeToCoordinate(t); };
    var Y = function (p) { return series.priceToCoordinate(p); };
    target.useMediaCoordinateSpace(function (scope) {
      var ctx = scope.context, H = scope.mediaSize.height, W = scope.mediaSize.width;
      var x0 = X(o.now.t), y0 = Y(o.now.p), ini = performance.now();
      if (x0 === null || y0 === null) return;
      ctx.save();
      if (passe === 'fundo') drawModel(ctx, o, X, Y, x0, y0, H);
      ctx.restore();
      try {                                            // um desenho com erro nao pode apagar o grafico
        M.pinta(ctx, montaCena(o, ts, Y, x0, W, H), passe);
        if (passe === 'fundo') { state.desenho.ms = performance.now() - ini; state.desenho.erro = null; }
      } catch (e) { state.desenho.erro = String(e && e.message || e); }
    });
  };

  /* Previsao do TimesFM e plano do modelo (extras do modo Completo). */
  function drawModel(ctx, o, X, Y, x0, y0, H) {
    if (o.fc) {
      ctx.strokeStyle = 'rgba(0,0,0,.18)';             // onde termina o passado e comeca a previsao
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 4]);
      ctx.beginPath(); ctx.moveTo(x0 + 0.5, 0); ctx.lineTo(x0 + 0.5, H); ctx.stroke();
      ctx.setLineDash([]);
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
        ctx.fillStyle = M.rgba(FC, alpha);
        ctx.fill();
      };
      band(0, 8, 0.07);  // 10%-90%
      band(2, 6, 0.11);  // 30%-70%
    }
    var p = o.plan;
    if (!p) return;
    var x1 = X(p.entryT), x2 = X(p.exitT), ye = Y(p.entry), yt = Y(p.target), ys = Y(p.stop);
    if (x1 === null || x2 === null || ye === null || yt === null || ys === null) return;
    var a1 = p.tradable ? 1 : 0.5, w = Math.max(x2 - x1, 2), cor = p.dir === 'long' ? BUY : SELL;
    var hline = function (y, color, dash) {
      ctx.strokeStyle = color;
      ctx.setLineDash(dash || []);
      ctx.beginPath(); ctx.moveTo(x1, Math.round(y) + 0.5); ctx.lineTo(x1 + w, Math.round(y) + 0.5); ctx.stroke();
      ctx.setLineDash([]);
    };
    ctx.fillStyle = M.rgba(cor, 0.1 * a1);
    ctx.fillRect(x1, Math.min(ye, yt), w, Math.abs(ye - yt));
    ctx.fillStyle = M.rgba(MUTED, 0.1 * a1);
    ctx.fillRect(x1, Math.min(ye, ys), w, Math.abs(ye - ys));
    ctx.lineWidth = 1;
    hline(yt, M.rgba(cor, 0.9 * a1));
    hline(ys, M.rgba(MUTED, 0.9 * a1));
    hline(ye, M.rgba(INK, 0.6 * a1), [4, 3]);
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

  var larguras = {}, regua = document.createElement('canvas').getContext('2d');
  function mede(texto, pequeno) {
    var k = (pequeno ? 'p' : 'n') + texto;
    if (larguras[k] === undefined) { regua.font = pequeno ? M.LETRA.p : M.LETRA.n; larguras[k] = regua.measureText(texto).width; }
    return larguras[k];
  }

  /* O que esta na tela deixou de ser atual? (sem MetaTrader 5, sem resposta do programa ou sem ticks) */
  function velho() {
    return !!(state.suspended || (state.mudo && state.mudo.code === 'falha') || (state.data && state.data.feed && state.data.feed.stale));
  }

  /* Coordenadas de agora -> marcas.js decide o lugar de cada traco e etiqueta. So refaz quando algo muda na tela. */
  function montaCena(o, ts, Y, x0, W, H) {
    var rows = state.rows, n = rows.length;
    if (!n || !state.spec) { state.cena = null; return null; }
    var bs = n > 1 ? x0 - ts.timeToCoordinate(rows[n - 2].time) : 6, p = rows[n - 1].close, nivel = MODES[S.mode] || 1;
    var parado = velho(), realce = state.over ? state.over.id : state.sel;
    var key = [state.ver, W, H, x0.toFixed(2), bs.toFixed(3), Y(p).toFixed(2), Y(p * 1.001).toFixed(2), rows[n - 1].high, rows[n - 1].low,
      nivel, S.off, S.hide, parado, realce].join('|');
    if (state.cenaKey === key && state.cena) return state.cena;
    var a = Math.max(0, Math.floor(n - 1 - x0 / bs) - 1), b = Math.min(n - 1, Math.ceil(n - 1 + (W - x0) / bs) + 1), bars = [], emas = {}, i;
    for (i = a; i <= b; i++) bars.push({ x: x0 - (n - 1 - i) * bs, yh: Y(rows[i].high), yl: Y(rows[i].low) });
    Object.keys(state.emas).forEach(function (id) {
      var v = state.emas[id], pts = [];
      for (i = a; i <= b; i++) if (num(v[i])) pts.push([x0 - (n - 1 - i) * bs, Y(v[i])]);
      emas[id] = pts;
    });
    var lg = $('legend'), reservados = [], margem = x0 + bs + M.FAIXA + M.FOLGA, fim = o.fc ? ts.timeToCoordinate(o.fc.times[o.fc.times.length - 1]) : null;
    if (lg.textContent) reservados.push([0, 0, lg.offsetLeft + lg.offsetWidth + 6, lg.offsetTop + lg.offsetHeight + 2]);
    reservados.push([margem - 2, Y(p) - 1, W, Y(p) + 2]);                       // a linha do preco nao risca os textos
    if (o.ask && num(o.ask)) reservados.push([margem - 2, Y(o.ask) - 1, W, Y(o.ask) + 2]);
    state.cena = M.cena({
      marks: S.hide ? [] : state.marks, spec: state.spec, nivel: nivel, off: lista(S.off), parado: parado, W: W, H: H, bs: bs, xLast: x0,
      X: makeXT(ts, o.tf, x0), Y: Y, bars: bars, emas: emas, mede: mede, reservados: reservados, escolhida: realce, fmt: fmt,
      xTexto: num(fim) && fim + 10 < W - 110 ? fim + 10 : 0, curto: W < 480
    });
    state.cenaKey = key;
    return state.cena;
  }

  // ----------------------------------------------------------------- grafico
  var chart, candles, medLine, loLine, hiLine, volSeries, overlay;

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
      color: M.rgba(FC, 0.45), lineWidth: 1, lineStyle: LWC.LineStyle.Dotted,
      priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false
    };
    loLine = chart.addLineSeries(bandOpts);
    hiLine = chart.addLineSeries(bandOpts);
    medLine = chart.addLineSeries({ color: FC, lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerRadius: 3 });
    volSeries = chart.addHistogramSeries({
      priceScaleId: 'vol', priceFormat: { type: 'volume' }, priceLineVisible: false, lastValueVisible: false
    });
    chart.priceScale('vol').applyOptions({ scaleMargins: { top: 0.87, bottom: 0 }, visible: false });
    overlay = new Overlay();
    candles.attachPrimitive(overlay);
    chart.subscribeCrosshairMove(onCrosshair);
    chart.subscribeClick(onChartClick);
    chart.timeScale().subscribeVisibleLogicalRangeChange(function () { if (!state.toque) hideTip(); });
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

  /* Desenha o grafico. O modo e as categorias so filtram a tela: os dados e a analise sao sempre os mesmos. */
  function render() {
    var d = state.data;
    if (!d) return;
    var tf = d.tf, completo = S.mode === 'completo', aberta = state.over;
    state.srcId = (d.source || {}).id || null;
    state.offsetH = d.mt5 && num(d.mt5.utc_offset_h) ? d.mt5.utc_offset_h : null;
    var rows = ascending(d.candles.map(function (c) {
      return { time: shift(c.time, tf), open: c.open, high: c.high, low: c.low, close: c.close, volume: c.volume || 0 };
    }));
    candles.setData(rows);
    state.rows = rows;
    state.marks = d.marks || [];
    state.spec = d.visual || state.spec;
    state.ver += 1;
    var hasVol = completo && S.vol && rows.some(function (r) { return r.volume > 0; });
    // o volume fica sempre carregado e so muda de visivel para oculto: a biblioteca (4.2) perde os candles quando uma
    // segunda serie entra depois de os candles, sozinhos, serem recarregados nos mesmos horarios
    volSeries.setData(rows.map(function (r) { return { time: r.time, value: r.volume, color: VOL }; }));
    volSeries.applyOptions({ visible: hasVol });
    var lastRow = rows[rows.length - 1];
    var fc = d.forecast, ov = { now: { t: lastRow.time, p: d.last }, fc: null, plan: null, tf: tf, ask: null };
    var marks = [], ft = null, fq = null;
    state.fcByTime = {};
    state.scaleExtra = null;
    state.future = [];

    if (fc) {
      var times = fc.times.map(function (t) { return shift(t, tf); }), keep = [], prev = lastRow.time;
      for (var i = 0; i < times.length; i++) {
        if (times[i] > prev) { keep.push(i); prev = times[i]; }
      }
      ft = keep.map(function (i) { return times[i]; });
      fq = keep.map(function (i) { return fc.q[i]; });
      if (!ft.length) fc = null;
    }
    var prever = !!fc && completo && S.bands;          // a previsao do modelo so aparece no modo Completo
    if (prever) {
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

    // medias exponenciais (mesma formula do MetaTrader 5), alinhadas com as barras; quem desenha e marcas.js
    var ser = d.analysis && d.analysis.indicators ? d.analysis.indicators.series : null, porHora = {};
    state.emas = {};
    d.candles.forEach(function (c, i) { porHora[shift(c.time, tf)] = i; });
    Object.keys(ser || {}).forEach(function (key) {
      if (!ser[key] || ser[key].length !== d.candles.length) return;
      state.emas[key] = rows.map(function (r) { return ser[key][porHora[r.time]]; });
    });

    // plano do modelo (extra do modo Completo): zonas atras dos candles, rotulos no eixo de precos
    clearPriceLines();
    var plan = prever && S.plan ? d.plan : null, ext = [];
    if (plan) {
      var long = plan.dir === 'long', mc = plan.tradable ? (long ? BUY : SELL) : MUTED;
      ov.plan = {
        entryT: lastRow.time, exitT: Math.min(shift(plan.exit_time, tf), ft[ft.length - 1]), entry: plan.entry, target: plan.target, stop: plan.stop,
        dir: plan.dir, tradable: plan.tradable, rr: plan.rr
      };
      marks.push({ time: lastRow.time, position: long ? 'belowBar' : 'aboveBar', color: mc, shape: long ? 'arrowUp' : 'arrowDown' });
      var axis = { lineVisible: false, axisLabelVisible: true, lineWidth: 1 };
      addPriceLine(Object.assign({ price: plan.target, color: mc, title: 'Alvo' }, axis));
      addPriceLine(Object.assign({ price: plan.stop, color: MUTED, title: 'Stop' }, axis));
      ext.push(plan.stop, plan.target);
    }
    medLine.setMarkers(marks);

    // mantem na escala o suporte, a resistencia e o sinal mais proximos (ate 3 ATR); o que esta longe fica so no painel
    if (num(d.atr) && !S.hide) {
      M.visiveis(state.marks, 1, lista(S.off), false).forEach(function (m) {
        if (num(m.price) && (m.cat === 'sr' || m.cat === 'sinal') && Math.abs(m.price - d.last) <= 3 * d.atr) ext.push(m.price);
      });
    }
    if (ext.length) state.scaleExtra = { min: Math.min.apply(null, ext), max: Math.max.apply(null, ext) };

    if (completo && d.quote && num(d.quote.ask)) {     // preco de compra (Ask); o candle mostra o de venda (Bid)
      ov.ask = d.quote.ask;
      state.askLine = candles.createPriceLine({
        price: d.quote.ask, color: ASK, lineWidth: 1, lineStyle: LWC.LineStyle.Dotted, axisLabelVisible: true, title: ''
      });
      state.priceLines.push(state.askLine);
    }

    renderPastMarkers();
    overlay.set(ov);

    var viewKey = sourceKey(d) + '|' + tf + '|' + (prever ? d.horizon : 0) + '|' + (S.tzsrv ? 1 : 0);
    if (state.viewKey !== viewKey) { state.viewKey = viewKey; enquadra(prever ? ft.length : 0); }
    legendDefault();
    renderKeys();
    if (aberta) requestAnimationFrame(function () { if (state.data === d) showTip(aberta.id, aberta.x, aberta.y); });    // a explicacao aberta acompanha a leitura nova
  }

  /* Enquadramento inicial: barras com largura legivel e uma margem a direita onde cabem as etiquetas. */
  function enquadra(futuro) {
    var W = ($('chart').clientWidth || 900) - 64, n = state.rows.length, margem = Math.min(150, Math.max(104, W * 0.2));
    var back = Math.max(30, Math.min(150, Math.floor((W - margem) / 6.5)));
    var extra = futuro ? futuro + Math.ceil(back * margem / W) : back * margem / (W - margem);
    chart.timeScale().setVisibleLogicalRange({ from: n - back, to: n + extra });
  }

  function btMatches() {
    var d = state.data;
    return !!(bt.data && d && bt.data.tf === d.tf && bt.data.source === (d.source || {}).id && bt.data.horizon === d.horizon);
  }

  function renderPastMarkers() {
    var d = state.data, rows = state.rows, marks = [];
    if (S.past && S.mode === 'completo' && btMatches() && rows.length) {
      var first = rows[0].time, last = rows[rows.length - 1].time;
      bt.data.trades.forEach(function (t) {
        var e = shift(t.entry_time, d.tf), x = shift(t.exit_time, d.tf), long = t.dir === 'long';
        if (e < first || x > last) return;
        marks.push({ time: e, position: long ? 'belowBar' : 'aboveBar', color: long ? BUY : SELL, shape: long ? 'arrowUp' : 'arrowDown', size: 0.9 });
        marks.push({ time: x, position: long ? 'aboveBar' : 'belowBar', color: MUTED, shape: 'circle', size: 0.7, text: signed(t.r, 1) + 'R' });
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
    if (param && param.point && !state.toque) passaMouse(param.point.x, param.point.y); else if (!state.toque) hideTip();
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

  // ------------------------------------------------- explicacao ao passar o mouse e painel de detalhes
  var INFO = [['significado', 'Significado'], ['motivo', 'Motivo'], ['criterios', 'Critérios'], ['interpretacao', 'Interpretação'],
    ['confirmacao', 'Confirma se'], ['invalidacao', 'Invalida se'], ['confianca', 'Confiança']];
  function markById(id) { return state.marks.filter(function (m) { return m.id === id; })[0] || null; }
  function estadoDe(m) { return (state.spec.states[m.state] || {}).label || ''; }
  function corDe(m, qual) { return state.spec.palette[m.color][qual || 'text']; }

  function simboloDe(m) {                      // o mesmo simbolo do grafico, num desenho pequeno
    var c = document.createElement('canvas'), k = window.devicePixelRatio || 1, x = c.getContext('2d');
    c.width = c.height = 14 * k; c.className = 'sym'; c.setAttribute('aria-hidden', 'true');
    x.scale(k, k);
    if (!m.dir && (m.state === 'confirmed' || m.state === 'possible')) {      // suporte, liquidez, media: um pedaco da linha
      x.strokeStyle = corDe(m, 'hex'); x.lineWidth = 2;
      x.setLineDash(m.state === 'possible' ? [4, 2.5] : []);
      x.beginPath(); x.moveTo(0, 7); x.lineTo(14, 7); x.stroke();
      return c;
    }
    var forma = m.state === 'invalidated' ? 'x' : m.state === 'neutral' ? 'ponto' : m.state === 'confirmed' ? 'cheio' : 'vazado';
    M.simbolo(x, forma, m.dir === 'up', 7, 7, forma === 'ponto' ? 14 : 11, corDe(m, 'hex'));
    return c;
  }

  /* Explicacao completa de uma marcacao: nome, estado e os campos preenchidos. longa: textos inteiros (painel lateral). */
  function explica(m, longa) {
    var box = el('div', 'expl ' + m.state), head = el('div', 'expl-head'), dl = el('dl'), junto = [];
    head.appendChild(simboloDe(m));
    head.appendChild(el('b', '', m.info.nome));
    var st = el('span', 'estado ' + m.state, estadoDe(m));
    st.title = (state.spec.states[m.state] || {}).text || '';
    head.appendChild(st);
    box.appendChild(head);
    box.style.setProperty('--cor', corDe(m, 'hex'));
    INFO.forEach(function (f) {
      if (!m.info[f[0]]) return;
      var linha = el('div', f[0]);
      linha.appendChild(el('dt', '', f[1]));
      linha.appendChild(el('dd', '', m.info[f[0]]));
      dl.appendChild(linha);
    });
    box.appendChild(dl);
    if (state.cena) {
      junto = (state.cena.junto[m.id] || []).concat(Object.keys(state.cena.carona).filter(function (id) { return state.cena.carona[id] === m.id; }));
    }
    junto.map(markById).filter(Boolean).forEach(function (o) {
      var p = el(longa ? 'button' : 'p', 'junto', 'Junto: ' + o.summary);
      if (longa) { p.type = 'button'; p.addEventListener('click', function () { seleciona(o.id); }); }
      box.appendChild(p);
    });
    return box;
  }

  function hideTip() {
    if (!state.over) return;
    state.over = null;
    $('tip').hidden = true;
    if (overlay.o) overlay.set(overlay.o);
  }
  function showTip(id, x, y) {
    var tip = clear($('tip')), m = markById(id), c = state.cena, area = $('chart');
    if (!m || !c || !c.marks.some(function (v) { return v.id === id; })) { hideTip(); tip.hidden = true; return; }
    var nova = !state.over || state.over.id !== id;
    state.over = { id: id, x: x, y: y };
    if (nova && overlay.o) overlay.set(overlay.o);
    tip.appendChild(explica(m, false));
    tip.className = 'tip' + (state.toque ? ' toque' : '');
    if (state.toque) {                         // sem mouse: a janela fica embaixo do grafico, ate tocar fora ou no X
      var fecha = el('button', 'tip-x', '×');
      fecha.type = 'button'; fecha.setAttribute('aria-label', 'Fechar a explicação');
      fecha.addEventListener('click', function () { seleciona(null); hideTip(); });
      tip.appendChild(fecha);
      tip.style.left = tip.style.top = '';
      tip.hidden = false;
      return;
    }
    tip.appendChild(el('p', 'tip-foot', 'Clique para abrir no painel'));
    tip.style.left = tip.style.top = '0px';
    tip.hidden = false;
    for (var n = 4; n >= 1 && tip.offsetHeight > area.clientHeight - 8; n--) tip.style.setProperty('--linhas', n);   // grafico baixo: textos mais curtos
    var p = M.lugar(c, x, y, tip.offsetWidth, tip.offsetHeight);
    state.over.b = [p.x, p.y, p.x + tip.offsetWidth, p.y + tip.offsetHeight];
    tip.style.left = (area.offsetLeft + p.x) + 'px';
    tip.style.top = (area.offsetTop + p.y) + 'px';
  }
  function passaMouse(x, y) {
    var id = M.acha(state.cena, x, y);
    if (!id || (id === state.sel && S.open && S.tab === 'resumo')) { hideTip(); return; }     // ja aberta no painel lateral
    var b = state.over && state.over.id === id ? state.over.b : null;       // continua na mesma marcacao: a janela nao fica pulando...
    if (b && !(x > b[0] && x < b[2] && y > b[1] && y < b[3])) return;       // ...so sai da frente se o mouse chegar embaixo dela
    showTip(id, x, y);
  }
  function estreito() { return !!(window.matchMedia && window.matchMedia('(max-width: 899px)').matches); }
  function onChartClick(param) {
    if (!param || !param.point) return;
    var id = M.acha(state.cena, param.point.x, param.point.y, state.toque ? 14 : 0);
    if (!id) { seleciona(null); hideTip(); return; }
    var folha = state.toque && (estreito() || !S.open);       // no toque, sem painel ao lado: a explicacao abre embaixo da tela
    if (!folha) hideTip();
    seleciona(id, folha);
    if (folha) showTip(id, param.point.x, param.point.y);
  }

  /* Abre a analise detalhada no painel lateral (e destaca a marcacao no grafico). soDestaque: tela estreita, o texto ja esta na janela. */
  function seleciona(id, soDestaque) {
    if (!id && !state.sel) return;
    state.sel = id || null;
    if (id && !soDestaque) {
      if (!S.open) { S.open = true; saveSettings(); syncControls(); }
      if (S.tab !== 'resumo') selectTab('resumo');
    }
    renderDetail();
    if (overlay.o) overlay.set(overlay.o);
    if (id && !soDestaque) $('lateral').scrollTop = 0;
  }
  function renderDetail() {
    var box = clear($('detail')), m = state.sel ? markById(state.sel) : null;
    if (state.sel && !m) state.sel = null;                // a marcacao saiu da analise
    box.hidden = !m;
    if (!m) return;
    var volta = el('button', 'btn voltar', '‹ Voltar ao resumo');
    volta.type = 'button';
    volta.addEventListener('click', function () { seleciona(null); });
    box.appendChild(volta);
    box.appendChild(explica(m, true));
  }

  // ------------------------------------------------------------------ resumo (painel lateral)
  function secao(id, titulo, dica) {
    var det = $('sec-' + id);
    if (det) return det.querySelector('dl');
    det = el('details', 'sec');
    det.id = 'sec-' + id;
    det.open = !lista(S.secs)[id];
    var sm = el('summary', '', titulo);
    if (dica) sm.title = dica;
    det.appendChild(sm);
    det.appendChild(el('dl'));
    det.addEventListener('toggle', function () { if (det.open === !!lista(S.secs)[id]) alterna('secs', id); });
    $('resumo-box').appendChild(det);
    return det.querySelector('dl');
  }
  function linhaResumo(dl, r) {
    var div = el('div'), dd = el('dd', r.tone || ''), alvo = r.mark && markById(r.mark);
    div.appendChild(el('dt', '', r.k));
    if (alvo) {
      var b = el('button', 'ver', r.v);
      b.type = 'button'; b.title = (r.hint ? r.hint + ' ' : '') + 'Clique para ver a análise desta marcação.';
      b.addEventListener('click', function () { seleciona(r.mark); });
      dd.appendChild(b);
    } else {
      dd.textContent = r.v;
      if (r.hint) dd.title = r.hint;
    }
    if (r.impact) dd.appendChild(el('small', '', r.impact));
    div.appendChild(dd);
    dl.appendChild(div);
    return dd;
  }
  function renderResumo() {
    var d = state.data, p = d && d.panel, mudo = state.mudo && state.mudo.code === 'falha' ? state.mudo : null, sus = state.suspended || mudo;
    renderDetail();
    if (!p) return;
    (p.titles || []).forEach(function (t) {
      var dl = clear(secao(t[0], t[1])), rows = p[t[0]] || [];
      if (sus && t[0] === 'status') rows = mudo ? [{ k: 'Programa', v: mudo.curto.toLowerCase(), tone: 'falha', hint: mudo.texto }] : statusSuspenso();
      if (sus && (t[0] === 'mercado' || t[0] === 'ia')) rows = [iniciando() ? { k: 'Análise', v: 'começa quando os preços chegarem', tone: 'neutro' } :
        { k: 'Análise', v: mudo ? 'suspensa até os dados voltarem' : 'suspensa até os preços voltarem', tone: 'falha' }];
      if (t[0] === 'mercado' && !sus) { state.vivo = {}; rows.forEach(function (r) { state.vivo[r.k] = linhaResumo(dl, r); }); return; }
      rows.forEach(function (r) { linhaResumo(dl, r); });
    });
    // lista das marcacoes que estao no grafico: a mesma informacao em texto (teclado, leitor de tela, toque)
    var dl2 = clear(secao('marcas', 'Marcações no gráfico', 'Tudo o que está desenhado agora, neste modo'));
    var vis = S.hide || sus ? [] : M.visiveis(state.marks, MODES[S.mode], lista(S.off), velho());
    $('sec-marcas').querySelector('summary').textContent = 'Marcações no gráfico (' + vis.length + ')';
    if (!vis.length) linhaResumo(dl2, { k: 'Nenhuma', v: S.hide ? 'todas ocultas: clique em Mostrar, no alto' : 'nada a mostrar neste modo', tone: 'neutro' });
    vis.forEach(function (m) { linhaResumo(dl2, { k: estadoDe(m), v: m.summary, mark: m.id }); });
  }
  /* O programa acabou de abrir e ainda procura o MetaTrader 5: nao ha falha nenhuma para mostrar. */
  function iniciando() { return !!(state.suspended && (state.suspended.payload.health || {}).phase === 'conectando'); }
  function statusSuspenso() {
    var sd = state.saude;
    if (!sd) return [{ k: 'MetaTrader 5', v: 'sem conexão', tone: 'falha' }];
    return [['Módulo de IA', sd.ai], ['MetaTrader 5', sd.data], ['Notícias', sd.news], ['Stop e alvo', sd.robot]].map(function (x) {
      return { k: x[0], v: x[1].short, tone: x[1].code, hint: x[1].text };
    });
  }

  // ------------------------------------------------------------------ legenda embaixo do grafico: so o que esta a vista
  function renderKeys() {
    var box = clear($('keys')), spec = state.spec;
    if (!spec) return;
    var nivel = MODES[S.mode], off = lista(S.off), vis = S.hide ? [] : M.visiveis(state.marks, nivel, off, velho()), usa = {}, est = {};
    vis.forEach(function (m) { usa[m.color] = true; est[m.state] = true; });
    [['suporte', 'linha', 'Suporte'], ['resistencia', 'linha', 'Resistência'], ['compra', 'cima', 'Compra'], ['venda', 'baixo', 'Venda'],
      ['liquidez', 'faixa', 'Liquidez'], ['tendencia', 'linha', nivel > 1 ? 'Tendência e estrutura' : 'Tendência (média 200)'], ['neutro', 'linha', 'Neutro']].forEach(function (k) {
      if (!usa[k[0]]) return;
      var sp = el('span'), i = el('i', 'k ' + k[1], k[1] === 'cima' ? '▲' : k[1] === 'baixo' ? '▼' : '');
      i.style.color = spec.palette[k[0]].hex;
      sp.appendChild(i); sp.appendChild(document.createTextNode(k[2]));
      sp.title = spec.palette[k[0]].nome + ': ' + spec.palette[k[0]].uso;
      box.appendChild(sp);
    });
    if (est.confirmed || est.possible) {
      [['confirmed', 'cont', 'confirmada'], ['possible', 'trac', 'possível']].forEach(function (k) {
        var sp = el('span', k[1] === 'cont' ? 'sep' : ''), i = el('i', 'k ' + k[1]);
        sp.appendChild(i); sp.appendChild(document.createTextNode(k[2]));
        sp.title = cap(spec.states[k[0]].text);
        box.appendChild(sp);
      });
    }
    if (nivel === 3 && state.data && state.data.quote && num(state.data.quote.ask)) {
      var ask = el('span'), linha = el('i', 'k pont');
      linha.style.color = ASK;
      ask.appendChild(linha); ask.appendChild(document.createTextNode('Ask'));
      ask.title = 'Preço por que você compra agora. O candle usa o Bid, por que você vende.';
      box.appendChild(ask);
    }
    if (S.hide) box.appendChild(el('span', '', 'Marcações ocultas. A IA continua analisando: clique em Mostrar para vê-las.'));
    if (nivel === 3 && S.bands && state.data && !state.data.forecast) {
      box.appendChild(el('span', '', { erro: 'Previsão indisponível: veja a aba Risco', calculando: 'Previsão: calculando',
        carregando: 'Previsão: carregando o modelo' }[faltaPrevisao(state.data)]));
    }
  }

  // ------------------------------------------------------------------ menu de categorias
  function renderCats() {
    var box = clear($('cats-list')), spec = state.spec, off = lista(S.off), n = 0;
    if (!spec) return;
    spec.categories.forEach(function (c) {
      var lab = el('label', 'chk'), inp = el('input');
      inp.type = 'checkbox'; inp.checked = !off[c.id]; inp.setAttribute('data-cat', c.id);
      inp.addEventListener('change', function () { alterna('off', c.id); changed(false); });
      lab.appendChild(inp); lab.appendChild(el('span', '', c.label));
      if (c.level > MODES[S.mode]) lab.appendChild(el('small', '', 'modo ' + spec.modes[c.level - 1].label));
      box.appendChild(lab);
      if (off[c.id]) n += 1;
    });
    $('cats-btn').firstChild.nodeValue = 'Categorias' + (n ? ' (' + n + (n === 1 ? ' desligada) ' : ' desligadas) ') : ' ');
    $('hide-all').setAttribute('aria-pressed', String(!!S.hide));
    $('hide-all').textContent = S.hide ? 'Mostrar' : 'Ocultar';
  }

  // ------------------------------------------------------------------ saude do sistema
  var ESTADO = { ok: ['ok', '✓', 'certo'], aviso: ['aviso', '!', 'atenção'], falha: ['falha', '✕', 'falha'], neutro: ['neutro', '•', 'em espera'] };
  function renderHealthPill(sd) {
    if (sd) state.saude = sd;
    sd = state.saude;
    if (!sd) return;
    var pill = $('pill-health');
    pill.className = 'pill ' + ({ ok: 'ok', aviso: 'late', falha: 'bad' }[sd.code] || '');
    pill.querySelector('i').textContent = (ESTADO[sd.code] || ESTADO.neutro)[1];
    pill.lastElementChild.textContent = sd.text;
    pill.title = [sd.data.text, sd.ai.text, sd.news.text].join(' · ') + (sd.total ? ' · ' + sd.ok + ' de ' + sd.total + ' verificações certas' : '') + '. Clique para ver.';
    pintaMudo();
  }
  function renderHealth(r) {
    var sd = r.resumo, badge = $('health-badge'), dl = clear($('health-mods')), ol = clear($('health-list'));
    renderHealthPill(sd);
    var cod = sd.code;                                              // verde so com todas certas: um aviso deixa amarelo, uma em espera, sem cor
    if (cod === 'ok' && sd.ok < sd.total) cod = (r.itens || []).some(function (x) { return x.estado === 'aviso'; }) ? 'aviso' : '';
    badge.className = 'badge ' + ({ ok: 'okc', aviso: 'wait', falha: 'bad' }[cod] || '');
    badge.textContent = sd.ok + ' DE ' + sd.total;
    setText('health-text', sd.text);
    setText('health-when', 'medido às ' + fmtClockS(r.agora));
    [['Dados', sd.data], ['Inteligência artificial', sd.ai], ['Notícias', sd.news], ['Robô de stop e alvo', sd.robot]].forEach(function (x) {
      var div = el('div');
      div.appendChild(el('dt', '', x[0]));
      div.appendChild(el('dd', 'wrap ' + x[1].code, x[1].text));
      dl.appendChild(div);
    });
    (r.itens || []).forEach(function (x) {
      var e = ESTADO[x.estado] || ESTADO.neutro, li = el('li', e[0]), i = el('i', '', e[1]);
      i.setAttribute('role', 'img'); i.setAttribute('aria-label', e[2]);
      li.appendChild(i);
      var t = el('div');
      t.appendChild(el('b', '', x.titulo));
      t.appendChild(el('span', '', x.texto));
      if (x.prova) t.appendChild(el('small', '', x.prova));
      li.appendChild(t);
      ol.appendChild(li);
    });
  }
  function loadHealth(agora) {
    var btn = $('health-now');
    if (agora) { btn.disabled = true; btn.textContent = 'Medindo…'; autoteste(true); }
    getJson('/api/saude' + (agora ? '?agora=1' : ''), 30000).then(renderHealth).catch(function (e) {      // sem medicao, nada fica verde
      var badge = $('health-badge');
      badge.className = 'badge bad'; badge.textContent = 'SEM MEDIÇÃO';
      setText('health-text', 'Não foi possível medir: ' + e.message);
      clear($('health-mods')); clear($('health-list'));
    })
      .then(function () { btn.disabled = false; btn.textContent = 'Verificar agora'; });
  }

  /* A pagina testa a si mesma: acha cada etiqueta pelo mesmo caminho do mouse, monta a explicacao fora da tela e confere se
     tem conteudo. O resultado vai para a verificacao 9 (explicacoes ao passar o mouse). */
  function autoteste(jaja) {
    var c = state.cena, agora = Date.now();
    if (!c || document.hidden || (!jaja && agora - state.teste.at < 60000)) return;
    var n = 0, ok = 0, alvos = c.alvos.filter(function (a) { return a.tipo === 'texto'; });
    alvos.forEach(function (a) {
      var id = M.acha(c, (a.b[0] + a.b[2]) / 2, (a.b[1] + a.b[3]) / 2), m = id && markById(id);
      n += 1;
      if (m && id === a.id && explica(m, false).querySelectorAll('dd').length >= 5 && M.lugar(c, a.b[0], a.b[1], 340, 220)) ok += 1;
    });
    if (!n && !state.desenho.erro) return;                 // nada desenhado agora: nao ha o que testar
    state.teste = { at: agora, ok: n > 0 && ok === n && !state.desenho.erro };
    postJson('/api/saude/pagina', { hover: state.teste.ok, marks: c.marks.length, draw_ms: Math.round(state.desenho.ms * 10) / 10 })
      .catch(function () { state.teste.at = 0; });
  }

  // ------------------------------------------------------------------ paineis
  function sourceKey(d) {
    var s = (d && d.source) || {};
    return (s.id || 'yahoo') + ':' + (s.symbol || '');
  }

  function renderHeader() {
    var d = state.data, mt5 = d.source && d.source.id === 'mt5';
    setText('instrument', mt5 ? d.source.symbol + ' · ' + String(d.source.broker || 'corretora').split(' ').slice(0, 2).join(' ') : d.instrument);
    $('instrument').title = d.instrument;
    renderSource();
    renderQuote();
    renderHealthPill(d.saude);
  }

  /* Tudo o que muda a cada tick: preco, compra/venda, spread, idade do ultimo preco e aviso de dados parados. */
  function renderQuote() {
    var d = state.data, feed = d.feed || {}, q = d.quote, mt5 = d.source && d.source.id === 'mt5';
    var ref = d.levels && num(d.levels.PDC) ? d.levels.PDC : d.prev_close;
    setText('price', fmt(d.last));
    var chg = d.last - ref;
    setText('chg', signed(chg) + '  (' + signed(ref ? chg / ref * 100 : 0) + '%)', 'quote-chg ' + (chg > 0 ? 'up' : chg < 0 ? 'down' : ''));
    var ba = clear($('bidask'));
    ba.hidden = !(mt5 && q && num(q.bid) && num(q.ask));
    if (!ba.hidden) {
      [['Bid ', q.bid], [' · Ask ', q.ask], [' · Spread ', q.spread]].forEach(function (x) {
        if (!num(x[1])) return;
        ba.appendChild(document.createTextNode(x[0]));
        ba.appendChild(el('b', '', fmt(x[1])));
      });
      var tk = d.ticks;
      ba.title = 'Bid: por quanto você vende agora. Ask: por quanto você compra agora. Spread: a diferença, o custo de entrar.' +
        (tk ? ' Nos últimos 5 minutos: spread médio ' + fmtN(tk.spread_avg, 2) + ', máximo ' + fmt(tk.spread_max) + ', em ' + tk.ticks + ' ticks.' : '');
      var vivo = state.vivo || {};                     // as mesmas linhas, ao vivo, no painel lateral
      if (vivo['Preço'] && !state.suspended) vivo['Preço'].textContent = fmt(q.bid);
      if (vivo['Bid / Ask'] && !state.suspended) vivo['Bid / Ask'].textContent = fmt(q.bid) + ' / ' + fmt(q.ask);
      if (vivo.Spread && num(q.spread) && !state.suspended) vivo.Spread.textContent = fmt(q.spread);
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
    pintaMudo();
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
      : 'Yahoo Finance (GC=F)' + (d.feed && d.feed.live ? ' + spot ao vivo' : '') +
        (num(d.basis) ? ', descontado o basis de ' + ((d.feed || {}).basis_source === 'provisório' ? '≈ ' : '') + signed(d.basis) : '')) +
      ' · Modelo: TimesFM 2.5, Google Research');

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

  /* Por que ainda nao ha previsao: 'erro', 'carregando' ou 'calculando'. Vazio quando ha. */
  function faltaPrevisao(d) {
    return d.forecast ? '' : d.model.error ? 'erro' : d.model.ready ? 'calculando' : 'carregando';
  }

  function renderSignal() {
    var d = state.data, p = d.forecast ? d.plan : null, falta = faltaPrevisao(d), badge = $('sig-dir'), card = $('card-signal');
    var ids = ['sig-entry', 'sig-target', 'sig-stop', 'sig-exit-t', 'sig-rr', 'sig-be', 'sig-cost'];
    var subs = ['sig-entry-t', 'sig-target-d', 'sig-stop-d', 'sig-rr-sub', 'sig-cost-sub'];
    if (!p) {
      badge.className = 'badge';
      card.className = 'card';
      badge.textContent = falta ? 'AGUARDANDO' : 'SEM VIÉS';
      setText('sig-sub', '');
      ids.forEach(function (id) { $(id).textContent = '—'; });
      subs.forEach(function (id) { setText(id, ''); });
      $('sig-rr').className = '';
      setText('sig-note', {
        '': 'A mediana prevista termina no mesmo preço de agora: o modelo não aponta direção. Escolha Compra ou Venda para avaliar um plano seu.',
        erro: (d.model.ready ? 'Sem previsão agora: ' : 'O modelo não carregou: ') + d.model.error,
        calculando: 'O modelo está calculando a previsão deste candle. Ela aparece sozinha; o resto da tela já está atualizado.',
        carregando: 'O modelo está sendo carregado. Na primeira execução ele é baixado (cerca de 900 MB).'
      }[falta], 'note');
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
    var muda = !state.calendar.length && !!state.calendarErr;
    $('card-cal').hidden = !evs.length && !muda;
    list.innerHTML = '';
    if (muda) list.appendChild(el('li', 'sem-agenda', 'A agenda não respondeu: o painel está sem os avisos antes dos indicadores importantes. Confira os horários em outra fonte.'));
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
    if (Date.now() < state.calendarNext) return;
    state.calendarNext = Date.now() + 30 * 60 * 1000;
    getJson('/api/calendar').then(usaAgenda, function (e) {       // com erro, a resposta ainda traz os eventos ja conhecidos
      if (e.payload && Array.isArray(e.payload.events)) usaAgenda(e.payload); else state.calendarNext = Date.now() + 5 * 60 * 1000;
    });
  }

  function usaAgenda(res) {
    var espera = res.error === 'aguardando';                      // a primeira busca ainda nao terminou
    state.calendar = Array.isArray(res.events) ? res.events : [];
    state.calendarErr = espera ? '' : res.error || '';
    if (res.error) state.calendarNext = Date.now() + (espera ? 10 : 150) * 1000;
    renderCalendar();
    if (state.data) { render(); renderSignal(); }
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
    var badge = $('sum-stance'), ini = iniciando();
    badge.className = 'badge ' + (ini ? 'wait' : 'bad'); badge.textContent = ini ? 'CONECTANDO' : 'SUSPENSA';
    setText('sum-headline', ini ? message : 'Análise em tempo real suspensa: ' + message);
    ['sum-trend', 'sum-dir', 'sum-mtf', 'sum-conf', 'sum-vol'].forEach(function (id) { setText(id, '—'); });
    ['sc-buy', 'sc-sell', 'sc-wait', 'dims', 'levels-box', 'sum-meter', 'ind-rows'].forEach(function (id) { clear($(id)); });
    $('sum-blockers').hidden = true;
    $('sum-diverge').hidden = true;
    setText('sum-conf-note', ini ? 'Os cenários aparecem sozinhos quando os preços da corretora chegarem.' :
      'Os cenários voltam sozinhos quando os preços da corretora voltarem.');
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

  // ------------------------------------------------------------ aba Sistema
  var PHASE = {
    ao_vivo: ['AO VIVO', 'long'], mercado_fechado: ['MERCADO FECHADO', ''], sem_ticks: ['SEM PREÇOS', 'bad'],
    sem_servidor: ['SEM SERVIDOR', 'bad'], desconectado: ['DESCONECTADO', 'bad'], sem_pacote: ['NÃO INSTALADO', 'bad'],
    conectando: ['CONECTANDO', 'wait']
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
    var nd = state.news;
    if (!nd) return;
    var n = nd.news, radar = nd.radar || {}, now = Date.now() / 1000, st = $('radar-status');
    var stale = n.ready && now - n.last_run > 2.5 * n.period_s;
    if (!radar.enabled) {
      st.textContent = 'O monitor automático está desligado neste programa (radar_enabled em config.json).';
    } else if (!n.ready) {
      st.textContent = 'Primeira verificação das fontes em andamento…';
    } else {
      var left = Math.max(0, n.next_run - now);
      st.textContent = 'Última verificação às ' + fmtClockS(n.last_run) + ' · próxima em ' +
        (left >= 60 ? Math.floor(left / 60) + ' min ' : '') + Math.round(left % 60) + ' s · ' +
        n.sources_ok + ' de ' + n.sources_total + ' fontes responderam' + (radar.news_error ? ' · erro: ' + radar.news_error : '') + '.';
      if (n.sources_ok === 0 || stale) st.textContent += ' As notícias mostradas podem estar desatualizadas.';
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
    var vez = state.newsVez = (state.newsVez || 0) + 1;              // so vale a resposta do ultimo pedido: o periodo e o filtro mudam no meio
    getJson('/api/news?tf=' + encodeURIComponent(S.tf) + '&src=' + S.src + (S.nhist ? '&history=1' : '')).then(function (res) {
      if (vez !== state.newsVez) return;
      var had = state.news && state.news.news ? state.news.news.last_run : null;
      state.news = res;
      renderNewsPanel();
      if (state.data && res.news.last_run !== had) render();        // marca as noticias novas no grafico
    }).catch(function () { /* o proximo ciclo tenta de novo */ });
  }

  // --------------------------------------------------------------- alertas
  function toast(a) {
    var box = clear($('toasts')), t = el('button', 'toast');
    t.type = 'button';
    t.appendChild(el('b', '', a.title));
    t.appendChild(el('span', '', a.text));
    t.title = a.text;
    t.addEventListener('click', function () { abreLateral('alerts'); if (t.parentNode) box.removeChild(t); });
    box.appendChild(t);
    setTimeout(function () { if (t.parentNode) box.removeChild(t); }, 10000);
  }

  // o som e a voz sao do assistente (assistente.js); aqui so a faixa embaixo do grafico e a contagem da aba
  function announce(a) {
    toast(a);
    A.notifica(a);
    if (S.tab !== 'alerts') state.unread += 1;
  }

  function renderAlertsPanel() {
    var r = state.radar || {}, st = $('alerts-status'), now = Date.now() / 1000;
    if (!state.alertsLoaded) st.textContent = 'Aguardando…';
    else if (!r.enabled) st.textContent = 'O monitor está desligado neste programa (radar_enabled em config.json): não há alertas automáticos.';
    else {
      var tfs = (r.alert_tfs || []).map(function (t) { return TF_SHORT[t] || t; }).join(', ');
      var srcTxt = r.src === 'mt5' ? 'MetaTrader 5' : 'referência externa';
      var bad = r.src === 'mt5' && r.phase && r.phase !== 'ao_vivo' && r.phase !== 'mercado_fechado';
      if (r.src === 'mt5' && r.phase === 'conectando') st.textContent = 'Conectando ao MetaTrader 5: os alertas técnicos começam quando os preços chegarem. Notícias e agenda já estão ligadas.';
      else if (bad) st.textContent = 'Rotina de mercado ligada, mas sem preços confiáveis do MetaTrader 5: alertas técnicos suspensos até a conexão voltar. Notícias e agenda continuam.';
      else if (r.tech_error) st.textContent = 'Rotina de mercado ligada, mas a última checagem falhou: ' + r.tech_error + '. Nova tentativa em segundos.';
      else if (r.last_tech && now - r.last_tech < 240) st.textContent = 'Rotina de mercado (' + srcTxt + '): ' + tfs + ' verificados às ' + fmtClockS(r.last_tech) +
        '. Rotina de notícias: a cada 5 minutos, independente.';
      else st.textContent = 'Rotinas ligadas (' + srcTxt + '). Checagens técnicas pausadas com o mercado fechado; notícias e agenda continuam.';
    }
    var cnt = $('alerts-count');
    cnt.hidden = !state.unread; cnt.textContent = state.unread;
    document.title = (state.unread ? '(' + state.unread + ') ' : '') + TITULO;
    var sig = state.alertSeq + '|' + state.alertRev + '|' + state.alerts.length + '|' + S.ainfo + '|' + new Date().toDateString();
    if (sig === state.alertSig) return;
    state.alertSig = sig;
    A.alertas(state.alerts.filter(function (a) { return a.severity !== 'info' || S.ainfo; }).slice().reverse());
  }

  function loadAlerts() {
    if (state.alertsBusy) { state.alertsBusy = 'de novo'; return; }           // chegou outro aviso durante o pedido: busca de novo no fim
    state.alertsBusy = true;
    getJson('/api/alerts?since=' + state.alertSeq, 12000).then(function (res) {
      A.contato(true);
      if (res.seq < state.alertSeq) {             // o programa foi reiniciado: recomeca a lista
        state.alerts = []; state.alertSeq = 0; state.alertsLoaded = false; state.alertSig = state.alertRev = null;
        state.alertsBusy = 'de novo';
        return;
      }
      var now = Date.now() / 1000, rows = res.alerts || [], primeira = !state.alertsLoaded, mudou = !primeira && state.alertRev !== res.rev;
      state.alertsLoaded = true;
      state.alertSeq = res.seq;
      state.alertRev = res.rev;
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
      if (mudou) return completa();
    }).catch(function () { A.contato(false); /* o proximo ciclo tenta de novo */ }).then(function () {
      var outra = state.alertsBusy === 'de novo';
      state.alertsBusy = false;
      if (outra) loadAlerts();
    });
  }
  /* Um aviso ja mostrado foi completado depois (foi dito em voz, apareceu em outro periodo): atualiza os ultimos. */
  function completa() {
    return getJson('/api/alerts?since=' + Math.max(0, state.alertSeq - 25), 12000).then(function (res) {
      var novos = {};
      (res.alerts || []).forEach(function (a) { novos[a.seq] = a; });
      state.alerts = state.alerts.map(function (a) { return novos[a.seq] || a; });
      state.alertRev = res.rev;
      state.alertSig = null;                      // as linhas mudaram sem mudar a quantidade: redesenha
      renderAlertsPanel();
    });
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
    if (TABS.indexOf(name) < 0) name = 'resumo';
    S.tab = name;
    saveSettings();
    Array.prototype.forEach.call($('tabs').children, function (b) {
      b.setAttribute('aria-selected', String(b.getAttribute('data-tab') === name));
    });
    TABS.forEach(function (t) { $('pane-' + t).hidden = t !== name; });
    if (name === 'alerts') { state.unread = 0; renderAlertsPanel(); }
    if (name === 'mt5') { loadCelular(); loadHealth(false); }
    if (name === 'scalp') loadScalp(true);
  }
  function abreLateral(aba) {              // abre o painel lateral (se estiver recolhido) na aba pedida
    if (!S.open) { S.open = true; syncControls(); }
    selectTab(aba);
    $('lateral').scrollTop = 0;
    if (estreito()) $('lateral').scrollIntoView({ block: 'start', behavior: 'smooth' });
  }

  // -------------------------------------------------------------------- dados
  function query() {
    return 'src=' + S.src + '&tf=' + encodeURIComponent(S.tf) + '&h=' + S.h + '&k=' + S.k + '&sm=' + S.sm +
      '&rr=' + S.rr + '&sp=' + S.sp + '&side=' + S.side + '&spot=' + (S.spot ? 1 : 0);
  }

  /* ms: tempo maximo de espera (sem ele, um tablet que perde a rede ficaria esperando para sempre) */
  function getJson(url, ms) {
    var ctl = ms && window.AbortController ? new AbortController() : null, fim = ctl ? setTimeout(function () { ctl.abort(); }, ms) : 0;
    return fetch(url, { cache: 'no-store', signal: ctl ? ctl.signal : undefined }).catch(function () {
      throw new Error('o programa não respondeu');
    }).then(function (r) {
      return r.json().catch(function () { throw new Error('resposta inválida do programa (HTTP ' + r.status + ')'); })
        .then(function (j) {
          clearTimeout(fim);
          if (!r.ok || j.error) {
            var err = new Error(j.error || 'HTTP ' + r.status);
            err.payload = j;
            throw err;
          }
          return j;
        });
    });
  }

  /* O programa nao respondeu (janela fechada, computador suspenso, tablet sem rede) ou respondeu com erro: o que esta na tela e
     antigo. Nada pode continuar verde, "ao vivo" ou com cor de sinal ativo. Sem erro (e = null): so avisa que esta atualizando. */
  function showMudo(e) {
    var erro = e && e.payload, longe = ['127.0.0.1', 'localhost', '[::1]'].indexOf(location.hostname) < 0;
    state.mudo = {
      code: e ? 'falha' : 'neutro', programa: !!erro,
      curto: !e ? 'Atualizando' : erro ? 'Análise não atualizada' : 'Programa sem resposta',
      texto: !e ? 'Buscando os dados de agora.' : erro ? 'Motivo: ' + String(e.message).replace(/[.\s]+$/, '') + '.' :
        'Confira se a janela do Gold TFM continua aberta no computador' + (longe ? ' e se o Tailscale está ligado nos dois aparelhos.' : '.')
    };
    pintaMudo();
    if (!e) return;
    hideTip();
    if (overlay.o) overlay.set(overlay.o);
    renderResumo();
    renderKeys();
    renderScenarioSuspended(state.mudo.curto.toLowerCase());
  }
  function pintaMudo() {
    var m = state.mudo, cls = m && m.code === 'falha' ? 'pill bad' : 'pill';
    if (!m) return;
    var ph = $('pill-health'), pm = $('pill-market'), sb = $('stale-banner'), desde = state.data ? ' desde ' + fmtClockS(state.lastGood / 1000) : '';
    ph.className = cls; ph.title = m.texto; ph.lastElementChild.textContent = m.curto;
    ph.querySelector('i').textContent = (ESTADO[m.code] || ESTADO.neutro)[1];
    if (!m.programa) {                         // com o programa no ar, o preco continua chegando a cada segundo
      pm.className = cls; pm.title = m.texto; pm.lastElementChild.textContent = m.code === 'falha' ? 'Parado' + desde : 'Atualizando';
      $('pill-src').className = 'pill';
    }
    if (m.code !== 'falha') return;
    sb.hidden = false;
    sb.textContent = m.curto + desde + '. ' + m.texto + (state.data ? ' O que está na tela é anterior a isso.' : '');
    document.querySelector('.chart-card').classList.add('stale');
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
    var h = payload.health || {}, phase = h.phase === 'sem_pacote' ? 'sem_pacote' : 'desconectado', ini = h.phase === 'conectando';
    var first = !state.suspended;
    state.suspended = { since: first ? Date.now() / 1000 : state.suspended.since, payload: payload };
    document.body.classList.add('suspended');
    $('price').title = 'Último preço recebido antes da desconexão: não é o preço de agora.';
    $('offline').hidden = ini;
    $('chart-loading').hidden = !ini;
    if (ini) setText('loading-text', 'Conectando ao MetaTrader 5…');
    setText('off-title', phase === 'sem_pacote' ? 'Integração com o MetaTrader 5 não instalada' : 'MetaTrader 5 não conectado');
    setText('off-text', message);
    var ol = clear($('off-steps'));
    OFF_STEPS[phase].forEach(function (t) { ol.appendChild(el('li', '', t)); });
    var sb = $('stale-banner');
    sb.hidden = ini && !state.data;
    sb.textContent = ini ? 'Conectando ao MetaTrader 5. O que está na tela é de antes de o programa abrir.' :
      (state.data ? 'Sem conexão com o MetaTrader 5 desde ' + fmtClockS(state.suspended.since) +
      '. O que está na tela é anterior a isso.' : 'Sem conexão com o MetaTrader 5.') + ' Análise em tempo real suspensa.';
    document.querySelector('.chart-card').classList.toggle('stale', !ini || !!state.data);
    var pill = $('pill-src');
    pill.className = ini ? 'pill wait' : 'pill bad';
    pill.lastElementChild.textContent = ini ? 'Conectando…' : phase === 'sem_pacote' ? 'MT5 não instalado' : 'MT5 desconectado';
    pill.title = message;
    var pm = $('pill-market');
    pm.className = ini ? 'pill wait' : 'pill bad'; pm.lastElementChild.textContent = ini ? 'Aguardando preços' : 'Análise suspensa'; pm.title = message;
    hideTip();
    if (payload.saude) state.saude = payload.saude;
    renderHealthPill();
    renderResumo();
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
    if (showSpinner) { setText('loading-text', 'Carregando dados…'); $('chart-loading').hidden = false; }
    loadCalendar();
    getJson('/api/data?' + query(), 60000).then(function (d) {
      if (my !== state.seq) return;
      state.data = d;
      state.lastGood = state.vivoEm = Date.now();
      state.mudo = null;
      hideOffline();
      fechaAbertura();
      $('chart-loading').hidden = true;
      render(); renderHeader(); renderResumo(); renderCats(); renderScenario(); renderIndicators(); renderSignal(); renderRisk(); renderForecast();
      renderCalendar(); renderBacktest(); renderMt5Tab();
      // o erro do modelo opcional aparece na aba Risco e na legenda do modo Completo: nao ocupa o alto da tela
      banner((d.warnings || []).filter(function (w) { return !(d.feed && d.feed.stale && w.indexOf(d.feed.text) === 0); }).join(' '), false);
      setTimeout(autoteste, 600);
      schedule({ carregando: 3000, calculando: 1500 }[faltaPrevisao(d)] || (d.refresh_s || 30) * 1000);
      maybeRunBacktest();
    }).catch(function (e) {
      if (my !== state.seq) return;
      $('chart-loading').hidden = true;
      if (e.payload && e.payload.suspended) {       // a corretora nao esta disponivel: explica e tenta de novo sozinho
        banner('', false);
        state.mudo = null;
        state.vivoEm = Date.now();
        showOffline(e.payload, e.message);
        if (!iniciando()) fechaAbertura(); else if ($('abertura-txt')) setText('abertura-txt', 'Procurando o MetaTrader 5…');
        schedule(iniciando() ? 1000 : 3000);
        return;
      }
      fechaAbertura();
      // uma falha isolada (rede do celular) tem segunda chance; passados 10 s sem dados, a tela para de parecer atual
      if (!state.data || showSpinner || Date.now() - state.lastGood > 10000) showMudo(e);
      schedule(state.mudo ? 5000 : 2000);
    });
  }

  /* Cotacao a cada segundo (so com o MetaTrader 5): atualiza o candle em formacao sem refazer a analise. */
  function pollQuote() {
    var d = state.data;
    if (!d || document.hidden || state.suspended || state.quoteBusy || !d.source || d.source.id !== 'mt5' || S.src !== 'mt5') return;
    var tf = d.tf;
    state.quoteBusy = true;
    getJson('/api/quote?src=mt5&tf=' + encodeURIComponent(tf), 6000).then(function (q) {
      state.quoteBusy = false;
      state.vivoEm = Date.now();
      if (state.mudo && !state.mudo.programa) { state.mudo.programa = true; loadData(false); return; }      // o programa voltou: refaz tudo ja
      if (state.data !== d || d.tf !== S.tf || q.source !== 'mt5' || !state.rows.length) return;
      var rows = state.rows, last = rows[rows.length - 1], t = shift(q.bar.time, tf);
      if (t < last.time) return;                     // resposta atrasada
      var row = { time: t, open: q.bar.open, high: q.bar.high, low: q.bar.low, close: q.bar.close, volume: q.bar.volume };
      if (t > last.time) { rows.push(row); schedule(400); }       // comecou uma barra nova: refaz a analise em seguida
      else rows[rows.length - 1] = row;
      candles.update({ time: row.time, open: row.open, high: row.high, low: row.low, close: row.close });
      volSeries.update({ time: t, value: row.volume || 0, color: VOL });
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
      else if (!e.payload && !state.mudo && Date.now() - state.vivoEm > 8000) showMudo(e);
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
    pressed('mode', S.mode);
    LAYERS.concat(['ainfo', 'nhist']).forEach(function (id) { $(id).checked = !!S[id]; });
    document.body.classList.toggle('sem-lateral', !S.open);
    $('side-toggle').textContent = S.open ? 'Recolher painel' : 'Abrir painel';
    $('side-toggle').setAttribute('aria-expanded', String(!!S.open));
    renderCats();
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
      if (state.data) renderResumo();
    }
  }

  function postJson(url, body) {
    var opts = { method: 'POST', cache: 'no-store', headers: { 'X-Requested-With': 'goldtfm' } };
    if (body) { opts.body = JSON.stringify(body); opts.headers['Content-Type'] = 'application/json'; }
    return fetch(url, opts).catch(function () {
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
    // modo de visualizacao, categorias e painel lateral: so mudam a tela, nunca a analise
    $('mode').addEventListener('click', function (ev) {
      var v = ev.target && ev.target.getAttribute && ev.target.getAttribute('data-v');
      if (!MODES[v] || (v === S.mode && !S.hide)) return;
      S.mode = v;
      S.hide = false;                      // escolher um modo volta a mostrar as marcacoes
      changed(false);
    });
    $('hide-all').addEventListener('click', function () { S.hide = !S.hide; hideTip(); changed(false); });
    $('side-toggle').addEventListener('click', function () { S.open = !S.open; saveSettings(); syncControls(); });
    $('pill-health').addEventListener('click', function () { abreLateral('mt5'); });
    $('health-now').addEventListener('click', function () { loadHealth(true); });
    // menus "Categorias" e "Ajustes": um aberto por vez; fecham com clique fora ou Esc
    var menus = [['cats-btn', 'cats-menu'], ['set-btn', 'set-menu']];
    function fechaMenus(menos) {
      menus.forEach(function (m) { if (m[1] !== menos) { $(m[1]).hidden = true; $(m[0]).setAttribute('aria-expanded', 'false'); } });
    }
    menus.forEach(function (m) {
      $(m[0]).addEventListener('click', function (ev) {
        ev.stopPropagation();
        fechaMenus(m[1]);
        $(m[1]).hidden = !$(m[1]).hidden;
        $(m[0]).setAttribute('aria-expanded', String(!$(m[1]).hidden));
      });
      $(m[1]).addEventListener('click', function (ev) { ev.stopPropagation(); });
    });
    document.addEventListener('click', function () { fechaMenus(); });
    document.addEventListener('keydown', function (ev) {
      if (ev.key !== 'Escape') return;
      fechaMenus(); hideTip(); seleciona(null);
    });
    // mouse ou toque: no toque a explicacao abre com um toque curto, em vez de ao passar por cima
    $('chart').addEventListener('pointerdown', function (ev) { state.toque = ev.pointerType === 'touch' || ev.pointerType === 'pen'; }, true);
    $('chart').addEventListener('pointermove', function (ev) { if (ev.pointerType === 'mouse') state.toque = false; }, true);
    $('chart').addEventListener('pointerleave', function (ev) { if (ev.pointerType === 'mouse') hideTip(); });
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
    $('ainfo').addEventListener('change', function () { S.ainfo = $('ainfo').checked; saveSettings(); renderAlertsPanel(); });
    $('nhist').addEventListener('change', function () {
      S.nhist = $('nhist').checked; saveSettings(); state.newsSig = null; loadNews();
    });
    // tela de "MetaTrader 5 nao conectado"
    $('off-yahoo').addEventListener('click', function () { S.src = 'yahoo'; hideOffline(); changed(true); });
    $('off-mt5tab').addEventListener('click', function () { abreLateral('mt5'); });
    $('cel-copy').addEventListener('click', function () {
      var url = $('cel-url').textContent, btn = $('cel-copy');
      var ok = function () { btn.textContent = 'Copiado'; setTimeout(function () { btn.textContent = 'Copiar'; }, 2000); };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(ok).catch(function () { window.prompt('Copie o endereço:', url); });
      } else {
        window.prompt('Copie o endereço:', url);
      }
    });
    // aba Sistema: copiar arquivos para o MetaTrader 5 e diagnostico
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
    document.addEventListener('visibilitychange', function () {
      if (document.hidden) return;
      if (state.data && !state.suspended && Date.now() - state.lastGood > 15000) showMudo(null);      // tela religada: ainda nao e o preco de agora
      loadData(false);
    });
    setInterval(function () { if (!document.hidden) renderCalendar(); }, 60000);   // contagem regressiva da agenda
    setInterval(pollQuote, 1000);                                                  // rotina de mercado: cotacao a cada tick
    setInterval(function () { if (!document.hidden && S.tab === 'mt5' && S.open) loadHealth(false); }, 10000);   // aba Sistema aberta: estado atual
    setInterval(function () { if (!document.hidden && S.tab === 'scalp') loadScalp(false); }, 15000);   // aba Scalp aberta: a cada minuto
    setInterval(loadNews, 30000);                                                  // painel de noticias (o servidor verifica a cada 5 min)
    setInterval(loadAlerts, 5000);                                                 // alertas novos, mesmo com a aba em segundo plano
    setInterval(function () { if (!document.hidden && state.news) renderNewsPanel(); }, 10000);   // contagem da proxima verificacao
  }

  // para conferir de fora (testes e suporte): so leitura do que esta desenhado agora
  window.GoldPainel = {
    cena: function () { return state.cena; }, dados: function () { return state.data; }, teste: function () { return state.teste; },
    desenho: function () { return state.desenho; }
  };

  // tela de abertura: sai assim que houver o que mostrar (os precos, ou o motivo de nao ter precos)
  var aberta = Date.now();
  function fechaAbertura() {
    var tela = $('abertura');
    if (!tela || tela.classList.contains('saindo')) return;
    setTimeout(function () {
      tela.classList.add('saindo');
      setTimeout(function () { if (tela.parentNode) tela.parentNode.removeChild(tela); }, 450);
      try { sessionStorage.setItem('goldtfm.aberto', '1'); } catch (e) { /* sem armazenamento */ }
    }, Math.max(0, 900 - (Date.now() - aberta)));
  }
  setTimeout(fechaAbertura, 6000);

  // --------------------------------------------------------------------- inicio
  if (!LWC) {
    banner('A biblioteca do gráfico não carregou (static/lightweight-charts.js).', true);
    $('chart-loading').hidden = true;
    return;
  }
  initChart();
  syncControls();
  bindControls();
  A.inicia({ el: el, clear: clear, fmt: fmt, getJson: getJson, postJson: postJson, novos: loadAlerts, abre: function () { abreLateral('alerts'); }, tf: function () { return S.tf; } });
  if (location.hash === '#alertas') { S.tab = 'alerts'; S.open = true; syncControls(); }        // aberto por uma notificacao
  selectTab(S.tab);
  renderMt5Tab();
  loadData(true);
  loadNews();
  loadAlerts();
})();
