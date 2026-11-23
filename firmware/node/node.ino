// =============================================
// Akilli Cop Kutusu - Kutu Dugumu (painlessMesh)
// TB-1 / TB-2 / TB-3 ayni kodu kullanir; sadece BOX_ID degisir.
// Kutular birbirleri uzerinden bridge'e ulasir
// Role 1 (GPIO 14): Sensor gucu
// Role 2 (GPIO 13): Lamba kontrolu
// =============================================
//
// ===== OLCUM MANTIGI (ENERJI TASARRUFU) =====
// Ultrasonik olcum SADECE: kutu yerinde VE kapak acik iken yapilir.
//  - Kutu var + kapak KAPALI -> olcum yok, son deger kullanilir (heartbeat).
//  - Kutu YOK               -> kapak durumu dinlenmez, sadece "kutu yok" (durum 4).
//  - Kutu var + kapak ACIK   -> gercek ultrasonik olcum.
//  - Boot                    -> bir kez zorunlu olcum (baseline).
//
// ===== RTC SAATI AYARLAMA (ONEMLI) =====
// 1) Bilgisayarinin saatini DOGRU yap (Istanbul / UTC+3).
// 2) Asagidaki "#define FORCE_RTC_SET" satiri AKTIFKEN derle + yukle (1 kez).
// 3) Saat dogruysa o satiri YORUM yap, tekrar derle + yukle.
// =============================================
#include "soc/soc.h"
#include "soc/rtc_cntl_reg.h"
#include "painlessMesh.h"
#include <Wire.h>
#include "RTClib.h"

#define MESH_PREFIX     "BinMesh"
#define MESH_PASSWORD   "binmesh1234"
#define MESH_PORT       5555

// Saati DUZELTMEK icin AKTIF et (1 kez yukle), sonra tekrar YORUM yap:
// #define FORCE_RTC_SET

Scheduler userScheduler;
painlessMesh mesh;

#define TRIG1 5
#define ECHO1 4
#define TRIG2 19
#define ECHO2 21
#define TRIG3 22
#define ECHO3 23
#define TRIG4 2
#define ECHO4 15

#define HALL_BIN_PIN 36
#define HALL_LID_PIN 39

#define SENSOR_POWER_PIN 14
#define LAMP_PIN         13

#define I2C_SDA 16
#define I2C_SCL 17
RTC_DS3231 rtc;

#define SOUND_SPEED           0.034
#define MAX_DISTANCE          400
#define FULL_DISTANCE         35
#define OBSTACLE_DISTANCE     20
#define OBSTACLE_TIME_SEC     300UL
#define MEASURE_COOLDOWN_SEC  60
#define LID_NO_OPEN_DAYS      2
#define NIGHT_START_HOUR      20
#define NIGHT_END_HOUR        6
#define BOX_ID                "TB-1"   // Her kutu icin degistir: "TB-1", "TB-2", "TB-3"
#define REPORT_INTERVAL_SEC   120
#define LID_CHECK_INTERVAL    200UL
#define LAMP_CHECK_INTERVAL   10000UL
#define SENSOR_STABILIZE_MS   500

int trigPins[] = {TRIG1, TRIG2, TRIG3, TRIG4};
int echoPins[] = {ECHO1, ECHO2, ECHO3, ECHO4};

bool sensorDisabled[4]    = {false, false, false, false};
long obstacleStartUnix[4] = {0, 0, 0, 0};
bool obstacleActive[4]    = {false, false, false, false};
bool obstacleAlertSent[4] = {false, false, false, false};
long lastMeasureUnix      = 0;
long lastLidOpenUnix      = 0;
long lastReportUnix       = 0;
int  lastStatusCode       = 0;
int  lastFullCount        = 0;
bool lastLidState         = false;
unsigned long lastLidCheckMs  = 0;
unsigned long lastLampCheckMs = 0;

bool rtcAvailable = false;

#define MAX_STATUSES 7
int activeStatuses[MAX_STATUSES];
int activeStatusCount = 0;

void addStatus(int code) {
  if (activeStatusCount < MAX_STATUSES) {
    activeStatuses[activeStatusCount++] = code;
  }
}

void receivedCallback(uint32_t from, String &msg) {
  // Kutular birbirinin mesajini isleme almaz
}

void newConnectionCallback(uint32_t nodeId) {
  Serial.printf("[MESH] Yeni baglanti: %u\n", nodeId);
}

void changedConnectionCallback() {
  Serial.println("[MESH] Topoloji degisti");
}

void nodeTimeAdjustedCallback(int32_t offset) {}

bool setupMesh() {
  setCpuFrequencyMhz(80);
  delay(100);
  
  mesh.setDebugMsgTypes(ERROR | STARTUP);
  mesh.init(MESH_PREFIX, MESH_PASSWORD, &userScheduler, MESH_PORT, WIFI_AP_STA, 1);
  mesh.onReceive(&receivedCallback);
  mesh.onNewConnection(&newConnectionCallback);
  mesh.onChangedConnections(&changedConnectionCallback);
  mesh.onNodeTimeAdjusted(&nodeTimeAdjustedCallback);
  mesh.setContainsRoot(true);
  WiFi.setTxPower(WIFI_POWER_8_5dBm);
  
  Serial.printf("[MESH] Hazir. Node ID: %u\n", mesh.getNodeId());
  return true;
}

void setupRTC() {
  Wire.begin(I2C_SDA, I2C_SCL);
  if (!rtc.begin()) {
    Serial.println("[RTC] HATA");
    rtcAvailable = false;
    return;
  }
  rtcAvailable = true;

  bool needSet = rtc.lostPower();   // pil bittiyse / hic ayarlanmadiysa true

#ifdef FORCE_RTC_SET
  needSet = true;                   // manuel zorla ayarlama
#endif

  if (needSet) {
    // Derleme saatini yazar. +8 sn yukleme/boot gecikmesi telafisi.
    rtc.adjust(DateTime(F(__DATE__), F(__TIME__)) + TimeSpan(0, 0, 0, 8));
    Serial.println("[RTC] Saat ayarlandi (derleme saati)");
  } else {
    Serial.println("[RTC] Saat korundu (yeniden ayarlanmadi)");
  }

  DateTime now = rtc.now();
  Serial.printf("[RTC] OK - %02d:%02d:%02d %02d/%02d/%d\n",
                now.hour(), now.minute(), now.second(),
                now.day(), now.month(), now.year());
}

long getUnixTime() {
  if (!rtcAvailable) return millis() / 1000;
  return rtc.now().unixtime();
}

bool isNight() {
  if (!rtcAvailable) return false;
  int hour = rtc.now().hour();
  return (hour >= NIGHT_START_HOUR || hour < NIGHT_END_HOUR);
}

void updateLamp() {
  static int lastLampState = -1;
  int newState = isNight() ? LOW : HIGH;
  if (newState != lastLampState) {
    digitalWrite(LAMP_PIN, newState);
    lastLampState = newState;
    Serial.printf("[LAMP] Durum degisti: %s\n", newState == LOW ? "ACIK" : "KAPALI");
  }
}

String buildJsonMessage(int fullCount) {
  String msg = "{\"id\":\"";
  msg += BOX_ID;
  msg += "\",\"statuses\":[";
  if (activeStatusCount == 0) {
    msg += "0";
  } else {
    for (int i = 0; i < activeStatusCount; i++) {
      if (i > 0) msg += ",";
      msg += activeStatuses[i];
    }
  }
  msg += "],\"full\":";
  msg += fullCount;
  msg += ",\"fillpct\":";
  msg += (fullCount * 100) / 4;
  msg += ",\"lamp\":";
  msg += (digitalRead(LAMP_PIN) == LOW) ? "1" : "0";
  msg += ",\"night\":";
  msg += isNight() ? "1" : "0";
  if (rtcAvailable) {
    msg += ",\"ts\":";
    msg += rtc.now().unixtime();
  }
  msg += "}";
  return msg;
}

void sendMessage() {
  String msg = buildJsonMessage(lastFullCount);
  Serial.printf("[MESH TX] %s\n", msg.c_str());
  bool sent = mesh.sendBroadcast(msg);
  Serial.printf("[MESH] Gonderim: %s\n", sent ? "OK" : "BASARISIZ");
}

float readDistance(int trigPin, int echoPin) {
  digitalWrite(trigPin, LOW);
  delayMicroseconds(5);
  digitalWrite(trigPin, HIGH);
  delayMicroseconds(10);
  digitalWrite(trigPin, LOW);
  long duration = pulseIn(echoPin, HIGH, 30000);
  if (duration == 0) return -1;
  float distance = (duration * SOUND_SPEED) / 2.0;
  if (distance > MAX_DISTANCE) return -1;
  return distance;
}

bool isBinPresent() { return (digitalRead(HALL_BIN_PIN) == LOW); }
bool isLidOpen()    { return (digitalRead(HALL_LID_PIN) == LOW); }

void sensorsOn()  { digitalWrite(SENSOR_POWER_PIN, LOW);  delay(SENSOR_STABILIZE_MS); }
void sensorsOff() { digitalWrite(SENSOR_POWER_PIN, HIGH); }

// Statu cikti + son durum kaydi (ortak kullanim)
void finalizeStatus(int fullCount) {
  if (activeStatusCount == 0) {
    Serial.printf("FINAL: NORMAL (%d/4)\n", fullCount);
    lastStatusCode = 0;
  } else {
    Serial.print("FINAL: ");
    for (int i = 0; i < activeStatusCount; i++) Serial.printf("%d ", activeStatuses[i]);
    Serial.println();
    lastStatusCode = activeStatuses[0];
  }
  lastFullCount = fullCount;
}

// force = true  -> kapak kapali olsa bile ultrasonik olcum yapilir (boot baseline icin)
// force = false -> ultrasonik sadece kapak acikken yapilir
void takeMeasurement(bool force) {
  long nowUnix = getUnixTime();
  activeStatusCount = 0;

  Serial.println("=== OLCUM ===");

  if (!rtcAvailable) { addStatus(7); }

  bool binPresent = isBinPresent();
  bool lidOpen    = isLidOpen();
  Serial.printf("Hall: kutu=%s, kapak=%s\n",
                binPresent ? "VAR" : "YOK", lidOpen ? "ACIK" : "KAPALI");

  // ---------------------------------------------------------
  // DURUM 1: KUTU YERINDE DEGIL
  // Kapak durumu anlamsiz. Sensorlere hic guc verilmez.
  // ---------------------------------------------------------
  if (!binPresent) {
    addStatus(4);                          // kutu yerinde degil
    Serial.println("Kutu yok -> sensor calistirilmadi (enerji tasarrufu)");
    lastMeasureUnix = nowUnix;
    finalizeStatus(0);                     // kutu yokken doluluk = 0
    return;
  }

  // ---------------------------------------------------------
  // KUTU YERINDE: ucuz statu kontrolleri (zaman / sensor durumu)
  // ---------------------------------------------------------
  if (rtcAvailable && lastLidOpenUnix > 0) {
    long gunFark = (nowUnix - lastLidOpenUnix) / 86400;
    if (gunFark >= LID_NO_OPEN_DAYS) { addStatus(5); }
  }
  bool anyDisabled = false;
  for (int i = 0; i < 4; i++) if (sensorDisabled[i]) { anyDisabled = true; break; }

  bool doUltrasonic = force || lidOpen;

  // ---------------------------------------------------------
  // DURUM 2: KUTU VAR + KAPAK KAPALI (zorlanmadi)
  // Doluluk degismez -> ultrasonik atlanir, son deger kullanilir.
  // ---------------------------------------------------------
  if (!doUltrasonic) {
    Serial.println("Kapak kapali -> ultrasonik atlandi (enerji tasarrufu)");
    if (anyDisabled) addStatus(2);
    if (lastFullCount >= 3) addStatus(1);  // son bilinen doluluk
    lastMeasureUnix = nowUnix;
    finalizeStatus(lastFullCount);         // fill degeri korunur
    return;
  }

  // ---------------------------------------------------------
  // DURUM 3: GERCEK ULTRASONIK OLCUM
  // (kutu var + kapak acik, ya da boot zorunlu olcumu)
  // ---------------------------------------------------------
  sensorsOn();
  delay(300);

  bool sensorError = false;
  int  fullCount   = 0;
  int  activeCount = 0;

  for (int i = 0; i < 4; i++) {
    if (sensorDisabled[i]) { Serial.printf("S%d: DEVRE DISI\n", i+1); continue; }
    float d = readDistance(trigPins[i], echoPins[i]);
    if (d < 0) {
      Serial.printf("S%d: HATA\n", i+1);
      sensorError = true;
    } else {
      Serial.printf("S%d: %.1f cm %s\n", i+1, d, d <= FULL_DISTANCE ? "DOLU" : "BOS");
      if (d <= FULL_DISTANCE) fullCount++;
      if (d <= OBSTACLE_DISTANCE) {
        if (!obstacleActive[i]) { obstacleActive[i] = true; obstacleStartUnix[i] = nowUnix; }
        else if (nowUnix - obstacleStartUnix[i] >= OBSTACLE_TIME_SEC && !obstacleAlertSent[i]) {
          sensorDisabled[i] = true; obstacleAlertSent[i] = true;
        }
      } else {
        obstacleActive[i] = false; obstacleStartUnix[i] = 0; obstacleAlertSent[i] = false;
      }
      activeCount++;
    }
    delay(200);
  }

  sensorsOff();
  lastMeasureUnix = nowUnix;

  if (sensorError) { addStatus(3); }
  anyDisabled = false;
  for (int i = 0; i < 4; i++) if (sensorDisabled[i]) { anyDisabled = true; break; }
  if (anyDisabled) { addStatus(2); }
  if (activeCount >= 4 && fullCount >= 3) { addStatus(1); }

  finalizeStatus(fullCount);
}

void checkLid() {
  // Kutu yerinde degilse kapak durumu anlamsiz -> isleme alma
  if (!isBinPresent()) {
    if (lastLidState) Serial.println("[LID] Kutu yok -> kapak takibi durduruldu");
    lastLidState = false;
    return;
  }

  bool currentLid = isLidOpen();
  if (currentLid && !lastLidState) {
    Serial.println("[LID] ACILDI");
    lastLidOpenUnix = getUnixTime();
    long saniyeFark = getUnixTime() - lastMeasureUnix;
    if (lastMeasureUnix == 0 || saniyeFark >= MEASURE_COOLDOWN_SEC) {
      takeMeasurement(true);   // kapak acildi -> gercek olcum
    }
  }
  if (!currentLid && lastLidState) Serial.println("[LID] KAPANDI");
  lastLidState = currentLid;
}

void checkPeriodicReport() {
  long nowUnix = getUnixTime();
  if (nowUnix - lastReportUnix >= REPORT_INTERVAL_SEC) {
    Serial.println("[REPORT] Periyodik durum + gonderim");
    takeMeasurement(false);   // idle ise ultrasonik calismaz, sadece heartbeat
    sendMessage();
    lastReportUnix = nowUnix;
  }
}

void setup() {
  WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0);
  
  Serial.begin(115200);
  delay(500);

  Serial.println("==============================");
  Serial.println("  " + String(BOX_ID) + " (painlessMesh)");
  Serial.println("==============================");

  for (int i = 0; i < 4; i++) {
    pinMode(trigPins[i], OUTPUT);
    pinMode(echoPins[i], INPUT);
    digitalWrite(trigPins[i], LOW);
  }
  pinMode(HALL_BIN_PIN,     INPUT);
  pinMode(HALL_LID_PIN,     INPUT);
  pinMode(SENSOR_POWER_PIN, OUTPUT);
  pinMode(LAMP_PIN,         OUTPUT);

  digitalWrite(SENSOR_POWER_PIN, HIGH);
  digitalWrite(LAMP_PIN,         HIGH);

  setupRTC();
  
  if (!setupMesh()) {
    Serial.println("[FATAL] Mesh basarisiz");
    delay(3000);
    ESP.restart();
  }
  
  delay(2000);
  
  updateLamp();
  Serial.printf("[LAMP] Baslangic: %s\n", isNight() ? "ACIK (gece)" : "KAPALI (gunduz)");

  lastLidState = isLidOpen();
  Serial.printf("[LID] Baslangic: %s\n", lastLidState ? "ACIK" : "KAPALI");

  Serial.println("[INIT] Ilk olcum...");
  takeMeasurement(true);   // boot'ta bir kez baseline olcum
  
  sendMessage();
  lastReportUnix = getUnixTime();

  Serial.println("[INIT] Loop basliyor");
}

void loop() {
  mesh.update();
  
  unsigned long nowMs = millis();

  if (nowMs - lastLidCheckMs >= LID_CHECK_INTERVAL) {
    checkLid();
    lastLidCheckMs = nowMs;
  }

  if (nowMs - lastLampCheckMs >= LAMP_CHECK_INTERVAL) {
    updateLamp();
    lastLampCheckMs = nowMs;
  }

  checkPeriodicReport();
  delay(10);
}
