#include <TM1637Display.h>
#include <Keypad.h>

// ============================================================
// Arduino UNO R3 - Semi-auto Silk Reeling Controller
// ใช้จริงกับ Raspberry Pi QC STOP signal
//
// Keypad:
//   0-9 = กรอกจำนวนรอบเป้าหมาย
//   *   = ลบตัวเลข 1 หลัก / ถ้าไม่มีตัวเลขจะล้าง input
//   #   = ยืนยันจำนวนรอบเป้าหมาย
//   A   = เริ่มมอเตอร์ตามจำนวนรอบที่ตั้งไว้
//   B   = หยุดมอเตอร์ / ถ้าหยุดอยู่แล้วจะล้างค่าเป้าหมาย
//   C   = แสดงค่าเป้าหมายซ้ำบนจอเป้ารอบ
//   D   = รีเซ็ตรอบนับเป็น 0 โดยยังคงค่าเป้าหมายไว้
//
// Pi STOP:
//   Raspberry Pi GPIO22 -> Arduino D8
//   HIGH = STOP, LOW = RUN/อนุญาตให้ทำงาน
//   ต้องต่อ GND ร่วม และแนะนำ D8 -- 10kΩ -- GND
// ============================================================

// ---------------- Pin Map ----------------
#define RELAY_PIN       7
#define HALL_SENSOR_PIN 5
#define PI_STOP_PIN     8

#define LED_GREEN       11
#define LED_YELLOW      12
#define LED_RED         13

// TM1637 Display 1: เป้ารอบ / input จาก keypad
#define CLK1 4
#define DIO1 6

// TM1637 Display 2: รอบที่นับได้จาก Hall sensor
#define CLK2 9
#define DIO2 10

// ---------------- Hardware Logic ----------------
// รีเลย์บางรุ่นเป็น Active LOW ถ้าทดสอบแล้วกลับด้าน ให้สลับ HIGH/LOW ตรงนี้เท่านั้น
#define MOTOR_ON  HIGH
#define MOTOR_OFF LOW

#define PI_STOP_ACTIVE HIGH
#define HALL_ACTIVE     LOW

const unsigned int PULSES_PER_REV = 1;
const unsigned long HALL_DEBOUNCE_MS = 80;
const unsigned long LOOP_DELAY_MS = 10;
const unsigned int MAX_TARGET_ROUND = 9999;

// ---------------- State ----------------
unsigned long pulseCount = 0;
unsigned int roundCount = 0;
unsigned int targetRound = 0;

bool targetReady = false;
bool motorRunning = false;
bool piStopLatched = false;
bool piReadySeen = false;      // ต้องเคยเห็น Pi ส่ง STOP HIGH อย่างน้อย 1 ครั้ง เพื่อกัน Arduino ทำงานตอน Pi ยังไม่เปิดโปรแกรม
bool lastHallState = HIGH;

String keypadInput = "";
unsigned long lastTriggerTime = 0;
unsigned long lastStatusPrintTime = 0;

TM1637Display displayTarget(CLK1, DIO1);
TM1637Display displayRound(CLK2, DIO2);

// ---------------- Keypad ----------------
const byte ROWS = 4;
const byte COLS = 4;
char keys[ROWS][COLS] = {
  {'1','2','3','A'},
  {'4','5','6','B'},
  {'7','8','9','C'},
  {'*','0','#','D'}
};

byte rowPins[ROWS] = {A0, A1, A2, A3};
byte colPins[COLS] = {A4, A5, 2, 3};

Keypad keypad = Keypad(makeKeymap(keys), rowPins, colPins, ROWS, COLS);

void setup() {
  pinMode(RELAY_PIN, OUTPUT);
  pinMode(HALL_SENSOR_PIN, INPUT_PULLUP);
  pinMode(PI_STOP_PIN, INPUT);       // ใช้ pulldown 10k ภายนอกที่ D8

  pinMode(LED_GREEN, OUTPUT);
  pinMode(LED_YELLOW, OUTPUT);
  pinMode(LED_RED, OUTPUT);

  digitalWrite(RELAY_PIN, MOTOR_OFF);

  displayTarget.setBrightness(7);
  displayRound.setBrightness(7);
  displayTarget.showNumberDec(0, false);
  displayRound.showNumberDec(0, false);

  Serial.begin(9600);
  Serial.println(F("Silk Reeling Controller Ready"));
  Serial.println(F("Keypad: digits target, # confirm, A start, B stop/clear, D reset count"));
  Serial.println(F("Pi STOP: D8 HIGH = STOP"));

  updateLEDs();
}

void loop() {
  handlePiStop();
  handleSerialDebug();
  handleKeypad();

  if (!piStopLatched && motorRunning) {
    handleHallSensor();
    checkTargetReached();
  }

  delay(LOOP_DELAY_MS);
}

// ============================================================
// Pi STOP Interlock
// ============================================================
bool isPiStopRequested() {
  return digitalRead(PI_STOP_PIN) == PI_STOP_ACTIVE;
}

void handlePiStop() {
  if (isPiStopRequested()) {
    piReadySeen = true;
    if (!piStopLatched) {
      piStopLatched = true;
      stopMotorKeepTarget();
      Serial.println(F("STOP from Raspberry Pi / QC fault"));
    } else if (motorRunning) {
      stopMotorKeepTarget();
    }
    updateLEDs();
    return;
  }

  if (piStopLatched) {
    piStopLatched = false;
    Serial.println(F("Pi STOP cleared. Press A to start again."));
    updateLEDs();
  }
}

// ============================================================
// Keypad Control
// ============================================================
void handleKeypad() {
  char key = keypad.getKey();
  if (!key) return;

  Serial.print(F("Key: "));
  Serial.println(key);

  if (key >= '0' && key <= '9') {
    if (!motorRunning && keypadInput.length() < 4) {
      keypadInput += key;
      unsigned int shown = keypadInput.toInt();
      displayTarget.showNumberDec(shown, false);
    }
    return;
  }

  switch (key) {
    case '*':
      handleBackspace();
      break;

    case '#':
      confirmTarget();
      break;

    case 'A':
      startMotorIfReady();
      break;

    case 'B':
      stopOrClear();
      break;

    case 'C':
      showTargetAgain();
      break;

    case 'D':
      resetRoundCount();
      break;
  }
}

void handleBackspace() {
  if (motorRunning) return;

  if (keypadInput.length() > 0) {
    keypadInput.remove(keypadInput.length() - 1);
  }

  unsigned int shown = keypadInput.length() > 0 ? keypadInput.toInt() : 0;
  displayTarget.showNumberDec(shown, false);
  Serial.println(F("Input backspace"));
}

void confirmTarget() {
  if (motorRunning) return;

  unsigned int val = keypadInput.toInt();
  if (val >= 1 && val <= MAX_TARGET_ROUND) {
    targetRound = val;
    targetReady = true;
    keypadInput = "";
    resetRoundCount();
    displayTarget.showNumberDec(targetRound, false);
    Serial.print(F("Target set: "));
    Serial.println(targetRound);
  } else {
    keypadInput = "";
    targetRound = 0;
    targetReady = false;
    displayTarget.showNumberDec(0, false);
    Serial.println(F("Invalid target. Enter 1-9999."));
  }
  updateLEDs();
}

void startMotorIfReady() {
  if (!piReadySeen) {
    Serial.println(F("Cannot start: Raspberry Pi app has not sent initial STOP yet"));
    blinkYellowQuick();
    return;
  }

  if (piStopLatched || isPiStopRequested()) {
    Serial.println(F("Cannot start: Pi STOP is active"));
    piStopLatched = true;
    stopMotorKeepTarget();
    updateLEDs();
    return;
  }

  if (!targetReady || targetRound == 0) {
    Serial.println(F("Cannot start: set target first"));
    blinkYellowQuick();
    return;
  }

  // เริ่มใหม่จาก 0 ทุกครั้ง เพื่อให้นับรอบชัดเจน
  roundCount = 0;
  pulseCount = 0;
  lastHallState = digitalRead(HALL_SENSOR_PIN);
  lastTriggerTime = millis();

  displayRound.showNumberDec(roundCount, false);
  digitalWrite(RELAY_PIN, MOTOR_ON);
  motorRunning = true;

  Serial.println(F("Motor START"));
  updateLEDs();
}

void stopOrClear() {
  if (motorRunning) {
    stopMotorKeepTarget();
    Serial.println(F("Motor STOP by keypad"));
  } else {
    keypadInput = "";
    targetRound = 0;
    targetReady = false;
    resetRoundCount();
    displayTarget.showNumberDec(0, false);
    Serial.println(F("Target cleared"));
  }
  updateLEDs();
}

void showTargetAgain() {
  displayTarget.showNumberDec(targetRound, false);
  Serial.print(F("Target: "));
  Serial.println(targetRound);
}

void resetRoundCount() {
  roundCount = 0;
  pulseCount = 0;
  displayRound.showNumberDec(0, false);
  Serial.println(F("Round count reset"));
}

// ============================================================
// Hall Sensor Counting
// ============================================================
void handleHallSensor() {
  bool hallState = digitalRead(HALL_SENSOR_PIN);
  unsigned long now = millis();

  if (lastHallState != HALL_ACTIVE && hallState == HALL_ACTIVE) {
    if (now - lastTriggerTime >= HALL_DEBOUNCE_MS) {
      pulseCount++;
      lastTriggerTime = now;

      if (pulseCount % PULSES_PER_REV == 0) {
        roundCount = pulseCount / PULSES_PER_REV;
        displayRound.showNumberDec(roundCount % 10000, false);
        Serial.print(F("Round: "));
        Serial.println(roundCount);
      }
    }
  }

  lastHallState = hallState;
}

void checkTargetReached() {
  if (targetReady && targetRound > 0 && roundCount >= targetRound) {
    stopMotorKeepTarget();
    Serial.println(F("Target reached. Motor STOP."));
    updateLEDs();
  }
}

// ============================================================
// Motor / LED
// ============================================================
void stopMotorKeepTarget() {
  digitalWrite(RELAY_PIN, MOTOR_OFF);
  motorRunning = false;
}

void updateLEDs() {
  if (!piReadySeen) {
    digitalWrite(LED_GREEN, LOW);
    digitalWrite(LED_YELLOW, HIGH);
    digitalWrite(LED_RED, HIGH);
  } else if (piStopLatched || isPiStopRequested()) {
    digitalWrite(LED_GREEN, LOW);
    digitalWrite(LED_YELLOW, HIGH);
    digitalWrite(LED_RED, HIGH);
  } else if (motorRunning) {
    digitalWrite(LED_GREEN, HIGH);
    digitalWrite(LED_YELLOW, LOW);
    digitalWrite(LED_RED, LOW);
  } else if (targetReady) {
    digitalWrite(LED_GREEN, LOW);
    digitalWrite(LED_YELLOW, HIGH);
    digitalWrite(LED_RED, LOW);
  } else {
    digitalWrite(LED_GREEN, LOW);
    digitalWrite(LED_YELLOW, LOW);
    digitalWrite(LED_RED, HIGH);
  }
}

void blinkYellowQuick() {
  for (byte i = 0; i < 2; i++) {
    digitalWrite(LED_YELLOW, HIGH);
    delay(100);
    digitalWrite(LED_YELLOW, LOW);
    delay(100);
  }
  updateLEDs();
}

// ============================================================
// Optional Serial Debug
// ============================================================
void handleSerialDebug() {
  if (!Serial.available()) return;

  String cmd = Serial.readStringUntil('\n');
  cmd.trim();
  cmd.toUpperCase();

  if (cmd == "STATUS") {
    printStatus();
  } else if (cmd == "STOP") {
    stopMotorKeepTarget();
    updateLEDs();
    Serial.println(F("Motor STOP by Serial"));
  } else if (cmd == "START") {
    startMotorIfReady();
  } else if (cmd.startsWith("TARGET ")) {
    unsigned int val = cmd.substring(7).toInt();
    if (val >= 1 && val <= MAX_TARGET_ROUND) {
      targetRound = val;
      targetReady = true;
      keypadInput = "";
      resetRoundCount();
      displayTarget.showNumberDec(targetRound, false);
      Serial.print(F("Target set by Serial: "));
      Serial.println(targetRound);
      updateLEDs();
    }
  }
}

void printStatus() {
  Serial.print(F("target="));
  Serial.print(targetRound);
  Serial.print(F(" round="));
  Serial.print(roundCount);
  Serial.print(F(" motor="));
  Serial.print(motorRunning ? F("ON") : F("OFF"));
  Serial.print(F(" piStop="));
  Serial.print(isPiStopRequested() ? F("YES") : F("NO"));
  Serial.print(F(" piReady="));
  Serial.println(piReadySeen ? F("YES") : F("NO"));
}
