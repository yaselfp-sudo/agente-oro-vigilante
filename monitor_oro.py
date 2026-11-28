"""AGENTE ORO - Vigilante v0.2, solo investigacion y paper trading.
No incluye integraciones con brokers, acceso a cuentas ni ordenes reales.
"""
from __future__ import annotations
import csv
import json
import os
import threading
import time
import traceback
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
from monitor_core import closed_bars, indicators, dxy_direction, candidate, simulate_bar_exit, open_paper_trade, ml_diagnostic

BASE = Path(__file__).resolve().parent
DATA = BASE / "datos_monitor"
DATA.mkdir(parents=True, exist_ok=True)
CONFIG = json.loads((BASE / "config_monitor.json").read_text(encoding="utf-8"))
STATE_PATH = DATA / "estado_demo.json"
UTC = timezone.utc


def now_utc():
    return datetime.now(UTC)


def timestamp(value):
    return pd.Timestamp(value).tz_convert("UTC") if pd.Timestamp(value).tzinfo else pd.Timestamp(value).tz_localize("UTC")


def append_csv(filename, record):
    path = DATA / filename
    with path.open("a", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(record))
        if path.stat().st_size == 0:
            w.writeheader()
        w.writerow(record)


def fetch_yahoo(ticker: str, interval: str, period="5d") -> pd.DataFrame:
    import yfinance as yf
    df = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=False, prepost=False, raise_errors=False)
    if df is None or df.empty:
        raise RuntimeError(f"Sin velas desde el proveedor ({ticker}, {interval}).")
    return df


class Vigilante:
    def __init__(self):
        self.lock = threading.RLock()
        self.capital = float(CONFIG["capital_demo_usd"])
        self.state = {"ultima_vela_utc": None, "saldo_demo_usd": self.capital,
                      "posicion": None, "pendiente": None, "ultimo_cierre_utc": None, "eventos": [],
                      "operaciones": [], "requiere_revision": False}
        if STATE_PATH.exists():
            try:
                old = json.loads(STATE_PATH.read_text(encoding="utf-8"))
                if isinstance(old, dict):
                    self.state.update({k: v for k, v in old.items() if k in self.state})
            except Exception:
                pass
        self.status = {"estado": "INICIANDO", "advertencia": "DATOS GRATUITOS POTENCIALMENTE DIFERIDOS. SOLO SIMULACION.",
                       "momento_actualizacion_utc": None, "datos_frescos": False, "oro": None,
                       "dxy": {"estado": "ESPERANDO"}, "senal": None, "ia": {"estado": "ESPERANDO"}, "grafico": [],
                       "error": None}
        self.ml_last = 0
        self.ml_output = {"estado": "PENDIENTE"}

    def persist(self):
        temp = STATE_PATH.with_suffix(".tmp")
        temp.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, STATE_PATH)

    def event(self, kind: str, text: str, candle_time=None):
        obj = {"momento_utc": now_utc().isoformat(), "vela_utc": str(candle_time or ""), "tipo": kind, "mensaje": text}
        self.state["eventos"] = (self.state["eventos"] + [obj])[-80:]
        append_csv("eventos.csv", obj)
        if kind in ("SENAL", "CIERRE") and CONFIG.get("alerta_sonora_windows"):
            try:
                import winsound
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            except Exception:
                pass

    def close_position(self, exit_payload, candle_time):
        pos = self.state["posicion"]
        pnl = round(float(exit_payload["pnl_neto_usd"]), 4)
        self.state["saldo_demo_usd"] = round(float(self.state["saldo_demo_usd"]) + pnl, 4)
        record = {"lado": pos["lado"], "fecha_entrada_utc": pos["fecha_entrada_utc"],
                  "fecha_salida_utc": str(candle_time), "entrada_usd_oz": pos["entrada"],
                  "salida_usd_oz": exit_payload["precio_salida"], "stop": pos["stop"],
                  "objetivo": pos["objetivo"], "unidades_oro_simuladas": pos["unidades"],
                  "resultado_demo_usd": pnl, "motivo": exit_payload["motivo"],
                  "saldo_demo_usd": self.state["saldo_demo_usd"]}
        append_csv("operaciones_demo.csv", record)
        self.state["operaciones"] = (self.state["operaciones"] + [record])[-60:]
        self.state["posicion"] = None
        self.state["ultimo_cierre_utc"] = str(candle_time)
        self.event("CIERRE", f"CIERRE SIMULADO {pos['lado']}: {exit_payload['motivo']} | P/L neto {pnl:+.2f} USD", candle_time)

    def process_candle(self, g, direction, dxy_info, current_time):
        t = g.index[-1]
        t_iso = t.isoformat()
        last_ts_str = self.state["ultima_vela_utc"]
        if last_ts_str == t_iso:
            return candidate(g, direction, CONFIG["requiere_confirmacion_dxy"])
        sig = candidate(g, direction, CONFIG["requiere_confirmacion_dxy"])
        if not last_ts_str:  # Primera vela: no simular operacion pasada
            self.state["ultima_vela_utc"] = t_iso
            self.persist()
            return sig
        last_ts = timestamp(last_ts_str)
        delta_m = (t - last_ts).total_seconds()/60
        if delta_m < 0:
            self.state["requiere_revision"] = True
            self.event("AVISO", "El proveedor retrocedio en el tiempo: revisar el historial.", t_iso)
            self.persist()
            return sig
        if delta_m > 2.5:  # Sin continuidad; jamas fingir stops/entradas durante un hueco
            self.state["pendiente"] = None
            if self.state["posicion"] is not None:
                self.state["requiere_revision"] = True
                self.event("AVISO", "Hueco de mercado con posicion demo abierta; POSICION NO AUDITADA. Reinicia el historial demo antes de seguir.", t_iso)
            else:
                self.event("AVISO", f"Hueco de {delta_m:.0f} min: se descartan senales anteriores.", t_iso)
            self.state["ultima_vela_utc"] = t_iso
            self.persist()
            return sig
        if self.state["requiere_revision"]:
            self.state["ultima_vela_utc"] = t_iso
            self.persist()
            return sig
        row = g.iloc[-1]
        pos = self.state["posicion"]
        just_closed = False
        # Abrir pendiente al inicio de la proxima vela observada. Se registra SOLO
        # al cierre de dicha vela, nunca pretende ser una ejecucion real.
        pending = self.state["pendiente"]
        if pending and pos is None:
            if CONFIG["requiere_confirmacion_dxy"] and (direction is None or (pending["lado"] == "COMPRA" and direction != "BAJA") or (pending["lado"] == "VENTA" and direction != "SUBE")):
                self.event("AVISO", "Entrada demo cancelada: DXY no confirma en la siguiente vela.", t_iso)
                pending = None
            if pending and timestamp(pending["senal_utc"]) < t:
                pos = open_paper_trade(pending["lado"], float(row["open"]),
                                       float(pending["atr"]), float(self.state["saldo_demo_usd"]),
                                       CONFIG["riesgo_por_operacion_pct"], CONFIG["deslizamiento_por_lado_pct"])
                if pos:
                    pos["fecha_entrada_utc"] = t_iso
                    self.state["posicion"] = pos
                    self.event("ENTRADA", f"Entrada DEMO {pos['lado']} a {pos['entrada']:.2f} USD/oz, SL {pos['stop']:.2f}, TP {pos['objetivo']:.2f}", t_iso)
            self.state["pendiente"] = None
        if self.state["posicion"]:
            outcome = simulate_bar_exit(self.state["posicion"], row,
                                        CONFIG["coste_por_lado_pct"], CONFIG["deslizamiento_por_lado_pct"])
            if outcome:
                self.close_position(outcome, t_iso)
                just_closed = True
        # Salida por cambio de tendencia al cierre, sin usar el cierre como una orden real.
        if self.state["posicion"] and not just_closed:
            side = self.state["posicion"]["lado"]
            reversal = (side == "COMPRA" and float(row["close"]) < float(row["ema10"]) and float(row["rsi14"]) < 45) or (side == "VENTA" and float(row["close"]) > float(row["ema10"]) and float(row["rsi14"]) > 55)
            if reversal:
                pos = self.state["posicion"]
                px = float(row["close"]) * (1 - CONFIG["deslizamiento_por_lado_pct"]/100 if side == "COMPRA" else 1 + CONFIG["deslizamiento_por_lado_pct"]/100)
                gross = (px - pos["entrada"]) * pos["unidades"] * (1 if side == "COMPRA" else -1)
                fees = (px + pos["entrada"]) * pos["unidades"] * CONFIG["coste_por_lado_pct"]/100
                self.close_position({"precio_salida": round(px, 5), "pnl_neto_usd": gross-fees, "motivo": "cambio_tendencia"}, t_iso)
                just_closed = True
        if sig["direccion"] and not just_closed and not self.state["posicion"] and not self.state["pendiente"]:
            recent = self.state["ultimo_cierre_utc"]
            min_gap = CONFIG["enfriamiento_minutos"]
            allow = not recent or (t - timestamp(recent)).total_seconds() / 60 >= min_gap
            if allow:
                self.state["pendiente"] = {"lado": sig["direccion"], "atr": sig["atr"], "senal_utc": t_iso}
                self.event("SENAL", f"CANDIDATO {sig['direccion']} | {sig['motivo']} | Se simulera entrada en proxima vela", t_iso)
        self.state["ultima_vela_utc"] = t_iso
        self.persist()
        return sig

    def scan_once(self):
        try:
            now = now_utc()
            oro = closed_bars(fetch_yahoo("GC=F", "1m"), 1, now)
            if len(oro) < 80:
                raise RuntimeError("Menos de 80 velas cerradas del oro disponibles.")
            g = indicators(oro)
            age_m = (pd.Timestamp(now) - (g.index[-1] + pd.Timedelta(minutes=1))).total_seconds()/60
            if age_m < -1 or age_m > CONFIG["max_antiguedad_oro_min"]:
                with self.lock:
                    self.status.update({"estado": "MERCADO CERRADO / COTIZACION ANTIGUA",
                                        "datos_frescos": False, "oro": {"cierre": round(float(g["close"].iloc[-1]), 4), "edad_min": round(age_m, 1), "ultima_vela_utc": g.index[-1].isoformat()},
                                        "momento_actualizacion_utc": now.isoformat(), "senal": None, "error": None})
                return
            dxy = None
            dxy_error = None
            symbol = None
            for ticker in ("DX-Y.NYB", "DX=F"):
                try:
                    cand = closed_bars(fetch_yahoo(ticker, "5m"), 5, now)
                    if len(cand) >= 4:
                        td, _ = dxy_direction(cand, g.index[-1] + pd.Timedelta(minutes=1), CONFIG["max_antiguedad_dxy_min"])
                        if td is not None:
                            dxy = cand
                            symbol = ticker
                            break
                        if dxy is None:
                            dxy = cand
                            symbol = ticker
                except Exception as ex:
                    dxy_error = str(ex)[:180]
            direction, dx_info = dxy_direction(dxy, g.index[-1] + pd.Timedelta(minutes=1), CONFIG["max_antiguedad_dxy_min"])
            dx_info["ticker"] = symbol if dxy is not None else None
            if direction is None and dxy_error:
                dx_info["detalle"] = dxy_error
            if time.monotonic() - self.ml_last >= 900:
                self.ml_output = ml_diagnostic(oro)
                self.ml_last = time.monotonic()
            with self.lock:
                sig = self.process_candle(g, direction, dx_info, now)
                self.status.update({"estado": "REVISAR POSICION DEMO" if self.state["requiere_revision"] else "VIGILANDO - SOLO DEMO",
                                    "momento_actualizacion_utc": now.isoformat(), "datos_frescos": True,
                                    "oro": {"ticker": "GC=F", "cierre": round(float(g["close"].iloc[-1]), 4),
                                            "edad_min": round(age_m, 2), "ultima_vela_utc": g.index[-1].isoformat()},
                                    "dxy": dx_info, "senal": sig, "ia": self.ml_output,
                                    "grafico": [{"t": idx.isoformat(), "c": round(float(row.close),4),
                                                 "e10": round(float(row.ema10),4), "e30": round(float(row.ema30),4)}
                                                for idx, row in g.iloc[-150:].iterrows()],
                                    "error": None})
        except Exception as ex:
            with self.lock:
                self.status.update({"estado": "SIN COTIZACION VERIFICADA - NO OPERAR",
                                    "datos_frescos": False, "senal": None, "error": str(ex)[:300],
                                    "momento_actualizacion_utc": now_utc().isoformat()})
            print("ERROR de actualizacion:", ex)

    def payload(self):
        with self.lock:
            return dict(self.status, estado_demo={k:v for k,v in self.state.items() if k != "eventos"},
                        eventos=self.state["eventos"][-20:], operaciones=self.state["operaciones"][-15:],
                        configuracion={"intervalo_segundos": CONFIG["actualizar_cada_segundos"],
                                       "requiere_dxy": CONFIG["requiere_confirmacion_dxy"],
                                       "capital_inicial_demo_usd": self.capital})


def main():
    engine = Vigilante()
    stop = threading.Event()
    def worker():
        while not stop.is_set():
            print("Actualizando mercado...", now_utc().isoformat(), flush=True)
            engine.scan_once()
            stop.wait(float(CONFIG["actualizar_cada_segundos"]))
    threading.Thread(target=worker, daemon=True).start()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            route = urlparse(self.path).path
            if route == "/api/status":
                body = json.dumps(engine.payload(), ensure_ascii=False, allow_nan=False).encode("utf-8")
                content_type = "application/json; charset=utf-8"
            elif route == "/historico":
                dest = BASE / "salidas" / "estudios_adelanto"
                reports = sorted(dest.glob("*/reporte.html"), key=lambda p: p.parent.name, reverse=True) if dest.exists() else []
                if reports:
                    body = reports[0].read_bytes()
                    content_type = "text/html; charset=utf-8"
                else:
                    body = b"<!doctype html><html lang='es'><meta charset='utf-8'><p>Aun no hay un informe. Ejecuta INICIAR_ESTUDIO_HISTORICO_WINDOWS.bat.</p></html>"
                    content_type = "text/html; charset=utf-8"
            elif route == "/":
                body = (BASE / "panel.html").read_bytes()
                content_type = "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache, no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *_):
            pass

    # Solo loopback: nunca publicar este panel en internet.
    port = int(CONFIG["puerto_local"])
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"\nAGENTE ORO - VIGILANTE SOLO DEMO\nPanel local: {url}\nCerrar con Ctrl+C.\n", flush=True)
    threading.Timer(2.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()


if __name__ == "__main__":
    main()
