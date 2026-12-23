/* CANCIAN Voice Assistant e Central de Alertas Inteligentes.

   A pagina nao interpreta o mercado nem escolhe o que merece ser dito: isso e do programa (nucleo.py e assistente.py).
   Aqui ela mostra os avisos, guarda as preferencias e, quando e a interface escolhida, toca a mensagem.

   Varias abas do mesmo navegador contam como um aparelho so. Uma delas, a lider (escolhida pela trava do proprio navegador),
   mantem o canal com o programa e toca; as outras recebem o estado dela. Assim nenhuma mensagem e ouvida duas vezes. */
(function () {
  'use strict';

  var LS = 'goldtfm.assistente', TRAVA = 'goldtfm-assistente';
  var $ = function (id) { return document.getElementById(id); };
  var io = {}, aba = Math.random().toString(36).slice(2, 10);
  var TIPOS = { atencao: ['Atenção', '◔'], oportunidade: ['Possível oportunidade', '◆'], confirmacao: ['Confirmação técnica', '✓'], risco: ['Risco', '!'], info: ['Informativo', 'i'] };
  var PRIO = { baixa: 'baixa', media: 'média', alta: 'alta', critica: 'crítica' };
  var SINAIS = [['atencao', 'Atenção'], ['oportunidade', 'Oportunidade'], ['confirmacao', 'Confirmação'], ['risco', 'Risco'], ['critico', 'Crítico']];
  var TF = { '1m': 'M1', '5m': 'M5', '15m': 'M15', '1h': 'H1', '4h': 'H4', '1d': 'D1' };
  var VAZIO = 'Nenhum aviso desde que o programa foi aberto.';

  var guardado = (function () { try { return JSON.parse(localStorage.getItem(LS) || '{}') || {}; } catch (e) { return {}; } })();
  if (!guardado.id) guardado.id = 'n' + Math.random().toString(36).slice(2, 12) + Date.now().toString(36);
  function guarda() { try { localStorage.setItem(LS, JSON.stringify(guardado)); } catch (e) { /* sem armazenamento */ } }
  guarda();

  var st = { estado: null, opcoes: null, diferenca: 0, contato: 0, lider: false, fluxo: null, audio: 'bloqueado', audioLider: null, tipo: null,
             tocando: null, vista: 'agora', abertos: {}, hist: { linhas: [], total: 0, vez: 0 }, linhas: [], canal: null, vistos: {}, mexendo: {}, sw: null };

  // ------------------------------------------------------------------- textos
  function agora() { return Date.now() / 1000 + st.diferenca; }                 // relogio do programa
  function hora(t) { return new Date((t - st.diferenca) * 1000).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }); }
  function quando(t) {
    var d = new Date((t - st.diferenca) * 1000), hoje = new Date(), ontem = new Date(hoje.getTime() - 86400000);
    if (d.toDateString() === hoje.toDateString()) return hora(t);
    return (d.toDateString() === ontem.toDateString() ? 'ontem' : d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })) + ' ' + hora(t);
  }
  function direcao(d) { return d > 0 ? ['▲ comprador', 'compra'] : d < 0 ? ['▼ vendedor', 'venda'] : ['neutro', 'neutro']; }
  function nomeNavegador() {
    var u = navigator.userAgent, nav = /Edg\//.test(u) ? 'Edge' : /OPR\//.test(u) ? 'Opera' : /Firefox\//.test(u) ? 'Firefox' : /Chrome\/|CriOS/.test(u) ? 'Chrome' : /Safari\//.test(u) ? 'Safari' : 'Navegador';
    var onde = /iPad/.test(u) || (/Macintosh/.test(u) && navigator.maxTouchPoints > 1) ? 'iPad' : /iPhone/.test(u) ? 'iPhone' : /Android/.test(u) ? (/Mobile/.test(u) ? 'celular' : 'tablet') :
      /Windows/.test(u) ? 'Windows' : /Mac/.test(u) ? 'Mac' : 'computador';
    return nav + (/iPad|iPhone|celular|tablet/.test(onde) ? ' no ' : ' (') + onde + (/iPad|iPhone|celular|tablet/.test(onde) ? '' : ')');
  }
  function el(tag, cls, texto) { return io.el(tag, cls, texto); }
  function troca(id, texto) { var n = $(id); if (n && n.textContent !== texto) n.textContent = texto; }

  // ------------------------------------------------------------------- som neste navegador
  var ctx = null, fonte = null;
  function contexto() {
    var AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    if (!ctx) { try { ctx = new AC(); } catch (e) { return null; } }
    return ctx;
  }
  function anunciaAudio(novo) {
    if (st.audio === novo) return;
    st.audio = novo;
    if (novo === 'pronto' && !st.lider && st.audioLider !== 'pronto') candidata(true);      // esta aba pode tocar e a lider nao: assume
    if (st.lider) { apresenta(); espalha(); }
    desenha();
  }
  /* Pede ao navegador para tocar. So da certo depois de um clique na pagina (ou se o navegador ja confia nela). */
  function libera() {
    var c = contexto();
    if (!c) { anunciaAudio('sem_suporte'); return Promise.resolve(false); }
    return Promise.race([c.resume(), new Promise(function (ok) { setTimeout(ok, 1500); })]).then(function () {
      var ok = c.state === 'running' && !!guardado.som;
      anunciaAudio(ok ? 'pronto' : 'bloqueado');
      if (ok) descansa(4000);
      return c.state === 'running';
    }, function () { anunciaAudio('bloqueado'); return false; });
  }
  var folga = 0;
  function descansa(ms) {                      // parado, o audio nao segura a placa de som nem impede o computador de dormir
    clearTimeout(folga);
    folga = setTimeout(function () { if (ctx && !fonte && ctx.state === 'running') ctx.suspend(); }, ms);
  }
  function ligaSom(sim) {
    guardado.som = !!sim; guarda();
    if (sim) return libera();
    para(); anunciaAudio('bloqueado');
    return Promise.resolve(false);
  }
  function primeiroClique() {
    if (!guardado.som || st.audio === 'pronto') return;
    libera();
  }
  function vozNavegador() {
    if (!window.speechSynthesis) return null;
    var v = speechSynthesis.getVoices().filter(function (x) { return /^pt[-_]BR/i.test(x.lang); });
    return v.filter(function (x) { return /natural|google/i.test(x.name); })[0] || v[0] || null;
  }
  function falaTexto(texto, velocidade, volume) {              // ultimo recurso: a voz do proprio navegador
    return new Promise(function (fim) {
      var voz = vozNavegador();
      if (!voz) return fim(false);
      speechSynthesis.cancel();
      var partes = texto.match(/[^.]+\.?/g) || [texto], n = partes.length;     // em frases: o Chrome corta falas longas
      partes.forEach(function (p) {
        var u = new SpeechSynthesisUtterance(p);
        u.voice = voz; u.lang = voz.lang; u.rate = velocidade; u.volume = volume / 100;
        u.onend = u.onerror = function () { n -= 1; if (!n) fim(true); };
        speechSynthesis.speak(u);
      });
    });
  }
  function para() {
    st.tocando = null;
    if (fonte) { try { fonte.onended = null; fonte.stop(); } catch (e) { /* ja terminou */ } fonte = null; }
    if (window.speechSynthesis) speechSynthesis.cancel();
    descansa(2000);
  }
  function toca(m) {
    var c = contexto(), vez = m.msg;
    if (!c || st.audio !== 'pronto') { posta('falhou', vez); return; }
    para();
    clearTimeout(folga);
    st.tocando = vez;
    Promise.all([
      fetch(m.audio, { cache: 'no-store' }).then(function (r) { if (!r.ok) throw new Error('sem audio'); return r.arrayBuffer(); }).then(function (b) { return c.decodeAudioData(b); }),
      Promise.race([c.resume(), new Promise(function (ok) { setTimeout(ok, 1500); })])
    ]).then(function (x) {
      if (c.state !== 'running') throw new Error('bloqueado');
      return posta('tocar', vez).then(function (r) {                            // a mensagem ainda e minha?
        if (!r || !r.ok || st.tocando !== vez) { if (st.tocando === vez) st.tocando = null; return; }
        fonte = c.createBufferSource();
        fonte.buffer = x[0];
        fonte.connect(c.destination);
        fonte.onended = function () {
          fonte = null;
          (m.falar_texto ? falaTexto(m.falar_texto, m.velocidade, m.volume) : Promise.resolve()).then(function () {
            if (st.tocando === vez) { st.tocando = null; posta('fim', vez); }
            descansa(4000);
          });
        };
        fonte.start();
      });
    }).catch(function () { st.tocando = null; posta('falhou', vez); });
  }

  // ------------------------------------------------------------------- uma aba conversa com o programa
  function apresenta(extra) {
    var d = { id: guardado.id, nome: nomeNavegador(), audio: st.audio, visivel: !document.hidden, fala: !!vozNavegador() };
    if (extra) Object.keys(extra).forEach(function (k) { d[k] = extra[k]; });
    return io.postJson('/api/assistente/aparelho', d).then(function (r) { if (r.tipo) { st.tipo = r.tipo; desenha(); } return r; }).catch(function () { return null; });
  }
  function posta(acao, msg) { return apresenta({ acao: acao, msg: msg }); }
  function espalha(extra) {
    if (!st.canal) return;
    var m = { de: aba, estado: st.estado, audio: st.audio, lider: st.lider, tipo: st.tipo };
    if (extra) Object.keys(extra).forEach(function (k) { m[k] = extra[k]; });
    st.canal.postMessage(m);
  }
  function abreFluxo() {
    fechaFluxo();
    if (!window.EventSource) return;
    var f = st.fluxo = new EventSource('/api/fluxo?aparelho=' + encodeURIComponent(guardado.id));
    var le = function (ev) { try { return JSON.parse(ev.data); } catch (e) { return null; } };
    f.onopen = function () { apresenta(); };
    f.addEventListener('estado', function (ev) { var e = le(ev); if (e) { recebeEstado(e); espalha(); } });
    f.addEventListener('evento', function () { io.novos(); espalha({ evento: true }); });
    f.addEventListener('falar', function (ev) { var m = le(ev); if (m) toca(m); });
    f.addEventListener('parar', function (ev) { var m = le(ev); if (m && st.tocando === m.msg) para(); });
    f.onerror = function () {
      if (f.readyState === 2 && st.fluxo === f) setTimeout(function () { if (st.lider && st.fluxo === f) abreFluxo(); }, 4000);
    };
  }
  function fechaFluxo() { if (st.fluxo) { st.fluxo.close(); st.fluxo = null; } }
  function assume() { st.lider = true; abreFluxo(); }
  function larga() { st.lider = false; fechaFluxo(); para(); }
  function candidata(tomar) {
    if (!(navigator.locks && window.BroadcastChannel)) {                        // navegador antigo: cada aba e um aparelho
      if (!st.lider) { guardado.id += '-' + aba; assume(); }
      return;
    }
    navigator.locks.request(TRAVA, tomar ? { steal: true } : {}, function () {
      assume();
      return new Promise(function () { /* ate a aba fechar, ou outra tomar */ });
    }).catch(function () { larga(); candidata(false); });
  }
  function recebeCanal(ev) {
    var m = ev.data || {};
    if (m.de === aba) return;
    if (m.pede && st.lider) return espalha();
    if (m.visto) { st.vistos[m.visto] = true; return; }
    if (m.lider) { st.audioLider = m.audio; if (m.tipo) st.tipo = m.tipo; if (m.estado) recebeEstado(m.estado); }
    if (m.evento) io.novos();
  }
  function recebeEstado(e) {
    var antes = st.estado;
    st.contato = Date.now();
    if (antes && antes.vida === e.vida && e.ordem < antes.ordem) return;        // chegou atrasado: vale o mais novo, que ja esta na tela
    st.estado = e;
    st.diferenca = Math.abs(e.agora - Date.now() / 1000) > 2 ? e.agora - Date.now() / 1000 : 0;
    desenha();
    if (st.vista === 'mensagens' && !document.hidden && e.ultima && e.ultima.msg !== st.ultimaMsg) carregaMensagens();
    st.ultimaMsg = e.ultima ? e.ultima.msg : null;
  }

  // ------------------------------------------------------------------- avisos do sistema (Windows, Android)
  function notifica(a) {
    var e = st.estado;
    if (!document.hidden) { if (st.canal) st.canal.postMessage({ de: aba, visto: a.seq }); return; }        // quem esta olhando ja viu
    if (!st.lider || !e || e.estado !== 'ativo' || !('Notification' in window) || Notification.permission !== 'granted') return;
    var local = st.tipo !== 'aparelho', inter = e.config.interfaces[local ? 'chrome' : 'aparelho'];
    if (!inter.avisos || (local && e.avisa_por === 'programa')) return;                                       // o programa ja avisa neste computador
    setTimeout(function () {
      if (st.vistos[a.seq]) return;
      var opts = { body: a.resumo || a.text, tag: 'goldtfm-' + (a.id || a.seq), icon: '/icon-192.png', lang: 'pt-BR', silent: true };
      var titulo = (TIPOS[a.tipo] || TIPOS.info)[0] + ' · Gold TFM';
      if (st.sw) st.sw.showNotification(titulo, opts).catch(function () { /* recusada */ });
      else { try { var n = new Notification(titulo, opts); n.onclick = function () { window.focus(); io.abre(); n.close(); }; } catch (x) { /* indisponivel */ } }
    }, 500);
  }
  function desenhaNotificacoes() {
    var b = $('notif-btn'), nota = $('notif-note'), p = 'Notification' in window ? Notification.permission : null;
    b.disabled = p !== 'default';
    b.textContent = p === null ? 'Notificações indisponíveis' : p === 'granted' ? 'Notificações ativadas' : p === 'denied' ? 'Notificações bloqueadas' : 'Ativar notificações';
    nota.textContent = p === null ? 'Este navegador não oferece notificações: os avisos aparecem nesta página.' :
      p === 'granted' ? (st.tipo !== 'aparelho' && st.estado && st.estado.avisa_por === 'programa' ? 'O programa já mostra os avisos no canto da tela deste computador; o Chrome só mostra se ele estiver fechado.' :
        'Com a página em segundo plano ou o Chrome minimizado, o aviso aparece no sistema.') :
        p === 'denied' ? 'O navegador bloqueou as notificações desta página. Libere no cadeado ao lado do endereço.' :
          'Sem autorização, os avisos aparecem só nesta página.';
  }

  // ------------------------------------------------------------------- painel
  function semContato() { return !st.estado || Date.now() - st.contato > 20000; }
  function desenha() {
    if (!io.el) return;
    var e = st.estado, sem = semContato(), c = e ? e.config : null, painel = $('assist');
    var silen = !sem && e.estado === 'silenciado', pausa = !sem && e.estado === 'pausado', mudo = !sem && !silen && !pausa && !e.fala_por && !podeSinal(e);
    var ate = silen ? (e.silencio_ate > 0 ? 'Silenciado até ' + hora(e.silencio_ate) : 'Silenciado') : '';
    var nome = sem ? 'Sem contato' : silen ? ate : pausa ? 'Pausado' : mudo ? 'Sem saída de som' : 'Ativo';
    var cls = sem || mudo ? 'falta' : silen ? 'silenciado' : pausa ? 'pausado' : 'ativo';
    // cabecalho
    troca('voz-texto', sem ? 'Assistente' : silen ? ate : pausa ? 'Assistente pausado' : mudo ? 'Assistente sem som' : 'Assistente ativo');
    $('voz-estado').className = 'pill voz-estado ' + cls + (e && e.falando && !sem ? ' falando' : '');
    $('voz-estado').title = sem ? 'Sem contato com o assistente' : e.falando ? 'Falando: ' + e.falando.titulo : e.analise ? e.analise.texto : 'Abrir a Central de Alertas';
    var bs = $('silencio');
    bs.disabled = sem || pausa; bs.setAttribute('aria-pressed', String(silen)); troca('silencio', silen ? 'Reativar' : 'Silenciar');
    // painel
    painel.className = 'assist ' + cls + (e && e.falando && !sem ? ' falando' : '');
    troca('as-estado', nome);
    $('as-ia').className = 'assist-ia' + (!sem && e.falando ? ' falando' : !sem && e.analise && e.analise.estado === 'analisando' ? ' analisando' : '');
    troca('as-ia-txt', sem ? 'Sem contato com o programa. Ele está aberto?' : e.falando ? 'Falando agora: ' + e.falando.titulo : e.analise ? e.analise.texto : 'Estado da análise desconhecido');
    if (!e) return;
    desenhaUltima(e); desenhaEvento(e); desenhaSaida(e);
    ['as-ativo', 'as-voz', 'as-agora', 'as-testar', 'as-vol', 'as-vel'].forEach(function (id) { $(id).disabled = sem; });
    $('as-ativo').setAttribute('aria-pressed', String(c.ativo)); troca('as-ativo', c.ativo ? 'Pausar' : 'Retomar');
    $('as-voz').setAttribute('aria-pressed', String(c.voz)); troca('as-voz', c.voz ? 'Voz ligada' : 'Voz desligada');
    $('as-reativar').hidden = !silen; $('as-silencio').hidden = silen;
    if (!st.mexendo.vol) { $('as-vol').value = c.volume; troca('as-vol-n', c.volume + '%'); }
    if (!st.mexendo.vel) { $('as-vel').value = c.velocidade; troca('as-vel-n', String(c.velocidade.toFixed(1)).replace('.', ',') + '×'); }
    var precisa = !sem && st.audio !== 'pronto' && st.audio !== 'sem_suporte' && (mudo || (!e.fala_por && c.voz) ||
      (c.quem_fala === 'chrome' && st.tipo === 'chrome') || (c.quem_fala === 'aparelho' && c.aparelho === guardado.id));
    $('as-liberar').hidden = !precisa;
    if (precisa) troca('as-liberar-txt', guardado.som ? 'O navegador espera um clique seu para voltar a tocar.' : 'O navegador só toca som depois da sua autorização.');
    desenhaCenarios(e);
    if (st.vista === 'ajustes') desenhaAjustes();
  }
  function podeSinal(e) { return e.config.sons && e.saidas.some(function (s) { return s.disponivel && s.sons && (s.id !== 'aparelho' || e.config.quem_fala === 'aparelho'); }); }
  function desenhaUltima(e) {
    var n = $('as-ultima'), u = e.ultima, sig = u ? u.msg : '';
    if (n.dataset.sig === sig) return;
    n.dataset.sig = sig; io.clear(n);
    if (!u) { n.textContent = 'Nenhuma desde que o programa abriu'; return; }
    n.appendChild(el('span', '', hora(u.hora) + ' · ' + u.titulo));
    if (u.texto) {
      n.appendChild(el('q', '', u.texto));
      var b = el('button', 'ver', 'Repetir');
      b.type = 'button';
      b.addEventListener('click', function () { pede('/api/assistente/repetir'); });
      n.appendChild(b);
    }
  }
  function desenhaEvento(e) {
    var n = $('as-evento'), v = e.ultimo_evento, sig = v ? v.seq + v.title : '';
    if (n.dataset.sig === sig) return;
    n.dataset.sig = sig; io.clear(n);
    if (!v) { n.textContent = 'Nenhum relevante até agora'; return; }
    n.appendChild(el('span', '', quando(v.time) + ' · ' + v.title));
    n.appendChild(el('span', 'prio p-' + v.prioridade, 'prioridade ' + (PRIO[v.prioridade] || v.prioridade)));
  }
  function desenhaSaida(e) {
    var s = e.saidas.filter(function (x) { return x.id === e.fala_por; })[0], c = e.config, texto, a = null;
    if (s) {
      texto = s.nome;
      if (s.id === 'aparelho' || s.id === 'chrome') { a = e.aparelhos.filter(function (x) { return x.tipo === s.id && x.audio === 'pronto'; })[0]; if (a) texto = a.id === guardado.id ? 'Este navegador' : a.nome; }
      if (!c.voz) texto += ' · só sinais (voz desligada)';
      else if (!e.motor) texto += s.id === 'programa' || s.id === 'mt5' || (a && !a.fala) ? ' · só sinais: voz ainda não instalada (INSTALAR_VOZ.bat)' : ' · voz do navegador';
    } else texto = 'Nenhuma interface pode falar agora';
    troca('as-saida', texto);
  }
  function desenhaCenarios(e) {
    var ul = $('al-cenarios'), sig = JSON.stringify(e.cenarios.map(function (c) { return [c.id, c.fase, c.confirma, c.invalida]; }));
    $('al-cenarios-card').hidden = !e.cenarios.length;
    if (ul.dataset.sig === sig) return;
    ul.dataset.sig = sig; io.clear(ul);
    e.cenarios.forEach(function (c) {
      var li = el('li'), d = direcao(c.dir), cab = el('div', 'cen-alto');
      cab.appendChild(el('b', '', (TF[c.tf] || c.tf) + ' '));
      cab.appendChild(el('span', 'dir ' + d[1], d[0]));
      cab.appendChild(el('span', 'fase f-' + c.fase, { formacao: 'em formação', oportunidade: 'possível oportunidade', reteste: 'aguardando reteste', incompleto: 'faltam critérios', confirmado: 'confirmado' }[c.fase] || c.estado));
      cab.appendChild(el('small', '', 'desde ' + quando(c.desde)));
      li.appendChild(cab);
      var acima = c.dir > 0, cond = [], alem = (acima ? 'acima' : 'abaixo') + ' de ' + io.fmt(c.confirma);
      if (c.confirma && c.fase === 'reteste') cond.push('Já fechou ' + alem + '; falta o preço voltar à região.');
      else if (c.confirma && c.fase === 'incompleto') cond.push('Já fechou ' + alem + ', sem o conjunto de critérios.');
      else if (c.confirma && c.fase !== 'confirmado') cond.push('Confirma com fechamento ' + alem + '.');
      if (c.invalida) cond.push('Invalida ' + (acima ? 'abaixo' : 'acima') + ' de ' + io.fmt(c.invalida) + '.');
      li.appendChild(el('p', '', cond.join(' ')));
      ul.appendChild(li);
    });
  }

  // ------------------------------------------------------------------- avisos
  var VOZ = { fila: 'na fila para ser dito', falado: 'dito em voz', som: 'sinal sonoro', registro: 'só registrado', substituido: 'não foi dito', junto: 'dito junto com outro',
              expirou: 'não foi dito', cancelado: 'não foi dito', interrompido: 'interrompido', sem_saida: 'não foi dito' };
  function nomeSaida(s, aparelho) {
    if (!s) return '';
    return aparelho && s !== 'programa' && s !== 'mt5' ? aparelho : { programa: 'programa', chrome: 'Chrome', aparelho: 'aparelho', mt5: 'MetaTrader 5' }[s] || s;
  }
  function comunicado(v) {
    if (!v) return 'só registrado';
    var t = VOZ[v.estado] || v.estado;
    if (v.estado === 'falado' || v.estado === 'som') return t + ' às ' + hora(v.hora) + (v.saida ? ' · ' + nomeSaida(v.saida, v.aparelho) : '');
    return t + (v.motivo ? ': ' + v.motivo : '');
  }
  function linhaDl(dl, nome, valor) {
    if (valor === null || valor === undefined || valor === '' || (Array.isArray(valor) && !valor.length)) return;
    var div = el('div'), dd = el('dd');
    div.appendChild(el('dt', '', nome));
    if (Array.isArray(valor)) { var ul = el('ul'); valor.forEach(function (x) { ul.appendChild(el('li', '', x)); }); dd.appendChild(ul); }
    else if (valor.nodeType) dd.appendChild(valor);
    else dd.textContent = valor;
    div.appendChild(dd); dl.appendChild(div);
  }
  function sinal(v) { return (v > 0 ? '+' : v < 0 ? '−' : '') + io.fmt(Math.abs(v)); }
  function detalhes(a, box) {
    var dl = el('dl', 'aviso-dl'), r = a.resultado, d = direcao(a.dir);
    linhaDl(dl, 'Quando', new Date((a.time - st.diferenca) * 1000).toLocaleString('pt-BR'));
    linhaDl(dl, 'Ativo', (a.ativo || 'XAUUSD') + (a.tf ? ' · ' + (TF[a.tf] || a.tf) : ''));
    linhaDl(dl, 'Direção', a.dir ? el('span', 'dir ' + d[1], d[0]) : 'neutra');
    linhaDl(dl, 'Fundamento', a.fundamentos);
    linhaDl(dl, 'Contra', a.contra);
    linhaDl(dl, 'Falta', a.faltam);
    if (a.criterios) linhaDl(dl, 'Critérios', a.criterios.pontos + ' de ' + a.criterios.max + ' a favor. É uma contagem, não uma probabilidade.');
    linhaDl(dl, 'Confirma', a.confirma && a.confirma.texto);
    linhaDl(dl, 'Invalida', a.invalida && a.invalida.texto);
    if (a.alvo) linhaDl(dl, 'Alvo técnico', a.alvo.texto + (a.alvo.preco ? ' (' + io.fmt(a.alvo.preco) + ')' : ''));
    if (a.juntos && a.juntos.length) linhaDl(dl, 'Também visto em', a.juntos.map(function (j) { return (j.tf ? (TF[j.tf] || j.tf) + ': ' : '') + j.title; }));
    if ('voz' in a) linhaDl(dl, 'Comunicação', comunicado(a.voz));
    if (r) {
      linhaDl(dl, 'Resultado', r.motivo || (r.final ? 'Encerrado' : 'Em acompanhamento'));
      var j = r.janelas || {}, ks = ['5', '15', '30', '60'].filter(function (k) { return j[k]; });
      if (ks.length) linhaDl(dl, 'Preço depois', ks.map(function (k) { return k + ' min: ' + sinal(j[k].move); }).join(' · '));
    }
    box.appendChild(dl);
    if (/^https?:\/\//.test(a.link || '')) {
      var l = el('a', 'aviso-link', 'Abrir a notícia');
      l.href = a.link; l.target = '_blank'; l.rel = 'noopener noreferrer';
      box.appendChild(l);
    }
  }
  var RES = { 'ACERTO': 'acerto', 'PARCIAL': 'parcial', 'ERRO': 'erro', 'NÃO CONFIRMADO': 'nao', 'INCONCLUSIVO': 'inc' };
  function cartao(a) {
    var t = TIPOS[a.tipo] || TIPOS.info, box = el('article', 'alcard t-' + (a.tipo || 'info') + ' p-' + (a.prioridade || 'baixa')), alto = el('div', 'aviso-alto'), chave = a.id || String(a.seq);
    var icone = el('i', 'aviso-ic', t[1]); icone.setAttribute('aria-hidden', 'true');
    alto.appendChild(icone);
    alto.appendChild(el('span', 'aviso-tipo', t[0]));
    if (a.prioridade === 'critica' || a.prioridade === 'alta') alto.appendChild(el('span', 'prio p-' + a.prioridade, 'prioridade ' + PRIO[a.prioridade]));
    var h = el('time', '', quando(a.time)); h.title = new Date((a.time - st.diferenca) * 1000).toLocaleString('pt-BR');
    alto.appendChild(h);
    box.appendChild(alto);
    box.appendChild(el('b', 'aviso-titulo', a.title));
    box.appendChild(el('p', '', a.text));
    if (a.resultado) {
      var rs = a.resultado, sel = el('span', 'res ' + (rs.decidido && RES[rs.status] ? RES[rs.status] : 'andamento'), rs.decidido && rs.status ? rs.status.charAt(0) + rs.status.slice(1).toLowerCase() : rs.final ? 'Medido' : 'Em acompanhamento');
      box.appendChild(sel);
    }
    var det = el('details', 'mini'), sum = el('summary', '', 'Fundamento, condições e registro');
    det.appendChild(sum);
    det.addEventListener('toggle', function () {
      if (det.open) { st.abertos[chave] = true; if (det.children.length === 1) detalhes(a, det); } else delete st.abertos[chave];
    });
    if (st.abertos[chave]) { detalhes(a, det); det.open = true; }
    box.appendChild(det);
    return box;
  }
  function alertas(linhas) {
    st.linhas = linhas;
    var lista = io.clear($('alerts-list'));
    if (!linhas.length) lista.appendChild(el('div', 'empty-box', VAZIO));
    linhas.slice(0, 80).forEach(function (a) { lista.appendChild(cartao(a)); });
  }

  // ------------------------------------------------------------------- historico permanente
  function filtros() {
    var q = [];
    [['tipo', 'ah-tipo'], ['tf', 'ah-tf'], ['dias', 'ah-dias']].forEach(function (x) { if ($(x[1]).value) q.push(x[0] + '=' + encodeURIComponent($(x[1]).value)); });
    return q.join('&');
  }
  function carregaHistorico(mais) {
    var f = filtros(), vez = ++st.hist.vez;                   // so vale a resposta do ultimo pedido: o filtro pode mudar no meio
    $('ah-csv').href = '/api/alertas/export.csv' + (f ? '?' + f : '');
    io.getJson('/api/alertas/historico?limit=40&offset=' + (mais ? st.hist.linhas.length : 0) + (f ? '&' + f : '')).then(function (r) {
      if (vez !== st.hist.vez) return;
      st.hist.linhas = mais ? st.hist.linhas.concat(r.linhas) : r.linhas;
      st.hist.total = r.total;
      var lista = mais ? $('ah-lista') : io.clear($('ah-lista'));
      if (!r.total) lista.appendChild(el('div', 'empty-box', 'Nenhum aviso gravado com estes filtros.'));
      r.linhas.forEach(function (a) { lista.appendChild(cartao(a)); });
      troca('ah-total', r.total === 1 ? '1 aviso' : r.total + ' avisos');
      $('ah-mais').hidden = st.hist.linhas.length >= r.total;
      desenhaMedida(r);
    }).catch(function (e) { if (vez === st.hist.vez) io.clear($('ah-lista')).appendChild(el('div', 'empty-box', 'Não foi possível ler o histórico: ' + e.message)); });
  }
  function desenhaMedida(r) {
    var box = io.clear($('ah-medida')), ks = Object.keys(TIPOS).filter(function (k) { return r.resultados[k]; });
    if (r.integridade && r.integridade.altered && r.integridade.altered.length) box.appendChild(el('p', 'note warn', 'Atenção: ' + r.integridade.altered.length + ' registro(s) foram alterados fora do programa.'));
    if (!ks.length) { box.appendChild(el('p', 'note small', 'O resultado de cada aviso é medido depois, com os preços do MetaTrader 5. Ainda não há nenhum encerrado.')); return; }
    var tb = el('table', 'tbl medida'), cab = el('tr');
    ['Medido', 'Acertos', 'Parciais', 'Erros', 'Faixa'].forEach(function (x, i) { cab.appendChild(el('th', i ? 'num' : '', x)); });
    var th = el('thead'), corpo = el('tbody'); th.appendChild(cab); tb.appendChild(th); tb.appendChild(corpo);
    ks.forEach(function (k) {
      var x = r.resultados[k], tr = el('tr');
      tr.appendChild(el('td', '', TIPOS[k][0]));
      [x.acertos, x.parciais, x.erros].forEach(function (v) { tr.appendChild(el('td', 'num', String(v))); });
      tr.appendChild(el('td', 'num', x.faixa ? x.faixa[0] + '% a ' + x.faixa[1] + '%' : 'poucos casos'));
      corpo.appendChild(tr);
    });
    var w = el('div', 'tbl-wrap'); w.appendChild(tb); box.appendChild(w);
    box.appendChild(el('p', 'note small', 'Contagem pelos critérios gravados junto com cada aviso, sem descontar spread. A faixa de acerto (intervalo de 95%) só aparece com pelo menos ' + r.minimo + ' casos. Resultado passado não garante resultado futuro.'));
  }
  function carregaMensagens() {
    var vez = st.vezMsg = (st.vezMsg || 0) + 1;
    io.getJson('/api/assistente/comunicacoes').then(function (r) {
      if (vez !== st.vezMsg) return;
      var ul = io.clear($('as-mensagens'));
      if (!r.linhas.length) ul.appendChild(el('li', 'vazia', 'Nenhuma mensagem até agora.'));
      r.linhas.forEach(function (m) {
        var li = el('li', 'm-' + m.estado), alto = el('div');
        alto.appendChild(el('time', '', quando(m.hora)));
        alto.appendChild(el('b', '', m.titulo));
        li.appendChild(alto);
        if (m.texto) li.appendChild(el('q', '', m.texto));
        li.appendChild(el('small', '', (VOZ[m.estado] || m.estado) + (m.saida ? ' · ' + nomeSaida(m.saida, m.aparelho) : '') + (m.motivo ? ': ' + m.motivo : '')));
        ul.appendChild(li);
      });
    }).catch(function () { /* o proximo pedido tenta de novo */ });
  }
  function vista(v) {
    st.vista = v;
    ['agora', 'historico', 'mensagens', 'ajustes'].forEach(function (x) { $('al-' + x).hidden = x !== v; });
    Array.prototype.forEach.call($('al-vistas').children, function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-v') === v)); });
    if (v === 'historico') carregaHistorico(false);
    if (v === 'mensagens') carregaMensagens();
    if (v === 'ajustes') carregaOpcoes();
  }

  // ------------------------------------------------------------------- ajustes
  function carregaOpcoes() {
    io.getJson('/api/assistente').then(function (r) { st.opcoes = r.opcoes; recebeEstado(r.estado); desenhaAjustes(); }).catch(function (e) { erro(e.message); });
  }
  function marca(id, v) { var n = $(id); if (n.type === 'checkbox') n.checked = !!v; else if (document.activeElement !== n) n.value = v; }
  function caixa(ligado, nome, aoMudar) {
    var i = el('input'); i.type = 'checkbox'; i.checked = !!ligado; i.setAttribute('aria-label', nome);
    i.addEventListener('change', function () { aoMudar(i.checked); });
    return i;
  }
  function desenhaAjustes() {
    var e = st.estado, o = st.opcoes;
    if (!e || !o) return;
    var c = e.config, sig = JSON.stringify([c, o.vozes, e.saidas, e.aparelhos, st.audio, st.tipo, e.motor]);
    desenhaNotificacoes();
    if ($('al-ajustes').dataset.sig === sig) return;
    $('al-ajustes').dataset.sig = sig;
    marca('aj-sons', c.sons); marca('aj-voz', c.voz); marca('aj-detalhe', c.detalhe);
    var it = $('aj-intervalo');
    if (!Array.prototype.some.call(it.options, function (x) { return +x.value === c.intervalo; })) { var op = el('option', '', c.intervalo + ' segundos'); op.value = c.intervalo; it.appendChild(op); }
    marca('aj-intervalo', String(c.intervalo));
    var sv = io.clear($('aj-voz-nome'));
    o.vozes.forEach(function (v) {
      var op = el('option', '', v.nome + (v.pronta ? '' : v.id === 'windows' ? ' (não encontrada)' : ' (baixar, 63 MB)'));
      op.value = v.id; op.disabled = v.id === 'windows' && !v.pronta; sv.appendChild(op);
    });
    sv.value = c.voz_nome;
    troca('aj-voz-nota', e.motor ? 'A voz é gerada neste computador: nenhum texto sai dele.' : 'Nenhuma voz instalada no computador. Feche o Gold TFM e dê dois cliques em INSTALAR_VOZ.bat. Até lá, o Chrome usa a voz dele.');
    var tp = io.clear($('aj-tipos'));
    Object.keys(o.classes).forEach(function (k) {
      var l = el('label'), s = el('select');
      l.appendChild(el('span', '', o.classes[k]));
      Object.keys(o.modos).forEach(function (m) { var op = el('option', '', o.modos[m]); op.value = m; s.appendChild(op); });
      s.value = c.eventos[k];
      s.addEventListener('change', function () { var x = {}; x[k] = s.value; configura({ eventos: x }); });
      l.appendChild(s); tp.appendChild(l);
    });
    var pf = $('aj-tfs'); while (pf.children.length > 1) pf.removeChild(pf.lastChild);
    ['5m', '15m', '1h'].forEach(function (tf) {
      var l = el('label', 'chk'); l.appendChild(caixa(c.periodos[tf], 'Falar do ' + TF[tf], function (v) { var x = {}; x[tf] = v; configura({ periodos: x }); }));
      l.appendChild(el('span', '', TF[tf])); pf.appendChild(l);
    });
    var tb = io.clear($('aj-onde').tBodies[0]);
    e.saidas.forEach(function (s) {
      var tr = el('tr'), td = el('td', '', s.nome);
      td.appendChild(el('small', s.disponivel ? 'pronta' : '', s.disponivel ? 'pronto para tocar' : { programa: 'sem saída de som', chrome: 'fechado ou sem autorização', aparelho: 'nenhum conectado com som', mt5: 'fechado ou sem o indicador' }[s.id]));
      tr.appendChild(td);
      ['sons', 'voz', 'avisos'].forEach(function (k) {
        var x = el('td');
        x.appendChild(caixa(s[k], { sons: 'Sinais', voz: 'Voz', avisos: 'Avisos na tela' }[k] + ' em ' + s.nome, function (v) { var a = {}, b = {}; b[k] = v; a[s.id] = b; configura({ interfaces: a }); }));
        tr.appendChild(x);
      });
      var ult = el('td'), bt = el('button', 'btn', 'Testar'); bt.type = 'button'; bt.disabled = !s.disponivel;
      bt.addEventListener('click', function () { pede('/api/assistente/teste', { tipo: 'oportunidade', voz: true, saida: s.id }); });
      ult.appendChild(bt); tr.appendChild(ult); tb.appendChild(tr);
    });
    marca('aj-quem', c.quem_fala);
    var ap = io.clear($('aj-aparelho')), lista = e.aparelhos.filter(function (a) { return a.tipo === 'aparelho'; });
    $('aj-aparelho-box').hidden = c.quem_fala !== 'aparelho';
    if (!lista.some(function (a) { return a.id === c.aparelho; })) { var nada = el('option', '', lista.length ? 'Escolha o aparelho' : 'Abra o painel no celular ou tablet'); nada.value = ''; ap.appendChild(nada); }
    lista.forEach(function (a) { var op = el('option', '', a.nome + (a.id === guardado.id ? ' (este)' : '') + (a.audio === 'pronto' ? '' : ': som não autorizado')); op.value = a.id; ap.appendChild(op); });
    ap.value = lista.some(function (a) { return a.id === c.aparelho; }) ? c.aparelho : '';
    var longe = st.tipo === 'aparelho', b = $('aj-som-btn');
    b.disabled = st.audio === 'sem_suporte';
    b.textContent = guardado.som && st.audio === 'pronto' ? (longe ? 'Parar de falar neste aparelho' : 'Desativar o som neste navegador') : longe ? 'Falar neste aparelho' : 'Ativar som neste navegador';
    troca('aj-som-nota', st.audio === 'sem_suporte' ? 'Este navegador não consegue tocar os sinais.' : st.audio === 'pronto' ? 'Som autorizado neste navegador.' + (longe ? '' : ' Ele fala quando o programa não estiver falando.') :
      guardado.som ? 'Autorizado antes. Clique em qualquer lugar da página para o navegador liberar o som.' : longe ? 'Escolha este aparelho para ouvir os avisos aqui. O computador deixa de falar enquanto ele estiver conectado.' : 'O navegador só toca som depois da sua autorização.');
    troca('aj-endereco', location.hostname);
  }
  function erro(texto) {
    var n = $('as-erro'); n.textContent = texto; n.hidden = !texto;
    clearTimeout(erro.t); if (texto) erro.t = setTimeout(function () { n.hidden = true; }, 9000);
  }
  function ninguemToca(e) { return !!e && !e.fala_por && !podeSinal(e); }
  function pede(url, corpo) {
    var livre = Promise.resolve(true);
    erro('');
    // logo depois de o som ser autorizado, o estado guardado aqui ainda e o de antes: antes de recusar, pergunta ao programa.
    // Um pedido que ja diz onde quer tocar (uma interface, este aparelho) nao depende de quem fala os avisos.
    if (ninguemToca(st.estado) && !(corpo && (corpo.saida || corpo.aparelho))) {
      livre = (st.lider ? apresenta() : livre).then(function () { return io.getJson('/api/assistente'); }).then(function (r) { recebeEstado(r.estado); return !ninguemToca(r.estado); });
    }
    return livre.then(function (sim) {
      if (!sim) { erro('Nenhuma interface pode tocar agora. Ative o som neste navegador, em Ajustes, ou abra o programa no computador.'); return null; }
      return io.postJson(url, corpo || {}).then(function (r) { if (r.estado) { recebeEstado(r.estado); espalha(); } return r; });
    }).catch(function (x) { erro('Não foi possível: ' + x.message); return null; });
  }
  function configura(m) { return io.postJson('/api/assistente', m).then(function (r) { recebeEstado(r.estado); espalha(); }).catch(function (x) { erro('Não foi possível guardar: ' + x.message); desenha(); }); }
  function silencia(min) { return io.postJson('/api/assistente/silencio', { minutos: min }).then(function (r) { recebeEstado(r.estado); espalha(); }).catch(function (x) { erro('Não foi possível: ' + x.message); }); }
  function somAqui(sim) {
    return ligaSom(sim).then(function (ok) {
      if (sim && !ok) return erro('O navegador não liberou o som. Clique de novo ou confira a permissão de som no cadeado ao lado do endereço.');
      if (st.tipo === 'aparelho') return configura(sim ? { quem_fala: 'aparelho', aparelho: guardado.id } : { quem_fala: 'auto' });
    }).then(function () { $('al-ajustes').dataset.sig = ''; desenha(); });
  }

  function liga() {
    $('voz-estado').addEventListener('click', function () { io.abre(); });
    $('silencio').addEventListener('click', function () { if (st.estado) silencia(st.estado.estado === 'silenciado' ? 0 : 60); });
    $('as-reativar').addEventListener('click', function () { silencia(0); });
    $('as-silencio').addEventListener('click', function (ev) { var m = ev.target.getAttribute && ev.target.getAttribute('data-min'); if (m) silencia(m === 'sempre' ? null : +m); });
    $('as-ativo').addEventListener('click', function () { if (st.estado) configura({ ativo: !st.estado.config.ativo }); });
    $('as-voz').addEventListener('click', function () { if (st.estado) configura({ voz: !st.estado.config.voz }); });
    $('as-testar').addEventListener('click', function () { pede('/api/assistente/teste', { tipo: 'oportunidade', voz: true }); });
    $('as-agora').addEventListener('click', function () {
      var tf = io.tf(), aqui = st.tipo === 'aparelho' && st.audio === 'pronto';
      pede('/api/assistente/situacao', { tf: tf === '1m' ? '5m' : tf === '4h' || tf === '1d' ? '1h' : tf, aparelho: aqui ? guardado.id : null });
    });
    [['as-vol', 'vol', 'volume', 'as-vol-n', function (v) { return v + '%'; }], ['as-vel', 'vel', 'velocidade', 'as-vel-n', function (v) { return v.toFixed(1).replace('.', ',') + '×'; }]].forEach(function (x) {
      var n = $(x[0]);
      n.addEventListener('input', function () { st.mexendo[x[1]] = true; troca(x[3], x[4](+n.value)); });
      n.addEventListener('change', function () { var m = {}; m[x[2]] = +n.value; configura(m).then(function () { st.mexendo[x[1]] = false; desenha(); }); });
    });
    $('as-liberar-btn').addEventListener('click', function () { somAqui(true); });
    $('aj-som-btn').addEventListener('click', function () { somAqui(!(guardado.som && st.audio === 'pronto')); });
    $('al-vistas').addEventListener('click', function (ev) { var v = ev.target.getAttribute && ev.target.getAttribute('data-v'); if (v) vista(v); });
    ['ah-tipo', 'ah-tf', 'ah-dias'].forEach(function (id) { $(id).addEventListener('change', function () { carregaHistorico(false); }); });
    $('ah-mais').addEventListener('click', function () { carregaHistorico(true); });
    [['aj-sons', 'sons'], ['aj-voz', 'voz']].forEach(function (x) { $(x[0]).addEventListener('change', function () { var m = {}; m[x[1]] = $(x[0]).checked; configura(m); }); });
    $('aj-detalhe').addEventListener('change', function () { configura({ detalhe: $('aj-detalhe').value }); });
    $('aj-intervalo').addEventListener('change', function () { configura({ intervalo: +$('aj-intervalo').value }); });
    $('aj-quem').addEventListener('change', function () {
      var v = $('aj-quem').value, m = { quem_fala: v };
      if (v === 'aparelho' && st.estado) { var a = st.estado.aparelhos.filter(function (x) { return x.tipo === 'aparelho'; })[0]; if (a && !st.estado.config.aparelho) m.aparelho = a.id; }
      configura(m);
    });
    $('aj-aparelho').addEventListener('change', function () { if ($('aj-aparelho').value) configura({ aparelho: $('aj-aparelho').value }); });
    $('aj-voz-nome').addEventListener('change', function () {
      var id = $('aj-voz-nome').value, v = (st.opcoes.vozes.filter(function (x) { return x.id === id; })[0]) || {};
      if (v.pronta || id === 'windows') return configura({ voz_nome: id });
      troca('aj-voz-nota', 'Baixando a voz (63 MB). Pode levar alguns minutos…');
      io.postJson('/api/assistente/voz', { voz: id }).then(function (r) { st.opcoes.vozes = r.vozes; return configura({ voz_nome: id }); })
        .catch(function (x) { erro('A voz não foi baixada: ' + x.message); }).then(function () { $('al-ajustes').dataset.sig = ''; desenha(); });
    });
    SINAIS.forEach(function (x) {
      var b = el('button', 'btn', x[1]); b.type = 'button';
      b.addEventListener('click', function () { pede('/api/assistente/teste', { tipo: x[0], voz: false }); });
      $('aj-sinais').appendChild(b);
    });
    $('notif-btn').addEventListener('click', function () {
      if (!('Notification' in window)) return;
      try { var r = Notification.requestPermission(desenhaNotificacoes); if (r && r.then) r.then(desenhaNotificacoes, desenhaNotificacoes); } catch (e) { desenhaNotificacoes(); }
    });
    ['click', 'keydown', 'touchend'].forEach(function (t) { document.addEventListener(t, primeiroClique, true); });
    if (window.speechSynthesis) speechSynthesis.addEventListener('voiceschanged', function () { if (st.lider) apresenta(); });       // a lista de vozes chega depois
    document.addEventListener('visibilitychange', function () { if (st.lider) apresenta(); if (!document.hidden) desenha(); });
  }

  window.GoldAssistente = {
    inicia: function (ferramentas) {
      io = ferramentas;
      liga();
      vista('agora');
      desenhaNotificacoes();
      if (navigator.serviceWorker) {
        navigator.serviceWorker.register('/sw.js').then(function () { return navigator.serviceWorker.ready; }).then(function (r) { st.sw = r; }).catch(function () { /* sem avisos do sistema fora da pagina */ });
        navigator.serviceWorker.addEventListener('message', function (ev) { if (ev.data && ev.data.abrir === 'alertas') io.abre(); });
      }
      if (document.wasDiscarded) {
        $('aj-descarte').hidden = false;
        $('aj-descarte').textContent = 'O Chrome descarregou esta aba para poupar memória e ela acabou de ser reaberta. O que aconteceu no intervalo está na lista de alertas.';
      }
      if (window.BroadcastChannel) { st.canal = new BroadcastChannel(TRAVA); st.canal.onmessage = recebeCanal; st.canal.postMessage({ de: aba, pede: true }); }
      io.getJson('/api/assistente').then(function (r) { st.opcoes = r.opcoes; recebeEstado(r.estado); }).catch(function () { desenha(); });
      candidata(false);
      if (guardado.som) libera(); else if (!(window.AudioContext || window.webkitAudioContext)) st.audio = 'sem_suporte';
      setInterval(desenha, 5000);
    },
    alertas: alertas,
    notifica: notifica,
    contato: function (ok) { if (ok && st.estado) st.contato = Date.now(); else if (!ok) desenha(); },
    vista: vista,
    teste: function () { return { lider: st.lider, audio: st.audio, tocando: st.tocando, estado: st.estado, id: guardado.id, tipo: st.tipo, contexto: ctx ? ctx.state : null, vista: st.vista, sw: !!st.sw }; }
  };
})();
