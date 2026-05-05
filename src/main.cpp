#include <Arduino.h>
#include <Servo.h>

const byte ULTRASONIC_ECHO_PIN = 4;
const byte ULTRASONIC_TRIGGER_PIN = 5;
const byte GATE_SERVO_PIN = 9;
const byte LED_PINS[] = {7, 10, 11, 12, 13};

const byte LED_COUNT = sizeof(LED_PINS) / sizeof(LED_PINS[0]);
const unsigned int PRESENCE_DISTANCE_CM = 20;
const unsigned long DISTANCE_READ_MS = 100;
const unsigned long STATUS_SEND_MS = 250;
const unsigned long LED_STEP_MS = 1000;
const unsigned long GATE_OPEN_MS = 8000;
const unsigned long GATE_CLOSE_MS = 1000;
const unsigned long COOLDOWN_MS = 1500;

const byte GATE_CLOSED_ANGLE = 0;
const byte GATE_OPEN_ANGLE = 90;
const int SG90_MIN_PULSE_US = 500;
const int SG90_MAX_PULSE_US = 2400;

enum SequenceState {
  WAITING,
  PREPARING,
  GATE_MOVING,
  GATE_RETURNING,
  COOLDOWN
};

Servo gateServo;

SequenceState state = WAITING;
unsigned long stateStartedAt = 0;
unsigned long lastDistanceReadAt = 0;
unsigned long lastStatusSentAt = 0;
long currentDistanceCm = -1;
byte gateAngle = GATE_CLOSED_ANGLE;
const char *ultrasonicWiring = "sem_leitura";

long readUltrasonicDistanceCm() {
  digitalWrite(ULTRASONIC_TRIGGER_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(ULTRASONIC_TRIGGER_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(ULTRASONIC_TRIGGER_PIN, LOW);

  const unsigned long duration = pulseIn(ULTRASONIC_ECHO_PIN, HIGH, 30000);

  if (duration == 0) {
    ultrasonicWiring = "sem_leitura";
    return -1;
  }

  ultrasonicWiring = "echo_4_trigger_5";
  return duration / 58;
}

const char *stateName() {
  switch (state) {
    case WAITING:
      return "aguardando";
    case PREPARING:
      return "preparando";
    case GATE_MOVING:
      return "catraca_movendo";
    case GATE_RETURNING:
      return "catraca_retornando";
    case COOLDOWN:
      return "finalizando";
  }

  return "desconhecido";
}

bool sequenceRunning() {
  return state == PREPARING || state == GATE_MOVING || state == GATE_RETURNING;
}

void setGateAngle(byte angle) {
  gateAngle = angle;
  gateServo.write(angle);
}

byte activeLedCount() {
  if (state != PREPARING) {
    return state == GATE_MOVING || state == GATE_RETURNING ? LED_COUNT : 0;
  }

  const unsigned long elapsed = millis() - stateStartedAt;
  const byte count = (elapsed / LED_STEP_MS) + 1;
  return min(count, LED_COUNT);
}

unsigned long sequenceElapsedMs() {
  if (!sequenceRunning()) {
    return 0;
  }

  return millis() - stateStartedAt;
}

void setLedCount(byte count) {
  for (byte i = 0; i < LED_COUNT; i++) {
    digitalWrite(LED_PINS[i], i < count ? HIGH : LOW);
  }
}

void enterState(SequenceState nextState) {
  state = nextState;
  stateStartedAt = millis();

  if (state == WAITING || state == COOLDOWN) {
    setLedCount(0);
    setGateAngle(GATE_CLOSED_ANGLE);
  }

  if (state == GATE_MOVING) {
    setLedCount(LED_COUNT);
    setGateAngle(GATE_OPEN_ANGLE);
  }

  if (state == GATE_RETURNING) {
    setGateAngle(GATE_CLOSED_ANGLE);
  }
}

void updateSequence() {
  const unsigned long elapsed = millis() - stateStartedAt;

  if (state == WAITING) {
    if (currentDistanceCm > 0 && currentDistanceCm <= PRESENCE_DISTANCE_CM) {
      enterState(PREPARING);
    }
    return;
  }

  if (state == PREPARING) {
    setLedCount(activeLedCount());

    if (activeLedCount() >= LED_COUNT) {
      enterState(GATE_MOVING);
    }
    return;
  }

  if (state == GATE_MOVING) {
    if (elapsed >= GATE_OPEN_MS) {
      enterState(GATE_RETURNING);
    }
    return;
  }

  if (state == GATE_RETURNING) {
    if (elapsed >= GATE_CLOSE_MS) {
      enterState(COOLDOWN);
    }
    return;
  }

  if (state == COOLDOWN && elapsed >= COOLDOWN_MS) {
    enterState(WAITING);
  }
}

void sendStatus() {
  Serial.print("{\"distance_cm\":");
  Serial.print(currentDistanceCm);
  Serial.print(",\"presence\":");
  Serial.print(currentDistanceCm > 0 && currentDistanceCm <= PRESENCE_DISTANCE_CM ? "true" : "false");
  Serial.print(",\"sequence_running\":");
  Serial.print(sequenceRunning() ? "true" : "false");
  Serial.print(",\"state\":\"");
  Serial.print(stateName());
  Serial.print("\",\"active_leds\":");
  Serial.print(activeLedCount());
  Serial.print(",\"elapsed_ms\":");
  Serial.print(sequenceElapsedMs());
  Serial.print(",\"gate_angle\":");
  Serial.print(gateAngle);
  Serial.print(",\"ultrasonic_wiring\":\"");
  Serial.print(ultrasonicWiring);
  Serial.print("\"");
  Serial.println("}");
}

void setup() {
  pinMode(ULTRASONIC_TRIGGER_PIN, OUTPUT);
  pinMode(ULTRASONIC_ECHO_PIN, INPUT);

  for (byte i = 0; i < LED_COUNT; i++) {
    pinMode(LED_PINS[i], OUTPUT);
  }

  setLedCount(0);
  gateServo.attach(GATE_SERVO_PIN, SG90_MIN_PULSE_US, SG90_MAX_PULSE_US);
  setGateAngle(GATE_CLOSED_ANGLE);

  Serial.begin(9600);
}

void loop() {
  const unsigned long now = millis();

  if (now - lastDistanceReadAt >= DISTANCE_READ_MS) {
    lastDistanceReadAt = now;
    currentDistanceCm = readUltrasonicDistanceCm();
  }

  updateSequence();

  if (now - lastStatusSentAt >= STATUS_SEND_MS) {
    lastStatusSentAt = now;
    sendStatus();
  }
}
