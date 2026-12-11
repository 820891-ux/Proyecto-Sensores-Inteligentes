# GymIMU · Implementación final

El Arduino Nano 33 BLE Sense Rev1 lee el acelerómetro y el giroscopio de la muñeca, ejecuta el modelo de Edge Impulse en la propia placa y envía el resultado al ordenador por Bluetooth Low Energy (BLE). La aplicación de Python muestra las probabilidades, el progreso de la captura y el historial, que se puede exportar a CSV. En esta fase no se envían las muestras crudas de la IMU.

El clasificador distingue **curl martillo, elevación lateral, extensión de tríceps, press de hombro y reposo**. Cada inferencia utiliza una ventana de 150 muestras por eje (3 segundos a 50 Hz nominales). El firmware espera 2 segundos antes de cada ventana y no solapa las ventanas; este ciclo en la placa es distinto del avance usado durante el análisis en Edge Impulse.


## Diagrama de funcionamiento

```mermaid
flowchart TD
    IMU["IMU en la muñeca<br/>Acelerómetro y giroscopio"]
    ADC["Arduino: muestreo a 50 Hz nominales<br/>Ventanas de 150 muestras por eje"]
    IA["Arduino: procesamiento e inferencia local<br/>Modelo de Edge Impulse"]
    BLE["BLE: envío de probabilidades<br/>y estado de captura"]
    PC["Python: muestra el ejercicio y el progreso<br/>Guarda el historial y lo exporta a CSV"]
    IMU --> ADC --> IA --> BLE --> PC
    PC -. "Iniciar o parar por BLE" .-> ADC
```

Al pulsar **Iniciar captura**, la placa espera 2 segundos, recoge una ventana de 3 segundos y la clasifica. El ordenador recibe el resultado y el estado de la captura, no las señales crudas. El ciclo se repite hasta pulsar **Parar captura**.

## Montaje en la muñeca

El Arduino va en un soporte colocado bajo la correa del guante, en la cara interna de la muñeca. Así, la IMU acompaña el movimiento de la muñeca durante el ejercicio.

<img src="./Arduino/montaje_muneca.png" alt="Arduino en un soporte bajo la correa del guante, junto a la muñeca" width="360">

## Archivos

- [Firmware Arduino](./Arduino/GymIMU_inferencia_BLE/GymIMU_inferencia_BLE.ino)
- [Aplicación de resultados en Python](./Python/GymIMU_resultados.py) y [dependencias](./Python/requirements.txt)
- [Capturas de la aplicación](./Capturas/README.md)
- [Análisis y resultados del modelo](https://github.com/820891-ux/Proyecto-Sensores-Inteligentes/blob/02_Analisis/README.md)

## 1. Preparar el Arduino

1. En Arduino IDE, instala el paquete de placas **Arduino Mbed OS Nano Boards** y las bibliotecas `Arduino_LSM9DS1` y `ArduinoBLE`.
2. En el [proyecto de Edge Impulse](https://studio.edgeimpulse.com/studio/1177634), abre **Deployment** y exporta el modelo de cinco clases como **Arduino library**. La exportación verificada se llama `ei-reconocimiento_gimnasio-arduino-1.0.6-impulse-#1.zip`. El ZIP se obtiene desde Edge Impulse y no se incluye aquí.
3. Abre `Arduino/GymIMU_inferencia_BLE/GymIMU_inferencia_BLE.ino`, selecciona **Arduino Nano 33 BLE** y carga el programa en la Rev1. El dispositivo debe anunciarse como `GymIMU-IA`. El monitor serie funciona a 115200 baudios.

## 2. Ejecutar la aplicación en Windows

Abre PowerShell en la carpeta descargada del repositorio:

```powershell
py -m pip install -r .\Python\requirements.txt
py .\Python\GymIMU_resultados.py
```

Activa Bluetooth, cierra el programa de adquisición si está abierto y pulsa **Conectar**. El Arduino espera hasta que pulses **Iniciar captura**. La pantalla muestra la pausa, el muestreo, el procesamiento y el resultado. **Parar captura** detiene el ciclo; el historial se conserva. La hora del CSV corresponde a la recepción del resultado en el ordenador.

Para probar la interfaz sin placa:

```powershell
py .\Python\GymIMU_resultados.py --demo
```

El modo demo muestra datos simulados, no predicciones del Arduino.

## Comunicación BLE

| Característica | Función |
| --- | --- |
| Resultado | Notifica la secuencia y las probabilidades de clasificación en un paquete de 20 bytes. |
| Etiquetas | Permite leer los nombres de las clases directamente del modelo instalado. |
| Estado | Notifica la fase de adquisición y su progreso. |
| Control | Recibe las órdenes de inicio (`0x01`) y parada (`0x00`). |

La prueba en placa debe comprobar que Python conecta con `GymIMU-IA`, que las cinco etiquetas se reciben en el orden del modelo y que se puede iniciar, parar y exportar una sesión.
