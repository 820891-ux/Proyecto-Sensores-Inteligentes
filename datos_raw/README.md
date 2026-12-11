# Datos de GymIMU

Esta carpeta contiene el conjunto de datos de Carlos Gil, formado por 50 archivos CSV de `Datos.rar` y organizado en cinco clases: curl martillo, elevación lateral, extensión de tríceps, press de hombro y reposo.

- **Archivos 1 a 5 de cada clase:** señales procedentes de capturas. En press de hombro y reposo, el eje temporal es regular y coincide con el intervalo del exportado de Edge Impulse; no debe interpretarse como el registro de los tiempos reales de llegada.
- **Archivos 6 a 10 de cada clase:** datos aumentados a partir de capturas. Utilizarlos solo para entrenamiento. Si se emplea un derivado en entrenamiento, su captura de origen tampoco debe estar en el conjunto de prueba.

Cada CSV tiene una columna de tiempo en milisegundos (`timestamp` o `timestamp_ms`), tres ejes de aceleración y tres de velocidad angular. Los intervalos no son iguales en todos los archivos. No se han renombrado las columnas, remuestreado las señales ni modificado los CSV al subirlos.
