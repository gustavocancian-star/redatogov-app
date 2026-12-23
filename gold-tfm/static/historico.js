/* Pagina do historico das marcacoes da IA: resumo, desempenho, sugestoes, registros e comparacao
   previsto x realizado. Todo texto vindo dos registros entra como texto puro (nunca como HTML). */
(function () {
  'use strict';

  var LWC = window.LightweightCharts;
  var $ = function (id) { return document.getElementById(id); };
  var nf2 = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  var nf1 = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  var nf0 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 });
  var nfx = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 });   // 60 min, 1,9 min, 4 h, 1,8 h
  // o mesmo padrao dos graficos: candles azuis (alta) e pretos (baixa); antes da marcacao, tons claros.
  // alvo verde e invalidacao vermelha, como o resultado; confirmacao cinza (pendente); estrutura ardosia, como no grafico
  var C = { up: '#005ae6', down: '#000000', preUp: '#a9c4f2', preDown: '#a0a0a0', target: '#2f6429', invalid: '#b02030',
            confirm: '#7b838f', entry: '#3d4652', mark: '#3d4652', seg: '#5b6b82' };
  var STATUS = [['acertos', 'ACERTO', 'st-acerto', 'Acerto'], ['parciais', 'PARCIAL', 'st-parcial', 'Parcial'],
                ['erros', 'ERRO', 'st-erro', 'Erro'], ['nao_confirmadas', 'NÃO CONFIRMADO', 'st-nao', 'Não confirmado'],
                ['inconclusivas', 'INCONCLUSIVO', 'st-inc', 'Inconclusivo']];
  var RES_CLASS = { 'ACERTO': 'acerto', 'PARCIAL': 'parcial', 'ERRO': 'erro', 'NÃO CONFIRMADO': 'nao', 'INCONCLUSIVO': 'inc' };
  var TF_STEP = { '1m': 60, '5m': 300, '15m': 900, '1h': 3600, '4h': 14400 };
  var SESSION = { asia: 'Ásia', londres: 'Londres', ny: 'Nova York' };
  var state = { offset: 0, limit: 100, total: 0, chart: null, open: null, timer: null };

  // ------------------------------------------------------------------ utilitarios
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); return n; }
  function fmt(x) { return x === null || x === undefined ? '—' : nf2.format(x); }
  function signed(x, nd) {
    if (x === null || x === undefined) return '—';
    var s = (nd === 1 ? nf1 : nf2).format(Math.abs(x));
    return (x > 0 ? '+' : x < 0 ? '−' : '') + s;
  }
  function dur(m) {
    if (m === null || m === undefined) return '—';
    if (m < 90) return nfx.format(m) + ' min';
    if (m < 2880) return nfx.format(m / 60) + ' h';
    return nfx.format(m / 1440) + ' dias';
  }
  function when(ts) {
    if (!ts) return '—';
    return new Date(ts * 1000).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit',
                                                         minute: '2-digit', second: '2-digit' });
  }
  function ago(ts) {
    if (!ts) return 'nunca';
    var s = Math.max(0, Date.now() / 1000 - ts);
    return s < 90 ? 'há ' + Math.round(s) + ' s' : s < 5400 ? 'há ' + Math.round(s / 60) + ' min' : 'há ' + nf1.format(s / 3600) + ' h';
  }
  function hhmm(ts) { return new Date(ts * 1000).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }); }
  function pct(x) { return x === null || x === undefined ? '—' : nf1.format(x) + '%'; }
  function ci(v) { return v ? nf0.format(v[0]) + '–' + nf0.format(v[1]) + '%' : '—'; }
  function localT(t) { return t - new Date(t * 1000).getTimezoneOffset() * 60; }   // o grafico mostra o relogio deste computador
  // comportamento do preco no prazo da marcacao, em palavras
  var BEHAVIOR = { 'continuidade': 'seguiu na direção esperada (continuidade)', 'reversão': 'andou a favor e depois voltou (reversão)',
                   'contrário': 'foi contra a direção esperada', 'lateral': 'ficou de lado, sem movimento relevante' };
  function badge(status, decided) {
    var b = el('span', 'res ' + (RES_CLASS[status] || 'nao') + (decided ? '' : ' andamento'), decided ? status : 'EM ANDAMENTO');
    b.title = decided ? 'Resultado decidido pelos critérios gravados; não muda mais.' : 'Ainda sem resultado: dentro do prazo de avaliação.';
    return b;
  }
  function dl(pairs) {
    var d = el('dl');
    pairs.forEach(function (p) {
      if (p[1] === null || p[1] === undefined || p[1] === '') return;
      d.appendChild(el('dt', '', p[0]));
      var dd = el('dd');
      if (p[1] instanceof Node) dd.appendChild(p[1]); else dd.textContent = String(p[1]);
      d.appendChild(dd);
    });
    return d;
  }
  function getJson(url) {
    return fetch(url, { cache: 'no-store' }).then(function (r) {
      return r.json().then(function (d) {
        if (!r.ok) throw new Error(d.error || ('erro ' + r.status));
        return d;
      });
    });
  }

  // ------------------------------------------------------------------ filtros
  function query(extra) {
    var p = new URLSearchParams();
    new FormData($('h-form')).forEach(function (v, k) { if (String(v).trim()) p.set(k, String(v).trim()); });
    Object.keys(extra || {}).forEach(function (k) { p.set(k, extra[k]); });
    return p;
  }
  function fromUrl() {
    var p = new URLSearchParams(location.search);
    Array.prototype.forEach.call($('h-form').elements, function (f) { if (f.name && p.has(f.name)) f.value = p.get(f.name); });
  }
  function isoDay(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }

  // ------------------------------------------------------------------ carga
  function load(append) {
    if (!append) state.offset = 0;
    var p = query({ offset: state.offset, limit: state.limit });
    var filters = query();
    history.replaceState(null, '', filters.toString() ? '?' + filters.toString() : location.pathname);
    $('h-export').href = '/api/history/export.csv' + (filters.toString() ? '?' + filters.toString() : '');
    return getJson('/api/history?' + p.toString()).then(function (d) {
      hideBanner();
      state.total = d.total;
      renderStatus(d);
      renderCriteria(d.criteria);
      renderKpis(d.stats.summary);
      renderCharts(d.stats.by);
      renderSuggestions(d.suggestions);
      renderTable(d.rows, append);
      $('h-count').textContent = d.total + (d.total === 1 ? ' registro' : ' registros') + ' com estes filtros';
    }).catch(function (e) { showBanner('Não foi possível carregar o histórico: ' + e.message); });
  }
  function showBanner(t) { var b = $('h-banner'); b.textContent = t; b.className = 'banner error'; b.hidden = false; }
  function hideBanner() { $('h-banner').hidden = true; }

  function pill(cls, text, title) {
    var p = el('span', 'pill ' + cls);
    p.appendChild(el('i'));
    p.appendChild(el('span', '', text));
    if (title) p.title = title;
    return p;
  }
  function renderStatus(d) {
    var box = clear($('h-status')), st = d.status, ig = d.integrity;
    box.appendChild(ig.ok ? pill('ok', 'Registro íntegro · ' + ig.records + ' marcações',
                                 'Cada linha do registro leva o código da anterior; nenhuma alteração encontrada.')
                          : pill('bad', 'ATENÇÃO: registro alterado fora do programa', ig.problems.join(' · ')));
    if (!st.enabled) box.appendChild(pill('bad', 'Histórico desligado', 'O registro está desligado nas configurações (history_enabled).'));
    else if (!st.connected) box.appendChild(pill('wait', 'MetaTrader 5 desconectado: registro e avaliação pausados'));
    else box.appendChild(pill('ok', 'MetaTrader 5 · ' + (st.symbol || 'ouro'), 'Última procura por marcações novas: ' + ago(st.last_scan)));
    if (st.connected) box.appendChild(pill(st.last_eval ? 'ok' : '', st.last_eval ? 'Avaliado ' + ago(st.last_eval) : 'Primeira avaliação em até 1 min',
                                           'As marcações em acompanhamento são reavaliadas a cada minuto com as barras do MetaTrader 5.'));
    if (st.error) box.appendChild(pill('bad', 'Erro: ' + st.error));
    if (!ig.ok) showBanner('O arquivo do histórico foi alterado depois de gravado: ' + ig.problems.slice(0, 3).join(' · ') +
                           '. Os registros afetados aparecem marcados como ALTERADO.');
  }
  function renderCriteria(cr) {
    $('h-criteria-v').textContent = 'critérios versão ' + cr.version;
    var ul = clear($('h-crit'));
    var cur = cr.log.filter(function (v) { return v.version === cr.version; })[0];
    (cur ? cur.details : []).forEach(function (t) { ul.appendChild(el('li', '', t)); });
    var vb = clear($('h-versions'));
    cr.log.slice().reverse().forEach(function (v) {
      var d = el('div', 'h-version');
      d.appendChild(el('h3', '', 'Versão ' + v.version + ' · ' + v.date + (v.version === cr.version ? ' (em uso)' : '')));
      d.appendChild(el('p', 'note', v.summary));
      var u = el('ul');
      (v.details || []).forEach(function (t) { u.appendChild(el('li', '', t)); });
      d.appendChild(u);
      vb.appendChild(d);
    });
  }

  // ------------------------------------------------------------------ resumo
  function kpi(cls, label, value, sub, title) {
    var d = el('dl', 'h-kpi ' + (cls || ''));
    d.appendChild(el('dt', '', label));
    var dd = el('dd', '', value);
    if (sub) dd.appendChild(el('small', '', sub));
    d.appendChild(dd);
    if (title) d.title = title;
    return d;
  }
  function renderKpis(s) {
    var box = clear($('h-kpis'));
    box.appendChild(kpi('', 'Marcações', nf0.format(s.total), s.em_andamento + ' ainda sem resultado',
                        s.acompanhando + ' com resultado e ainda acompanhadas até o fim do prazo.'));
    box.appendChild(kpi('acerto', 'Acertos', nf0.format(s.acertos), 'alvo antes da invalidação'));
    box.appendChild(kpi('parcial', 'Parciais', nf0.format(s.parciais), 'metade do caminho, sem alvo'));
    box.appendChild(kpi('erro', 'Erros', nf0.format(s.erros), 'invalidada ou contrária'));
    box.appendChild(kpi('', 'Percentual de acerto', pct(s.taxa_acerto),
                        s.avaliadas ? 'IC 95% ' + ci(s.ic_acerto) + ' · ' + s.avaliadas + ' avaliadas' : 'nenhuma avaliada ainda',
                        'Acertos ÷ análises avaliadas (acerto + parcial + erro). Com os parciais: ' + pct(s.taxa_acerto_parcial) + '.'));
    box.appendChild(kpi('', 'Não confirmadas', pct(s.taxa_nao_confirmadas), nf0.format(s.nao_confirmadas) + ' de ' + nf0.format(s.decididas) + ' com resultado'));
    box.appendChild(kpi('', 'Inconclusivas', nf0.format(s.inconclusivas), 'dados ou evento excepcional'));
    box.appendChild(kpi('', 'Até a confirmação', dur(s.tempo_confirmacao_min), 'média (gatilho ou confirmação)'));
    box.appendChild(kpi('', 'Até o desfecho', dur(s.tempo_desfecho_min), 'mediana ' + dur(s.tempo_desfecho_mediana_min)));
    box.appendChild(kpi('', 'Movimento médio', s.mfe_atr_medio === null ? '—' : signed(s.mfe_atr_medio) + ' / ' + signed(s.mae_atr_medio),
                        'ATR: maior a favor / contra', 'Médias, nas marcações com resultado, do maior movimento a favor e contra até o resultado, em ATR.'));
  }

  // ------------------------------------------------------------------ graficos de desempenho
  function barsCard(title, sub, group) {
    var card = el('section', 'card h-chart');
    var h = el('h2', '', title);
    if (sub) h.appendChild(el('small', '', sub));
    card.appendChild(h);
    var box = el('div', 'h-bars');
    if (!group || !group.items.length) box.appendChild(el('p', 'h-empty-chart', 'Sem marcações com estes filtros.'));
    (group ? group.items : []).forEach(function (g) {
      var row = el('div', 'h-bar-row');
      var lab = el('div', 'h-bar-label', g.group + ' ');
      lab.appendChild(el('small', '', '(' + g.total + ')'));
      lab.title = g.group;
      row.appendChild(lab);
      var bar = el('div', 'h-bar');
      STATUS.forEach(function (s) {
        if (!g[s[0]]) return;
        var i = el('i', s[2]);
        i.style.width = (100 * g[s[0]] / g.total) + '%';
        i.title = s[3] + ': ' + g[s[0]];
        bar.appendChild(i);
      });
      row.appendChild(bar);
      var note = g.taxa_acerto === null ? 'sem avaliações encerradas' :
        pct(g.taxa_acerto) + ' de acerto · IC 95% ' + ci(g.ic_acerto) + ' · ' + g.avaliadas + ' avaliadas' +
        (g.avaliadas < 20 ? ' · amostra pequena' : '');
      row.appendChild(el('div', 'h-bar-note', note));
      box.appendChild(row);
    });
    card.appendChild(box);
    var key = el('div', 'h-key');
    STATUS.forEach(function (s) { var sp = el('span'); sp.appendChild(el('i', s[2])); sp.appendChild(document.createTextNode(s[3])); key.appendChild(sp); });
    card.appendChild(key);
    return card;
  }
  function weekCard(group) {
    var card = el('section', 'card h-chart');
    var h = el('h2', '', 'Evolução semanal');
    h.appendChild(el('small', '', 'percentual de acerto por semana'));
    card.appendChild(h);
    var box = el('div', 'h-week');
    var items = (group ? group.items : []).slice(-16);
    if (!items.length) box.appendChild(el('p', 'h-empty-chart', 'Sem marcações com estes filtros.'));
    items.forEach(function (g) {
      var col = el('div', 'col');
      col.appendChild(el('b', '', g.taxa_acerto === null ? '—' : nf0.format(g.taxa_acerto) + '%'));
      var v = el('div', 'v');
      v.style.height = Math.max(2, (g.taxa_acerto || 0) * 0.9) + 'px';
      v.title = g.group + ': ' + g.total + ' marcações, ' + g.avaliadas + ' avaliadas';
      col.appendChild(v);
      col.appendChild(el('small', '', g.group.replace(/^\d{4}-/, '')));
      col.appendChild(el('small', '', 'n=' + g.avaliadas));
      box.appendChild(col);
    });
    card.appendChild(box);
    card.appendChild(el('p', 'note small', 'Barras altas com n pequeno não querem dizer muito: veja o intervalo de confiança nos outros quadros.'));
    return card;
  }
  function renderCharts(by) {
    var box = clear($('h-charts'));
    box.appendChild(barsCard('Por tipo de padrão', '', by.kind));
    box.appendChild(barsCard('Por tempo gráfico', '', by.tf));
    box.appendChild(barsCard('Comprador × vendedor', 'direção esperada', by.side));
    box.appendChild(barsCard('Notícias', 'análises de notícias e técnicas perto delas', by.news));
    box.appendChild(barsCard('Por grau de confiança', 'confirmações a favor na identificação', by.confidence));
    box.appendChild(barsCard('Por sessão', 'horário de Nova York', by.session));
    box.appendChild(barsCard('Por volatilidade', 'ATR em relação ao normal recente', by.volatility));
    box.appendChild(barsCard('Tempo maior', 'a favor ou contra a tendência do período acima', by.alignment));
    box.appendChild(barsCard('Por versão dos critérios', 'compare antes e depois de cada mudança', by.criteria));
    box.appendChild(weekCard(by.week));
  }
  function renderSuggestions(list) {
    var ul = clear($('h-sugg'));
    (list || []).forEach(function (s) { ul.appendChild(el('li', s.level || 'info', s.text)); });
  }

  // ------------------------------------------------------------------ tabela
  function renderTable(rows, append) {
    var tb = $('h-table').tBodies[0];
    if (!append) clear(tb);
    rows.forEach(function (r) {
      var tr = el('tr');
      tr.dataset.id = r.id;
      tr.appendChild(el('td', '', r.identified_text));
      tr.appendChild(el('td', '', r.tf_label));
      var pat = el('td', 'pat', r.pattern);
      pat.appendChild(el('small', '', r.description));
      tr.appendChild(pat);
      tr.appendChild(el('td', 'dir-' + r.direction, r.direction));
      tr.appendChild(el('td', 'num', fmt(r.price)));
      tr.appendChild(el('td', '', r.confidence ? r.confidence.points + '/' + r.confidence.max : '—'));
      var res = el('td');
      res.appendChild(badge(r.status, r.decided));
      if (r.decided && !r.final) res.appendChild(el('small', 'h-track', 'acompanhando'));
      res.title = (r.reason || '') + (r.tracking ? ' · Acompanhamento: ' + r.tracking : '');
      tr.appendChild(res);
      var mv = el('td', 'num ' + (r.move_60 > 0 ? 'h-pos' : r.move_60 < 0 ? 'h-neg' : ''),
                  r.move_60 === null || r.move_60 === undefined ? '—' : signed(r.move_60) + (r.move_60_atr !== null ? ' (' + signed(r.move_60_atr) + ' ATR)' : ''));
      mv.title = 'Movimento a favor da direção esperada, 60 minutos de pregão depois da identificação';
      tr.appendChild(mv);
      tr.appendChild(el('td', 'num', dur(r.resolve_min)));
      var bh = el('td', '', r.behavior || '—');
      if (r.behavior) bh.title = (BEHAVIOR[r.behavior] || r.behavior) + (r.final ? '' : ' (até agora)');
      tr.appendChild(bh);
      tr.addEventListener('click', function () { openItem(r.id); });
      tb.appendChild(tr);
    });
    var shown = tb.rows.length;
    $('h-more').hidden = shown >= state.total;
    var empty = $('h-empty');
    empty.hidden = state.total > 0;
    empty.textContent = 'Nenhuma marcação registrada com estes filtros. O histórico é preenchido enquanto o painel está aberto, ' +
      'com o MetaTrader 5 conectado e o mercado funcionando: cada marcação nova entra no momento em que aparece.';
  }

  // ------------------------------------------------------------------ previsto x realizado
  function openItem(id) {
    state.open = id;
    getJson('/api/history/item?id=' + encodeURIComponent(id)).then(renderItem)
      .catch(function (e) { showBanner('Não foi possível abrir o registro: ' + e.message); });
  }
  function closeItem() {
    $('h-modal').hidden = true;
    state.open = null;
    if (state.chart) { state.chart.remove(); state.chart = null; }
  }
  function barAt(bars, ts, step) {
    for (var i = 0; i < bars.length; i++) if (bars[i].t <= ts && ts < bars[i].t + step) return bars[i];
    for (var j = 0; j < bars.length; j++) if (bars[j].t >= ts) return bars[j];
    return null;
  }
  function drawChart(item) {
    var rec = item.record, out = item.outcome || {}, snap = rec.snapshot || {};
    var tf = snap.tf || rec.tf, step = TF_STEP[tf] || 300, t0 = rec.identified_at;
    var box = clear($('h-m-chart'));
    if (state.chart) { state.chart.remove(); state.chart = null; }
    if (!LWC) { box.appendChild(el('p', 'note', 'A biblioteca do gráfico não carregou.')); return; }
    var chart = LWC.createChart(box, {
      autoSize: true,
      layout: { background: { type: LWC.ColorType.Solid, color: '#ffffff' }, textColor: '#1f2329', fontSize: 11 },
      grid: { vertLines: { visible: false }, horzLines: { visible: false } },
      rightPriceScale: { borderColor: '#d0d4da' },
      timeScale: { borderColor: '#d0d4da', timeVisible: true, secondsVisible: false, rightOffset: 6 },
      localization: { locale: 'pt-BR', priceFormatter: function (p) { return nf2.format(p); } }
    });
    state.chart = chart;
    var series = chart.addCandlestickSeries({ upColor: C.up, downColor: C.down, borderUpColor: C.up, borderDownColor: C.down,
                                              wickUpColor: C.up, wickDownColor: C.down, priceLineVisible: false, lastValueVisible: false });
    var map = {};
    (snap.bars || []).forEach(function (b) { map[b[0]] = { t: b[0], o: b[1], h: b[2], l: b[3], c: b[4] }; });
    (item.after || []).forEach(function (b) { map[b[0]] = { t: b[0], o: b[1], h: b[2], l: b[3], c: b[4] }; });
    var bars = Object.keys(map).map(function (k) { return map[k]; }).sort(function (a, b) { return a.t - b.t; });
    series.setData(bars.map(function (b) {
      var pre = b.t + step <= t0, up = b.c >= b.o;
      var d = { time: localT(b.t), open: b.o, high: b.h, low: b.l, close: b.c };
      if (pre) { var col = up ? C.preUp : C.preDown; d.color = col; d.wickColor = col; d.borderColor = col; }
      return d;
    }));
    (snap.marks || []).forEach(function (m) {
      if (m.type === 'hline' && m.price !== null && m.price !== undefined) {
        series.createPriceLine({ price: m.price, title: m.label, lineWidth: 1, axisLabelVisible: true,
                                 color: m.role === 'target' ? C.target : m.role === 'invalid' ? C.invalid : C.confirm,
                                 lineStyle: m.role === 'confirm' ? LWC.LineStyle.Dotted : LWC.LineStyle.Dashed });
      } else if (m.type === 'zone') {
        [m.lo, m.hi].forEach(function (p, k) {
          series.createPriceLine({ price: p, title: k ? 'Entrada' : '', color: C.entry, lineWidth: 1, lineStyle: LWC.LineStyle.Solid, axisLabelVisible: true });
        });
      } else if ((m.type === 'segment' || m.type === 'box') && bars.length) {
        var lvls = m.type === 'box' ? [m.p1, m.p2] : [m.p1];
        lvls.forEach(function (p, k) {
          var a = barAt(bars, m.t1, step), b = barAt(bars, m.t2, step);
          if (!a || !b || a.t >= b.t) return;
          var p2 = m.type === 'segment' ? m.p2 : p;
          var ls = chart.addLineSeries({ color: C.seg, lineWidth: 2, lineStyle: k ? LWC.LineStyle.Dotted : LWC.LineStyle.Solid,
                                         priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
          ls.setData([{ time: localT(a.t), value: p }, { time: localT(b.t), value: p2 }]);
        });
      }
    });
    var marks = [];
    function mark(ts, text, color, shape, pos) {
      var b = ts ? barAt(bars, ts, step) : null;
      if (b) marks.push({ time: localT(b.t), position: pos || 'aboveBar', color: color, shape: shape || 'arrowDown', text: text });
    }
    // a seta da marcacao aponta para a direcao esperada; o alvo fica do lado para onde o preco deveria ir
    var up = rec.direction !== 'baixa', near = up ? 'belowBar' : 'aboveBar', far = up ? 'aboveBar' : 'belowBar';
    mark(t0, 'IA marcou', C.mark, up ? 'arrowUp' : 'arrowDown', near);
    if (out.confirmed_at && out.confirmed_at !== Math.floor(t0) && out.confirmed_at !== out.target_at)
      mark(out.confirmed_at, rec.kind === 'cenario' ? 'gatilho' : 'confirmou', C.confirm, 'circle', near);
    if (out.target_at) mark(out.target_at, 'alvo', C.target, 'circle', far);
    if (out.invalidated_at) mark(out.invalidated_at, 'invalidou', C.invalid, 'square', near);
    marks.sort(function (a, b) { return a.time - b.time; });
    series.setMarkers(marks);
    chart.timeScale().fitContent();
    var lg = clear($('h-m-legend'));
    [['Antes da marcação (como a IA viu)', C.preUp], ['Depois da marcação', C.up], ['Alvo', C.target], ['Invalidação / stop', C.invalid],
     ['Confirmação', C.confirm]].forEach(function (x) {
      var s = el('span'); var i = el('i'); i.style.background = x[1]; s.appendChild(i); s.appendChild(document.createTextNode(x[0])); lg.appendChild(s);
    });
    lg.appendChild(el('span', '', item.after_source ? 'Barras de depois: ' + item.after_source : 'Sem barras de depois (MetaTrader 5 desconectado).'));
  }
  function renderItem(item) {
    var rec = item.record, out = item.outcome || {}, ctx = rec.context || {};
    $('h-m-title').textContent = rec.pattern + ' · ' + (rec.tf === 'news' ? 'notícia' : ({ '1m': 'M1', '5m': 'M5', '15m': 'M15', '1h': 'H1', '4h': 'H4' }[rec.tf] || rec.tf)) +
      ' · expectativa de ' + rec.direction;
    var sub = clear($('h-m-sub'));
    sub.appendChild(document.createTextNode('Identificada em ' + when(rec.identified_at) + ' · ' + (rec.symbol || 'ouro') + ' · '));
    sub.appendChild(badge(out.status || 'NÃO CONFIRMADO', !!(out.decided || out.final)));
    if (item.altered) { sub.appendChild(document.createTextNode(' ')); sub.appendChild(el('span', 'h-altered', 'REGISTRO ALTERADO FORA DO PROGRAMA')); }
    $('h-modal').hidden = false;
    // previsto
    var pred = clear($('h-m-pred'));
    pred.appendChild(el('p', '', rec.description));
    var conf = rec.confidence ? rec.confidence.text : 'sem grau atribuído';
    if (rec.evidence !== null && rec.evidence !== undefined) conf += ' · evidência ' + rec.evidence + '/100';
    var near = (ctx.news_recent || []).map(function (n) { return n.title + ' (' + n.impact + ', há ' + n.age_min + ' min)'; }).join(' · ');
    pred.appendChild(dl([
      ['Preço', 'venda ' + fmt(rec.price.bid) + ' · compra ' + fmt(rec.price.ask)],
      ['Direção esperada', rec.direction],
      ['Confiança', conf],
      ['Confirmação', (rec.confirm || {}).text],
      ['Invalidação', (rec.invalidation || {}).text],
      ['Alvo', (rec.target || {}).text],
      ['Prazo', dur(rec.horizon_min) + ' de pregão'],
      ['Contexto', [SESSION[ctx.session] || ctx.session, ctx.volatility ? 'volatilidade ' + ctx.volatility : '',
                    ctx.alignment ? 'tempo maior ' + ctx.alignment : ''].filter(Boolean).join(' · ')],
      ['Notícias recentes', near],
      ['Próximo indicador', ctx.event_next ? ctx.event_next.title + ' em ' + dur(ctx.event_next.in_min) : ''],
      ['Versão', 'critérios v' + rec.criteria + ' · detector ' + rec.detector]
    ]));
    if (rec.justification && rec.justification.length) {
      pred.appendChild(el('p', 'note small', 'Justificativas técnicas registradas:'));
      var ul = el('ul');
      rec.justification.forEach(function (j) { ul.appendChild(el('li', '', j)); });
      pred.appendChild(ul);
    }
    // realizado
    var real = clear($('h-m-real'));
    var head = el('p');
    var decided = !!(out.decided || out.final);
    head.appendChild(badge(out.status || 'NÃO CONFIRMADO', decided));
    head.appendChild(document.createTextNode(' ' + (out.reason || 'Ainda sem avaliação.')));
    real.appendChild(head);
    real.appendChild(dl([
      [rec.kind === 'cenario' ? 'Gatilho' : 'Confirmação', out.confirmed_at ? when(out.confirmed_at) + ' (' + dur(out.confirm_min) + ' depois)' : 'não ocorreu' + (decided ? '' : ' ainda')],
      ['Alvo atingido', out.target_hit ? 'sim, ' + when(out.target_at) : 'não'],
      ['Invalidada', out.invalidated ? 'sim, ' + when(out.invalidated_at) : 'não'],
      ['Desfecho', out.resolve_min !== null && out.resolve_min !== undefined ? dur(out.resolve_min) + ' depois da identificação' : ''],
      ['No prazo', out.behavior ? (BEHAVIOR[out.behavior] || out.behavior) + (out.final ? '' : ' (até agora)') : ''],
      ['Maior a favor', out.mfe === null || out.mfe === undefined ? '' : signed(out.mfe) + (out.mfe_atr !== null ? ' (' + signed(out.mfe_atr) + ' ATR)' : '') + (decided ? ' até o resultado' : '')],
      ['Maior contra', out.mae === null || out.mae === undefined ? '' : (out.mae === 0 ? '0,00 (não foi contra)' : signed(out.mae) + (out.mae_atr !== null ? ' (' + signed(out.mae_atr) + ' ATR)' : '')) + (decided ? ' até o resultado' : '')],
      ['Acompanhamento', out.tracking || (decided ? '' : 'até o resultado e depois até o fim do prazo (' + dur(rec.horizon_min) + ' de pregão)')],
      ['Indicador no caminho', out.event ? out.event.title + ' às ' + hhmm(out.event.time) : ''],
      ['Avaliado com', out.data ? 'barras de ' + out.data + ' do MetaTrader 5 · ' + (out.bars || 0) + ' barras · ' + when(out.evaluated_at) : '']
    ]));
    var w = out.windows || {}, keys = ['5', '15', '30', '60', '240', '1440'].filter(function (k) { return w[k]; });
    if (keys.length) {
      var t = el('table', 'h-win');
      var hr = el('tr');
      ['Depois de', 'Movimento', 'ATR', 'Máx. a favor', 'Máx. contra'].forEach(function (x) { hr.appendChild(el('th', '', x)); });
      t.appendChild(hr);
      keys.forEach(function (k) {
        var x = w[k], r = el('tr');
        r.appendChild(el('td', '', dur(Number(k))));
        r.appendChild(el('td', x.move > 0 ? 'h-pos' : x.move < 0 ? 'h-neg' : '', signed(x.move)));
        r.appendChild(el('td', '', x.move_atr === null ? '—' : signed(x.move_atr)));
        r.appendChild(el('td', '', signed(x.max_fav)));
        r.appendChild(el('td', '', signed(x.max_adv)));
        t.appendChild(r);
      });
      real.appendChild(t);
      real.appendChild(el('p', 'note small', 'Movimentos a partir do preço da identificação, medidos a favor da direção esperada (positivo = a favor; ' +
                                             'máx. contra = 0 quando o preço não foi contra). As janelas continuam sendo medidas depois do resultado, até o fim do prazo.'));
    }
    // comparacao
    var cmp = clear($('h-m-cmp'));
    var tgt = (rec.target || {}).price, inv = (rec.invalidation || {}).level;
    cmp.appendChild(el('p', '', 'Previsto: ' + rec.direction + ' a partir de ' + fmt(rec.price.bid) + (tgt ? ', alvo em ' + fmt(tgt) : '') +
                               (inv ? ', invalidação em ' + fmt(inv) : '') + ', dentro de ' + dur(rec.horizon_min) + ' de pregão.'));
    var w60 = w['60'];
    var real60 = w60 ? 'Em 60 minutos o preço andou ' + signed(w60.move) + ' (' + (w60.move > 0 ? 'a favor' : w60.move < 0 ? 'contra' : 'parado') + ')' : '';
    cmp.appendChild(el('p', '', 'Realizado: ' + (decided ? out.status + '. ' : 'ainda sem resultado. ') + (real60 ? real60 + '.' : '') +
                               (out.behavior ? ' No prazo, o preço ' + (BEHAVIOR[out.behavior] || out.behavior) + (out.final ? '.' : ' (até agora).') : '')));
    if (!decided) cmp.appendChild(el('p', 'note small', 'O resultado só é classificado pelos critérios gravados; um movimento momentâneo a favor não conta como acerto.'));
    // linha do tempo
    var tl = clear($('h-m-timeline'));
    (item.timeline || []).forEach(function (e) {
      var li = el('li');
      var dec = e.decided || e.final;
      li.appendChild(el('b', '', when(e.at) + ' · ' + (e.final ? 'acompanhamento encerrado: ' + e.status : dec ? 'resultado: ' + e.status : 'em andamento') + ' '));
      li.appendChild(document.createTextNode(e.final && e.tracking ? e.tracking : (e.reason || '')));
      tl.appendChild(li);
    });
    if (!(item.timeline || []).length) tl.appendChild(el('li', 'note', 'Ainda sem avaliação gravada.'));
    drawChart(item);
  }

  // ------------------------------------------------------------------ inicio
  fromUrl();
  $('h-form').addEventListener('submit', function (e) { e.preventDefault(); load(false); });
  $('h-clear').addEventListener('click', function () { $('h-form').reset(); load(false); });
  $('h-print').addEventListener('click', function () { window.print(); });
  $('h-more').addEventListener('click', function () { state.offset += state.limit; load(true); });
  Array.prototype.forEach.call($('h-quick').querySelectorAll('button'), function (b) {
    b.addEventListener('click', function () {
      var days = Number(b.dataset.days), f = $('h-form');
      if (days) {
        var d = new Date();
        f.elements.ate.value = isoDay(d);
        d.setDate(d.getDate() - (days - 1));
        f.elements.de.value = isoDay(d);
      } else { f.elements.de.value = ''; f.elements.ate.value = ''; }
      Array.prototype.forEach.call($('h-quick').querySelectorAll('button'), function (x) { x.setAttribute('aria-pressed', String(x === b)); });
      load(false);
    });
  });
  $('h-m-close').addEventListener('click', closeItem);
  $('h-modal').addEventListener('click', function (e) { if (e.target === $('h-modal')) closeItem(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && state.open) closeItem(); });
  load(false);
  state.timer = setInterval(function () { if (!state.open && document.visibilityState === 'visible') load(false); }, 60000);
})();
