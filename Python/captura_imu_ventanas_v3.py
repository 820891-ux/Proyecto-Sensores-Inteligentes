import asyncio
import csv
import math
import queue
import re
import struct
import threading
import time
import traceback
from collections import deque
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import ttk, messagebox
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

DEVICE_NAME = 'GymIMU'
CHAR_UUID = '19b10001-e8f2-537e-4f6c-d104768a1214'
PACKET = struct.Struct('<IIhhhhhh')
MASK = 0xffffffff
FS = 50
OUTPUT = Path.home() / 'Documents' / 'capturas_IMU'
HEADER = ['timestamp', 'sample', 'accX', 'accY', 'accZ', 'gyrX', 'gyrY', 'gyrZ']


def safe_name(name):
    return re.sub(r'[^\w-]+', '_', name.strip()).strip('_')[:60] or 'captura'


class Capture:
    def __init__(self, seconds, name):
        self.duration = round(seconds * 1000)
        self.name = safe_name(name)
        self.rows = []
        self.first = None
        self.last = None
        self.lost = 0

    def add(self, timestamp, sample, values):
        if self.first is None:
            self.first = timestamp
        elapsed = (timestamp - self.first) & MASK
        if elapsed >= self.duration:
            return True
        if self.last is not None:
            diff = (sample - self.last) & MASK
            if diff == 0 or diff >= 2**31:
                return False
            self.lost += diff - 1
        self.rows.append([elapsed, sample, *values])
        self.last = sample
        return False

    def save(self, incomplete=False):
        if not self.rows:
            return None
        OUTPUT.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        suffix = '_INCOMPLETA' if incomplete else ''
        path = OUTPUT / f'{self.name}_{stamp}{suffix}.csv'
        with path.open('x', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(HEADER)
            writer.writerows(self.rows)
        return path


def bluetooth_worker(events, stop, demo=False):
    def status(s):
        print(s, flush=True)
        events.put(('status', s))

    async def run():
        if demo:
            status('Modo SIMULADO: sin Arduino')
            events.put(('connected', True))
            start = time.monotonic()
            n = 0
            while not stop.is_set():
                t = time.monotonic() - start
                a = math.sin(2 * math.pi * 0.5 * t)
                b = math.cos(2 * math.pi * 0.5 * t)
                events.put(('data', (n*20, n, (.6*a, .2*b, 1+.1*a, 80*b, 20*a, 5*b), time.monotonic())))
                n += 1
                await asyncio.sleep(max(0, start+n/FS-time.monotonic()))
            return
        # Importar Bleak en este hilo; ninguna operacion de GUI aqui.
        from bleak import BleakClient, BleakScanner
        status('Buscando GymIMU...')
        device = await asyncio.wait_for(BleakScanner.find_device_by_name(DEVICE_NAME, timeout=12), timeout=18)
        if device is None:
            raise RuntimeError('No se encuentra GymIMU. Revisa alimentacion, Bluetooth y otros programas conectados.')
        status(f'Encontrado: {device.address}. Conectando...')
        def notify(_sender, data):
            if len(data) != PACKET.size:
                return
            ts, n, ax, ay, az, gx, gy, gz = PACKET.unpack(data)
            events.put(('data', (ts, n, (ax/1000, ay/1000, az/1000, gx/10, gy/10, gz/10), time.monotonic())))
        async with BleakClient(device, timeout=15) as client:
            status('Conectado. Activando notificaciones...')
            await asyncio.wait_for(client.start_notify(CHAR_UUID, notify), timeout=12)
            events.put(('connected', True))
            status('Bluetooth preparado. Esperando muestras...')
            try:
                while client.is_connected and not stop.is_set():
                    await asyncio.sleep(.1)
            finally:
                if client.is_connected:
                    await asyncio.wait_for(client.stop_notify(CHAR_UUID), timeout=5)
            if not stop.is_set():
                status('Bluetooth desconectado.')
    try:
        asyncio.run(run())
    except Exception as exc:
        traceback.print_exc()
        status(f'Error BLE: {type(exc).__name__}: {exc or "tiempo de espera agotado"}')
    finally:
        events.put(('connected', False))
        events.put(('finished', None))


class App:
    def __init__(self, root, demo=False):
        self.root = root
        self.demo = demo
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.worker = None
        self.connected = False
        self.live = deque(maxlen=FS*10)
        self.first = self.last = self.last_arrival = None
        self.received = self.lost = 0
        self.capture = None
        self.pending = None
        self.deadline = None
        self.closing = False
        self.root.title('GymIMU v3' + (' - SIMULACION' if demo else ''))
        self.root.geometry('1050x740')
        self.root.minsize(720, 530)
        self.connection = tk.StringVar(value='Preparando...')
        self.stats = tk.StringVar(value='Sin muestras')
        self.status = tk.StringVar(value='Esperando conexion')
        ttk.Label(root, textvariable=self.connection, wraplength=950).pack(fill='x', padx=12, pady=5)
        ttk.Label(root, textvariable=self.stats).pack(fill='x', padx=12)
        fig = Figure(figsize=(10, 5), dpi=100)
        self.axes = fig.subplots(2, 1, sharex=True)
        self.lines = []
        for ax, prefix, ylabel in zip(self.axes, ('Acc', 'Gyr'), ('Aceleracion (g)', 'Velocidad angular (deg/s)')):
            for axis in 'XYZ':
                line, = ax.plot([], [], label=f'{prefix} {axis}')
                self.lines.append(line)
            ax.set_ylabel(ylabel)
            ax.grid(True, alpha=.3)
            ax.legend(loc='upper right', ncol=3)
        self.axes[0].set_ylim(-2, 2)
        self.axes[1].set_ylim(-100, 100)
        self.axes[1].set_xlabel('Tiempo (s)')
        self.axes[1].set_xlim(0, 10)
        fig.tight_layout()
        self.canvas = FigureCanvasTkAgg(fig, master=root)
        self.canvas.get_tk_widget().pack(fill='both', expand=True)
        self.canvas.draw()
        controls = ttk.Frame(root, padding=10)
        controls.pack(fill='x')
        self.name = tk.StringVar(value='captura')
        self.duration = tk.StringVar(value='20')
        ttk.Label(controls, text='Nombre:').grid(row=0, column=0, sticky='w')
        ttk.Entry(controls, textvariable=self.name, width=30).grid(row=0, column=1, padx=6)
        ttk.Label(controls, text='Duracion (s):').grid(row=0, column=2)
        ttk.Entry(controls, textvariable=self.duration, width=8).grid(row=0, column=3, padx=6)
        self.start_btn = ttk.Button(controls, text='Iniciar captura', command=self.start_capture, state='disabled')
        self.start_btn.grid(row=0, column=4, padx=6)
        ttk.Button(controls, text='Cancelar', command=self.cancel).grid(row=0, column=5, padx=6)
        self.retry = ttk.Button(controls, text='Reconectar', command=self.connect, state='disabled')
        self.retry.grid(row=0, column=6, padx=6)
        ttk.Label(root, textvariable=self.status, wraplength=950).pack(fill='x', padx=12, pady=4)
        ttk.Label(root, text=f'Carpeta: {OUTPUT}', wraplength=950).pack(fill='x', padx=12, pady=(0, 8))
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(50, self.connect)
        root.after(80, self.tick)

    def connect(self):
        if self.worker and self.worker.is_alive():
            return
        self.stop.clear()
        self.live.clear()
        self.first = self.last = self.last_arrival = None
        self.received = self.lost = 0
        self.connected = False
        self.start_btn.configure(state='disabled')
        self.retry.configure(state='disabled')
        self.worker = threading.Thread(target=bluetooth_worker, args=(self.events, self.stop, self.demo), daemon=True)
        self.worker.start()

    def start_capture(self):
        if self.capture is not None or self.pending is not None:
            return
        if not self.connected or self.last_arrival is None or time.monotonic()-self.last_arrival > 2:
            self.status.set('No llegan muestras; comprueba el Bluetooth.')
            return
        try:
            seconds = float(self.duration.get().replace(',', '.'))
            if not math.isfinite(seconds) or not .1 <= seconds <= 600:
                raise ValueError
        except ValueError:
            self.status.set('Duracion valida: de 0.1 a 600 segundos.')
            return
        name = ('SIMULACION_' if self.demo else '') + self.name.get()
        self.pending = (seconds, name)
        self.deadline = time.monotonic() + 3
        self.status.set('Preparado: empieza en 3 s')
        self.start_btn.configure(state='disabled')

    def cancel(self):
        if self.pending is None and self.capture is None:
            return
        self.pending = self.deadline = self.capture = None
        self.status.set('Captura cancelada. No se ha guardado.')

    def finish(self, incomplete=False):
        if self.capture is None:
            return True
        c = self.capture
        try:
            path = c.save(incomplete)
        except OSError as exc:
            self.status.set(f'Error al guardar: {exc}. Los datos siguen en memoria.')
            messagebox.showerror('Error de guardado', str(exc))
            return False
        self.capture = None
        msg = f'{"INCOMPLETA" if incomplete else "Guardada"}: {len(c.rows)} muestras | Perdidas internas: {c.lost}'
        if path is not None:
            msg += f' | {path.name}'
            print(msg, flush=True)
        else:
            msg = 'No se recibieron muestras en la captura.'
        self.status.set(msg)
        return True

    def data(self, packet):
        ts, n, values, arrival = packet
        if self.last is not None:
            diff = (n-self.last) & MASK
            if diff == 0 or diff >= 2**31:
                return
            self.lost += diff-1
        self.last = n
        self.last_arrival = arrival
        self.received += 1
        if self.first is None:
            self.first = ts
        self.live.append((((ts-self.first)&MASK)/1000, *values))
        if self.pending is not None and arrival >= self.deadline:
            self.capture = Capture(*self.pending)
            self.pending = self.deadline = None
        if self.capture is not None and self.capture.add(ts, n, values):
            self.finish()

    def tick(self):
        if self.closing:
            return
        changed = False
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == 'data':
                self.data(value)
                changed = True
            elif kind == 'status':
                self.connection.set(value)
            elif kind == 'connected':
                self.connected = value
                if not value:
                    self.finish(True)
                    self.pending = self.deadline = None
            elif kind == 'finished':
                self.retry.configure(state='normal')
        now = time.monotonic()
        fresh = self.last_arrival is not None and now-self.last_arrival <= 2
        if self.pending is not None:
            if not fresh:
                self.pending = self.deadline = None
                self.status.set('Captura cancelada: no llegan muestras.')
            else:
                self.status.set(f'Preparado: empieza en {max(0, math.ceil(self.deadline-now))} s')
        if self.capture is not None:
            if not fresh:
                self.finish(True)
            else:
                elapsed = self.capture.rows[-1][0]/1000 if self.capture.rows else 0
                self.status.set(f'GRABANDO {elapsed:.1f} / {self.capture.duration/1000:g} s | {len(self.capture.rows)} muestras')
        self.start_btn.configure(state='normal' if self.connected and fresh and self.capture is None and self.pending is None else 'disabled')
        if changed and len(self.live)>1:
            t, *channels = zip(*self.live)
            for line, channel in zip(self.lines, channels):
                line.set_data(t, channel)
            for ax in self.axes:
                ax.relim()
                ax.autoscale(enable=True, axis='y')
            self.axes[1].set_xlim(max(0, t[-1]-10), max(10, t[-1]))
            rate = (len(t)-1)/(t[-1]-t[0]) if t[-1]>t[0] else 0
            self.stats.set(f'Fs recibida: {rate:.1f} Hz | Recibidas: {self.received} | Perdidas: {self.lost}')
            self.canvas.draw_idle()
        if self.connected and not fresh:
            self.stats.set('Conectado, pero no llegan muestras. Revisa alimentacion y firmware.')
        self.root.after(100, self.tick)

    def close(self):
        if not self.finish(True):
            if not messagebox.askyesno('Cerrar', 'No se pudo guardar. Cerrar y perder los datos?'):
                return
        self.closing = True
        self.stop.set()
        self.root.destroy()


if __name__ == '__main__':
    import sys
    print('Iniciando GymIMU v3...', flush=True)
    root = tk.Tk()
    app = App(root, demo='--demo' in sys.argv)
    root.mainloop()
