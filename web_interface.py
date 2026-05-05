import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import serial
except ImportError:
    serial = None


HTML = """<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Catraca Sensor Presenca</title>
  <style>
    :root {
      color-scheme: light;
      font-family: Arial, Helvetica, sans-serif;
      background: #f4f7fb;
      color: #1d2733;
    }

    body {
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
    }

    main {
      width: min(920px, calc(100vw - 32px));
      display: grid;
      gap: 18px;
    }

    h1 {
      margin: 0;
      font-size: clamp(28px, 5vw, 44px);
      letter-spacing: 0;
    }

    .panel {
      background: #ffffff;
      border: 1px solid #dce4ef;
      border-radius: 8px;
      padding: 22px;
      box-shadow: 0 14px 40px rgba(32, 48, 70, 0.08);
    }

    .grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 14px;
    }

    .metric {
      min-height: 124px;
      display: grid;
      align-content: center;
      gap: 8px;
      border: 1px solid #e1e8f2;
      border-radius: 8px;
      padding: 18px;
      background: #fbfcfe;
    }

    .metric.wide {
      grid-column: 1 / -1;
      min-height: 92px;
    }

    .label {
      color: #657286;
      font-size: 14px;
    }

    .value {
      font-size: 34px;
      font-weight: 700;
      line-height: 1.05;
    }

    .status {
      display: inline-flex;
      align-items: center;
      width: fit-content;
      gap: 8px;
      border-radius: 999px;
      padding: 8px 12px;
      background: #e8edf5;
      color: #2d3948;
      font-weight: 700;
      text-transform: capitalize;
    }

    .status.running {
      background: #fff0c2;
      color: #6a4b00;
    }

    .status.open {
      background: #dff7e8;
      color: #176237;
    }

    .dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: currentColor;
    }

    .lights {
      display: grid;
      grid-template-columns: repeat(5, 1fr);
      gap: 10px;
      margin-top: 18px;
    }

    .light {
      aspect-ratio: 1;
      border-radius: 50%;
      background: #d8dee8;
      box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.08);
    }

    .light.on {
      background: #f9c74f;
      box-shadow: 0 0 22px rgba(249, 199, 79, 0.78);
    }

    .footer {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      color: #657286;
      font-size: 14px;
    }

    @media (max-width: 720px) {
      body {
        place-items: start center;
        padding: 16px 0;
      }

      .grid {
        grid-template-columns: 1fr;
      }
    }
  </style>
</head>
<body>
  <main>
    <h1>Catraca com Sensor Presença</h1>

    <section class="panel">
      <div class="grid">
        <article class="metric">
          <div class="label">Distância Identificada</div>
          <div class="value"><span id="distance">--</span> cm</div>
        </article>
        <article class="metric">
          <div class="label">Presença</div>
          <div class="value" id="presence">--</div>
        </article>
        <article class="metric">
          <div class="label">Sequência</div>
          <div class="status" id="state"><span class="dot"></span><span>conectando</span></div>
        </article>
        <article class="metric wide">
          <div class="label">Tempo Restante de Abertura</div>
          <div class="value"><span id="open-time">--</span> s</div>
        </article>
      </div>

      <div class="lights" aria-label="LEDs">
        <span class="light"></span>
        <span class="light"></span>
        <span class="light"></span>
        <span class="light"></span>
        <span class="light"></span>
      </div>
    </section>

    <div class="footer">
      <span id="serial">Serial: aguardando dados</span>
      <span id="updated">Atualizado: --</span>
    </div>
  </main>

  <script>
    const distance = document.querySelector("#distance");
    const presence = document.querySelector("#presence");
    const state = document.querySelector("#state");
    const openTime = document.querySelector("#open-time");
    const serial = document.querySelector("#serial");
    const updated = document.querySelector("#updated");
    const lights = [...document.querySelectorAll(".light")];

    function prettyState(value) {
      return String(value || "desconhecido").replaceAll("_", " ");
    }

    async function refresh() {
      try {
        const response = await fetch("/api/status", { cache: "no-store" });
        const data = await response.json();

        distance.textContent = data.distance_cm > 0 ? data.distance_cm : "--";
        presence.textContent = data.presence ? "Sim" : "Não";
        const wiring = data.ultrasonic_wiring ? ` | Ultrassom: ${prettyState(data.ultrasonic_wiring)}` : "";
        serial.textContent = data.connected ? `Serial: ${data.port}${wiring}` : `Serial: sem dados em ${data.port}`;
        updated.textContent = data.last_seen ? `Atualizado: ${new Date(data.last_seen * 1000).toLocaleTimeString()}` : "Atualizado: --";

        state.className = "status";
        if (data.sequence_running) {
          state.classList.add("running");
        }
        if (data.state === "catraca_movendo") {
          state.classList.add("open");
        }
        state.lastElementChild.textContent = `${prettyState(data.state)} | catraca ${data.gate_angle || 0} graus`;

        const remainingOpenSeconds = data.state === "catraca_movendo"
          ? Math.max(0, Math.ceil((8000 - Number(data.elapsed_ms || 0)) / 1000))
          : null;
        openTime.textContent = remainingOpenSeconds === null ? "--" : remainingOpenSeconds;

        lights.forEach((light, index) => {
          light.classList.toggle("on", index < Number(data.active_leds || 0));
        });
      } catch (error) {
        serial.textContent = "Serial: erro ao atualizar";
      }
    }

    refresh();
    setInterval(refresh, 300);
  </script>
</body>
</html>
"""


class SerialReader:
    def __init__(self, port, baudrate):
        self.port = port
        self.baudrate = baudrate
        self.lock = threading.Lock()
        self.status = {
            "distance_cm": -1,
            "presence": False,
            "sequence_running": False,
            "state": "conectando",
            "active_leds": 0,
            "elapsed_ms": 0,
            "gate_angle": 0,
            "connected": False,
            "port": port,
            "last_seen": None,
        }

    def start(self):
        thread = threading.Thread(target=self._run, daemon=True)
        thread.start()

    def get_status(self):
        with self.lock:
            status = dict(self.status)

        if status["last_seen"] is None or time.time() - status["last_seen"] > 2:
            status["connected"] = False

        return status

    def _update(self, values):
        with self.lock:
            self.status.update(values)
            self.status["connected"] = True
            self.status["port"] = self.port
            self.status["last_seen"] = time.time()

    def _set_disconnected(self):
        with self.lock:
            self.status["connected"] = False
            self.status["port"] = self.port

    def _run(self):
        if serial is None:
            print("Instale a dependencia com: python -m pip install pyserial")
            return

        while True:
            try:
                with serial.Serial(self.port, self.baudrate, timeout=1) as board:
                    time.sleep(2)
                    board.reset_input_buffer()

                    while True:
                        line = board.readline().decode("utf-8", errors="ignore").strip()
                        if not line:
                            continue

                        try:
                            self._update(json.loads(line))
                        except json.JSONDecodeError:
                            print(f"Ignorando linha serial: {line}")
            except serial.SerialException as error:
                self._set_disconnected()
                print(f"Nao foi possivel abrir {self.port}: {error}")
                time.sleep(2)


class AppHandler(BaseHTTPRequestHandler):
    reader = None

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            self._send(200, "text/html; charset=utf-8", HTML.encode("utf-8"))
            return

        if self.path == "/api/status":
            payload = json.dumps(self.reader.get_status()).encode("utf-8")
            self._send(200, "application/json; charset=utf-8", payload)
            return

        self._send(404, "text/plain; charset=utf-8", b"Not found")

    def log_message(self, format, *args):
        return

    def _send(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description="Interface web da catraca com Arduino/RedBoard.")
    parser.add_argument("--serial-port", default="COM4", help="Porta serial da placa. Padrao: COM4")
    parser.add_argument("--baudrate", type=int, default=9600, help="Velocidade serial. Padrao: 9600")
    parser.add_argument("--host", default="127.0.0.1", help="Host do servidor web. Padrao: 127.0.0.1")
    parser.add_argument("--port", type=int, default=5000, help="Porta do servidor web. Padrao: 5000")
    args = parser.parse_args()

    reader = SerialReader(args.serial_port, args.baudrate)
    reader.start()
    AppHandler.reader = reader

    server = ThreadingHTTPServer((args.host, args.port), AppHandler)
    print(f"Interface web: http://{args.host}:{args.port}")
    print(f"Lendo Arduino em {args.serial_port} @ {args.baudrate} baud")
    server.serve_forever()


if __name__ == "__main__":
    main()
