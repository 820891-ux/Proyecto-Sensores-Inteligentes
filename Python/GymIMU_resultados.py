"""GymIMU: receptor BLE de clasificaciones de Edge Impulse."""
import argparse
import asyncio
import csv
from datetime import datetime
import queue
import struct
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

DEVICE = 'GymIMU-IA'
SERVICE = '19b20000-e8f2-537e-4f6c-d104768a1214'
RESULT = '19b20001-e8f2-537e-4f6c-d104768a1214'
LABELS = '19b20002-e8f2-537e-4f6c-d104768a1214'
STATE = '19b20003-e8f2-537e-4f6c-d104768a1214'
CONTROL = '19b20004-e8f2-537e-4f6c-d104768a1214'
STATE_PACKET = struct.Struct('<BBII')
PACKET = struct.Struct('<BBH8H')
DEMO_LABELS = ['curl_martillo', 'elevacion_lateral',
               'extension_triceps', 'press_hombro', 'reposo']


def decode_labels(raw):
    names = raw.decode('utf-8').strip('\x00\n').splitlines()
    if not 1 <= len(names) <= 8 or any(not n for n in names) or len(set(names)) != len(names):
        raise ValueError('Lista de clases BLE invalida')
    return names


def decode_packet(raw, labels):
    if len(raw) != PACKET.size:
        raise ValueError(f'Longitud de paquete: {len(raw)} (esperada: 20)')
    version, count, seq, *values = PACKET.unpack(raw)
    if version != 1 or count != len(labels) or not 1 <= count <= 8:
        raise ValueError('Protocolo o numero de clases incompatible')
    if any(v > 10000 for v in values[:count]):
        raise ValueError('Probabilidad fuera de rango')
    return seq, dict(zip(labels, (v / 100 for v in values[:count])))


def decode_state(raw):
    if len(raw) != STATE_PACKET.size:
        raise ValueError('Longitud de estado BLE incorrecta')
    version, phase, done, total = STATE_PACKET.unpack(raw)
    if version != 1 or phase > 5 or done > total:
        raise ValueError('Estado BLE incompatible')
    return phase, done, total


def display_label(name):
    names = {'curl_martillo': 'Curl martillo',
             'elevacion_lateral': 'Elevación lateral', 'elevaciones_laterales': 'Elevaciones laterales',
             'extension_triceps': 'Extensión de tríceps', 'press_hombro': 'Press de hombro',
             'reposo': 'Reposo'}
    return names.get(name, name.replace('_', ' ').capitalize())


def worker(events, stop, commands, demo):
    def status(text):
        events.put(('status', text))

    def deliver(raw, labels):
        try:
            seq, probs = decode_packet(raw, labels)
            events.put(('result', (datetime.now().astimezone(), seq, probs)))
        except ValueError as exc:
            events.put(('warning', str(exc)))

    def deliver_state(raw):
        try:
            events.put(('phase', decode_state(raw)))
        except ValueError as exc:
            events.put(('warning', str(exc)))

    async def run():
        if demo:
            events.put(('labels', DEMO_LABELS))
            events.put(('connected', True))
            status('SIMULACIÓN · No conectado a un Arduino')
            seq = 0
            active = False
            started = 0.0
            last_state = 0.0
            deliver_state(STATE_PACKET.pack(1, 0, 0, 0))
            while not stop.is_set():
                now = time.monotonic()
                try:
                    while True:
                        cmd = commands.get_nowait()
                        if cmd == 1 and not active:
                            active, started = True, now
                        elif cmd == 0:
                            active = False
                        last_state = 0.0
                except queue.Empty:
                    pass
                if now - last_state >= .15:
                    last_state = now
                    elapsed = now - started
                    if not active:
                        deliver_state(STATE_PACKET.pack(1, 0, 0, 0))
                    elif elapsed < 2:
                        deliver_state(STATE_PACKET.pack(1, 1, int(elapsed * 1000), 2000))
                    elif elapsed < 5:
                        deliver_state(STATE_PACKET.pack(1, 2, int((elapsed - 2) * 50), 150))
                    elif elapsed < 5.35:
                        deliver_state(STATE_PACKET.pack(1, 3, 150, 150))
                    else:
                        values = [150] * len(DEMO_LABELS)
                        values[seq % len(values)] = 10000 - 150 * (len(values) - 1)
                        seq = (seq + 1) & 0xffff
                        deliver(PACKET.pack(1, len(values), seq, *(values + [0] * (8 - len(values)))), DEMO_LABELS)
                        deliver_state(STATE_PACKET.pack(1, 4, 150, 150))
                        started = now
                await asyncio.sleep(.05)
            return

        from bleak import BleakClient, BleakScanner
        status(f'Buscando {DEVICE}…')
        device = await BleakScanner.find_device_by_filter(
            lambda d, a: a.local_name == DEVICE or d.name == DEVICE
            or SERVICE in [u.lower() for u in a.service_uuids], timeout=12)
        if stop.is_set():
            return
        if device is None:
            raise RuntimeError(f'No se encuentra {DEVICE}. Comprueba que has cargado el nuevo sketch.')
        status('Conectando…')
        async with BleakClient(device, timeout=15) as client:
            if stop.is_set():
                return
            if any(client.services.get_characteristic(uuid) is None
                   for uuid in (LABELS, RESULT, STATE, CONTROL)):
                raise RuntimeError('Actualiza el sketch Arduino: falta el servicio de control START/STOP.')
            labels = decode_labels(await client.read_gatt_char(LABELS))
            events.put(('labels', labels))
            await client.start_notify(RESULT, lambda _, raw: deliver(raw, labels))
            await client.start_notify(STATE, lambda _, raw: deliver_state(raw))
            # Una nueva conexion siempre comienza detenida.
            await asyncio.wait_for(client.write_gatt_char(CONTROL, b'\x00', response=True), 5)
            events.put(('connected', True))
            deliver_state(await client.read_gatt_char(STATE))
            status('Conectado · Pulsa Iniciar para comenzar')
            try:
                while client.is_connected and not stop.is_set():
                    try:
                        command = commands.get_nowait()
                    except queue.Empty:
                        await asyncio.sleep(.05)
                        continue
                    await asyncio.wait_for(client.write_gatt_char(CONTROL, bytes([command]), response=True), 5)
                # No se presupone que una escritura GATT sea confirmacion de fase.
            finally:
                if client.is_connected:
                    try:
                        await asyncio.wait_for(client.write_gatt_char(CONTROL, b'\x00', response=True), 1)
                    except Exception:
                        pass  # La desconexion tambien detiene el Arduino.
                    for uuid in (STATE, RESULT):
                        try:
                            await asyncio.wait_for(client.stop_notify(uuid), 1)
                        except Exception:
                            pass
            if not stop.is_set():
                status('Conexión BLE perdida. Puedes reconectar.')

    try:
        asyncio.run(run())
    except Exception as exc:
        status(f'Error: {exc or type(exc).__name__}')
    finally:
        events.put(('connected', False))
        if stop.is_set():
            status('Desconectado')
        events.put(('finished', None))


class App:
    def __init__(self, root, demo=False):
        self.root, self.demo = root, demo
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.commands = queue.Queue()
        self.phase = None
        self.pending_command = None
        self.pending_since = None
        self.thread = None
        self.connected = False
        self.labels = []
        self.bars = {}
        self.records = []
        self.last = None
        self.prev_seq = None
        self.missed = 0
        self.session = 0
        self.closing = False
        self.phase_time = None
        self.phase_supported = False
        root.title('GymIMU | Reconocimiento de ejercicios' + (' [SIMULACIÓN]' if demo else ''))
        root.geometry('860x850')
        root.minsize(630, 640)
        style = ttk.Style(root)
        if 'clam' in style.theme_names():
            style.theme_use('clam')
        style.configure('TFrame', background='#f3f5f8')
        style.configure('TLabel', background='#f3f5f8', foreground='#243347', font=('Segoe UI', 10))
        style.configure('Title.TLabel', font=('Segoe UI', 22, 'bold'))
        style.configure('Sub.TLabel', foreground='#50637b')
        style.configure('Winner.TLabel', font=('Segoe UI', 24, 'bold'), foreground='#126454')
        style.configure('Gym.Horizontal.TProgressbar', background='#759bb7', troughcolor='#e0e6ed', thickness=13)
        style.configure('Win.Horizontal.TProgressbar', background='#16967d', troughcolor='#e0e6ed', thickness=13)
        outer = ttk.Frame(root, padding=20)
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text='GymIMU', style='Title.TLabel').pack(anchor='w')
        ttk.Label(outer, text='Clasificación de ejercicios · Inferencia local y Bluetooth LE', style='Sub.TLabel').pack(anchor='w', pady=(0, 10))
        controls = ttk.Frame(outer)
        controls.pack(fill='x', pady=(0, 6))
        self.connect_btn = ttk.Button(controls, text='Conectar', command=self.connect)
        self.connect_btn.pack(side='left')
        self.disconnect_btn = ttk.Button(controls, text='Desconectar', command=self.disconnect, state='disabled')
        self.disconnect_btn.pack(side='left', padx=8)
        self.save_btn = ttk.Button(controls, text='Guardar resultados CSV', command=self.save, state='disabled')
        self.save_btn.pack(side='right')
        acquisition = ttk.Frame(outer)
        acquisition.pack(fill='x', pady=(0, 6))
        self.start_btn = ttk.Button(acquisition, text='Iniciar captura', command=lambda: self.command(1), state='disabled')
        self.start_btn.pack(side='left', padx=(0, 8))
        self.halt_btn = ttk.Button(acquisition, text='Parar captura', command=lambda: self.command(0), state='disabled')
        self.halt_btn.pack(side='left')
        self.status = tk.StringVar(value='Sin conexión')
        ttk.Label(outer, textvariable=self.status, wraplength=780).pack(anchor='w', fill='x')
        phase_box = ttk.LabelFrame(outer, text='Estado del Arduino', padding=10)
        phase_box.pack(fill='x', pady=(8, 0))
        self.phase_text = tk.StringVar(value='Sin conexión')
        self.phase_detail = tk.StringVar(value='Esperando conexión BLE')
        self.phase_label = tk.Label(phase_box, textvariable=self.phase_text,
                                    font=('Segoe UI', 17, 'bold'), fg='#50637b', bg='#f3f5f8')
        self.phase_label.pack(fill='x')
        self.phase_bar = ttk.Progressbar(phase_box, maximum=100, style='Win.Horizontal.TProgressbar')
        self.phase_bar.pack(fill='x', pady=5)
        ttk.Label(phase_box, textvariable=self.phase_detail).pack(anchor='center')
        self.winner = tk.StringVar(value='—')
        self.confidence = tk.StringVar(value='Esperando datos')
        result_box = ttk.LabelFrame(outer, text='Último estado detectado', padding=12)
        result_box.pack(fill='x', pady=10)
        ttk.Label(result_box, textvariable=self.winner, style='Winner.TLabel').pack(anchor='center')
        ttk.Label(result_box, textvariable=self.confidence).pack(anchor='center')
        self.bar_box = ttk.LabelFrame(outer, text='Probabilidades del modelo', padding=10)
        self.bar_box.pack(fill='x', pady=(0, 10))
        self.bar_box.columnconfigure(1, weight=1)
        self.info = tk.StringVar(value='Aún no se han recibido predicciones.')
        ttk.Label(outer, textvariable=self.info, style='Sub.TLabel', wraplength=780).pack(anchor='w')
        hist = ttk.LabelFrame(outer, text='Historial de predicciones', padding=6)
        hist.pack(fill='both', expand=True, pady=(8, 0))
        self.tree = ttk.Treeview(hist, columns=('time', 'exercise', 'confidence', 'seq'), show='headings', height=6)
        for name, title, width in [('time', 'Hora', 100), ('exercise', 'Ejercicio', 210), ('confidence', 'Confianza', 100), ('seq', 'Secuencia', 80)]:
            self.tree.heading(name, text=title)
            self.tree.column(name, width=width, anchor='center')
        scroll = ttk.Scrollbar(hist, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.tree.pack(fill='both', expand=True)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(100, self.tick)
        if demo:
            root.after(150, self.connect)

    def connect(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop.clear()
        self.commands = queue.Queue()
        self.phase = None
        self.pending_command = None
        self.pending_since = None
        self.update_controls()
        self.prev_seq = None
        self.last = None
        self.phase_time = None
        self.phase_supported = False
        self.reset_phase('Conectando…', 'Esperando estado del Arduino')
        self.missed = 0
        self.session += 1
        self.winner.set('—')
        self.confidence.set('Esperando datos')
        self.info.set('Esperando la primera predicción de esta conexión.')
        self.connect_btn.configure(state='disabled')
        self.disconnect_btn.configure(state='normal')
        self.thread = threading.Thread(target=worker, args=(self.events, self.stop, self.commands, self.demo), daemon=True)
        self.thread.start()

    def disconnect(self):
        self.stop.set()
        self.disconnect_btn.configure(state='disabled')
        self.status.set('Desconectando…')
        self.update_controls()

    def update_controls(self):
        available = self.connected and not self.stop.is_set() and self.phase is not None
        idle = self.phase == 0
        self.start_btn.configure(state='normal' if available and idle and self.pending_command is None else 'disabled')
        self.halt_btn.configure(state='normal' if available and not idle and self.pending_command is None else 'disabled')

    def command(self, value):
        if not self.connected or self.stop.is_set():
            return
        self.pending_command = value
        self.pending_since = time.monotonic()
        self.commands.put(value)
        self.status.set('Enviando inicio…' if value else 'Enviando parada…')
        self.update_controls()

    def reset_phase(self, title, detail):
        self.phase_text.set(title)
        self.phase_detail.set(detail)
        self.phase_label.configure(fg='#50637b')
        self.phase_bar.configure(value=0)

    def show_phase(self, state):
        phase, done, total = state
        self.phase = phase
        if ((self.pending_command == 1 and phase != 0) or
                (self.pending_command == 0 and phase == 0)):
            self.pending_command = None
            self.pending_since = None
        if self.pending_command is None and self.connected:
            prefix = 'SIMULACIÓN · ' if self.demo else 'Conectado · '
            self.status.set(prefix + ('Captura detenida' if phase == 0 else 'Captura activa'))
        self.update_controls()
        self.phase_supported = True
        self.phase_time = time.monotonic()
        color = '#50637b'
        progress = 100 * done / total if total else 0
        if phase == 1:
            remaining = max(0, total - done) / 1000
            title, detail = 'PREPÁRATE', f'Empieza en {remaining:.1f} s'
            color = '#ad7100'
        elif phase == 2:
            title, detail = 'MUESTREANDO · HAZ EL EJERCICIO', f'{done} / {total} muestras por eje · {progress:.0f} %'
            color = '#08794f'
        elif phase == 3:
            title, detail = 'PROCESANDO', 'El Arduino está ejecutando el clasificador.'
            color = '#2756a6'
        elif phase == 4:
            title, detail = 'CAPTURA TERMINADA', 'Resultado de la ventana enviado por BLE.'
            color = '#08794f'
        elif phase == 5:
            title, detail = 'ERROR DE CAPTURA O INFERENCIA', 'Ventana descartada. El Arduino volverá a intentarlo.'
            color = '#b42318'
        else:
            title, detail = 'CAPTURA DETENIDA', 'Pulsa Iniciar captura para empezar.'
        self.phase_text.set(title)
        self.phase_detail.set(detail)
        self.phase_label.configure(fg=color)
        self.phase_bar.configure(value=progress)

    def setup_labels(self, labels):
        for widget in self.bar_box.winfo_children():
            widget.destroy()
        self.labels = labels
        self.bars = {}
        for row, name in enumerate(labels):
            ttk.Label(self.bar_box, text=display_label(name)).grid(row=row, column=0, sticky='w', padx=(0, 12), pady=3)
            bar = ttk.Progressbar(self.bar_box, maximum=100, style='Gym.Horizontal.TProgressbar')
            bar.grid(row=row, column=1, sticky='ew', pady=3)
            value = ttk.Label(self.bar_box, text='—', width=9, anchor='e')
            value.grid(row=row, column=2, padx=(10, 0), pady=3)
            self.bars[name] = (bar, value)

    def show(self, record):
        timestamp, seq, probs = record
        if self.prev_seq is not None:
            diff = (seq - self.prev_seq) & 0xffff
            if diff == 0:
                return
            if diff < 0x8000:
                self.missed += diff - 1
        self.prev_seq = seq
        self.last = time.monotonic()
        best = max(probs, key=probs.get)
        conf = probs[best]
        self.winner.set(display_label(best))
        self.confidence.set(f'Confianza: {conf:.2f} %')
        for name, probability in probs.items():
            bar, value = self.bars[name]
            bar.configure(value=probability, style='Win.Horizontal.TProgressbar' if name == best else 'Gym.Horizontal.TProgressbar')
            value.configure(text=f'{probability:.2f} %')
        self.records.append((timestamp, self.session, seq, best, conf, probs))
        self.tree.insert('', 0, values=(timestamp.strftime('%H:%M:%S'), display_label(best), f'{conf:.2f} %', seq))
        children = self.tree.get_children()
        if len(children) > 200:
            self.tree.delete(children[-1])
        self.info.set(f'Última recepción: {timestamp:%H:%M:%S} | Predicciones: {len(self.records)} | Saltos de secuencia: {self.missed}')
        self.save_btn.configure(state='normal')
        if self.pending_command is None:
            self.status.set('SIMULACIÓN · Datos de ejemplo' if self.demo else 'Conectado · Recibiendo resultados BLE')

    def tick(self):
        if self.closing:
            return
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == 'status':
                self.status.set(value)
            elif kind == 'labels':
                self.setup_labels(value)
            elif kind == 'connected':
                self.connected = value
                if not value:
                    self.confidence.set('Sin conexión · último resultado no actualizado')
                    self.reset_phase('Sin conexión', 'Estado no actualizado')
                    self.phase_time = None
                    self.phase_supported = False
                    self.phase = None
                    self.pending_command = None
                    self.pending_since = None
                self.update_controls()
            elif kind == 'phase':
                self.show_phase(value)
            elif kind == 'legacy':
                self.reset_phase('Firmware anterior', 'Actualiza también el programa de Arduino para ver el muestreo.')
            elif kind == 'result':
                self.show(value)
            elif kind == 'warning':
                self.status.set('Aviso BLE: ' + value)
            elif kind == 'finished':
                self.connect_btn.configure(state='normal')
                self.disconnect_btn.configure(state='disabled')
        if self.connected and self.phase == 0 and self.last is not None:
            self.confidence.set('Captura detenida · último resultado conservado')
        elif self.connected and self.last is not None and time.monotonic() - self.last > 12:
            self.confidence.set('Sin nuevas predicciones · resultado anterior')
        if self.connected and self.pending_since is not None and time.monotonic() - self.pending_since > 8:
            self.disconnect()  # No afirmar que se ha parado sin confirmacion.
            self.reset_phase('Sin confirmación', 'Desconectando por seguridad; vuelve a conectar.')
            self.pending_since = None
        if self.connected and self.phase_supported and self.phase_time is not None and time.monotonic() - self.phase_time > 10:
            self.reset_phase('Estado sin actualizar', 'No se han recibido nuevos estados del Arduino.')
            self.disconnect()
        self.root.after(100, self.tick)

    def save(self):
        path = filedialog.asksaveasfilename(defaultextension='.csv', filetypes=[('CSV', '*.csv')], initialfile='GymIMU_resultados.csv')
        if not path:
            return
        labels = list(dict.fromkeys(k for *_, p in self.records for k in p))
        try:
            with open(path, 'w', newline='', encoding='utf-8-sig') as file:
                w = csv.writer(file)
                w.writerow(['timestamp_pc', 'origen', 'conexion', 'secuencia', 'ejercicio', 'confianza_pct'] + [f'{label}_pct' for label in labels])
                for ts, session, seq, best, conf, probs in self.records:
                    w.writerow([ts.isoformat(timespec='milliseconds'), 'simulacion' if self.demo else 'BLE', session, seq, best, f'{conf:.2f}'] + [f'{probs[k]:.2f}' if k in probs else '' for k in labels])
            messagebox.showinfo('GymIMU', f'Resultados guardados: {len(self.records)}')
        except OSError as exc:
            messagebox.showerror('GymIMU', str(exc))

    def close(self):
        self.closing = True
        self.stop.set()
        # Dar tiempo al hilo para cerrar BLE, sin bloquear la GUI.
        deadline = time.monotonic() + 2
        def finish():
            if self.thread and self.thread.is_alive() and time.monotonic() < deadline:
                self.root.after(50, finish)
            else:
                self.root.destroy()
        finish()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demo', action='store_true', help='Prueba de interfaz sin Arduino (datos simulados)')
    args = parser.parse_args()
    root = tk.Tk()
    App(root, args.demo)
    root.mainloop()


if __name__ == '__main__':
    main()
