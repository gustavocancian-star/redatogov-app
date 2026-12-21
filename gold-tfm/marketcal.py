"""Calendario de pregao do ouro (CME/COMEX), compartilhado pelos demais modulos.

O ouro negocia de domingo 18:00 a sexta 17:00 no horario de Nova York, com pausa
diaria das 17:00 as 18:00. O "dia de pregao" comeca as 18:00 da vespera.
Feriados nao sao tratados.
"""

from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo("America/New_York")
except Exception:  # sem tzdata: aproxima Nova York como UTC-5
    ET = timezone(timedelta(hours=-5))


def et_hour(ts):
    return datetime.fromtimestamp(ts, ET).hour


def trading_day(ts):
    """Dia de pregao a que o instante pertence (abre 18:00 ET da vespera)."""
    return (datetime.fromtimestamp(ts, ET) + timedelta(hours=6)).date()


def trading_week(ts):
    """(ano ISO, semana ISO) do dia de pregao."""
    iso = trading_day(ts).isocalendar()
    return iso[0], iso[1]


def day_start(ts):
    """Meia-noite UTC do dia de pregao a que o instante ts pertence."""
    d = trading_day(ts)
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


def market_open(ts):
    et = datetime.fromtimestamp(ts, ET)
    wd, h = et.weekday(), et.hour  # seg=0 ... dom=6
    if wd == 5 or (wd == 4 and h >= 17) or (wd == 6 and h < 18):
        return False
    return h != 17  # pausa diaria 17:00-18:00 ET


def session_of(ts):
    """Sessao aproximada pelo relogio de Nova York: 'asia', 'londres' ou 'ny'."""
    h = et_hour(ts)
    if h >= 18 or h < 3:
        return "asia"
    return "londres" if h < 8 else "ny"
