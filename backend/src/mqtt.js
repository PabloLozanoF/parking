import fs from 'node:fs';
import mqtt from 'mqtt';

// Cliente MQTT del aplicatiu: envía las órdenes de abrir a las barreras
// (ESP32) y escucha su estado. Va cifrado con TLS y con usuario y contraseña.
// Solo se activa si MQTT_URL está configurado en backend/.env.
const {
  MQTT_URL,                 // p. ej. mqtts://192.168.1.50:8883
  MQTT_USER = 'aplicatiu',
  MQTT_PASS,
  MQTT_CA_FILE,             // ruta al ca.crt del servidor MQTT
  MQTT_TLS_NOM = 'mqtt.tarraco.local',
} = process.env;

export const TOPIC_ORDRE = (sentit) => `tarraco/barrera/${sentit === 'salida' ? 'sortida' : 'entrada'}/ordre`;
export const TOPIC_ESTAT = 'tarraco/barrera/estat';

let client = null;
let ultimEstat = { estat: 'desconeguda' };

export const mqttActiu = () => Boolean(MQTT_URL);

function connectar() {
  if (client || !MQTT_URL) return client;
  client = mqtt.connect(MQTT_URL, {
    username: MQTT_USER,
    password: MQTT_PASS,
    ca: MQTT_CA_FILE ? fs.readFileSync(MQTT_CA_FILE) : undefined,
    servername: MQTT_TLS_NOM,          // nombre que debe tener el certificado
    rejectUnauthorized: true,          // si el certificado no es de nuestra CA, no se conecta
    clientId: `aplicatiu-${process.pid}`,
    reconnectPeriod: 3000,
    connectTimeout: 5000,
  });
  client.on('connect', () => {
    console.log(`[MQTT] Conectado a ${MQTT_URL} como ${MQTT_USER}`);
    client.subscribe(TOPIC_ESTAT, { qos: 1 });
  });
  client.on('message', (topic, payload) => {
    if (topic !== TOPIC_ESTAT) return;
    try { ultimEstat = { ...JSON.parse(payload.toString()), rebut: new Date().toISOString() }; } catch { /* ignorar */ }
  });
  client.on('error', (e) => console.error('[MQTT] Error:', e.message));
  client.on('offline', () => console.warn('[MQTT] Sin conexión con el servidor MQTT'));
  return client;
}

// Arranca la conexión en cuanto se carga el backend (si está configurado)
connectar();

// Envía la orden de abrir. Devuelve { enviat, topic } o { enviat: false, motiu }.
export function enviarOrdreObrir(sentit, dades) {
  if (!MQTT_URL) return Promise.resolve({ enviat: false, motiu: 'MQTT no configurat' });
  const c = connectar();
  const topic = TOPIC_ORDRE(sentit);
  const missatge = JSON.stringify({ accio: 'obrir', ...dades, ts: new Date().toISOString() });
  return new Promise((resolve) => {
    if (!c.connected) return resolve({ enviat: false, topic, motiu: 'Servidor MQTT no disponible' });
    const temps = setTimeout(() => resolve({ enviat: false, topic, motiu: 'Temps esgotat' }), 4000);
    c.publish(topic, missatge, { qos: 1 }, (err) => {
      clearTimeout(temps);
      resolve(err ? { enviat: false, topic, motiu: err.message } : { enviat: true, topic });
    });
  });
}

export const estatBarrera = () => ({ mqtt: mqttActiu() ? (client?.connected ? 'connectat' : 'desconnectat') : 'no configurat', ...ultimEstat });
