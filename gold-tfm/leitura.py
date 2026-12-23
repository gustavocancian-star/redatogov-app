"""Rotina de leitura: liga o motor de analise ao que aparece na tela, sem mudar nenhum calculo.

    motor de analise          structure.py, indicators.py, scenario.py
    camada de representacao   visual.py     (o que desenhar, com que cor, forma e texto)
    painel de informacoes     painel.py
    sistema de alertas        nucleo.py (eventos unicos e memoria dos cenarios) e assistente.py (som e voz)
    conexao com o MT5         mt5feed.py (precos, so leitura) e mt5bridge.py (arquivos que o indicador le)
    saude                     saude.py      (14 verificacoes com medicoes)

A cada poucos segundos: le os periodos, monta as marcacoes, entrega a leitura ao MetaTrader 5, confere o que o grafico
respondeu e atualiza a saude do sistema. Ocultar uma marcacao e coisa da tela: aqui a analise continua igual.
"""
import collections
import os
import threading
import time

import mt5bridge
import painel
import saude
import scenario
import visual

# de quantos em quantos segundos cada periodo e relido (a conta so e refeita quando o preco mudou)
PLAN = {"mt5": {"1m": 5, "5m": 5, "15m": 15, "1h": 15, "4h": 15}, "yahoo": {"15m": 60, "1h": 60}}
REDO = 60                 # segundos: mesmo com o preco parado, a leitura e refeita (noticias, agenda e historico mudam)
CHECK_EVERY = 15          # segundos entre duas rodadas das 14 verificacoes
STATE_EVERY = 3           # segundos entre duas gravacoes do estado.txt
# estas comparam medidas feitas em instantes diferentes: uma falha so vale quando se repete na rodada seguinte
TWICE = ("precos", "candles", "indicadores", "criterios", "comunicacao")


class Leitura:
    """app: o modulo app.py (fonte de precos, analise, noticias e historico)."""

    def __init__(self, app, enabled=True):
        self.app = app
        self.enabled = enabled            # entregar a leitura ao MetaTrader 5 (config.json: mt5_leitura)
        self.reset()

    def reset(self):
        self.src, self.rows, self.due, self.log = None, {}, {}, {}
        self.installed, self.error, self.folder = False, None, None
        self.items, self.checked, self.page, self.returns = None, None, None, {}
        self.next_check = self.next_state = 0.0
        self.cpu, self._clock, self.phase = None, None, None

    # ---------------------------------------------------------------- analise -> marcacoes

    def draw(self, an, sc, view, closed, now):
        """As marcacoes que representam uma analise pronta."""
        app = self.app
        return visual.build(an, sc, app.news_snapshot(), app.calendar_events(), now, app.mark_stats(), closed < len(view), view)

    def read(self, src, tf, now):
        """Uma leitura de um periodo: analise do motor, cenarios e marcacoes."""
        app = self.app
        used, _raw, bars, basis, _warnings, feed = app.prepare({"src": src, "tf": tf, "spot": True})
        issue = feed.get("text") if feed.get("stale") else None
        stamp, old = (used, bars[-1][0], bars[-1][4], issue), self.rows.get(tf)
        if old and old["stamp"] == stamp and now - old["made"] < REDO:
            return dict(old, time=now, delay=feed.get("delay_s"))
        news, events = app.news_snapshot(), app.calendar_events()          # antes do cronometro: podem esperar a internet
        t0 = time.perf_counter()
        an, view, closed = app.analyze_bars(bars, tf, now, used, app.reference_bars(tf, used, basis))
        mtf = app.mtf_trends(used, tf)
        spread = app.MT5.state().get("spread") if used == "mt5" else None
        sc = scenario.build(an, mtf, news, app.MACRO.snapshot(), events, now=now,
                            market_open=app.market_open(now), feed_delay=feed.get("delay_s"), data_issue=issue,
                            **({"spread": spread} if spread else {}))
        marks = self.draw(an, sc, view, closed, now)
        return {"tf": tf, "src": used, "time": now, "made": now, "every": PLAN[src].get(tf, 60), "stamp": stamp, "an": an, "sc": sc,
                "view": view, "closed": closed, "mtf": mtf, "marks": marks, "issue": issue, "delay": feed.get("delay_s"),
                "ms": (time.perf_counter() - t0) * 1000.0 if old else None}          # a primeira carrega tudo: nao conta

    def panel(self, r, quote, now, status=None):
        """As quatro secoes do painel lateral para uma leitura."""
        app = self.app
        h = app.mt5_health(now) if r["src"] == "mt5" else {"usable": True}
        return painel.build(r["an"], r["sc"], r["marks"], quote, r["view"], r["tf"], r["mtf"], app.news_snapshot(), app.calendar_events(),
                            status if status is not None else self.status(now), now, h["usable"], None if h["usable"] else h["text"])

    # ---------------------------------------------------------------- saude

    def context(self, now, full=True):
        """O que as verificacoes medem. full=False: so o que muda a cada segundo (conexao, ticks, leitura, noticias)."""
        app, src = self.app, self.src or self.app.radar_source()
        snap, radar = app.news_snapshot(), app.RADAR
        c = {"now": now, "src": src, "health": app.mt5_health(now), "mt5": app.MT5.state(), "market_open": app.market_open(now),
             "uptime": now - (radar.get("started") or now), "radar": bool(radar.get("enabled")), "readings": dict(self.rows),
             "news": {"last_run": snap.get("last_run"), "sources_ok": snap.get("sources_ok") or 0,
                      "sources_total": snap.get("sources_total") or 0, "error": radar.get("news_error"),
                      "agenda": app.AGENDA["recebida"], "agenda_erro": (app.AGENDA["dados"] or {}).get("error")}}
        folder = (app.MT5.terminal or {}).get("data_path") if app.MT5.connected else None
        c["robot"] = app.cached(("robo", folder), 2, lambda: {"installed": mt5bridge.robot_installed(folder),
                                                              "life": mt5bridge.read_robot(folder)})
        if not full:
            return c
        quote, bars = None, {}
        if src == "mt5" and app.MT5.connected:
            try:
                for tf in ("5m", "15m", "1h", "4h"):
                    bars[tf] = app.load_bars(tf, "mt5")
                bars["1m"] = app.MT5.rates("1m")          # direto do terminal, no mesmo instante da cotacao
                quote = app.MT5.quote()
            except RuntimeError:
                pass
        self.returns = mt5bridge.read_returns(folder)
        hist, journal, took = app.HIST, app.HISTORY, [r["ms"] for r in c["readings"].values() if r["ms"] is not None]
        rows = journal.rows() if hist["enabled"] else []
        c.update({
            "quote": quote, "bars": bars, "offset": app.MT5.offset_s or 0, "returns": self.returns, "page": self.page,
            "ticks": app.cached(("tick_stats", app.MT5.symbol), 20, lambda: app.MT5.tick_stats(300)) if quote else None,
            "validation": app.external_check(quote["mid"], now) if quote else None,
            "history": {"enabled": hist["enabled"], "error": hist["error"], "last_scan": hist["last_scan"], "count": len(rows),
                        "integrity": journal.integrity() if hist["enabled"] else None,
                        "last_record": max((r["identified_at"] for r, _o in rows), default=None)},
            "errors": app.errors(), "logs": app.cached(("mt5_logs", folder), 60, lambda: saude.terminal_log_errors(folder, now)),
            "perf": {"loop_age": None if radar.get("last_market") is None else now - radar["last_market"],
                     "read_ms": round(sum(took)) if took else None, "cpu": self.cpu},
            "bridge": {"enabled": self.enabled, "installed": self.installed, "error": self.error,
                       "log": {tf: list(v) for tf, v in self.log.items()}},
        })
        return c

    def check(self, now=None):
        """Roda as 14 verificacoes agora."""
        now = time.time() if now is None else now
        items = saude.run(self.context(now))
        before = {x["id"]: x for x in self.items or []}
        again = False
        for x in items:
            last = before.get(x["id"])
            if x["estado"] == saude.FALHA and x["id"] in TWICE and not (last and (last["estado"] == saude.FALHA or last.get("repetir"))):
                x.update(estado=saude.AVISO, repetir=True, texto=x["texto"] + " Conferindo de novo.")
                again = True
        self.items, self.checked = items, now
        self.next_check = now + (4 if again else CHECK_EVERY)
        return items

    def summary(self, now=None):
        """O estado para o topo do painel, medido na hora. Sem verificacao recente nunca sai verde."""
        now = time.time() if now is None else now
        s = saude.summary(self.context(now, full=False), self.items)
        age = None if self.checked is None else now - self.checked
        if s["code"] == saude.OK and (age is None or age > 4 * CHECK_EVERY):
            s.update({"code": saude.NEUTRO, "text": "Fazendo a primeira verificação"} if age is None else
                     {"code": saude.FALHA, "text": "As verificações pararam há %s" % saude.ago(age)})
        return dict(s, checked=None if self.checked is None else int(self.checked), time=int(now))

    def status(self, now=None, summary=None):
        """Linhas da secao Status do robo."""
        now = time.time() if now is None else now
        last = max((r["time"] for r in dict(self.rows).values()), default=None)
        return painel.status(summary or self.summary(now), self.items, now, self.app.MT5.state().get("last_tick_utc"), last)

    # ---------------------------------------------------------------- entrega ao MetaTrader 5

    def publish(self, now):
        """Grava a leitura para o indicador: as marcacoes quando mudam e o estado a cada poucos segundos."""
        app, mt5 = self.app, self.app.MT5
        folder = (mt5.terminal or {}).get("data_path") if mt5.connected else None
        self.installed = mt5bridge.installed(folder)
        if folder != self.folder:
            self.folder, self.log = folder, {}
        if not (self.enabled and self.installed and self.src == "mt5"):
            return False
        off, wrong = mt5.offset_s or 0, None
        for tf, r in list(self.rows.items()):
            if r.get("sent") is r["marks"]:
                continue
            seq, text = mt5bridge.marks_text(tf, r["marks"], off, now)
            log = self.log.setdefault(tf, collections.deque(maxlen=60))
            name = "marcas_%s.txt" % tf
            if not log or log[-1][1] != seq or not os.path.exists(os.path.join(mt5bridge.folder(folder), name)):
                good, why = mt5bridge.write(folder, name, text)
                if not good:
                    wrong = why
                    continue
                log.append((now, seq))
            r["sent"] = r["marks"]
        if now >= self.next_state:
            self.next_state = now + STATE_EVERY
            s = self.summary(now)
            status, quote = self.status(now, s), dict(mt5.last_quote or {}, spread=mt5.spread)
            panels = {tf: self.panel(r, quote, now, status) for tf, r in list(self.rows.items())}
            meta = {"symbol": mt5.symbol, "bid": quote.get("bid"), "ask": quote.get("ask"), "version": app.VERSION, "code": s["code"],
                    "text": s["text"]}
            good, why = mt5bridge.write(folder, "estado.txt", mt5bridge.state_text(
                meta, panels, {tf: v[-1][1] for tf, v in self.log.items() if v}, now, off))
            wrong = wrong or (None if good else why)
        self.error = wrong
        return wrong is None

    # ---------------------------------------------------------------- rotina

    def pronta(self):
        """Todos os periodos ja foram lidos ao menos uma vez?"""
        return self.src is not None and len(self.rows) == len(PLAN[self.src])

    def step(self, now=None):
        """Um passo da rotina. Um periodo com problema nao impede os outros."""
        app = self.app
        now = time.time() if now is None else now
        src = app.radar_source()
        if src != self.src:
            self.src, self.rows, self.due = src, {}, {}
        phase = app.mt5_health(now).get("phase")
        if phase != self.phase:                           # a conexao caiu ou voltou: as verificacoes de antes ja nao valem
            self.phase, self.next_check = phase, 0.0
        if src != "mt5" or app.MT5.connected:
            for tf, every in PLAN[src].items():
                if now < self.due.get(tf, 0.0):
                    continue
                self.due[tf] = now + every
                try:
                    self.rows[tf] = self.read(src, tf, now)
                except RuntimeError:                      # sem precos agora: a saude mostra a leitura envelhecendo
                    continue
                except Exception as e:  # noqa: BLE001
                    app.note_error("leitura do %s" % visual.TF_NAME[tf], e)
        self.publish(now)
        if now >= self.next_check:
            self.check(now)

    def loop(self):
        while True:
            t0, c0 = time.monotonic(), time.thread_time()
            try:
                self.step()
            except Exception as e:  # noqa: BLE001 - a rotina nunca pode morrer
                self.app.note_error("rotina de leitura", e)
            time.sleep(1.0)
            wall, used = time.monotonic() - t0, time.thread_time() - c0
            now = 100.0 * used / max(wall, 1e-6)
            self.cpu = now if self.cpu is None else 0.95 * self.cpu + 0.05 * now       # media de ~20 passos

    def start(self):
        threading.Thread(target=self.loop, name="rotina-leitura", daemon=True).start()
