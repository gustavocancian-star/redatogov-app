/* Usa a Central de Alertas num navegador de verdade (Chromium, pelo Playwright). Usado por test_central.py.

     node confere_central.js <endereco> <som|abas|celular|silencio|avisos|telas|fechado>    -> JSON {falhas: [...], conferidos: {...}}

   O navegador roda com a regra normal de audio: sem um clique do usuario, nada toca. Cada inicio de audio fica anotado em __toques. */
'use strict';
const { chromium } = require('playwright');
const [, , url, roteiro] = process.argv;
const falhas = [], conferidos = {};
const falha = (onde, o, q) => falhas.push(onde + ': ' + o + (q === undefined ? '' : ' ' + JSON.stringify(q)));
const conta = k => { conferidos[k] = (conferidos[k] || 0) + 1; };

const ESPIAO = () => {
  window.__toques = []; window.__cortes = 0; window.__oculta = false;
  const n = AudioBufferSourceNode.prototype, start = n.start, stop = n.stop;
  n.start = function () { window.__toques.push({ hora: Date.now(), dura: this.buffer.duration, pico: Math.max(...this.buffer.getChannelData(0).slice(0, 20000)), estado: this.context.state }); return start.apply(this, arguments); };
  n.stop = function () { window.__cortes++; return stop.apply(this, arguments); };
  Object.defineProperty(document, 'hidden', { get: () => window.__oculta });
  Object.defineProperty(document, 'visibilityState', { get: () => window.__oculta ? 'hidden' : 'visible' });
};
async function contexto(b, w, h, toque, extra) {
  const ctx = await b.newContext(Object.assign({ viewport: { width: w || 1440, height: h || 900 }, deviceScaleFactor: 1, locale: 'pt-BR', timezoneId: 'America/Sao_Paulo', hasTouch: !!toque, isMobile: !!toque }, extra || {}));
  await ctx.addInitScript(ESPIAO);
  return ctx;
}
async function abre(ctx, nome) {
  const p = await ctx.newPage();
  p.on('pageerror', e => falha(nome, 'erro na pagina', e.message));
  await p.goto(url, { waitUntil: 'load' });
  await p.waitForFunction(() => document.getElementById('chart-loading').hidden && !document.getElementById('abertura') && window.GoldAssistente && GoldAssistente.teste().estado, null, { timeout: 25000 });
  return p;
}
const espera = (p, f, arg, ms) => p.waitForFunction(f, arg, { timeout: ms || 10000 }).then(() => true, () => false);
const texto = (p, s) => p.evaluate(s => { const n = document.querySelector(s); return n ? n.textContent.trim() : null; }, s);
const evento = (p, q) => p.evaluate(q => fetch('/teste/evento?' + q).then(r => r.json()), q);
const toques = p => p.evaluate(() => window.__toques);
const como = p => p.evaluate(() => GoldAssistente.teste());
const central = async (p, t) => { await p[t ? 'tap' : 'click']('#voz-estado'); await espera(p, () => !!document.getElementById('assist').offsetParent); };
async function autoriza(p) {
  await central(p);
  await p.click('#as-liberar-btn');
  return espera(p, () => GoldAssistente.teste().audio === 'pronto' && document.getElementById('voz-texto').textContent === 'Assistente ativo');
}

const ROTEIROS = {
  /* Sem autorizacao nao ha som; com ela, cada mensagem toca uma vez, a seguinte espera a vez e uma critica corta. */
  som: async b => {
    const p = await abre(await contexto(b), 'som');
    if (await texto(p, '#voz-texto') !== 'Assistente sem som') falha('sem autorizacao', 'o cabecalho nao diz que nao ha som', await texto(p, '#voz-texto'));
    await central(p);
    if (await p.isHidden('#as-liberar')) falha('sem autorizacao', 'falta o botao para autorizar');
    const a = await evento(p, 'classe=oportunidade&prio=media&titulo=Primeiro');
    if (!await espera(p, () => [...document.querySelectorAll('#alerts-list .aviso-titulo')].some(x => x.textContent === 'Primeiro'))) falha('sem autorizacao', 'o aviso nao apareceu na lista');
    await p.waitForTimeout(3500);
    if ((await toques(p)).length || (await como(p)).contexto) falha('sem autorizacao', 'mexeu no audio antes da autorizacao', await como(p));
    conta('mudo');
    if (!await autoriza(p)) falha('autorizacao', 'o clique nao liberou o som', await como(p));
    if (await p.isVisible('#as-liberar')) falha('autorizacao', 'o pedido continua na tela');
    if (await texto(p, '#as-saida') !== 'Este navegador') falha('autorizacao', 'quem fala', await texto(p, '#as-saida'));
    // clicar em testar no instante em que o som foi liberado: a pagina ainda guarda o estado de antes, e nao pode recusar
    await p.evaluate(() => { const e = GoldAssistente.teste().estado; e.fala_por = null; e.saidas.forEach(s => { s.disponivel = false; }); document.getElementById('as-testar').click(); });
    if (!await espera(p, () => window.__toques.length === 1)) falha('testar', 'o clique logo depois da autorizacao foi recusado', await texto(p, '#as-erro'));
    if (!await espera(p, () => !GoldAssistente.teste().estado.falando && !GoldAssistente.teste().tocando, null, 9000)) falha('testar', 'nao terminou');
    await p.evaluate(() => { window.__toques.length = 0; });
    // uma mensagem comum: sinal e fala em um audio so
    await evento(p, 'classe=oportunidade&prio=media&d=-1&titulo=Segundo');
    if (!await espera(p, () => window.__toques.length === 1)) falha('mensagem', 'nao tocou', await como(p));
    const t = (await toques(p))[0] || {};
    if (!(t.dura > 1.5) || !(t.pico > 0.01) || t.estado !== 'running') falha('mensagem', 'audio estranho', t);
    if (!await espera(p, () => document.getElementById('assist').classList.contains('falando') && document.getElementById('as-ia-txt').textContent === 'Falando agora: Segundo')) falha('mensagem', 'o painel nao mostra que esta falando');
    if (!await espera(p, () => !GoldAssistente.teste().estado.falando && !GoldAssistente.teste().tocando, null, 9000)) falha('mensagem', 'nao terminou');
    if (!/Segundo/.test(await texto(p, '#as-ultima')) || !/“|"|Cancian\./.test(await texto(p, '#as-ultima q'))) falha('mensagem', 'ultima comunicacao', await texto(p, '#as-ultima'));
    await p.evaluate(() => document.querySelector('#alerts-list details summary').click());
    if (!await espera(p, () => /dito em voz às .* · Chrome/.test(document.querySelector('#alerts-list .aviso-dl').textContent))) falha('mensagem', 'o cartao nao diz o que foi feito', await texto(p, '#alerts-list .aviso-dl'));
    conta('ditas');
    // duas seguidas: a segunda espera o intervalo (10 s neste teste) e nunca toca junto
    await evento(p, 'classe=confirmacao&prio=alta&titulo=Terceiro&fala=' + encodeURIComponent('Cancian. ' + 'frase longa '.repeat(18)));
    if (!await espera(p, () => window.__toques.length === 2, null, 16000)) falha('fila', 'a segunda mensagem nao tocou', await como(p));
    const v = await toques(p), fim1 = v[0].hora + v[0].dura * 1000;
    if (v[1] && v[1].hora < fim1 + 8500) falha('fila', 'nao respeitou o intervalo', [v[1].hora - fim1]);
    conta('ditas');
    // critica: corta a que esta em andamento
    await p.waitForTimeout(600);
    await evento(p, 'classe=noticias&prio=critica&d=0&tf=&titulo=Urgente');
    if (!await espera(p, () => window.__toques.length === 3, null, 8000)) falha('critica', 'nao tocou', await como(p));
    if (await p.evaluate(() => window.__cortes) !== 1) falha('critica', 'nao cortou a mensagem em andamento');
    if (!await espera(p, () => /Urgente/.test(document.getElementById('as-ultima').textContent))) falha('critica', 'nao virou a ultima comunicacao');
    conta('critica'); conta('ditas');
    await p.click('#al-vistas button[data-v="mensagens"]');
    if (!await espera(p, () => document.querySelectorAll('#as-mensagens li.m-falado').length === 4 && document.querySelectorAll('#as-mensagens li.m-interrompido').length === 1)) falha('mensagens', 'registro', await texto(p, '#as-mensagens'));
    // uma resposta velha que chega por ultimo nao cobre a nova
    let guardada = null;
    await p.route('**/api/assistente/comunicacoes', r => { if (guardada) return r.continue(); guardada = () => r.fulfill({ json: { linhas: [] } }); });
    await p.click('#al-vistas button[data-v="mensagens"]');
    for (let i = 0; i < 60 && !guardada; i++) await p.waitForTimeout(100);
    await p.click('#al-vistas button[data-v="mensagens"]'); await p.waitForTimeout(500);
    if (guardada) await guardada(); else falha('mensagens', 'o teste nao segurou a resposta');
    await p.waitForTimeout(400);
    if (await p.evaluate(() => document.querySelectorAll('#as-mensagens li.m-falado').length) !== 4) falha('mensagens', 'a resposta velha cobriu a nova', await texto(p, '#as-mensagens'));
  },

  /* Duas abas do mesmo navegador: um aparelho, uma voz. Fechada a que tocava, a outra assume. */
  abas: async b => {
    const ctx = await contexto(b), p1 = await abre(ctx, 'aba 1');
    if (!await autoriza(p1)) falha('aba 1', 'sem som', await como(p1));
    const p2 = await abre(ctx, 'aba 2');
    if (!await espera(p2, () => document.getElementById('voz-texto').textContent === 'Assistente ativo')) falha('aba 2', 'nao recebeu o estado', await texto(p2, '#voz-texto'));
    const l = [(await como(p1)).lider, (await como(p2)).lider];
    if (l.filter(Boolean).length !== 1) falha('abas', 'devia haver uma lider', l);
    await evento(p1, 'classe=oportunidade&prio=media&titulo=A');
    await espera(p1, () => window.__toques.length > 0);
    await p2.waitForTimeout(1500);
    let n = [(await toques(p1)).length, (await toques(p2)).length];
    if (n[0] + n[1] !== 1) falha('abas', 'a mensagem devia tocar uma vez', n);
    if (!await espera(p2, () => [...document.querySelectorAll('#alerts-list .aviso-titulo')].some(x => x.textContent === 'A'), null, 7000)) falha('aba 2', 'sem o aviso na lista');
    conta('trocas');
    // o Modo Silencioso ligado em uma aba aparece na outra
    await p2.click('#silencio');
    if (!await espera(p1, () => /^Silenciado até/.test(document.getElementById('voz-texto').textContent))) falha('abas', 'a outra aba nao soube do silencio');
    await p1.click('#silencio');
    if (!await espera(p2, () => document.getElementById('voz-texto').textContent === 'Assistente ativo')) falha('abas', 'a outra aba nao soube da volta');
    conta('trocas');
    // fecha a que tocava: a outra assume (o clique em p2 ja autorizou o som nela)
    await p1.close();
    if (!await espera(p2, () => GoldAssistente.teste().lider && GoldAssistente.teste().audio === 'pronto' && GoldAssistente.teste().estado.fala_por === 'chrome')) falha('aba 2', 'nao assumiu', await como(p2));
    await evento(p2, 'classe=confirmacao&prio=alta&d=-1&titulo=B');
    if (!await espera(p2, () => window.__toques.length === 1, null, 16000)) falha('aba 2', 'nao tocou depois de assumir', await como(p2));
    conta('trocas');
  },

  /* Acesso de fora, como pelo Tailscale: o celular so fala os avisos se for escolhido. O que e pedido nele toca nele. */
  celular: async b => {
    const p = await abre(await contexto(b, 390, 844, true, { extraHTTPHeaders: { 'X-Forwarded-For': '100.64.0.7' } }), 'celular');
    if (!await espera(p, () => GoldAssistente.teste().tipo === 'aparelho')) falha('celular', 'nao foi reconhecido como outro aparelho', await como(p));
    await evento(p, 'classe=confirmacao&prio=alta&titulo=Antes');
    await p.waitForTimeout(3000);
    if ((await toques(p)).length) falha('celular', 'tocou sem ser escolhido');
    conta('mudo');
    await central(p, true); await p.tap('#as-liberar-btn');
    if (!await espera(p, () => { const t = GoldAssistente.teste(); return t.audio === 'pronto' && t.estado.config.quem_fala === 'aparelho' && t.estado.fala_por === 'aparelho'; })) falha('celular', 'o toque nao passou a voz para ele', await como(p));
    await evento(p, 'classe=confirmacao&prio=alta&d=-1&titulo=No celular');
    if (!await espera(p, () => window.__toques.length === 1, null, 16000)) falha('celular', 'o aviso nao tocou', await como(p));
    if (!await espera(p, () => { const u = GoldAssistente.teste().estado.ultima; return !!u && u.titulo === 'No celular' && u.saida === 'aparelho'; })) falha('celular', 'o registro nao diz onde tocou', await como(p));
    conta('ditas');
    // a voz volta para o computador, que nao esta tocando: o celular se cala, mas responde ao que for pedido nele
    await p.evaluate(() => fetch('/api/assistente', { method: 'POST', headers: { 'X-Requested-With': 'goldtfm', 'Content-Type': 'application/json' }, body: '{"quem_fala":"auto","intervalo":10}' }));
    if (!await espera(p, () => { const e = GoldAssistente.teste().estado; return e.config.quem_fala === 'auto' && !e.fala_por && !e.falando; }, null, 16000)) falha('celular', 'a voz nao voltou para o computador', await como(p));
    await p.waitForTimeout(11000);
    await evento(p, 'classe=confirmacao&prio=alta&titulo=No computador');
    await p.waitForTimeout(3000);
    if ((await toques(p)).length !== 1) falha('celular', 'tocou um aviso que era do computador');
    await p.tap('#as-agora');
    if (!await espera(p, () => window.__toques.length === 2, null, 8000)) falha('celular', 'nao respondeu a "Ouvir a situacao agora"', await texto(p, '#as-erro'));
    conta('pedidos');
  },

  silencio: async b => {
    const p = await abre(await contexto(b), 'silencio');
    await autoriza(p);
    // um clique no cabecalho cala; o aviso continua na lista e a analise continua
    await p.click('#silencio');
    if (!await espera(p, () => /^Silenciado até \d\d:\d\d$/.test(document.getElementById('voz-texto').textContent) && document.getElementById('silencio').textContent === 'Reativar')) falha('silencio', 'cabecalho', await texto(p, '#voz-texto'));
    await evento(p, 'classe=noticias&prio=critica&d=0&tf=&titulo=Calado');
    if (!await espera(p, () => [...document.querySelectorAll('#alerts-list .aviso-titulo')].some(x => x.textContent === 'Calado'))) falha('silencio', 'o aviso sumiu da lista');
    await p.waitForTimeout(3000);
    if ((await toques(p)).length) falha('silencio', 'tocou no Modo Silencioso');
    if (!/Analisando/.test(await texto(p, '#as-ia-txt'))) falha('silencio', 'a analise parece parada', await texto(p, '#as-ia-txt'));
    await p.evaluate(() => document.querySelector('#alerts-list details summary').click());
    if (!await espera(p, () => /só registrado: Modo Silencioso/.test(document.querySelector('#alerts-list .aviso-dl').textContent))) falha('silencio', 'o motivo nao aparece', await texto(p, '#alerts-list .aviso-dl'));
    await p.click('#as-reativar');
    if (!await espera(p, () => document.getElementById('as-estado').textContent === 'Ativo')) falha('silencio', 'nao reativou');
    conta('controles');
    // silenciar no meio de uma fala: ela para na hora
    await evento(p, 'classe=oportunidade&prio=media&titulo=Longo&fala=' + encodeURIComponent('Cancian. ' + 'frase longa '.repeat(20)));
    await espera(p, () => window.__toques.length === 1);
    await p.click('#as-silencio button[data-min="15"]');
    if (!await espera(p, () => window.__cortes === 1 && !GoldAssistente.teste().tocando, null, 3000)) falha('silencio', 'a fala continuou', await como(p));
    await p.click('#as-reativar');
    conta('controles');
    // pausar, desligar so a voz, volume e velocidade ficam guardados no programa
    await p.click('#as-ativo');
    if (!await espera(p, () => document.getElementById('as-estado').textContent === 'Pausado' && document.getElementById('as-ativo').textContent === 'Retomar')) falha('pausar', 'estado', await texto(p, '#as-estado'));
    await p.click('#as-ativo');
    await p.click('#as-voz');
    if (!await espera(p, () => document.getElementById('as-voz').textContent === 'Voz desligada' && /só sinais/.test(document.getElementById('as-saida').textContent))) falha('voz', 'botao', await texto(p, '#as-saida'));
    await p.click('#as-testar');
    await p.click('#as-voz');
    conta('controles');
    await p.evaluate(() => { [['as-vol', 40], ['as-vel', 1.3]].forEach(x => { const n = document.getElementById(x[0]); n.value = x[1]; n.dispatchEvent(new Event('input')); n.dispatchEvent(new Event('change')); }); });
    if (!await espera(p, () => { const c = GoldAssistente.teste().estado.config; return c.volume === 40 && c.velocidade === 1.3 && document.getElementById('as-vel-n').textContent === '1,3×'; })) falha('volume', 'nao guardou', (await como(p)).estado.config);
    await p.reload({ waitUntil: 'load' });
    if (!await espera(p, () => document.getElementById('as-vol').value === '40' && document.getElementById('as-vol-n').textContent === '40%')) falha('volume', 'perdeu ao recarregar');
    conta('controles');
    // recarregada, a pagina volta a tocar no primeiro clique, sem pedir de novo
    await p.waitForTimeout(300);
    await p.click('#side-toggle'); await p.click('#side-toggle');
    if (!await espera(p, () => GoldAssistente.teste().audio === 'pronto')) falha('recarregar', 'o clique nao devolveu o som', await como(p));
    const antes = (await toques(p)).length;
    await central(p); await p.click('#as-testar');
    if (!await espera(p, n => window.__toques.length === n + 1, antes, 16000)) falha('testar', 'nao tocou', await como(p));
    conta('controles');
  },

  /* Pagina escondida: o aviso vai para o sistema, uma vez, sem som proprio. Visivel: fica so na pagina. */
  avisos: async b => {
    const ctx = await contexto(b);
    await ctx.grantPermissions(['notifications'], { origin: new URL(url).origin });
    const p = await abre(ctx, 'avisos');
    if (!await espera(p, () => GoldAssistente.teste().sw)) falha('avisos', 'o servico de avisos nao ligou');
    const abertos = () => p.evaluate(() => navigator.serviceWorker.ready.then(r => r.getNotifications()).then(l => l.map(n => ({ t: n.title, b: n.body, tag: n.tag, s: n.silent }))));
    await evento(p, 'classe=oportunidade&prio=media&titulo=Na%20tela');
    await espera(p, () => [...document.querySelectorAll('.toast, #toast')].some(x => !x.hidden) || document.querySelectorAll('#alerts-list .aviso-titulo').length);
    await p.waitForTimeout(1200);
    if ((await abertos()).length) falha('avisos', 'avisou no sistema com a pagina visivel', await abertos());
    conta('avisos');
    await p.evaluate(() => { window.__oculta = true; document.dispatchEvent(new Event('visibilitychange')); });
    const r = await evento(p, 'classe=confirmacao&prio=alta&d=1&titulo=Escondida');
    await p.waitForTimeout(2500);
    const n = await abertos();
    if (n.length !== 1 || n[0].t !== 'Confirmação técnica · Gold TFM' || n[0].b !== 'Escondida' || n[0].tag !== 'goldtfm-' + r.id || n[0].s !== true) falha('avisos', 'aviso do sistema', n);
    if (!/^\(\d+\) Gold TFM/.test(await p.title())) falha('avisos', 'a aba nao mostra a contagem', await p.title());
    conta('avisos');
    // outra aba visivel ja mostra: nao avisa de novo. E no Modo Silencioso tambem nao
    const p2 = await abre(ctx, 'aba visivel');
    await evento(p, 'classe=noticias&prio=alta&d=0&tf=&titulo=Vista');
    await p.waitForTimeout(6000);
    if ((await abertos()).length !== 1) falha('avisos', 'avisou no sistema com outra aba visivel', await abertos());
    await p2.click('#silencio'); await p2.close();
    await evento(p, 'classe=risco&prio=critica&d=0&tf=&titulo=Silenciosa');
    await p.waitForTimeout(2500);
    if ((await abertos()).length !== 1) falha('avisos', 'avisou no Modo Silencioso', await abertos());
    conta('avisos');
  },

  telas: async b => {
    for (const [nome, w, h, toque] of [['computador', 1440, 900, false], ['tablet em pe', 800, 1280, true], ['tablet deitado', 1280, 800, true], ['celular', 390, 844, true]]) {
      const ctx = await contexto(b, w, h, toque), p = await abre(ctx, nome), clica = s => p[toque ? 'tap' : 'click'](s);
      if (nome === 'computador') for (const q of ['classe=formacao&prio=media', 'classe=oportunidade&prio=media&d=-1', 'classe=confirmacao&prio=alta', 'classe=invalidacao&prio=critica&d=-1&tf=1h', 'classe=noticias&prio=alta&d=0&tf=&titulo=' + encodeURIComponent('<img src=x onerror="window.__xss=1"> título com HTML')]) await evento(p, q);
      await central(p, toque);
      if (!await espera(p, () => document.querySelectorAll('#alerts-list .alcard').length === 5)) falha(nome, 'cartoes', await p.evaluate(() => document.querySelectorAll('#alerts-list .alcard').length));
      if (await p.evaluate(() => window.__xss || document.querySelector('#alerts-list img'))) falha(nome, 'texto de fora virou HTML');
      for (const v of ['agora', 'historico', 'mensagens', 'ajustes']) {
        await clica('#al-vistas button[data-v="' + v + '"]');
        await p.waitForTimeout(500);
        const x = await p.evaluate(t => ({ sobra: document.documentElement.scrollWidth - window.innerWidth,
          fora: [...document.querySelectorAll('#pane-alerts *, .topbar *')].filter(n => n.offsetParent && n.getBoundingClientRect().width > 0 && (n.getBoundingClientRect().right > window.innerWidth + 1 || n.getBoundingClientRect().left < -1) && !n.closest('.tbl-wrap')).map(n => n.tagName + '.' + n.className).slice(0, 4),
          cortado: [...document.querySelectorAll('#pane-alerts button, .topbar button')].filter(n => n.offsetParent && (n.scrollWidth > n.clientWidth + 1 || n.scrollHeight > n.clientHeight + 1)).map(n => n.textContent.trim()),
          pequeno: t ? [...document.querySelectorAll('#pane-alerts button:not(.ver), .topbar button')].filter(n => n.offsetParent && n.getBoundingClientRect().height < 30).map(n => n.textContent.trim()) : [] }), toque);
        if (x.sobra > 0 || x.fora.length) falha(nome + ' ' + v, 'passa da largura da tela', x);
        if (x.cortado.length) falha(nome + ' ' + v, 'texto cortado no botao', x.cortado);
        if (x.pequeno.length) falha(nome + ' ' + v, 'botao pequeno demais para o dedo', x.pequeno);
      }
      if (nome === 'computador') {
        // expectativa, confirmacao e o que falta nao se misturam na lista de cenarios
        await clica('#al-vistas button[data-v="agora"]');
        await p.evaluate(() => fetch('/teste/cenarios'));
        if (!await espera(p, () => document.querySelectorAll('#al-cenarios li').length === 4)) falha('cenarios', 'lista', await texto(p, '#al-cenarios'));
        const linhas = await p.evaluate(() => [...document.querySelectorAll('#al-cenarios li p')].map(n => n.textContent));
        const certo = ['Invalida acima de 3.990,00.', 'Já fechou acima de 4.016,00; falta o preço voltar à região. Invalida abaixo de 3.990,00.',
          'Já fechou abaixo de 4.016,00, sem o conjunto de critérios. Invalida acima de 3.990,00.', 'Confirma com fechamento acima de 4.016,00. Invalida abaixo de 3.990,00.'];
        if (JSON.stringify(linhas) !== JSON.stringify(certo)) falha('cenarios', 'texto de cada fase', linhas);
        await clica('#al-vistas button[data-v="historico"]');
        if (!await espera(p, () => document.querySelectorAll('#ah-lista .alcard').length === 5 && document.getElementById('ah-total').textContent === '5 avisos')) falha('historico', 'lista', await texto(p, '#ah-total'));
        await p.selectOption('#ah-tipo', 'risco');
        if (!await espera(p, () => document.querySelectorAll('#ah-lista .alcard').length === 2)) falha('historico', 'filtro', await texto(p, '#ah-total'));
        const csv = await p.evaluate(() => fetch(document.getElementById('ah-csv').href).then(r => r.text()));
        if (csv.trim().split('\r\n').length !== 3) falha('historico', 'planilha com o mesmo filtro', csv.slice(0, 200));
        await clica('#al-vistas button[data-v="ajustes"]');
        await p.selectOption('#aj-tipos label:nth-child(1) select', 'registro');
        await p.click('#aj-tfs label:nth-of-type(1) input');
        await p.click('#aj-onde tbody tr:nth-child(4) td:nth-child(3) input');
        // duas mudancas seguidas, e a resposta da primeira chega depois da segunda: a tela nao pode voltar ao ajuste antigo
        await p.route('**/api/assistente', async r => {
          if (!/"intervalo"/.test(r.request().postData() || '')) return r.continue();
          const resposta = await r.fetch();
          guardada = () => r.fulfill({ response: resposta });
        });
        let guardada = null;
        await p.selectOption('#aj-intervalo', '300');
        for (let i = 0; i < 60 && !guardada; i++) await p.waitForTimeout(100);
        await p.selectOption('#aj-quem', 'aparelho');
        if (!await espera(p, () => { const c = GoldAssistente.teste().estado.config; return Object.values(c.eventos).filter(x => x === 'registro').length === 1 && c.periodos['5m'] === false && c.interfaces.mt5.voz === false && c.intervalo === 300 && c.quem_fala === 'aparelho'; })) falha('ajustes', 'nao guardou', (await como(p)).estado.config);
        if (guardada) await guardada(); else falha('ajustes', 'o teste nao segurou a primeira resposta');
        await p.waitForTimeout(400);
        if (await p.isHidden('#aj-aparelho-box') || await p.inputValue('#aj-quem') !== 'aparelho') falha('ajustes', 'a tela voltou ao ajuste antigo', (await como(p)).estado.config.quem_fala);
        await p.unroute('**/api/assistente');
        if (await p.evaluate(() => document.querySelectorAll('#aj-onde tbody tr:nth-child(1) button:disabled').length) !== 1) falha('ajustes', 'Testar ligado em uma interface fechada');
        await p.selectOption('#aj-quem', 'auto'); await p.waitForTimeout(300);
        conta('ajustes');
      }
      conta('telas');
      await ctx.close();
    }
  },

  /* O programa sumiu: em poucos segundos o assistente deixa de parecer ativo. Volta sozinho. */
  fechado: async b => {
    const ctx = await contexto(b), p = await abre(ctx, 'fechado');
    await autoriza(p);
    await ctx.setOffline(true);
    if (!await espera(p, () => document.getElementById('as-estado').textContent === 'Sem contato' && !/ativo/i.test(document.getElementById('voz-texto').textContent), null, 32000)) falha('fechado', 'ainda parece ativo', [await texto(p, '#as-estado'), await texto(p, '#voz-texto')]);
    if (await p.isEnabled('#as-testar') || await p.isEnabled('#silencio')) falha('fechado', 'botoes ligados sem o programa');
    conta('quedas');
    await ctx.setOffline(false);
    if (!await espera(p, () => document.getElementById('as-estado').textContent === 'Ativo', null, 25000)) falha('fechado', 'nao voltou', await como(p));
    await evento(p, 'classe=oportunidade&prio=media&titulo=Depois');
    if (!await espera(p, () => window.__toques.length === 1, null, 16000)) falha('fechado', 'voltou sem tocar', await como(p));
    conta('voltas');
  }
};

(async () => {
  // os avisos do sistema so existem no Chromium completo, nao na versao reduzida que o Playwright usa por padrao
  const b = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : roteiro === 'avisos' ? { channel: 'chromium' } : {});
  try { await ROTEIROS[roteiro](b); } catch (e) { falha(roteiro, 'ROTEIRO', e.message.split('\n').slice(0, 3).join(' ')); }
  await b.close();
  process.stdout.write(JSON.stringify({ falhas: falhas, conferidos: conferidos }));
})();
