# GymIMU · Análisis de datos

El objetivo de esta parte es reconocer cuatro ejercicios y distinguirlos del reposo a partir del acelerómetro y el giroscopio de la muñeca. El análisis y el entrenamiento se hicieron en Edge Impulse.

## Datos y preparación

En [`datos_raw/`](./datos_raw/) hay **50 archivos CSV**, repartidos en cinco clases con 10 archivos por clase: curl martillo, elevación lateral, extensión de tríceps, press de hombro y reposo.

Cada CSV incluye el tiempo en milisegundos y los tres ejes del acelerómetro y del giroscopio. Para el análisis en Edge Impulse se configuró una frecuencia de 50 Hz. Las señales se analizaron en ventanas de 3 segundos, con un avance de 0,5 segundos entre ventanas consecutivas.

### Entrenamiento y prueba

La [captura del conjunto de datos en Edge Impulse](./resultados/grabaciones_de_prueba.png) muestra **48 grabaciones en Training y 10 en Test**. El listado de Test permite verificar el reparto por clase:

| Clase | CSV en el repositorio | Grabaciones en Test |
| --- | ---: | ---: |
| Curl martillo | 10 | 2 |
| Elevación lateral | 10 | 2 |
| Extensión de tríceps | 10 | 2 |
| Press de hombro | 10 | 2 |
| Reposo | 10 | 2 |
| **Total** | **50** | **10** |

Los recuentos de GitHub y Edge Impulse corresponden a listas distintas. La exportación disponible tiene ocho archivos de entrenamiento por cada una de las cinco clases finales y ocho de una sexta clase usada en una versión anterior. La captura final confirma el total de 48 en Training, pero no muestra su desglose. Tampoco se ha podido confirmar que Training y Test no compartan capturas de origen.

[Proyecto `reconocimiento_gimnasio` en Edge Impulse Studio](https://studio.edgeimpulse.com/studio/1177634) (requiere iniciar sesión y tener acceso al proyecto).

## Métodos probados

| Procesamiento | Qué recibe la red | Qué se observó |
| --- | --- | --- |
| **Spectral Analysis + Flatten** | 456 características por ventana obtenidas a partir de los seis ejes. | La versión inicial confundía los dos tipos de curl. Se mantuvo este procesamiento y se sustituyó el curl de bíceps por press de hombro en las clases finales. |
| **Raw Data** | 900 valores temporales por ventana: 150 muestras × 6 ejes. | En el ensayo con Arduino, el modelo tendía a predecir curl de bíceps para movimientos distintos. No se usó en la implementación final. |

Se eligió **Spectral Analysis + Flatten** para la implementación final. Las dos versiones no se evaluaron con las mismas clases, así que los resultados no permiten atribuir la diferencia de rendimiento solo al procesamiento.

### Configuración final

- **Entrada:** seis ejes a 50 Hz, ventanas de 3.000 ms y avance de 500 ms.
- **Características:** análisis espectral y características estadísticas con Flatten. Ambos bloques usan los seis ejes.
- **Red:** 456 entradas, dos capas densas de 20 y 10 neuronas y cinco salidas.
- **Entrenamiento:** 50 ciclos, tasa de aprendizaje de 0,0005. Los resultados de abajo corresponden al modelo cuantizado a 8 bits.

[Configuración del impulso](./resultados/configuracion_impulso.png) · [Configuración del clasificador](./resultados/configuracion_clasificador.png)

## Resultados

| Evaluación | Exactitud | Observación |
| --- | ---: | --- |
| [Validación](./resultados/validacion_modelo_int8.png) | **99,6 %** | La matriz muestra un 1,8 % de casos de curl martillo clasificados como press de hombro. |
| [Model testing](./resultados/matriz_confusion_modelo_final.png) | **100 %** | La matriz no muestra confusiones entre las cinco clases en el conjunto evaluado. |

![Matriz de confusión del modelo int8 en Model testing](./resultados/matriz_confusion_modelo_final.png)

## Conclusiones

El modelo final distinguió los cuatro ejercicios y el reposo sin confusiones en el conjunto de prueba mostrado. El **100 %** describe esta prueba, con dos grabaciones por clase; las ventanas solapadas de una misma grabación no son ensayos independientes. Para comprobar si el resultado se mantiene, conviene probar con nuevas sesiones y usuarios, y verificar la independencia entre las grabaciones de entrenamiento y prueba.
