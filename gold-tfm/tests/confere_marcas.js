/* Confere a camada de desenho do painel (static/marcas.js) fora do navegador. Usado por test_marcas_js.py.

   Entrada (JSON, pela entrada padrao): {spec, casos: [{nome, marks, bars, emas, bid}]}
   Saida (JSON): {falhas: [...], textos, setas, carona, semTexto, visiveis, maior: {limpo}, tempo} */
'use strict';
const M = require('../static/marcas.js');
const NIVEL = { limpo: 1, analise: 2, completo: 3 };
const TELAS = [[1440, 760, 6], [1010, 720, 6], [820, 480, 4], [700, 900, 9], [330, 480, 6], [1900, 420, 2]];
const ALT = 15;

function cruza(a, b, f) { return a[0] < b[2] - f && b[0] < a[2] - f && a[1] < b[3] - f && b[1] < a[3] - f; }

/* Grafico de mentira: as ultimas barras que cabem, com folga em cima e embaixo, como na pagina. */
function monta(caso, W, H, bs, nivel, extra, respiro) {
  const margem = W < 560 ? 104 : 150, n = Math.max(20, Math.floor((W - margem) / bs)), b = caso.bars.slice(-n), passo = caso.bars[1][0] - caso.bars[0][0];
  const alto = Math.max(...b.map(x => x[2])), baixo = Math.min(...b.map(x => x[3])), folga = (alto - baixo) * (respiro || 0.16) || 1;
  const t0 = b[0][0], x0 = bs / 2, max = alto + folga, min = baixo - folga;
  const X = t => x0 + (t - t0) / passo * bs, Y = p => (max - p) / (max - min) * H;
  const emas = {};
  Object.keys(caso.emas).forEach(id => { emas[id] = caso.emas[id].slice(-n).filter(q => q[1] !== null).map(q => [X(q[0]), Y(q[1])]); });
  return Object.assign({
    marks: caso.marks, spec: extra.spec, nivel: nivel, off: {}, parado: false, W: W, H: H, bs: bs, xLast: X(b[b.length - 1][0]), X: X, Y: Y,
    bars: b.map(q => ({ x: X(q[0]), yh: Y(q[2]), yl: Y(q[3]) })), emas: emas, mede: (t, p) => t.length * (p ? 5.6 : 6.3),
    reservados: [[0, 0, Math.min(W * 0.5, 430), 26]], xTexto: 0, escolhida: null, fmt: p => p.toFixed(2), curto: W < 560
  }, extra.env || {});
}

/* Contexto de desenho que so anota: que passe pintou o que, com que espessura, traco e transparencia. */
function gravador() {
  const usos = [], c = { textAlign: '', textBaseline: '', font: '', globalAlpha: 1, lineWidth: 1, strokeStyle: '', fillStyle: '', dash: [], pilha: [] };
  const anota = (tipo, mais) => usos.push(Object.assign({ tipo: tipo, w: c.lineWidth, dash: c.dash.slice(), traco: c.strokeStyle, cheio: c.fillStyle, a: c.globalAlpha }, mais));
  c.save = () => c.pilha.push([c.lineWidth, c.strokeStyle, c.fillStyle, c.dash, c.globalAlpha]);
  c.restore = () => { const p = c.pilha.pop(); if (p) [c.lineWidth, c.strokeStyle, c.fillStyle, c.dash, c.globalAlpha] = p; };
  c.setLineDash = d => { c.dash = d; };
  ['beginPath', 'closePath', 'moveTo', 'lineTo', 'arc', 'clip', 'rect'].forEach(k => { c[k] = () => {}; });
  c.stroke = () => anota('stroke'); c.fill = () => anota('fill');
  c.fillRect = (x, y, w, h) => anota('fillRect', { b: [x, y, x + w, y + h] });
  c.strokeRect = (x, y, w, h) => anota('strokeRect', { b: [x, y, x + w, y + h] });
  c.fillText = t => anota('texto', { t: t }); c.strokeText = t => anota('contorno', { t: t });
  c.measureText = t => ({ width: t.length * 6.3 });
  return { ctx: c, usos: usos };
}

let entrada = '';
process.stdin.on('data', d => { entrada += d; });
process.stdin.on('end', () => {
  const dados = JSON.parse(entrada), spec = dados.spec, out = { falhas: [], textos: 0, setas: 0, carona: 0, semTexto: 0, visiveis: 0, limpo: 0, tempo: 0, fora: 0, trap: 0, muda: 0 };
  const falha = (onde, o, q) => { if (out.falhas.length < 12) out.falhas.push(onde.join(' ') + ': ' + o + (q === undefined ? '' : ' ' + JSON.stringify(q))); else out.fora++; };
  dados.casos.forEach((caso, ci) => {
    const antes = JSON.stringify(caso.marks);
    TELAS.forEach((tela, ti) => {
      if ((ci + ti) % 2 && dados.casos.length > 12) return;                       // metade das combinacoes em cada tela
      let ids = null;
      Object.keys(NIVEL).forEach(modo => {
        const respiro = ci % 3 ? 0.16 : 0.03;                                     // um terco dos graficos quase sem folga em cima e embaixo
        const onde = [caso.nome, tela.join('x'), modo], env = monta(caso, tela[0], tela[1], tela[2], NIVEL[modo], { spec: spec }, respiro);
        const t0 = process.hrtime.bigint(), c = M.cena(env);
        out.tempo = Math.max(out.tempo, Number(process.hrtime.bigint() - t0) / 1e6);
        out.textos += c.textos.length; out.setas += c.setas.length; out.semTexto += c.semTexto.length; out.visiveis += c.marks.length;
        out.carona += Object.keys(c.carona).length;
        // modos: cada um mostra tudo o que o anterior mostrava
        const agora = new Set(c.marks.map(m => m.id));
        if (ids) ids.forEach(id => { if (!agora.has(id)) falha(onde, 'sumiu ao detalhar mais', id); });
        ids = agora;
        if (modo === 'limpo') out.limpo = Math.max(out.limpo, c.textos.length);
        // nada por cima de candle, de outro texto ou fora do grafico
        const caixas = c.textos.map(t => ({ n: t.texto, b: t.b })).concat(c.setas.map(s => ({ n: 'seta', b: [s.x - s.tam / 2, s.acima ? s.y - s.tam : s.y, s.x + s.tam / 2, s.acima ? s.y : s.y + s.tam] })));
        caixas.forEach((k, i) => {
          if (k.b.some(v => !isFinite(v))) falha(onde, 'posicao invalida', k);
          if (k.b[0] < -5 || k.b[1] < -5 || k.b[2] > env.W + 5 || k.b[3] > env.H + 5) falha(onde, 'fora do grafico', k);
          env.bars.forEach(q => { if (cruza(k.b, [q.x - env.bs * 0.4, q.yh, q.x + env.bs * 0.4, q.yl], 0.8)) falha(onde, 'em cima de candle', k); });
          caixas.slice(i + 1).forEach(o => { if (cruza(k.b, o.b, 0.8)) falha(onde, 'texto sobre texto', [k, o]); });
          if (k.n !== 'seta' && env.reservados.some(r => cruza(k.b, r, 0.8))) falha(onde, 'em cima do cabecalho do grafico', k);
        });
        // etiquetas da margem: na ordem dos precos e perto do proprio nivel
        const margem = c.textos.filter(t => t.margem).sort((a, b) => a.y - b.y);
        margem.forEach((t, i) => {
          if (i && t.nivel < margem[i - 1].nivel - 1e-6) falha(onde, 'fora da ordem dos precos', [margem[i - 1].texto, t.texto]);
          if (Math.abs(t.y - t.nivel) > 1.6 * ALT + 0.6) falha(onde, 'longe do nivel', t.texto);
          if (Math.abs(t.y - t.nivel) > 3 && !t.guia && t.b[0] > c.xr + M.FAIXA) falha(onde, 'deslocada sem linha guia', t.texto);
        });
        // todo texto responde ao mouse com a propria explicacao
        c.textos.forEach(t => {
          const id = M.acha(c, (t.b[0] + t.b[2]) / 2, t.y, 6);
          if (id !== t.id) falha(onde, 'o mouse no texto abriu outra marcacao', [t.texto, id, t.id]);
          const p = M.lugar(c, (t.b[0] + t.b[2]) / 2, t.y, 300, 220), mx = (t.b[0] + t.b[2]) / 2;
          if (env.W > 700 && env.H > 470 && (p.x < 0 || p.y < 0 || p.x + 300 > env.W || p.y + 220 > env.H)) falha(onde, 'janela fora do grafico', p);
          if (env.W > 700 && env.H > 470 && mx > p.x && mx < p.x + 300 && t.y > p.y && t.y < p.y + 220) falha(onde, 'janela debaixo do mouse', t.texto);
        });
        // seta de armadilha nunca fica muda: sem espaco alem dela, a etiqueta vai para o lado
        c.setas.forEach(s => { const m = c.marks.find(x => x.id === s.id);
          if (m.cat !== 'trap' || m.old) return;
          out.trap++;
          if (!c.textos.some(t => t.id === s.id)) out.muda++; });
        // o que cobre a area dos candles e pintado atras deles, fino e transparente
        const f = gravador(), g = gravador();
        M.pinta(f.ctx, c, 'fundo'); M.pinta(g.ctx, c, 'frente');
        f.usos.forEach(u => {
          if (u.tipo === 'texto') falha(onde, 'texto atras dos candles', u.t);
          if (u.tipo === 'stroke' && u.w > 2) falha(onde, 'linha grossa', u.w);                    // 2 so na media de 200 (tendencia principal)
          if (u.tipo === 'fillRect') {
            const a = /rgba\(.*,\s*([\d.]+)\)/.exec(u.cheio);
            if (!a || +a[1] > 0.25) falha(onde, 'faixa pouco transparente', u.cheio);
          }
        });
        g.usos.forEach(u => {
          if ((u.tipo === 'fillRect' || u.tipo === 'strokeRect') && env.bars.some(q => cruza(u.b, [q.x - env.bs * 0.4, q.yh, q.x + env.bs * 0.4, q.yl], 0.8))) falha(onde, 'fundo de etiqueta sobre candle', u.b);
        });
        if (f.ctx.pilha.length || g.ctx.pilha.length) falha(onde, 'save sem restore');
        // estados pelo traco: confirmada continua, possivel tracejada; nada depende so da cor
        const por = {}; c.marks.forEach(m => { por[m.id] = m; });
        c.linhas.forEach(l => {
          const m = por[l.id], est = spec.states[m.state].line;
          if (m.cat === 'estr' || m.cat === 'media') return;
          if (m.state === 'possible' && !l.dash.length) falha(onde, 'possivel com linha continua', m.id);
          if (est === 'solid' && l.dash.length && m.cat === 'sr') falha(onde, 'confirmada com linha tracejada', m.id);
          if (l.w > 1) falha(onde, 'linha grossa', m.id);
        });
        c.textos.forEach(t => {
          if (!t.simbolo) return;
          const m = por[t.id], quer = m.state === 'invalidated' ? 'x' : m.state === 'neutral' ? 'ponto' : m.state === 'confirmed' ? 'cheio' : 'vazado';
          if (t.simbolo.forma !== quer) falha(onde, 'simbolo nao mostra o estado', [m.id, m.state, t.simbolo.forma]);
        });
      });
    });
    // categorias e precos parados: so escondem ou acinzentam
    const [W, H, bs] = TELAS[0], tudo = M.cena(monta(caso, W, H, bs, 3, { spec: spec })), cinza = spec.palette.neutro;
    new Set(caso.marks.map(m => m.cat)).forEach(cat => {
      const s = M.cena(monta(caso, W, H, bs, 3, { spec: spec, env: { off: { [cat]: true } } }));
      if (s.marks.some(m => m.cat === cat)) falha([caso.nome, cat], 'categoria desligada continua no grafico');
      if (tudo.marks.filter(m => m.cat !== cat).length !== s.marks.length) falha([caso.nome, cat], 'desligar uma categoria escondeu outra');
    });
    const p = M.cena(monta(caso, W, H, bs, 3, { spec: spec, env: { parado: true } }));
    p.textos.forEach(t => { if (t.cor !== cinza.text) falha([caso.nome], 'precos parados com etiqueta colorida', t.texto); });
    p.linhas.concat(p.faixas).forEach(l => { if (l.cor !== cinza.hex) falha([caso.nome], 'precos parados com linha colorida', l.id); });
    if (p.marks.some(m => m.cat === 'sinal')) falha([caso.nome], 'sinal ao vivo com precos parados');
    if (JSON.stringify(caso.marks) !== antes) falha([caso.nome], 'o desenho mudou a analise');
  });
  process.stdout.write(JSON.stringify(out));
});
