/* Camada de representacao grafica do painel: recebe as marcacoes prontas (visual.py, campo "marks" de /api/data) e decide
   onde cada traco e cada etiqueta cabe na tela. Nao calcula sinal e nao muda a analise: os modos e as categorias so
   filtram o que aparece. Sao as mesmas regras do indicador OURO_Leitura_IA, no MetaTrader 5:

     - tracos e faixas ficam atras dos candles; etiquetas, na margem direita ou num lugar sem candle e sem outro texto;
     - a marcacao mais importante escolhe o lugar primeiro; sem lugar perto, o codigo dela entra na etiqueta vizinha;
     - possivel = tracejado e simbolo vazado; confirmada = linha continua e simbolo cheio; invalidada = X cinza;
       neutra = ponto cinza. As cores vem do servidor (visual.spec), cada uma com uma finalidade so.

   Nao usa a pagina nem a biblioteca do grafico: quem chama entrega as coordenadas prontas (assim da para testar sozinho). */
(function (root) {
  'use strict';

  var FONTE = 'Inter, -apple-system, "Segoe UI", Roboto, sans-serif';
  var LETRA = { n: '600 11px ' + FONTE, p: '600 10px ' + FONTE };
  var ALT = 15, ALT_P = 13;              // altura das etiquetas
  var FAIXA = 16;                        // largura, na margem, da regiao de entrada e das linhas de SL e TP
  var FOLGA = 7;                         // entre a faixa e as etiquetas
  var LUGAR_SETA = 13;                   // espaco do simbolo antes do texto
  var PE = 18;                           // altura do risco de noticia ou evento, no pe do grafico
  var TRACOS = { solid: [], dash: [6, 4], dot: [1.5, 3.5] };
  var ALCANCE = 6;                       // distancia do mouse ate uma linha para ela responder
  var PRESOS = { sinal: 1, trap: 1 };    // com os dados parados, sinal e armadilha antigos nao podem parecer atuais

  function rgba(hex, a) {
    var n = parseInt(hex.slice(1), 16);
    return 'rgba(' + (n >> 16) + ',' + ((n >> 8) & 255) + ',' + (n & 255) + ',' + a + ')';
  }
  function num(v) { return typeof v === 'number' && isFinite(v); }
  function lim(v, a, b) { return v < a ? a : v > b ? b : v; }

  /* Filtro de exibicao: nivel do modo (1 Limpo, 2 Analise, 3 Completo) e categorias desligadas. */
  function visiveis(marks, nivel, off, parado) {
    return (marks || []).filter(function (m) { return m.level <= nivel && !(off && off[m.cat]) && !(parado && PRESOS[m.cat]); });
  }

  /* env: marks, spec, nivel, off, parado, W, H, bs (largura de uma barra), xLast (centro da ultima barra), X(t), Y(preco),
     bars [{x, yh, yl}] (as visiveis, em ordem), emas {id: [[x, y], ...]}, mede(texto, pequeno), reservados [[x1,y1,x2,y2]],
     xTexto (onde as etiquetas comecam, quando ha algo na margem), escolhida (id), fmt(preco), curto (tela estreita). */
  function cena(env) {
    var W = env.W, H = env.H, X = env.X, Y = env.Y, bars = env.bars || [], bs = env.bs;
    var marks = visiveis(env.marks, env.nivel, env.off, env.parado), pal = env.spec.palette, estados = env.spec.states;
    var out = { marks: marks, faixas: [], linhas: [], curvas: [], setas: [], textos: [], alvos: [], junto: {}, lider: {}, carona: {},
      semTexto: [], bars: bars, W: W, H: H, bs: bs, xr: env.xLast + bs, xLast: env.xLast };
    var xr = out.xr, xf = xr + FAIXA, ocupado = (env.reservados || []).slice(), porId = {}, riscos = [];

    marks.forEach(function (m) { porId[m.id] = m; });
    marks.forEach(function (m) {                                    // no mesmo lugar: divide a etiqueta com a lider
      if (!m.group || !porId[m.group] || m.group === m.id) return;
      out.lider[m.id] = m.group;
      (out.junto[m.group] = out.junto[m.group] || []).push(m.id);
    });

    function cinza(m) { return env.parado || m.state === 'invalidated' || m.state === 'neutral'; }
    function corTraco(m) { return pal[cinza(m) ? 'neutro' : m.color].hex; }
    function corTexto(m) { return pal[cinza(m) ? 'neutro' : m.color].text; }
    function forca(m) { return m.old || env.parado ? 0.45 : 1; }

    // ------------------------------------------------------------ o que ja esta ocupado
    function semTexto(b, ate) {
      for (var i = 0, n = ate === undefined ? ocupado.length : ate; i < n; i++) {
        var o = ocupado[i];
        if (b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]) return false;
      }
      return true;
    }
    function entre(x1, x2) {                                        // indices das barras entre dois x
      if (!bars.length) return [0, -1];
      return [Math.max(0, Math.floor((x1 - bars[0].x) / bs - 0.5)), Math.min(bars.length - 1, Math.ceil((x2 - bars[0].x) / bs + 0.5))];
    }
    function semCandle(b) {
      var r = entre(b[0], b[2]);
      for (var i = r[0]; i <= r[1]; i++) if (bars[i].yh - 2 < b[3] && bars[i].yl + 2 > b[1]) return false;
      return true;
    }
    function setaLivre(x, tam, y1, y2) {                            // movimento ingreme: o candle vizinho pode passar da ponta da seta
      return !bars.some(function (q) { return Math.abs(q.x - x) < tam / 2 + bs * 0.45 && q.yh < y2 && q.yl > y1; });
    }
    function semLinha(b) {
      var i, k;
      for (i = 0; i < riscos.length; i++) {
        if (riscos[i][1] >= b[1] && riscos[i][1] <= b[3] && b[0] < riscos[i][2] && b[2] > riscos[i][0]) return false;
      }
      for (k = 0; k < out.curvas.length; k++) {
        var pts = out.curvas[k].pts;
        for (i = 0; i < pts.length; i++) if (pts[i][0] >= b[0] - bs && pts[i][0] <= b[2] + bs && pts[i][1] >= b[1] && pts[i][1] <= b[3]) return false;
      }
      return true;
    }

    // ------------------------------------------------------------ tracos
    function linha(m, x1, y1, x2, y2, estilo, largura) {
      if (x1 === null || x2 === null || y1 === null || y2 === null) return;
      if (x2 < 0 || x1 > W || (y1 < -2 && y2 < -2) || (y1 > H + 2 && y2 > H + 2)) return;
      if (y1 === y2) { x1 = Math.max(x1, 0); riscos.push([x1, y1, Math.min(x2, W)]); }
      if (x2 - x1 < 1 && y1 === y2) return;
      out.linhas.push({ id: m.id, x1: x1, y1: y1, x2: x2, y2: y2, cor: corTraco(m), a: forca(m), dash: TRACOS[estilo] || [], w: largura || 1 });
      out.alvos.push({ id: m.id, tipo: 'linha', b: [x1, y1, x2, y2] });
    }
    function faixa(m, x1, x2, lo, hi, estilo, borda, vazada, alfa) {
      var a = Y(hi), b = Y(lo);
      if (x1 === null || x2 === null || a === null || b === null) return;
      var ya = Math.min(a, b), yb = Math.max(a, b);
      x1 = Math.max(x1, 0);
      if (x2 <= x1 || yb < 0 || ya > H) return;
      if (yb - ya < 2) { ya -= 1; yb += 1; }
      out.faixas.push({ id: m.id, x1: x1, y1: ya, x2: x2, y2: yb, cor: corTraco(m), a: alfa * forca(m), vazada: !!vazada });
      out.alvos.push({ id: m.id, tipo: 'faixa', b: [x1, ya, x2, yb] });
      if (num(borda)) linha(m, x1, Y(borda), x2, Y(borda), estilo);  // o estado aparece na borda: continua ou tracejada
    }
    /* A seta fica perto da maxima (ou minima) marcada, mas livre dos candles vizinhos. */
    function ponta(x, y, acima) {
      var fim = y, r = entre(x - 6, x + 6);
      for (var i = r[0]; i <= r[1]; i++) {
        if (acima && bars[i].yh < fim && bars[i].yh > y - 40) fim = bars[i].yh;
        if (!acima && bars[i].yl > fim && bars[i].yl < y + 40) fim = bars[i].yl;
      }
      return acima ? fim - 4 : fim + 4;
    }
    function simbolo(m) {                                           // cheio, vazado, X ou ponto: o estado nao depende da cor
      if (m.state === 'invalidated') return 'x';
      if (m.state === 'neutral' || env.parado || !m.dir) return 'ponto';
      return m.state === 'confirmed' ? 'cheio' : 'vazado';
    }

    var pedidos = [];
    marks.forEach(function (m) {
      var estilo = (estados[m.state] || estados.neutral).line, so = !out.lider[m.id];
      if (env.parado) estilo = 'dot';
      m.strokes.forEach(function (s) {
        if ((s.level || 1) > env.nivel) return;
        if (s.kind === 'level') {
          if (so) linha(m, X(s.t1), Y(s.p), xr, Y(s.p), estilo);
        } else if (s.kind === 'zone') {
          if (so) faixa(m, X(s.t1), s.t2 ? X(s.t2) : xr, s.lo, s.hi, estilo, s.edge, s.hollow, env.spec.zone_alpha);
        } else if (s.kind === 'segment') {
          linha(m, X(s.t1), Y(s.p1), X(s.t2), Y(s.p2), estilo);
        } else if (s.kind === 'vertical') {
          var xv = X(s.t);
          if (xv !== null && xv >= 0 && xv <= W) linha(m, xv, H - PE, xv + 0.01, H, 'solid');
        } else if (s.kind === 'ema') {
          var pts = env.emas && env.emas[s.id];
          if (pts && pts.length > 1) {
            out.curvas.push({ id: m.id, pts: pts, cor: corTraco(m), a: env.parado ? 0.45 : 0.9, w: s.width, dash: TRACOS[s.line] || [] });
            out.alvos.push({ id: m.id, tipo: 'curva', pts: pts });
          }
        } else if (s.kind === 'arrow') {
          var acima = s.side === 'above', xa = X(s.t), ya = Y(s.p), tam = s.small ? 7 : 10;
          if (xa === null || ya === null || xa < 0 || xa > W) return;
          var tip = ponta(xa, ya, acima), b = [xa - tam / 2 - 1, acima ? tip - tam : tip, xa + tam / 2 + 1, acima ? tip : tip + tam];
          if (b[1] < 0 || b[3] > H || !semTexto(b) || !setaLivre(xa, tam, b[1], b[3])) { out.semTexto.push(m.id); return; }   // sem lugar: so no painel
          out.setas.push({ id: m.id, x: xa, y: tip, acima: acima, tam: tam, forma: simbolo(m), sobe: m.dir === 'up', cor: corTraco(m), a: forca(m) });
          out.alvos.push({ id: m.id, tipo: 'seta', b: b });
          ocupado.push(b);
        } else if (s.kind === 'margin') {
          var ym = Y(s.p);
          if (ym === null || xr > W) return;
          linha(m, xr, ym, xf, ym, estilo);
          if (s.text) pedidos.push({ m: m, texto: s.text + ' ' + env.fmt(s.p), prio: m.prio - 12, y: ym, sinal: false });
        } else if (s.kind === 'margin_zone') {
          if (xr > W) return;
          faixa(m, xr, xf, s.lo, s.hi, estilo, null, false, 0.24);
          linha(m, xr, Y(s.hi), xf, Y(s.hi), estilo);
          linha(m, xr, Y(s.lo), xf, Y(s.lo), estilo);
        }
      });
      if (m.label && m.label.at === 'margin' && so) {
        var texto = m.label.text, junto = out.junto[m.id] || [];
        if (env.curto) {                                                     // tela estreita: "S 3.658,66+"; o resto aparece ao tocar
          texto = m.cat === 'sinal' ? texto.split(' ')[0] : texto.replace(/ \u00d7\d+$/, '');
          if (junto.length) texto += '+';
        } else junto.forEach(function (id) { if (texto.indexOf(porId[id].code) < 0) texto += ' \u00b7 ' + porId[id].code; });
        pedidos.push({ m: m, texto: texto, prio: m.prio, y: Y(m.label.p), sinal: !!m.label.sym });
      }
    });

    // ------------------------------------------------------------ etiquetas
    function escreve(m, texto, b, sinal, pequeno) {
      var t = { id: m.id, texto: texto, x: b[0] + (sinal ? LUGAR_SETA : 0), y: (b[1] + b[3]) / 2, b: b, cor: corTexto(m), pequeno: !!pequeno, a: env.parado ? 0.7 : 1 };
      if (sinal) t.simbolo = { forma: simbolo(m), sobe: m.dir === 'up', cor: corTraco(m) };
      out.textos.push(t);
      out.alvos.push({ id: m.id, tipo: 'texto', b: b, texto: t });
      ocupado.push(b);
      return t;
    }

    /* Etiqueta sem lugar: o codigo dela entra na etiqueta vizinha mais proxima ("R 3.666,39 . OB"). Nada fica por cima de nada. */
    function pegaCarona(p) {
      var cod = p.texto.split(' ')[0], extra = env.curto ? '+' : ' \u00b7 ' + cod, melhor = null, menor = Infinity;
      out.textos.forEach(function (t) {
        if (!t.margem || t.id === p.m.id) return;
        var d = Math.abs(t.y - p.y);
        if (d > 2 * ALT) return;
        if (t.cor !== corTexto(p.m)) d += ALT;                      // de preferencia uma etiqueta da mesma cor
        var ja = t.texto.indexOf(extra) >= 0 || t.texto.indexOf(cod + ' ') === 0;
        var novo = env.mede(t.texto + extra), x2 = t.x + novo + 3;
        if (!ja && (x2 > W - 2 || !semTexto([t.b[2] + 0.5, t.b[1], x2, t.b[3]]) || (t.b[0] < xr && !semCandle([t.b[2], t.b[1], x2, t.b[3]])))) return;
        if (d < menor) { menor = d; melhor = { t: t, ja: ja, x2: x2 }; }
      });
      if (!melhor) { out.semTexto.push(p.m.id); return; }
      out.carona[p.m.id] = melhor.t.id;
      if (melhor.ja) return;
      melhor.t.texto += extra;
      melhor.t.b[2] = melhor.x2;                                    // a mesma caixa esta em ocupado e nos alvos
    }

    pedidos.sort(function (a, b) { return b.prio - a.prio; });
    var xt = Math.max(xf + FOLGA, env.xTexto || 0), maximo = Math.round(1.6 * ALT), antes = ocupado.length;
    pedidos.forEach(function (p) {
      if (p.y === null || p.y < 0 || p.y > H) return;
      var w = env.mede(p.texto) + (p.sinal ? LUGAR_SETA : 0) + 4, x = xt, d, s, b, achou = null;
      if (x + w > W - 2) x = W - 2 - w;                             // sem margem (grafico rolado ou apertado): so onde nao ha candle
      if (x < 2) return;
      for (d = 0; d <= maximo && !achou; d++) {
        for (s = -1; s <= 1 && !achou; s += 2) {
          b = [x, p.y + s * d - ALT / 2, x + w, p.y + s * d + ALT / 2];
          if (b[1] >= 0 && b[3] <= H && semTexto(b) && (x >= xr || semCandle(b))) achou = b;
        }
      }
      if (!achou) { pegaCarona(p); return; }
      var t = escreve(p.m, p.texto, achou, p.sinal);
      t.margem = true;
      t.nivel = p.y;
      t.pedido = p;
    });

    /* Na margem, a ordem das etiquetas e a dos precos: as alturas escolhidas acima sao repartidas de cima para baixo.
       Repartir em ordem nunca aumenta o maior deslocamento, entao toda etiqueta continua perto do nivel dela. Se um texto
       largo nao couber na altura que lhe toca, a menos importante das trocadas deixa a margem e entra na etiqueta vizinha. */
    var margem, alturas;
    function cabe(t, i) {
      var b = [t.b[0], alturas[i] - ALT / 2, t.b[2], alturas[i] + ALT / 2];
      return semTexto(b, antes) && (b[0] >= xr || semCandle(b));
    }
    function tira(t) {
      out.textos.splice(out.textos.indexOf(t), 1);
      ocupado.splice(ocupado.indexOf(t.b), 1);
      out.alvos = out.alvos.filter(function (a) { return a.texto !== t; });
      pegaCarona(t.pedido);
      Object.keys(out.carona).forEach(function (id) { if (out.carona[id] === t.id) out.carona[id] = out.carona[t.id] || t.id; });
    }
    for (;;) {
      margem = out.textos.filter(function (t) { return t.margem; }).sort(function (a, b) { return a.nivel - b.nivel || a.y - b.y; });
      alturas = margem.map(function (t) { return t.y; }).sort(function (a, b) { return a - b; });
      if (margem.every(cabe)) break;
      var cede = null;
      margem.forEach(function (t, i) { if (t.y !== alturas[i] && (!cede || t.pedido.prio < cede.pedido.prio)) cede = t; });
      if (!cede) break;
      tira(cede);
    }
    margem.forEach(function (t, i) { t.y = alturas[i]; t.b[1] = t.y - ALT / 2; t.b[3] = t.y + ALT / 2; });
    margem.forEach(function (t) {
      var x = t.b[0];
      if (Math.abs(t.y - t.nivel) > 3 && x > xf) t.guia = [xf, t.nivel, x - 2, t.y];             // liga a etiqueta deslocada ao nivel dela
      else if (x > xf + 3 * FOLGA) t.guia = [xr, t.nivel, x - 3, t.y];                          // etiqueta depois da previsao
    });

    /* Etiqueta curta junto de um candle (BOS, CHOCH, TRAP): procura um lugar sem candle e sem outro texto, afastando-se do preco.
       Sem espaco (topo na borda da tela), vai para o lado da seta. */
    function cabeJunto(b, linhas, aoLado) {
      return b[0] >= 2 && b[2] <= W - 2 && semTexto(b) && (aoLado ? ladoLivre(b) : semCandle(b)) && (!linhas || semLinha(b));
    }
    function ladoLivre(b) {                                         // como semCandle, sem contar o candle marcado, que fica fora da caixa
      return !bars.some(function (q) { return q.x + bs * 0.45 > b[0] && q.x - bs * 0.45 < b[2] && q.yh - 2 < b[3] && q.yl + 2 > b[1]; });
    }
    marks.forEach(function (m) {
      if (!m.label || m.label.at !== 'point' || m.old) return;
      var x = X(m.label.t), y0 = Y(m.label.p);
      if (x === null || y0 === null || x < 0 || x > W) return;
      var texto = m.label.text, seta = m.strokes.some(function (s) { return s.kind === 'arrow'; });
      if (seta && !out.setas.some(function (s) { return s.id === m.id; })) return;              // sem a seta, o texto sozinho confunde
      (out.junto[m.id] || []).forEach(function (id) { texto += ' \u00b7 ' + porId[id].code; });
      var sinal = !!m.label.sym && !!m.dir, w = env.mede(texto) + (sinal ? LUGAR_SETA : 0) + 4, acima = m.label.side === 'above';
      if (seta) y0 = out.setas.filter(function (s) { return s.id === m.id; })[0].y;
      var folga = seta ? 12 : 3, volta, passo, v, b;
      for (volta = 0; volta < 2; volta++) {
        for (passo = 0; passo <= (volta ? 14 : 7); passo++) {
          var y1 = acima ? y0 - folga - ALT - passo * 4 : y0 + folga + passo * 4;
          if (y1 < 0 || y1 + ALT > H) break;
          for (v = 0; v < 3; v++) {
            var x1 = v === 0 ? x - w / 2 : v === 1 ? x - w : x;
            b = [x1, y1, x1 + w, y1 + ALT];
            if (!cabeJunto(b, volta === 0)) continue;
            escreve(m, texto, b, sinal);
            return;
          }
        }
      }
      var ys = Math.max(0, Math.min(H - ALT, y0 + (acima ? -5 : 5) - ALT / 2)), vao = Math.max(8, bs / 2 + 2);
      for (volta = 0; seta && volta < 2; volta++) {
        for (v = 0; v < 2; v++) {
          var xl = v ? x + vao : x - vao - w;
          b = [xl, ys, xl + w, ys + ALT];
          if (!cabeJunto(b, volta === 0, true)) continue;
          escreve(m, texto, b, sinal);
          return;
        }
      }
      out.semTexto.push(m.id);
    });

    /* Noticias e eventos: texto pequeno no pe do grafico, ao lado do risco. */
    marks.forEach(function (m) {
      if (!m.label || m.label.at !== 'bottom') return;
      var x = X(m.label.t);
      if (x === null || x < 0 || x > W) return;
      var w = env.mede(m.label.text, true) + 4;
      for (var v = 0; v < 2; v++) {
        var x1 = v ? x - 3 - w : x + 3, b = [x1, H - ALT_P - 2, x1 + w, H - 2];
        if (x1 < 0 || x1 + w > W || !semTexto(b) || !semCandle(b)) continue;
        escreve(m, m.label.text, b, false, true);
        return;
      }
      out.semTexto.push(m.id);
    });
    out.escolhida = env.escolhida && porId[env.escolhida] ? (out.lider[env.escolhida] || env.escolhida) : null;
    return out;
  }

  // ---------------------------------------------------------------- desenho
  function risca(ctx, x1, y1, x2, y2) {
    if (y1 === y2) y1 = y2 = Math.round(y1) + 0.5;                  // linha de 1 ponto, nitida
    if (Math.abs(x2 - x1) < 0.5) x1 = x2 = Math.round(x1) + 0.5;
    ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
  }
  /* Simbolo de estado: triangulo cheio (confirmada), vazado (possivel), X (invalidada) ou ponto (neutra), dentro de um quadrado. */
  function desenhaSimbolo(ctx, forma, sobe, x, y, tam, cor) {
    var r = tam / 2;
    ctx.setLineDash([]);
    ctx.strokeStyle = ctx.fillStyle = cor;
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    if (forma === 'x') {
      r *= 0.72;
      ctx.moveTo(x - r, y - r); ctx.lineTo(x + r, y + r); ctx.moveTo(x + r, y - r); ctx.lineTo(x - r, y + r); ctx.stroke();
      return;
    }
    if (forma === 'ponto') { ctx.arc(x, y, r * 0.5, 0, Math.PI * 2); ctx.fill(); return; }
    var s = sobe ? -1 : 1;
    ctx.moveTo(x - r * 0.95, y - s * r * 0.8); ctx.lineTo(x + r * 0.95, y - s * r * 0.8); ctx.lineTo(x, y + s * r * 0.95); ctx.closePath();
    if (forma === 'cheio') ctx.fill();
    else { ctx.save(); ctx.fillStyle = '#ffffff'; ctx.fill(); ctx.restore(); ctx.stroke(); }
  }

  function pinta(ctx, c, passe) {
    if (!c) return;
    ctx.save();
    ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
    if (passe === 'fundo') {                                        // atras dos candles
      c.faixas.forEach(function (f) {
        var sel = f.id === c.escolhida;
        if (f.vazada) {
          ctx.setLineDash([]); ctx.lineWidth = 1; ctx.strokeStyle = rgba(f.cor, sel ? 0.8 : 0.4);
          ctx.strokeRect(Math.round(f.x1) + 0.5, Math.round(f.y1) + 0.5, Math.round(f.x2 - f.x1), Math.round(f.y2 - f.y1));
        } else { ctx.fillStyle = rgba(f.cor, sel ? Math.min(0.32, f.a * 2) : f.a); ctx.fillRect(f.x1, f.y1, f.x2 - f.x1, f.y2 - f.y1); }
      });
      c.curvas.forEach(function (l) {
        ctx.strokeStyle = rgba(l.cor, l.a); ctx.lineWidth = l.w + (l.id === c.escolhida ? 1 : 0); ctx.setLineDash(l.dash); ctx.lineJoin = 'round';
        ctx.beginPath();
        l.pts.forEach(function (p, i) { if (i) ctx.lineTo(p[0], p[1]); else ctx.moveTo(p[0], p[1]); });
        ctx.stroke();
      });
      c.linhas.forEach(function (l) {
        ctx.strokeStyle = rgba(l.cor, l.a); ctx.lineWidth = l.w + (l.id === c.escolhida ? 1 : 0); ctx.setLineDash(l.dash);
        risca(ctx, l.x1, l.y1, l.x2, l.y2);
      });
      c.textos.forEach(function (t) {
        if (!t.guia) return;
        ctx.strokeStyle = rgba(c.corGuia || '#7B838F', 0.45); ctx.lineWidth = 1; ctx.setLineDash([]);
        ctx.beginPath(); ctx.moveTo(t.guia[0], t.guia[1]); ctx.lineTo(t.guia[2], t.guia[3]); ctx.stroke();
      });
    } else {                                                        // etiquetas e setas: nunca caem sobre um candle
      c.setas.forEach(function (s) {
        ctx.globalAlpha = s.a;
        desenhaSimbolo(ctx, s.forma, s.sobe, s.x, s.acima ? s.y - s.tam / 2 : s.y + s.tam / 2, s.tam, s.cor);
        ctx.globalAlpha = 1;
      });
      c.textos.forEach(function (t) {
        var b = t.b, sel = t.id === c.escolhida;
        ctx.fillStyle = sel ? '#eef0f3' : 'rgba(255,255,255,.86)';
        ctx.fillRect(b[0], b[1], b[2] - b[0], b[3] - b[1]);
        if (sel) { ctx.strokeStyle = t.cor; ctx.lineWidth = 1; ctx.setLineDash([]); ctx.strokeRect(b[0] - 1.5, b[1] - 0.5, b[2] - b[0] + 3, b[3] - b[1] + 1); }
        ctx.globalAlpha = t.a;
        if (t.simbolo) desenhaSimbolo(ctx, t.simbolo.forma, t.simbolo.sobe, b[0] + 5.5, t.y, 9, t.simbolo.cor);
        ctx.font = t.pequeno ? LETRA.p : LETRA.n;
        ctx.fillStyle = t.cor;
        ctx.fillText(t.texto, t.x + 1, t.y + 0.5);
        ctx.globalAlpha = 1;
      });
    }
    ctx.restore();
  }

  // ---------------------------------------------------------------- mouse
  function ateReta(x, y, b) {
    var dx = b[2] - b[0], dy = b[3] - b[1], q = dx * dx + dy * dy, u = q ? lim(((x - b[0]) * dx + (y - b[1]) * dy) / q, 0, 1) : 0;
    return Math.hypot(b[0] + u * dx - x, b[1] + u * dy - y);
  }

  /* Marcacao debaixo do ponto: textos e setas valem mais que linhas, e linhas mais que faixas. -> id ou null */
  function acha(c, x, y, alcance) {
    if (!c) return null;
    var melhor = null, nota = Infinity, r = alcance || ALCANCE;
    c.alvos.forEach(function (a) {
      var n = Infinity, b = a.b, d;
      if (a.tipo === 'texto') { if (x >= b[0] - 3 && x <= b[2] + 3 && y >= b[1] - 2 && y <= b[3] + 2) n = 0; }
      else if (a.tipo === 'seta') { if (x >= b[0] - 5 && x <= b[2] + 5 && y >= b[1] - 5 && y <= b[3] + 5) n = 1; }
      else if (a.tipo === 'linha') { d = ateReta(x, y, b); if (d < r) n = 100 + d; }
      else if (a.tipo === 'curva') {
        for (var i = 1; i < a.pts.length; i++) {
          if (a.pts[i][0] < x - c.bs || a.pts[i - 1][0] > x + c.bs) continue;
          d = ateReta(x, y, [a.pts[i - 1][0], a.pts[i - 1][1], a.pts[i][0], a.pts[i][1]]);
          if (d < Math.min(n, r - 1)) n = 250;
        }
      } else if (x >= b[0] && x <= b[2] && y >= b[1] - 2 && y <= b[3] + 2) n = 300 + (b[3] - b[1]) * 0.1;      // faixa mais estreita vale mais
      if (n < nota) { nota = n; melhor = a.id; }
    });
    return melhor;
  }

  /* Lugar da janela de explicacao: dos cantos em volta do mouse, o que cobre menos candles (os ultimos valem mais). */
  function lugar(c, mx, my, w, h) {
    var xs = [mx + 18, mx - 18 - w, mx - w / 2], ys = [my + 18, my - 18 - h, my - h / 2, my - h / 4], melhor = null, menos = Infinity;
    xs.forEach(function (px, p) {
      ys.forEach(function (py, q) {
        var x = lim(px, 4, Math.max(4, c.W - w - 4)), y = lim(py, 4, Math.max(4, c.H - h - 4)), custo = p + q;
        if (mx >= x - 6 && mx <= x + w + 6 && my >= y - 6 && my <= y + h + 6) custo += 1e6;                     // nunca debaixo do mouse
        c.bars.forEach(function (b, i) {
          if (b.x >= x && b.x <= x + w && b.yh < y + h && b.yl > y) custo += c.bars.length - i <= 12 ? 40 : 10;
        });
        if (custo < menos) { menos = custo; melhor = { x: x, y: y }; }
      });
    });
    return melhor;
  }

  var api = { cena: cena, pinta: pinta, acha: acha, lugar: lugar, visiveis: visiveis, simbolo: desenhaSimbolo, rgba: rgba, LETRA: LETRA, FAIXA: FAIXA, FOLGA: FOLGA };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GoldMarcas = api;
})(typeof window !== 'undefined' ? window : this);
