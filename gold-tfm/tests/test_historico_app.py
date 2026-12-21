"""O historico das marcacoes ligado ao servidor, com o MetaTrader 5 simulado (sem rede).

    python tests/test_historico_app.py
"""
import csv
import io
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "fake_mt5"))

import MetaTrader5 as fake  # noqa: E402  (o falso, nao o pacote real)
import app  # noqa: E402
import historico  # noqa: E402
from test_mt5 import Sandbox, feed  # noqa: E402


class History:
    """Historico novo, numa pasta temporaria, so durante o teste."""

    def __enter__(self):
        self.old = (app.HISTORY, dict(app.HIST))
        self.folder = tempfile.mkdtemp()
        app.HISTORY = historico.Journal(self.folder)
        app.HIST.update(enabled=True, last={}, seen_scen={}, news_seen=None, ctx15=None, next_scan=0.0, next_eval=0.0,
                        last_scan=None, last_eval=None, error=None, new=0)
        return self

    def __exit__(self, *exc):
        app.HISTORY = self.old[0]
        app.HIST.clear()
        app.HIST.update(self.old[1])


def get(port, path):
    try:
        with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d%s" % (port, path)), timeout=60) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_registra_avalia_e_mostra_com_o_mt5():
    f = feed(fast=False)
    assert f.connect()
    with Sandbox(f, open_market=True), History() as hist:
        now = time.time()
        app.history_scan(now)
        # primeira passada: so anota o que ja existia (nada e reconstruido do passado)
        assert app.HISTORY.integrity()["records"] == 0 and set(app.HIST["last"]) == set(app.HIST_TFS)
        assert all(isinstance(v, set) for v in app.HIST["seen_scen"].values())
        app.history_scan(now + 1)
        assert app.HISTORY.integrity()["records"] == 0                         # nenhuma barra nova fechou
        # conexao "caiu" por 300 barras: so o que surgiu nas 2 ultimas barras fechadas pode entrar
        last = dict(app.HIST["last"])
        for tf in app.HIST_TFS:
            app.HIST["last"][tf] -= 300 * app.TIMEFRAMES[tf][2]
        app.history_scan(now + 2)
        for r in (app.HISTORY.records[i] for i in app.HISTORY.order):
            if r["kind"] != "cenario":
                assert r["bar_time"] > last[r["tf"]] - app.HIST_MAX_LAG_BARS * app.TIMEFRAMES[r["tf"]][2], r["key"]
        # para testar o registro com bastante material, o teste abre a janela (so aqui)
        old_lag = app.HIST_MAX_LAG_BARS
        try:
            app.HIST_MAX_LAG_BARS = 400
            for tf in app.HIST_TFS:
                app.HIST["last"][tf] -= 300 * app.TIMEFRAMES[tf][2]
            app.history_scan(now + 2.5)
        finally:
            app.HIST_MAX_LAG_BARS = old_lag
        recs = [app.HISTORY.records[i] for i in app.HISTORY.order]
        assert recs and app.HIST["new"] == len(recs)
        q = f.quote()
        for r in recs:
            assert r["source"] == "mt5" and r["symbol"] == "GOLD" and r["tf"] in app.HIST_TFS and abs(r["price"]["bid"] - q["bid"]) < 3
            assert r["kind"] in historico.KIND_LABEL and r["direction"] in ("alta", "baixa") and r["description"]
            assert r["justification"] and r["confirm"]["text"] and r["invalidation"]["text"] and r["target"]["price"]
            assert r["snapshot"]["bars"] and r["snapshot"]["tf"] == r["tf"] and r["criteria"] == historico.CRITERIA_VERSION
            assert r["horizon_min"] == historico.CRITERIA["horizon_min"][r["tf"]] and r["context"]["session"]
        # a mesma marcacao nao entra duas vezes
        n = len(recs)
        for tf in app.HIST_TFS:
            app.HIST["last"][tf] -= 300 * app.TIMEFRAMES[tf][2]
        app.history_scan(now + 3)
        assert len(app.HISTORY.order) == n
        # avaliacao: so com barras do MT5; cada registro ganha uma situacao
        calls_before = len(fake.STATE["calls"])
        app.history_evaluate(now + 4)
        assert set(app.HISTORY.outcomes) == {r["id"] for r in recs}
        for r in recs:
            out = app.HISTORY.outcomes[r["id"]]
            assert out["status"] in historico.STATUSES and out["criteria"] == historico.CRITERIA_VERSION
            if out["final"]:
                assert out["path"] and out["reason"]
        new_calls = fake.STATE["calls"][calls_before:]
        assert all(c[0] in ("copy_rates_from_pos", "copy_ticks_range") for c in new_calls)   # so leitura de barras
        assert not any(c[0] in ("order_send", "order_check", "positions_get", "orders_get", "login") for c in fake.STATE["calls"])
        # API: lista, estatisticas, registro aberto e planilha
        res = app.api_history({})
        assert res["total"] == n and res["integrity"]["ok"] and res["stats"]["summary"]["total"] == n
        assert res["status"]["enabled"] and res["status"]["connected"] and res["criteria"]["version"] == historico.CRITERIA_VERSION
        assert [x["id"] for x in res["rows"]] == sorted([r["id"] for r in recs], key=lambda i: -app.HISTORY.records[i]["identified_at"])
        one = recs[0]
        item = app.api_history_item({"id": [one["id"]]})
        assert item["record"] == one and item["outcome"]["id"] == one["id"] and not item["altered"]
        assert item["after"] and item["after_source"] and item["timeline"]
        assert app.api_history({"tipo": [one["kind"]]})["total"] == sum(1 for r in recs if r["kind"] == one["kind"])
        try:
            app.api_history_item({"id": ["nao-existe"]})
            raise AssertionError("registro inexistente")
        except RuntimeError as e:
            assert "não encontrado" in str(e)
        try:
            app.api_history({"de": ["13/11/2026"]})
            raise AssertionError("data invalida")
        except RuntimeError as e:
            assert "AAAA-MM-DD" in str(e)
        # o registro continua igual depois da avaliacao (a previsao nao e reescrita)
        again = historico.Journal(hist.folder)
        assert again.integrity()["ok"] and [again.records[i] for i in again.order] == recs

        # pelo HTTP, como a pagina usa
        srv = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        try:
            code, head, body = get(port, "/historico")
            assert code == 200 and head["Content-Type"].startswith("text/html") and "Histórico".encode() in body
            code, head, body = get(port, "/api/history?limit=5")
            data = json.loads(body)
            assert code == 200 and data["total"] == n and len(data["rows"]) == min(5, n)
            code, head, body = get(port, "/api/history/item?id=" + one["id"])
            assert code == 200 and json.loads(body)["record"]["id"] == one["id"]
            code, head, body = get(port, "/api/history/item?id=zzz")
            assert code == 503 and "não encontrado" in json.loads(body)["error"]
            code, head, body = get(port, "/api/history/export.csv")
            assert code == 200 and head["Content-Type"].startswith("text/csv") and "attachment" in head["Content-Disposition"]
            rows = list(csv.reader(io.StringIO(body.decode("utf-8-sig")), delimiter=";"))
            assert len(rows) == n + 1 and rows[0][0] == "id"
        finally:
            srv.shutdown()
            srv.server_close()


def test_sem_mt5_nada_e_registrado_nem_avaliado():
    f = feed(fast=False)
    assert f.connect()
    with Sandbox(f, open_market=True), History():
        f._disconnect("teste")
        st = {"next_tech": 9e18, "next_events": 9e18, "next_bridge": 9e18}
        app.market_tick(st, time.time())
        assert app.HISTORY.integrity()["records"] == 0 and app.HIST["last"] == {} and app.HIST["last_eval"] is None


if __name__ == "__main__":
    tests = [(n, fn) for n, fn in sorted(globals().items()) if n.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print("%d testes passaram" % len(tests))
