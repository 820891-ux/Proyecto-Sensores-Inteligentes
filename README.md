# GymIMU — Reconocimiento de ejercicios mediante sensores inerciales

Proyecto de la asignatura de Redes de Sensores y Sistemas Embebidos de la Universidad de Zaragoza.

## 1. Introducción

GymIMU es un sistema de monitorización de ejercicios de musculación basado en sensores inerciales y técnicas de aprendizaje automático. El proyecto busca identificar automáticamente el ejercicio que está realizando el usuario a partir del movimiento de su muñeca, sin necesidad de utilizar cámaras ni introducir manualmente el tipo de actividad.

Para ello se emplea una placa Arduino Nano 33 BLE Sense, que permite adquirir simultáneamente las señales del acelerómetro y del giroscopio. Los datos se transmiten mediante Bluetooth Low Energy (BLE) a un ordenador, donde se visualizan y almacenan para su posterior análisis. A partir de estas señales se desarrolla un modelo de clasificación mediante Edge Impulse, con el objetivo final de ejecutar la inferencia en el propio microcontrolador.

## 2. Objetivos del proyecto

El objetivo principal es desarrollar un sistema embebido capaz de reconocer cuatro ejercicios de musculación utilizando una única unidad de medida inercial (IMU):

| Ejercicio | Etiqueta del clasificador |
| --- | --- |
| Curl de bíceps | `curl_biceps` |
| Curl martillo | `curl_martillo` |
| Elevaciones laterales | `elevacion_lateral` |
| Extensión de tríceps por detrás de la cabeza | `extension_triceps` |

Como objetivos complementarios se plantea:

- Diseñar un sistema de adquisición inalámbrica y almacenamiento de señales inerciales.
- Construir una base de datos de los cuatro ejercicios y analizar las características que permiten diferenciarlos.
- Entrenar y evaluar un clasificador compatible con los recursos de un microcontrolador.
- Integrar la adquisición, el procesamiento, la clasificación y la transmisión de resultados en el dispositivo final.
- Proponer un diseño hardware compacto y alimentado mediante batería, eliminando los componentes de la placa de desarrollo que no sean necesarios.

Como ampliación, se contempla incorporar el conteo automático de repeticiones y la distinción entre repeticiones completas y parciales. Estas funciones quedan fuera del alcance del clasificador inicial de cuatro ejercicios.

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
| Clasificador inicial | Red neuronal densa de 20 y 10 neuronas ocultas, con cuatro salidas |
| Implementación final prevista | Inferencia local en Arduino y transmisión inalámbrica de resultados |
| Alimentación final prevista | Batería de ion-litio recargable |

Los parámetros del clasificador corresponden a la configuración experimental y podrán modificarse durante su optimización. La frecuencia de 50 Hz es nominal; durante la adquisición inalámbrica se han observado pérdidas de muestras que deben tenerse en cuenta en el procesamiento de los datos.

## 4. Funcionamiento general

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
    I --> J[Inferencia local en Arduino - prevista]
    B --> J
    J --> K[Envío del ejercicio identificado - previsto]
```

Durante la fase de desarrollo, las señales se registran en el ordenador para construir la base de datos y estudiar el comportamiento de los distintos ejercicios. El modelo analiza ventanas temporales y extrae características espectrales y estadísticas de los seis canales. La red neuronal utiliza estas características para asignar el movimiento a una de las cuatro clases.

En la implementación final se pretende trasladar el procesamiento y la clasificación al dispositivo, de manera que no sea necesario enviar continuamente todas las muestras al ordenador para realizar la inferencia.

## 5. Estado del desarrollo

Se han realizado capturas de los cuatro ejercicios y se han probado configuraciones de clasificación basadas en análisis espectral y características estadísticas. También se han generado datos sintéticos derivados de capturas reales como técnica de aumento de datos; estos deben mantenerse identificados y utilizarse exclusivamente para entrenamiento, evitando que sus grabaciones de origen pertenezcan al conjunto de prueba.

En una evaluación preliminar del modelo cuantizado a 8 bits se obtuvo un 87,22 % de exactitud global en el conjunto de prueba, frente al 99,6 % de validación durante el entrenamiento. La principal dificultad observada es la similitud entre el curl de bíceps y el curl martillo. Por tanto, los resultados todavía no constituyen una validación definitiva del sistema y requieren comprobar la independencia de los datos y la generalización con nuevas capturas reales.

## 6. Organización del repositorio

```text
GymIMU/
├── README.md
├── 01_Extraccion/
├── 02_Analisis/
├── 03_Implementacion_Final/
├── 04_Hardware/
└── 05_Estado_de_la_Cuestion/
```

| Apartado | Contenido |
| --- | --- |
| Extracción | Firmware de adquisición, aplicación de captura y documentación del funcionamiento. |
| Análisis | Datos originales, datos aumentados diferenciados, algoritmos probados, gráficas, configuraciones de Edge Impulse y resultados. |
| Implementación final | Firmware que integra el muestreo, el procesamiento, la inferencia y la comunicación de resultados. |
| Hardware | Propuesta de diseño electrónico, comparativa de sensores inerciales y alternativas de alimentación mediante batería. |
| Estado de la cuestión | Manuscrito científico y documentación de la revisión bibliográfica. |

## 7. Estado de la cuestión

El desarrollo se complementa con una revisión del estado de la cuestión centrada en el reconocimiento de ejercicios físicos mediante sensores inerciales y técnicas de aprendizaje automático. Su finalidad es estudiar las alternativas existentes y fundamentar las decisiones de diseño adoptadas en GymIMU.

[Consultar el manuscrito del estado de la cuestión](./05_Estado_de_la_Cuestion/manuscrito.pdf) *(enlace previsto; pendiente de incorporar el manuscrito al repositorio).*
