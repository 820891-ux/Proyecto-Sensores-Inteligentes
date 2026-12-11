# GymIMU — Reconocimiento de ejercicios mediante sensores inerciales

Proyecto de la asignatura de Redes de Sensores y Sistemas Embebidos de la Universidad de Zaragoza.

## 1. Introducción

GymIMU es un sistema de monitorización de ejercicios de musculación basado en sensores inerciales y técnicas de aprendizaje automático. El proyecto busca identificar automáticamente el ejercicio que está realizando el usuario a partir del movimiento de su muñeca, sin necesidad de utilizar cámaras ni introducir manualmente el tipo de actividad.

Para ello se emplea una placa Arduino Nano 33 BLE Sense, que permite adquirir simultáneamente las señales del acelerómetro y del giroscopio. Los datos se transmiten mediante Bluetooth Low Energy (BLE) a un ordenador, donde se visualizan y almacenan para su posterior análisis. A partir de estas señales se desarrolla un modelo de clasificación mediante Edge Impulse, con el objetivo final de ejecutar la inferencia en el propio microcontrolador.

## 2. Objetivos del proyecto

El objetivo principal es desarrollar un sistema embebido capaz de reconocer cuatro ejercicios de musculación y distinguirlos del reposo utilizando una única unidad de medida inercial (IMU):

| Ejercicio | Etiqueta del clasificador |
| --- | --- |
| Press de hombro | `press_hombro` |
| Curl martillo | `curl_martillo` |
| Elevaciones laterales | `elevacion_lateral` |
| Extensión de tríceps por detrás de la cabeza | `extension_triceps` |
| Reposo | `reposo` |

Como objetivos complementarios se plantea:

- Diseñar un sistema de adquisición inalámbrica y almacenamiento de señales inerciales.
- Construir una base de datos de los cuatro ejercicios y analizar las características que permiten diferenciarlos.
- Entrenar y evaluar un clasificador compatible con los recursos de un microcontrolador.
- Integrar la adquisición, el procesamiento, la clasificación y la transmisión de resultados en el dispositivo final.
- Proponer un diseño hardware compacto y alimentado mediante batería, eliminando los componentes de la placa de desarrollo que no sean necesarios.

Como ampliación, se contempla incorporar el conteo automático de repeticiones y la distinción entre repeticiones completas y parciales. Estas funciones quedan fuera del alcance del clasificador actual.

## 3. Especificaciones técnicas

| Parámetro | Especificación |
| --- | --- |
| Plataforma de desarrollo | Arduino Nano 33 BLE Sense |
| Sensor | IMU de seis ejes: acelerómetro y giroscopio triaxiales |
| Ubicación | Muñeca, con fijación solidaria al movimiento de la mano |
| Frecuencia de muestreo nominal | 50 Hz |
| Variables adquiridas | `accX`, `accY`, `accZ`, `gyrX`, `gyrY`, `gyrZ` |
| Unidades | Aceleración en g y velocidad angular en °/s |
| Comunicación inalámbrica | Bluetooth Low Energy (BLE) |
| Aplicación de adquisición | GymIMU v3 (Python, PC) |
| Formato de almacenamiento | CSV con marca temporal y seis canales inerciales |
| Duración habitual de captura | 20 segundos |
| Plataforma de aprendizaje automático | Edge Impulse |
| Ventana de análisis inicial | 3000 ms |
| Avance de ventana inicial | 500 ms |
| Extracción de características | Spectral Analysis (FFT de 128 puntos) y Flatten |
| Clasificador | Red neuronal densa con dos capas ocultas de 20 y 10 neuronas y cinco salidas |
| Implementación final | Inferencia local en Arduino y transmisión inalámbrica de resultados |
| Alimentación propuesta para una versión portátil | Batería de ion-litio recargable |

La tabla recoge tanto la configuración experimental como las especificaciones de diseño de la implementación final. Los parámetros del clasificador corresponden a la configuración experimental y podrán modificarse durante su optimización. La frecuencia de 50 Hz es nominal; durante la adquisición inalámbrica se han observado pérdidas de muestras que deben tenerse en cuenta en el procesamiento de los datos.

## 4. Funcionamiento general del sistema

```mermaid
flowchart TD
    A[Movimiento del usuario] --> B[IMU en la muñeca]
    B --> C[Arduino Nano 33 BLE Sense]
    C --> D[Transmisión BLE de señales]
    D --> E[Aplicación GymIMU v3]
    E --> F[Capturas CSV]
    F --> G[Procesamiento y extracción de características]
    G --> H[Entrenamiento y evaluación en Edge Impulse]
    H --> I[Modelo para sistema embebido]
    I --> J[Inferencia local en Arduino]
    B --> J
    J --> K[Envío del ejercicio identificado]
```

Durante la fase de desarrollo, las señales se registran en el ordenador para construir la base de datos y estudiar el comportamiento de los distintos ejercicios. El modelo analiza ventanas temporales y extrae características espectrales y estadísticas de los seis canales. La red neuronal utiliza estas características para asignar el movimiento a uno de los cuatro ejercicios o al reposo.

El diseño de la implementación final integra el procesamiento y la clasificación en el dispositivo, de manera que no sea necesario enviar continuamente todas las muestras al ordenador para realizar la inferencia.

## 5. Estado del desarrollo

Se han realizado capturas de los cuatro ejercicios y se han probado configuraciones de clasificación basadas en análisis espectral y características estadísticas. La metodología de preparación de los datos y la procedencia de las muestras se documentan en el apartado de análisis.

Para evaluar la configuración actual, se debe comprobar el rendimiento del clasificador en un conjunto de prueba independiente y verificar que generaliza a nuevas capturas reales.

## 6. Organización del repositorio

El proyecto se entrega en cuatro ramas de Git:

| Rama | Contenido |
| --- | --- |
| [Introducción](https://github.com/820891-ux/Proyecto-Sensores-Inteligentes/tree/00_Introduccion) | Especificación del proyecto y referencia al manuscrito. |
| [Extracción](https://github.com/820891-ux/Proyecto-Sensores-Inteligentes/tree/01_Extraccion) | Código, diagrama y explicación de la captura de datos. |
| [Análisis](https://github.com/820891-ux/Proyecto-Sensores-Inteligentes/tree/02_Analisis) | Datos, métodos probados, gráficas y resultados del modelo. |
| [Implementación final](https://github.com/820891-ux/Proyecto-Sensores-Inteligentes/tree/03_Implementacion_Final) | Firmware de inferencia, aplicación Python, diagrama y foto del montaje. |

## 7. Estado de la cuestión

El desarrollo se complementa con una revisión del estado de la cuestión centrada en el reconocimiento de ejercicios físicos mediante sensores inerciales y técnicas de aprendizaje automático. Su finalidad es estudiar las alternativas existentes y fundamentar las decisiones de diseño adoptadas en GymIMU.

El manuscrito está pendiente de incorporarse. Una vez subido, se enlazará desde este README.
