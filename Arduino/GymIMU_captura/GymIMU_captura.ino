#include <Arduino_LSM9DS1.h>
#include <ArduinoBLE.h>
#include <math.h>

#define PERIODO_MS 20

// Servicio Bluetooth
BLEService imuService(
    "19b10000-e8f2-537e-4f6c-d104768a1214"
);

// Caracteristica de transmision
BLECharacteristic imuChar(
    "19b10001-e8f2-537e-4f6c-d104768a1214",
    BLERead | BLENotify, 20, true
);

// Paquete de datos (20 bytes)
struct IMUPacket {
    uint32_t timestamp;
    uint32_t sample;

    int16_t ax;
    int16_t ay;
    int16_t az;

    int16_t gx;
    int16_t gy;
    int16_t gz;
};

static_assert(sizeof(IMUPacket) == 20,
              "Tamano de paquete incorrecto");

IMUPacket paquete;

uint32_t ultimaMuestra = 0;
uint32_t contador = 0;

float ax, ay, az;
float gx, gy, gz;

void setup() {

    Serial.begin(115200);

    // Inicializar IMU
    if (!IMU.begin()) {
        Serial.println("Error al iniciar IMU");
        while (1);
    }

    // Inicializar Bluetooth
    if (!BLE.begin()) {
        Serial.println("Error al iniciar BLE");
        while (1);
    }

    BLE.setLocalName("GymIMU");
    BLE.setDeviceName("GymIMU");
    BLE.setAdvertisedService(imuService);

    imuService.addCharacteristic(imuChar);
    BLE.addService(imuService);

    BLE.advertise();

    Serial.println("GymIMU preparado");
}

void loop() {

    BLE.poll();

    // Esperar conexion y suscripcion
    if (!BLE.connected() || !imuChar.subscribed()) {
        return;
    }

    uint32_t ahora = millis();

    // Frecuencia de muestreo: 50 Hz
    if (ahora - ultimaMuestra < PERIODO_MS) {
        return;
    }

    // Comprobar disponibilidad de los sensores
    if (IMU.accelerationAvailable() &&
        IMU.gyroscopeAvailable()) {

        ultimaMuestra = ahora;

        // Leer acelerometro
        IMU.readAcceleration(ax, ay, az);

        // Leer giroscopio
        IMU.readGyroscope(gx, gy, gz);

        // Preparar paquete
        paquete.timestamp = ahora;
        paquete.sample = contador++;

        paquete.ax = (int16_t)roundf(ax * 1000);
        paquete.ay = (int16_t)roundf(ay * 1000);
        paquete.az = (int16_t)roundf(az * 1000);

        paquete.gx = (int16_t)roundf(gx * 10);
        paquete.gy = (int16_t)roundf(gy * 10);
        paquete.gz = (int16_t)roundf(gz * 10);

        // Enviar datos por Bluetooth
        imuChar.writeValue(
            (const uint8_t*)&paquete,
            sizeof(paquete)
        );
    }
}
