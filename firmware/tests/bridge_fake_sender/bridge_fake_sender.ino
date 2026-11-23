/*
 * bridge_fake_sender.ino
 *
 * Bridge ESP icin GECICI sahte gonderici.
 * Gercek mesh yokken Pi tarafini test etmek icin kullanilir.
 *
 * Format: MSG|<from>|{"id":"TB-X","statuses":[N],"full":F,"fillpct":P,"lamp":0,"night":0,"ts":T}
 * Cikti baud rate: 115200
 *
 * Kutu ESP'leri hazir oldugunda bu sketch'i kaldirip
 * orijinal bridge firmware'ini geri yukle.
 */

// Sahte kutular ve mesh node ID'leri (gercektekine benzer rastgele sayilar)
const char* boxIds[]    = {"TB-1", "TB-2", "TB-3"};
const long  meshIds[]   = {2847291, 2847292, 2847293};
const int   numBoxes    = 3;

// Hangi durumlari hangi olasilikla gonderelim
// 0=Normal, 1=Dolu, 2=Yabanci cisim, 3=Sensor hatasi,
// 4=Kutu yok, 5=2 gun acilmadi, 6=Calinma, 7=RTC hatasi
const int statusPool[] = {0, 0, 0, 0, 0, 1, 1, 2, 3, 5};  // Cogu normal, bazen dolu/sorunlu
const int poolSize = sizeof(statusPool) / sizeof(statusPool[0]);

int boxIndex = 0;

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println();
  Serial.println("=== FAKE BRIDGE SENDER ===");
  Serial.println("Her 5 sn'de bir sahte mesaj gonderiyor");
  Serial.println("==========================");

  randomSeed(analogRead(0));  // Rastgelelik tohumu
}

void loop() {
  // Sahte timestamp — gercek RTC olmadan da olur, Pi kendi zamanini kullanir
  // ama bridge'in birsey gondermesi lazim
  unsigned long fakeTs = millis() / 1000 + 1731499200UL;

  // Rastgele bir durum sec
  int status = statusPool[random(poolSize)];

  // Sahte doluluk: 4 sensorden kaci dolu (dolu durumunda en az 3)
  int full = (status == 1) ? 3 + random(2) : random(3);

  // Bridge formatinda yaz (kutu firmware'iyle ayni JSON yapisi)
  Serial.print("MSG|");
  Serial.print(meshIds[boxIndex]);
  Serial.print("|{\"id\":\"");
  Serial.print(boxIds[boxIndex]);
  Serial.print("\",\"statuses\":[");
  Serial.print(status);
  Serial.print("],\"full\":");
  Serial.print(full);
  Serial.print(",\"fillpct\":");
  Serial.print(full * 25);
  Serial.print(",\"lamp\":0,\"night\":0,\"ts\":");
  Serial.print(fakeTs);
  Serial.println("}");

  // Sonraki kutuya gec (sirayla)
  boxIndex = (boxIndex + 1) % numBoxes;

  delay(5000);
}
