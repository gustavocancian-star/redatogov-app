/* Abre a pagina do Gold TFM num navegador de verdade (Chromium, pelo Playwright) e usa como o operador usa: periodos, modos,
   mouse, clique, toque, painel recolhido, categorias e quedas de conexao. Usado por test_pagina.py.

     node confere_pagina.js <endereco> <modos|mouse|controles|toque|abertura|modelo|ticks|programa>    -> JSON {falhas: [...], conferidos: {...}} */
'use strict';
const { chromium } = require('playwright');
const [, , url, roteiro] = process.argv;
const falhas = [], conferidos = {};
const falha = (onde, o, q) => falhas.push(onde + ': ' + o + (q === undefined ? '' : ' ' + JSON.stringify(q)));
const conta = (k, n) => { conferidos[k] = (conferidos[k] || 0) + (n === undefined ? 1 : n); };

async function abre(b, nome, w, h, toque) {
  const ctx = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1, locale: 'pt-BR', timezoneId: 'America/Sao_Paulo', hasTouch: !!toque, isMobile: !!toque });
  const p = await ctx.newPage();
  p.on('pageerror', e => falha(nome, 'erro na pagina', e.message));
  await p.goto(url, { waitUntil: 'load' });
  await pronto(p);
  return p;
}
const pronto = p => p.waitForFunction(() => document.getElementById('chart-loading').hidden && window.GoldPainel && GoldPainel.cena(), null, { timeout: 25000 });
const espera = (p, f, arg, ms) => p.waitForFunction(f, arg, { timeout: ms || 15000 }).then(() => true, () => false);
async function troca(p, tf, modo, toque) {
  const f = toque ? 'tap' : 'click', antes = await p.evaluate(() => GoldPainel.dados().tf);
  await p[f]('#tf button[data-v="' + tf + '"]');
  if (antes !== tf) await p.waitForFunction(t => GoldPainel.dados().tf === t && document.getElementById('chart-loading').hidden, tf, { timeout: 20000 });
  await p[f]('#mode button[data-v="' + modo + '"]');
  await p.waitForTimeout(250);
}
/* Pontos da tela com a cor exata dos candles (alta e baixa) no maior desenho da pagina. */
const candles = p => p.evaluate(() => {
  const c = [...document.querySelectorAll('#chart canvas')].sort((a, b) => b.width * b.height - a.width * a.height).slice(0, 2);
  let azul = 0, preto = 0;
  c.forEach(k => { const d = k.getContext('2d').getImageData(0, 0, k.width, k.height).data;
    for (let i = 0; i < d.length; i += 4) { if (d[i + 3] === 255) { if (!d[i] && d[i + 1] === 90 && d[i + 2] === 230) azul++; else if (!d[i] && !d[i + 1] && !d[i + 2]) preto++; } } });
  return [azul, preto];
});
const etiquetas = p => p.evaluate(() => { const r = document.getElementById('chart').getBoundingClientRect();
  return GoldPainel.cena().textos.map(t => ({ id: t.id, texto: t.texto, x: r.x + (t.b[0] + t.b[2]) / 2, y: r.y + t.y })); });
const janela = p => p.evaluate(() => { const t = document.getElementById('tip'), r = t.getBoundingClientRect();
  return t.hidden ? null : { titulo: (t.querySelector('b') || t).textContent, campos: [...t.querySelectorAll('dt')].map(x => x.textContent), vazios: [...t.querySelectorAll('dd')].filter(x => !x.textContent.trim()).length, b: [r.left, r.top, r.right, r.bottom] }; });

const ROTEIROS = {
  modos: async b => {
    const p = await abre(b, 'modos', 1440, 900);
    if (await p.getAttribute('#mode button[data-v="limpo"]', 'aria-pressed') !== 'true') falha('modos', 'o modo Limpo nao e o inicial');
    for (const [tf, modo] of [['5m', 'limpo'], ['5m', 'completo'], ['1h', 'completo'], ['15m', 'limpo'], ['1m', 'analise'], ['4h', 'completo'], ['5m', 'analise'], ['1d', 'completo'], ['15m', 'completo']]) {
      await troca(p, tf, modo);
      const onde = tf + ' ' + modo, [azul, preto] = await candles(p), n = await p.evaluate(m => {
        const c = GoldPainel.cena(), niv = { limpo: 1, analise: 2, completo: 3 }[m], v = GoldPainel.dados().candles.slice(-c.bars.length);
        return { alta: v.filter(q => q.close > q.open).length, baixa: v.filter(q => q.close < q.open).length, errado: c.marks.filter(x => x.level > niv).length, total: GoldPainel.dados().marks.length, vistas: c.marks.length, erro: GoldPainel.desenho().erro };
      }, modo);
      // cada candle a vista pinta ao menos 3 pontos da sua cor (num movimento forte, quase todos podem ser da mesma)
      if (n.alta + n.baixa < 40 || azul < 3 * n.alta || preto < 3 * n.baixa) falha(onde, 'candles sumiram do grafico', { azul, preto, alta: n.alta, baixa: n.baixa });
      if (n.erro) falha(onde, 'erro no desenho', n.erro);
      if (n.errado) falha(onde, 'marcacao de um modo mais detalhado', n);
      if (modo === 'completo' && n.vistas !== n.total) falha(onde, 'o modo Completo nao mostra tudo', n);
      conta('telas');
    }
  },
  mouse: async b => {
    const p = await abre(b, 'mouse', 1440, 900);
    for (const tf of ['5m', '15m']) {
      await troca(p, tf, 'analise');
      for (const t of await etiquetas(p)) {
        await p.mouse.move(t.x - 3, t.y); await p.mouse.move(t.x, t.y);
        const j = await janela(p);
        if (!j) { falha('mouse ' + tf, 'sem explicacao em', t.texto); continue; }
        if (['Significado', 'Motivo', 'Critérios', 'Interpretação', 'Confirma se', 'Invalida se', 'Confiança'].some(c => !j.campos.includes(c))) falha('mouse ' + tf, 'explicacao incompleta', [t.texto, j.campos]);
        if (j.vazios) falha('mouse ' + tf, 'campo vazio', t.texto);
        if (t.x > j.b[0] && t.x < j.b[2] && t.y > j.b[1] && t.y < j.b[3]) falha('mouse ' + tf, 'janela debaixo do mouse', t.texto);
        conta('explicacoes');
      }
      await p.mouse.move(5, 5);
      if (await janela(p)) falha('mouse ' + tf, 'a janela ficou aberta depois de o mouse sair');
      const t = (await etiquetas(p))[0];
      await p.mouse.move(t.x, t.y); const j = await janela(p);
      await p.mouse.click(t.x, t.y); await p.waitForTimeout(80);
      const d = await p.evaluate(() => { const x = document.getElementById('detail'); return x.hidden ? null : x.textContent; });
      if (!d || !j || !d.includes(j.titulo)) falha('clique ' + tf, 'o clique nao abriu a analise no painel lateral', [t.texto, d && d.slice(0, 80)]);
      await p.keyboard.press('Escape'); await p.waitForTimeout(50);
      if (!await p.evaluate(() => document.getElementById('detail').hidden)) falha('clique ' + tf, 'Esc nao fechou a analise');
      conta('cliques');
    }
  },
  controles: async b => {
    let p = await abre(b, 'controles', 1440, 900);
    await troca(p, '15m', 'analise');
    const largura = () => p.evaluate(() => document.getElementById('chart').clientWidth), l0 = await largura();
    await p.click('#side-toggle'); await p.waitForTimeout(250);
    if (await largura() < l0 + 300) falha('painel', 'recolher nao ampliou o grafico', [l0, await largura()]);
    await p.reload({ waitUntil: 'load' }); await pronto(p);
    if (await largura() < l0 + 300) falha('painel', 'a escolha nao ficou guardada');
    if (await p.getAttribute('#mode button[data-v="analise"]', 'aria-pressed') !== 'true') falha('painel', 'o modo escolhido nao ficou guardado');
    await p.click('#side-toggle'); await p.waitForTimeout(250);
    const todas = await p.evaluate(() => GoldPainel.dados().marks.length);
    await p.click('#hide-all'); await p.waitForTimeout(150);
    if ((await etiquetas(p)).length || await p.evaluate(() => GoldPainel.dados().marks.length) !== todas) falha('ocultar', 'nao escondeu tudo, ou mexeu na analise');
    if (await p.textContent('#hide-all') !== 'Mostrar') falha('ocultar', 'o botao nao diz como voltar');
    await p.click('#mode button[data-v="analise"]'); await p.waitForTimeout(150);
    if (!(await etiquetas(p)).length) falha('ocultar', 'escolher um modo nao trouxe as marcacoes de volta');
    await p.click('#cats-btn');
    const cats = await p.$$eval('#cats-list input', x => x.length);
    if (cats !== 9) falha('categorias', 'esperava 9', cats);
    await p.click('#cats-list label:first-child'); await p.waitForTimeout(150);
    const v = await p.evaluate(() => { const c = {}; GoldPainel.cena().marks.forEach(m => { c[m.cat] = 1; }); return [Object.keys(c), GoldPainel.dados().marks.some(m => m.cat === 'sr')]; });
    if (v[0].includes('sr') || !v[0].length || !v[1]) falha('categorias', 'desligar suportes e resistencias', v);
    // "Historico 7 dias" ligado e desligado em seguida: a resposta do primeiro pedido chega por ultimo e nao pode ficar na tela
    let guardada = null;
    await p.route('**/api/news*', async r => {
      const hist = /history=1/.test(r.request().url()), resposta = await r.fetch(), j = await resposta.json();
      Object.assign(j.news, { ready: true, count: hist ? 777 : 333, last_run: hist ? 2 : 1 });
      if (hist) guardada = () => r.fulfill({ response: resposta, json: j }); else await r.fulfill({ response: resposta, json: j });
    });
    await p.evaluate(() => document.getElementById('nhist').click());
    for (let i = 0; i < 60 && !guardada; i++) await p.waitForTimeout(100);
    await p.evaluate(() => document.getElementById('nhist').click());
    if (!await espera(p, () => / de 333$/.test(document.getElementById('news-shown').textContent))) falha('noticias', 'a lista nao atualizou', await p.textContent('#news-shown'));
    if (guardada) await guardada(); else falha('noticias', 'o teste nao segurou a resposta');
    await p.waitForTimeout(400);
    if (!/ de 333$/.test(await p.textContent('#news-shown'))) falha('noticias', 'a resposta velha cobriu a nova', await p.textContent('#news-shown'));
    conta('controles');
  },
  toque: async b => {
    for (const [nome, w, h] of [['celular', 390, 844], ['tablet em pe', 800, 1280], ['tablet deitado', 1280, 800]]) {
      const p = await abre(b, nome, w, h, true);
      await troca(p, '15m', 'limpo', true);
      const sobra = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (sobra > 0) falha(nome, 'a pagina rola para o lado', sobra);
      const pequeno = await p.evaluate(() => [...document.querySelectorAll('.toolbar button, .tabs button')].filter(x => x.offsetParent && x.getBoundingClientRect().height < 30).map(x => x.textContent));
      if (pequeno.length) falha(nome, 'botao pequeno demais para o dedo', pequeno);
      if (nome === 'celular' && await p.evaluate(() => document.getElementById('chart').getBoundingClientRect().top) > h * 0.42) falha(nome, 'o grafico comeca muito embaixo');
      if (nome === 'tablet deitado') { await p.tap('#side-toggle'); await p.waitForTimeout(250); }        // com o painel aberto a analise abre nele
      const t = (await etiquetas(p)).find(x => x.texto[0] === 'S' || x.texto[0] === 'R');
      await p.touchscreen.tap(t.x, t.y); await p.waitForTimeout(400);
      const j = await janela(p);
      if (!j || j.campos.length < 6) falha(nome, 'o toque nao abriu a explicacao', [t.texto, j]);
      else { await p.tap('.tip-x'); await p.waitForTimeout(100); if (await janela(p)) falha(nome, 'o X nao fechou a explicacao'); }
      conta('toques');
      await p.context().close();
    }
  }
};

const selo = p => p.evaluate(() => ({ texto: document.getElementById('pill-health').lastElementChild.textContent, classe: document.getElementById('pill-health').className,
  verdes: [...document.querySelectorAll('.topbar .pill.ok')].map(x => x.textContent.trim()), faixa: document.getElementById('stale-banner').hidden ? '' : document.getElementById('stale-banner').textContent,
  cores: [...new Set(GoldPainel.cena().textos.map(t => t.cor))], sinal: GoldPainel.cena().marks.some(m => m.cat === 'sinal') }));
const muda = (p, q) => p.evaluate(q => fetch('/teste/estado?' + q).then(r => r.text()), q);
const saude = (p, trecho, ms) => espera(p, t => document.getElementById('pill-health').lastElementChild.textContent.includes(t), trecho, ms);

async function abreQuedas(b) {
  const p = await abre(b, 'quedas', 1100, 760);
  await troca(p, '5m', 'analise');
  const parado = async (onde, texto, cinza) => {
    const s = await selo(p);
    if (/\bok\b/.test(s.classe) || !s.texto.includes(texto)) falha(onde, 'o selo de saude nao mostra o problema', s);
    if (s.verdes.length) falha(onde, 'ha um selo verde com o sistema parado', s.verdes);
    if (cinza && (s.cores.length !== 1 || s.sinal)) falha(onde, 'marcacoes ainda parecem ativas', [s.cores, s.sinal]);
    if (!s.faixa) falha(onde, 'sem o aviso de que os dados sao antigos');
    conta('quedas');
  };
  const vivo = async onde => {
    if (!await saude(p, 'Conectado e recebendo dados', 20000)) { falha(onde, 'nao voltou ao normal', await selo(p)); return; }
    await p.waitForTimeout(400);
    const s = await selo(p);
    if (!/\bok\b/.test(s.classe) || s.verdes.length < 2 || s.faixa || s.cores.length < 2) falha(onde, 'voltou pela metade', s);
    conta('voltas');
  };
  await vivo('abertura');
  return { p: p, parado: parado, vivo: vivo };
}

/* O programa acabou de abrir e ainda procura o MetaTrader 5: nem alarme, nem verde, e o grafico entra sozinho. */
ROTEIROS.abertura = async b => {
  const p = await abre(b, 'abertura', 1100, 760);
  const olha = () => p.evaluate(() => { const v = id => !!document.getElementById(id).offsetParent, t = id => document.getElementById(id).textContent;
    return { espera: v('chart-loading') ? t('loading-text') : '', instrucoes: v('offline'), faixa: v('stale-banner') ? t('stale-banner') : '',
      selos: [...document.querySelectorAll('.topbar .pill')].map(x => [x.textContent.trim(), x.className]), cenario: t('sum-stance'), resumo: t('resumo-box') }; });
  const abrindo = async (onde, comDados) => {
    if (!await saude(p, 'Conectando ao MetaTrader 5', 15000)) falha(onde, 'o selo nao diz que esta conectando', await selo(p));
    const s = await olha();
    if (s.espera !== 'Conectando ao MetaTrader 5…' || s.instrucoes) falha(onde, 'devia so esperar, sem instrucoes de falha', s);
    if (s.selos.some(x => /\b(ok|bad)\b/.test(x[1]))) falha(onde, 'selo verde ou vermelho antes de medir', s.selos);
    if (s.cenario !== 'CONECTANDO' || /suspensa/i.test(s.resumo + s.faixa)) falha(onde, 'fala em analise suspensa', s);
    if (comDados !== /é de antes/.test(s.faixa)) falha(onde, 'faixa de dados antigos', s.faixa);
    conta('aberturas');
  };
  await muda(p, 'abrindo=1'); await abrindo('programa reaberto com a pagina aberta', true);
  await p.reload({ waitUntil: 'load' }); await abrindo('pagina aberta junto com o programa', false);
  await muda(p, 'abrindo=0');
  await pronto(p);
  if (!await saude(p, 'Conectado e recebendo dados', 20000)) falha('abertura', 'nao entrou sozinho', await selo(p));
  const s = await olha();
  if (s.espera || s.instrucoes || s.faixa || s.cenario === 'CONECTANDO') falha('abertura', 'entrou pela metade', s);
  conta('aberturas');
};

/* Modelo de previsao ocupado: precos e analise nao esperam por ele. Agenda sem resposta: a pagina diz. */
ROTEIROS.modelo = async b => {
  const p = await abre(b, 'modelo', 1440, 900);
  const olha = () => p.evaluate(() => ({ previsao: !!GoldPainel.dados().forecast, candles: GoldPainel.dados().candles.length, marcas: GoldPainel.dados().marks.length,
    selo: document.getElementById('sig-dir').textContent, nota: document.getElementById('sig-note').textContent, grafico: document.querySelector('.chart-card').textContent }));
  await p.click('#mode button[data-v="completo"]'); await p.waitForTimeout(100);
  const s = await olha();
  if (s.previsao) falha('modelo', 'a pagina esperou a previsao para abrir');
  if (s.candles < 300 || !s.marcas) falha('modelo', 'abriu sem os precos ou sem a analise', [s.candles, s.marcas]);
  if (s.selo !== 'AGUARDANDO' || !/calculando a previsão/.test(s.nota)) falha('modelo', 'nao diz que esta calculando', [s.selo, s.nota]);
  if (!s.grafico.includes('Previsão: calculando')) falha('modelo', 'a legenda nao diz que esta calculando');
  if (!await espera(p, () => !!GoldPainel.dados().forecast, null, 25000)) falha('modelo', 'a previsao nao entrou sozinha');
  await p.waitForTimeout(150);
  const f = await olha();
  if (f.selo === 'AGUARDANDO' || /calculando/.test(f.nota) || f.grafico.includes('Previsão: calculando')) falha('modelo', 'o aviso ficou na tela depois da previsao', [f.selo, f.nota]);
  conta('previsoes');
  const muda = await p.evaluate(() => { const c = document.getElementById('card-cal'); return c.hidden ? '' : c.textContent; });
  if (!muda.includes('A agenda não respondeu')) falha('agenda', 'a pagina nao avisa que a agenda nao respondeu', muda);
  conta('agendas');
  await p.waitForTimeout(9000);                      // o backtest esta usando o modelo: os pedidos de precos continuam rapidos
  const t = await p.evaluate(() => performance.getEntriesByType('resource').filter(x => x.name.includes('/api/data')).map(x => Math.round(x.duration)));
  // o primeiro faz toda a analise (devagar, com a maquina ocupada); a previsao leva 8 s, e nenhum pode ter esperado por ela
  if (t[0] >= 8000 || Math.max(...t.slice(1)) >= 4000) falha('modelo', 'um pedido de precos esperou o modelo', t);
  conta('pedidos', t.length);
};

/* O programa no ar e o problema no MetaTrader 5: ticks parados e terminal fechado. */
ROTEIROS.ticks = async b => {
  const { p, parado, vivo } = await abreQuedas(b);
  await p.click('#pill-health');
  if (!await espera(p, () => document.querySelectorAll('#health-list li').length === 14)) falha('saude', 'a lista nao mostra as 14 verificacoes');
  if (!/ DE 14$/.test(await p.textContent('#health-badge'))) falha('saude', 'contagem', await p.textContent('#health-badge'));
  const cont = await p.evaluate(() => { const c = e => document.querySelectorAll('#health-list li.' + e).length, b = document.getElementById('health-badge');
    return { ok: c('ok'), aviso: c('aviso'), falha: c('falha'), verde: b.classList.contains('okc'), amarelo: b.classList.contains('wait') }; });
  if (cont.verde !== (cont.ok === 14) || (cont.aviso && !cont.falha && !cont.amarelo)) falha('saude', 'cor do contador', JSON.stringify(cont));
  await p.click('.tabs button[data-tab="resumo"]').catch(() => p.click('#tab-resumo'));
  // mercado aberto e nenhum tick novo: primeiro o aviso, depois de 90 s os dados sao tratados como parados
  await muda(p, 'frozen=45');
  if (!await saude(p, 'Conectado, mas sem novos ticks', 15000)) falha('sem ticks', 'o selo nao mudou', await selo(p));
  if (/\bok\b/.test((await selo(p)).classe)) falha('sem ticks', 'selo verde sem ticks novos');
  await muda(p, 'frozen=240');
  if (!await saude(p, 'Dados desatualizados', 15000)) falha('dados parados', 'o selo nao mudou', await selo(p));
  await p.waitForTimeout(1200);
  await parado('dados parados', 'Dados desatualizados', true);
  await muda(p, 'frozen=0'); await vivo('ticks de volta');
  // terminal fechado
  await muda(p, 'crashed=1');
  if (!await espera(p, () => !document.getElementById('offline').hidden, null, 15000)) falha('terminal fechado', 'sem as instrucoes para reconectar');
  await p.waitForTimeout(300);
  await parado('terminal fechado', '', true);
  await muda(p, 'crashed=0'); await vivo('terminal de volta');
};

/* Programa fechado (ou tablet sem rede), e programa no ar com erro na analise. */
ROTEIROS.programa = async b => {
  const { p, parado, vivo } = await abreQuedas(b);
  await p.route('**/api/**', r => r.abort());
  if (!await saude(p, 'Programa sem resposta', 20000)) falha('programa fechado', 'o selo nao mudou', await selo(p));
  await parado('programa fechado', 'Programa sem resposta', true);
  const resumo = await p.textContent('#resumo-box');
  if (!/suspensa até os dados voltarem/.test(resumo) || /recebendo dados/.test(resumo)) falha('programa fechado', 'o painel lateral ainda parece atual');
  await p.unroute('**/api/**'); await vivo('programa de volta');
  // o programa responde, mas a analise falha
  await p.route('**/api/data?**', r => r.fulfill({ status: 500, contentType: 'application/json', body: '{"error": "falha de teste"}' }));
  if (!await saude(p, 'Análise não atualizada', 25000)) falha('analise com erro', 'o selo nao mudou', await selo(p));
  const s = await selo(p);
  if (/\bok\b/.test(s.classe) || !/falha de teste/.test(s.faixa)) falha('analise com erro', 'sem o motivo', s);
  await p.unroute('**/api/data?**'); await vivo('analise de volta');
};

(async () => {
  const b = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  try { await ROTEIROS[roteiro](b); } catch (e) { falha(roteiro, 'ROTEIRO', e.message.split('\n').slice(0, 3).join(' ')); }
  await b.close();
  process.stdout.write(JSON.stringify({ falhas: falhas, conferidos: conferidos }));
})();
