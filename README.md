# GymIMU · Extracción de datos

Esta rama contiene el firmware de adquisición y la aplicación de captura. Su objetivo es registrar el movimiento de la muñeca en un CSV para el [análisis posterior](https://github.com/820891-ux/Proyecto-Sensores-Inteligentes/tree/02_Analisis). En esta fase no se clasifica el ejercicio.

## Diagrama de funcionamiento

```mermaid
flowchart LR
    A["IMU: acelerómetro y giroscopio"] --> B["Arduino Nano 33 BLE Sense: muestreo"]
    B --> C["Bluetooth LE: envío de muestras"]
    C --> D["Python: recepción y gráficas en directo"]
    D --> E["CSV: captura de duración configurable"]
```

El Arduino lee los seis ejes de la IMU a **50 Hz nominales** y envía cada muestra con su marca de tiempo y un contador. Python muestra las señales en directo y guarda solo la ventana seleccionada. El contador permite detectar saltos en la secuencia recibida.

## Cómo hacer una captura

1. **Arduino.** Abre [GymIMU_captura.ino](./Arduino/GymIMU_captura/GymIMU_captura.ino) en Arduino IDE. Selecciona **Arduino Nano 33 BLE Sense (Rev1)** e instala las bibliotecas `ArduinoBLE` y `Arduino_LSM9DS1`. Carga el sketch en la placa.
2. **Ordenador.** Con Bluetooth activado, ejecuta desde la raíz de la rama:

   ```bash
   python -m pip install -r Python/requirements.txt
   python Python/captura_imu_ventanas_v3.py
   ```

3. **Grabación.** Espera a que se reciban muestras de `GymIMU`. Escribe un nombre y una duración, pulsa **Iniciar captura** y empieza el ejercicio cuando termine la cuenta atrás de tres segundos. El CSV se guarda en `Documents/capturas_IMU` dentro de tu carpeta de usuario.

Para comprobar la interfaz sin la placa, ejecuta `python Python/captura_imu_ventanas_v3.py --demo`. Los CSV de esta prueba llevan el prefijo `SIMULACION_` y no son medidas reales.

## Formato del CSV

| Columnas | Contenido |
| --- | --- |
| `timestamp` | Tiempo desde la primera muestra de la captura, en ms |
| `sample` | Contador de muestra del Arduino |
| `accX`, `accY`, `accZ` | Aceleración en g |
| `gyrX`, `gyrY`, `gyrZ` | Velocidad angular en °/s |

Las capturas reales del proyecto se documentan en la [rama de análisis](https://github.com/820891-ux/Proyecto-Sensores-Inteligentes/tree/02_Analisis).
