/* Edge Impulse ingestion SDK
 * Copyright (c) 2022 EdgeImpulse Inc.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 *
 */

#include <reconocimiento_gimnasio_inferencing.h>
#include <Arduino_LSM9DS1.h>
#include <ArduinoBLE.h>
#include <math.h>
#include <string.h>

// GymIMU: inferencia local con acelerometro y giroscopio.
static const bool debug_nn = false;
static const uint32_t periodo_us =
    (uint32_t)(EI_CLASSIFIER_INTERVAL_MS * 1000.0f);
static const size_t canales = EI_CLASSIFIER_RAW_SAMPLES_PER_FRAME;
static float buffer[EI_CLASSIFIER_DSP_INPUT_FRAME_SIZE];
static bool listo = false;

// Ajustar a 0 para eliminar la pausa entre ventanas (sin solapamiento).
static const uint32_t PAUSA_MS = 2000;
static const char *DEVICE_NAME = "GymIMU-IA";
static const size_t MAX_CLASES = 8;
static_assert(EI_CLASSIFIER_LABEL_COUNT > 0 &&
              EI_CLASSIFIER_LABEL_COUNT <= MAX_CLASES,
              "El protocolo BLE admite de 1 a 8 clases");

// Servicio distinto al de captura de señales crudas GymIMU.
BLEService resultadosService("19b20000-e8f2-537e-4f6c-d104768a1214");
BLECharacteristic resultadosChar(
    "19b20001-e8f2-537e-4f6c-d104768a1214", BLERead | BLENotify, 20, true);
BLECharacteristic etiquetasChar(
    "19b20002-e8f2-537e-4f6c-d104768a1214", BLERead, 256);

// Estado de adquisicion independiente de las predicciones.
BLECharacteristic estadoChar(
    "19b20003-e8f2-537e-4f6c-d104768a1214", BLERead | BLENotify, 10, true);
// Control remoto: 0 = STOP, 1 = START.
BLEByteCharacteristic controlChar(
    "19b20004-e8f2-537e-4f6c-d104768a1214", BLEWrite);
enum Fase : uint8_t {
    EN_ESPERA = 0, PAUSA = 1, MUESTREANDO = 2,
    PROCESANDO = 3, TERMINADO = 4, ERROR_CAPTURA = 5
};
static bool ble_listo = false;
static uint16_t secuencia = 0;
static uint32_t ultimo_poll = 0;
static bool conectado = false;
static bool activo = false;
static bool cancelar_ventana = false;
static bool estado_pendiente = true;
static uint32_t ultimo_reposo = 0;

// Los callbacks se atienden en BLE.poll(). No enviar notificaciones desde ellos.
void al_conectar(BLEDevice central) {
    (void)central;
    conectado = true;
    activo = false;
    cancelar_ventana = true;
    estado_pendiente = true;
}
void al_desconectar(BLEDevice central) {
    (void)central;
    conectado = false;
    activo = false;
    cancelar_ventana = true;
    estado_pendiente = true;
}
void al_control(BLEDevice central, BLECharacteristic caracteristica) {
    (void)central;
    if (!conectado || caracteristica.valueLength() != 1) return;
    uint8_t comando = controlChar.value();
    if (comando == 0) {
        activo = false;
        cancelar_ventana = true;
        estado_pendiente = true;
    } else if (comando == 1) {
        activo = true;
    }
}

bool en_marcha() {
    return conectado && activo && !cancelar_ventana;
}

// Atender BLE durante las esperas, sin imprimir en cada muestra.
void atender_BLE() {
    if (!ble_listo) return;
    uint32_t ahora = micros();
    if ((uint32_t)(ahora - ultimo_poll) >= 1000) {
        ultimo_poll = ahora;
        BLE.poll();
    }
}

// Protocolo <BBII: version, fase, avance, total (little endian).
// En PAUSA los valores son ms; en MUESTREANDO son muestras por eje.
void enviar_estado(Fase fase, uint32_t avance, uint32_t total) {
    if (!ble_listo) return;
    uint8_t p[10] = {1, (uint8_t)fase};
    for (uint8_t i = 0; i < 4; i++) {
        p[2+i] = (uint8_t)(avance >> (8*i));
        p[6+i] = (uint8_t)(total >> (8*i));
    }
    // Actualiza el valor GATT incluso sin suscriptor, para lectura al conectar.
    estadoChar.writeValue(p, sizeof(p));
}

void esperar_error() {
    uint32_t t = millis();
    while ((uint32_t)(millis() - t) < 800) {
        atender_BLE();
        if (!en_marcha()) return;
        delay(1);
    }
}

bool esperar_BLE(uint32_t ms) {
    enviar_estado(PAUSA, 0, ms);
    uint32_t inicio = millis();
    uint32_t ultimo = inicio;
    while ((uint32_t)(millis() - inicio) < ms) {
        atender_BLE();
        if (!en_marcha()) return false;
        uint32_t ahora = millis();
        if ((uint32_t)(ahora - ultimo) >= 200) {
            ultimo = ahora;
            uint32_t avance = ahora - inicio;
            enviar_estado(PAUSA, avance > ms ? ms : avance, ms);
        }
        delay(1);
    }
    return en_marcha();
}

bool iniciar_BLE() {
    // Nombres de clase, uno por linea, en el orden de la biblioteca.
    char etiquetas[256];
    size_t usados = 0;
    for (size_t i = 0; i < EI_CLASSIFIER_LABEL_COUNT; i++) {
        const char *label = ei_classifier_inferencing_categories[i];
        size_t n = strlen(label);
        if (n == 0 || strchr(label, '\n') || usados + n + 1 >= sizeof(etiquetas))
            return false;
        memcpy(etiquetas + usados, label, n);
        usados += n;
        etiquetas[usados++] = '\n';
    }
    if (!BLE.begin()) return false;
    BLE.setLocalName(DEVICE_NAME);
    BLE.setAdvertisedService(resultadosService);
    resultadosService.addCharacteristic(resultadosChar);
    resultadosService.addCharacteristic(etiquetasChar);
    resultadosService.addCharacteristic(estadoChar);
    resultadosService.addCharacteristic(controlChar);
    BLE.addService(resultadosService);
    BLE.setEventHandler(BLEConnected, al_conectar);
    BLE.setEventHandler(BLEDisconnected, al_desconectar);
    controlChar.setEventHandler(BLEWritten, al_control);
    controlChar.writeValue((uint8_t)0);

    uint8_t inicial[20] = {0};
    resultadosChar.writeValue(inicial, sizeof(inicial));
    uint8_t estadoInicial[10] = {1, EN_ESPERA};
    estadoChar.writeValue(estadoInicial, sizeof(estadoInicial));
    etiquetasChar.writeValue((const uint8_t *)etiquetas, usados);
    if (!BLE.advertise()) {
        BLE.end();
        return false;
    }
    return true;
}

// Formato de notificacion: <BBH8H (little endian), 20 bytes.
// version, numero de clases, secuencia, 8 probabilidades x10000.
// Los campos de probabilidad no utilizados se rellenan con cero.
void enviar_BLE(const ei_impulse_result_t &result) {
    if (!ble_listo) return;
    BLE.poll();
    if (!en_marcha()) return;
    uint8_t paquete[20] = {0};
    paquete[0] = 1;
    paquete[1] = (uint8_t)EI_CLASSIFIER_LABEL_COUNT;
    uint16_t id = ++secuencia;
    paquete[2] = (uint8_t)id;
    paquete[3] = (uint8_t)(id >> 8);
    for (size_t i = 0; i < EI_CLASSIFIER_LABEL_COUNT; i++) {
        float p = result.classification[i].value;
        if (!isfinite(p) || p < 0.0f || p > 1.0f) {
            ei_printf("ERROR: Probabilidad invalida.\r\n");
            return;
        }
        uint16_t valor = (uint16_t)lroundf(p * 10000.0f);
        paquete[4 + 2*i] = (uint8_t)valor;
        paquete[5 + 2*i] = (uint8_t)(valor >> 8);
    }
    if (conectado && activo && !cancelar_ventana && resultadosChar.subscribed()) {
        if (!resultadosChar.writeValue(paquete, sizeof(paquete)))
            ei_printf("AVISO: No se pudo enviar la prediccion BLE.\r\n");
    }
    BLE.poll();
}


// Orden de canales fisicos de la IMU.
static const char *nombres[] = {
    "accX", "accY", "accZ", "gyrX", "gyrY", "gyrZ"
};
static uint8_t orden[6];

// Adaptar el orden de los datos al modelo exportado.
bool configurar_ejes() {
    if (canales == 0 || canales > 6 || periodo_us == 0 ||
        EI_CLASSIFIER_DSP_INPUT_FRAME_SIZE % canales != 0)
        return false;

    char ejes[] = EI_CLASSIFIER_FUSION_AXES_STRING;
    size_t n = 0;
    for (char *eje = strtok(ejes, "+ "); eje != NULL;
         eje = strtok(NULL, "+ ")) {
        if (n >= canales) return false;
        int encontrado = -1;
        for (int i = 0; i < 6; i++) {
            if (strcmp(eje, nombres[i]) == 0) {
                encontrado = i;
                break;
            }
        }
        if (encontrado < 0) return false;
        orden[n++] = (uint8_t)encontrado;
    }
    return n == canales;
}

// Leer una muestra nueva de cada sensor, sin cambiar unidades.
bool leer_IMU(float *v) {
    bool acc_ok = false, gyr_ok = false;
    uint32_t inicio = micros();

    while ((uint32_t)(micros() - inicio) < periodo_us) {
        if (!acc_ok && IMU.accelerationAvailable())
            acc_ok = IMU.readAcceleration(v[0], v[1], v[2]);

        if (!gyr_ok && IMU.gyroscopeAvailable())
            gyr_ok = IMU.readGyroscope(v[3], v[4], v[5]);

        if (acc_ok && gyr_ok) return true;
        delayMicroseconds(100);
    }
    return false;
}

void setup() {
    Serial.begin(115200);
    uint32_t inicio = millis();
    while (!Serial && (uint32_t)(millis() - inicio) < 5000)
        delay(10);

    if (!configurar_ejes()) {
        ei_printf("ERROR: Ejes incompatibles con la IMU.\r\n");
        return;
    }
    if (!IMU.begin()) {
        ei_printf("ERROR: No se pudo inicializar la IMU.\r\n");
        return;
    }

    ble_listo = iniciar_BLE();
    listo = ble_listo;
    if (ble_listo) {
        ei_printf("BLE preparado: %s\r\n", DEVICE_NAME);
    } else {
        ei_printf("ERROR: BLE no disponible; adquisicion detenida.\r\n");
    }
    ei_printf("GymIMU - Reconocimiento de ejercicios\r\n");
    ei_printf("Frecuencia: %.1f Hz\r\n", (double)EI_CLASSIFIER_FREQUENCY);
    ei_printf("Muestras por eje: %d\r\n", (int)EI_CLASSIFIER_RAW_SAMPLE_COUNT);
    ei_printf("Clases: %d\r\n", (int)EI_CLASSIFIER_LABEL_COUNT);
    ei_printf("Ejes: %s\r\n", EI_CLASSIFIER_FUSION_AXES_STRING);
    for (size_t i = 0; i < EI_CLASSIFIER_LABEL_COUNT; i++)
        ei_printf("  %s\r\n", ei_classifier_inferencing_categories[i]);
}

void loop() {
    if (!listo) {
        delay(1000);
        return;
    }

    atender_BLE();
    // Al conectar no se adquieren ventanas hasta recibir START.
    if (!conectado || !activo) {
        if (estado_pendiente || (uint32_t)(millis() - ultimo_reposo) >= 1000) {
            estado_pendiente = false;
            ultimo_reposo = millis();
            enviar_estado(EN_ESPERA, 0, 0);
        }
        delay(2);
        return;
    }
    cancelar_ventana = false;
    estado_pendiente = false;
    ei_printf("\nPreparado. Pausa: %lu ms\r\n", (unsigned long)PAUSA_MS);
    if (!esperar_BLE(PAUSA_MS)) return;
    atender_BLE();
    if (!en_marcha()) return;
    ei_printf("Muestreando...\r\n");

    const uint32_t total_muestras = EI_CLASSIFIER_DSP_INPUT_FRAME_SIZE / canales;
    enviar_estado(MUESTREANDO, 0, total_muestras);
    atender_BLE();
    uint32_t siguiente = micros();
    uint32_t ultimo_estado = millis();
    uint32_t tomadas = 0;

    // 1. Adquirir una ventana completa.
    for (size_t ix = 0; ix < EI_CLASSIFIER_DSP_INPUT_FRAME_SIZE;
         ix += canales) {
        if (!en_marcha()) return;
        while ((int32_t)(micros() - siguiente) < 0) {
            // Actualizar el progreso solo cuando queda margen temporal.
            if (tomadas && (uint32_t)(millis() - ultimo_estado) >= 250 &&
                (int32_t)(siguiente - micros()) > 8000) {
                enviar_estado(MUESTREANDO, tomadas, total_muestras);
                ultimo_estado = millis();
            }
            // No iniciar una llamada BLE en los ultimos 2 ms del periodo.
            if ((int32_t)(siguiente - micros()) > 2000)
                atender_BLE();
            if (!en_marcha()) return;
            delayMicroseconds(50);
        }

        if (!en_marcha()) return;
        siguiente += periodo_us;
        float v[6];

        if (!leer_IMU(v) || (int32_t)(micros() - siguiente) >= 0) {
            ei_printf("ERROR: Muestra no disponible a tiempo.\r\n");
            enviar_estado(ERROR_CAPTURA, tomadas, total_muestras);
            esperar_error();
            return;
        }
        for (size_t i = 0; i < canales; i++)
            buffer[ix + i] = v[orden[i]];
        tomadas++;
    }
    enviar_estado(PROCESANDO, total_muestras, total_muestras);
    atender_BLE();
    if (!en_marcha()) return;

    // 2. Preparar la entrada del modelo.
    signal_t signal;
    int err = numpy::signal_from_buffer(
        buffer, EI_CLASSIFIER_DSP_INPUT_FRAME_SIZE, &signal);
    if (err != 0) {
        ei_printf("ERROR signal_from_buffer: %d\r\n", err);
        enviar_estado(ERROR_CAPTURA, tomadas, total_muestras);
        esperar_error();
        return;
    }

    // 3. Ejecutar el clasificador.
    ei_impulse_result_t result = {0};
    err = run_classifier(&signal, &result, debug_nn);
    // La inferencia es sincrona: atender STOP antes de publicar el resultado.
    BLE.poll();
    if (!en_marcha()) return;
    if (err != EI_IMPULSE_OK) {
        ei_printf("ERROR run_classifier: %d\r\n", err);
        enviar_estado(ERROR_CAPTURA, tomadas, total_muestras);
        esperar_error();
        return;
    }

    // Enviar una notificacion por ventana completa.
    enviar_BLE(result);
    if (!en_marcha()) return;
    enviar_estado(TERMINADO, total_muestras, total_muestras);

    // 4. Mostrar todas las clases y seleccionar la mas probable.
    size_t mejor = 0;
    ei_printf("\nPredicciones:\r\n");
    for (size_t i = 0; i < EI_CLASSIFIER_LABEL_COUNT; i++) {
        ei_printf("  %s: %.2f %%\r\n",
            result.classification[i].label,
            result.classification[i].value * 100.0f);
        if (result.classification[i].value >
            result.classification[mejor].value)
            mejor = i;
    }

    ei_printf("\nEstado detectado: %s\r\n",
        result.classification[mejor].label);
    ei_printf("Confianza: %.2f %%\r\n",
        result.classification[mejor].value * 100.0f);
    ei_printf("DSP: %d ms | Clasificacion: %d ms\r\n",
        result.timing.dsp, result.timing.classification);

#if EI_CLASSIFIER_HAS_ANOMALY == 1
    ei_printf("Anomalia: %.3f\r\n", result.anomaly);
#endif
}
