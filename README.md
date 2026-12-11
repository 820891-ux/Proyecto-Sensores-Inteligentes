# GymIMU · Análisis de datos

El objetivo de esta parte es reconocer cuatro ejercicios y distinguirlos del reposo a partir del acelerómetro y el giroscopio de la muñeca. El análisis y el entrenamiento se hicieron en Edge Impulse.

## Datos y preparación

El conjunto de datos de Carlos Gil contiene **50 archivos CSV**, disponibles en [`datos_raw/`](./datos_raw/), con 10 archivos por clase: curl martillo, elevación lateral, extensión de tríceps, press de hombro y reposo. Cada archivo contiene el tiempo en milisegundos, tres ejes de aceleración y tres de velocidad angular. La [nota del conjunto de datos](./datos_raw/README.md) explica las diferencias del eje temporal entre archivos.

El [listado de prueba](./resultados/grabaciones_de_prueba.png) contiene **10 grabaciones**, dos por clase, seleccionadas entre los archivos 1 a 5. Los archivos 6 a 10 se reservan para entrenamiento. Para garantizar una evaluación independiente, los archivos que comparten una captura de origen deben mantenerse en el mismo conjunto.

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
