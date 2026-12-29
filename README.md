# Akıllı Çöp Kutusu — IoT Tabanlı Kentsel Atık İzleme Sistemi

🌐 **Proje sayfası:** https://devrimdaskiran.github.io/projeler/akilli-cop-konteyneri/ · **Geliştirici:** [Devrim Daşkıran](https://devrimdaskiran.github.io/)

Üniversite bitirme projesi. Sokağa yerleştirilen çöp kutularının doluluğunu, yerinde olup olmadığını ve arıza durumlarını uzaktan izleyen bir sistem. Kutulardaki ESP32'ler kendi aralarında kablosuz mesh ağı kurar, veriler bir köprü ESP32 üzerinden Raspberry Pi 5'e ulaşır, belediye ekipleri de durumu harita ve kartlardan oluşan bir web panelinden görür.

**Amaç:** Araçların her gün tüm güzergâhı dolaşması yerine sadece dolan ya da müdahale gerektiren kutulara gitmesi. Bu sayede yakıt ve iş gücü daha verimli kullanılır, arızalar sahaya çıkmadan tespit edilir.

![Web paneli](docs/img/web-paneli.png)
<sub>Web paneli, örnek veriyle çalıştırılmış hali.</sub>

<img src="docs/img/test-duzenegi.jpg" width="320" alt="Kutu düğümünün test düzeneği: ESP32, 4 HC-SR04 sensörü ve röle modülü beyaz bir tablada">

<sub>Kutu düğümünün test düzeneği: klemens kartındaki ESP32, dört HC-SR04 ultrasonik sensör ve röle modülü. Test videosundan alınmış bir karedir.</sub>

---

## İçindekiler

- [Öne çıkanlar](#öne-çıkanlar)
- [Sistem mimarisi](#sistem-mimarisi)
- [Donanım](#donanım)
- [Pin tablosu](#pin-tablosu-kutu-düğümü)
- [Durum kodları](#durum-kodları)
- [Çalışma mantığı](#çalışma-mantığı)
- [Mesaj biçimi](#mesaj-biçimi)
- [Repo yapısı](#repo-yapısı)
- [Kurulum](#kurulum)
- [Test](#test)
- [Web paneli ve REST API](#web-paneli-ve-rest-api)
- [Geliştirme süreci](#geliştirme-süreci)
- [Karşılaşılan sorunlar ve çözümleri](#karşılaşılan-sorunlar-ve-çözümleri)
- [Bilinen sınırlamalar](#bilinen-sınırlamalar)
- [Geliştirenler](#geliştirenler)

---

## Öne çıkanlar

- **3 kutu düğümü + 1 köprü**, painlessMesh ile çok sıçramalı (multi-hop) ağ. Köprüye doğrudan ulaşamayan kutu, diğer kutuyu aracı olarak kullanır. Bu, sahada yürüyerek test edildi.
- **Kutu başına 4 ultrasonik sensör.** Çöp düzensiz yığıldığında tek sensörün yanılmasını önler.
- **2 hall sensörü** ile kapak açık/kapalı ve kutu yerinde mi bilgisi.
- **8 durum kodu**: dolu, yabancı cisim, sensör arızası, kutu yok, 2 gündür kullanılmıyor, çalınma şüphesi, RTC hatası. Bir kutuda aynı anda birden fazla durum olabilir.
- **Enerji tasarrufu**: Ultrasonik sensörlere sadece kutu yerindeyken ve kapak açıldığında güç verilir.
- **Sokak lambası kontrolü**: RTC saatine göre 20:00–06:00 arası röle ile lamba yanar.
- **Raspberry Pi 5 sunucusu**: Python dinleyici, SQLite veritabanı, Flask web paneli. Hepsi systemd servisi olarak açılışta başlar.
- **Web paneli**: Leaflet/OpenStreetMap haritası, renk kodlu kartlar, doluluk çubuğu, kutu geçmişi, sessiz/çevrimdışı uyarıları.

---

## Sistem mimarisi

```mermaid
flowchart LR
    subgraph Saha
        TB1["TB-1<br/>ESP32-WROOM-32D"]
        TB2["TB-2<br/>ESP32-WROOM-32D"]
        TB3["TB-3<br/>ESP32-WROOM-32D"]
    end
    TB3 -. painlessMesh .-> TB2
    TB1 -. painlessMesh .-> BR
    TB2 -. painlessMesh .-> BR
    BR["Köprü<br/>ESP32-S3<br/>(mesh ROOT)"] -- "USB seri<br/>115200 baud" --> L
    subgraph PI["Raspberry Pi 5"]
        L["listener.py<br/>pyserial"] --> D[("SQLite<br/>data.db")]
        D --> W["web.py<br/>Flask :5000"]
    end
    W -- HTTP --> U["Tarayıcı<br/>harita + kartlar"]
```

<details>
<summary>Diğer diyagramlar</summary>

![Sistem mimarisi](docs/img/mimari.png)
![Kutu düğümü blok şeması](docs/img/dugum-blok-semasi.png)
![Mesh topolojisi](docs/img/mesh-topoloji.png)
![Veri akışı](docs/img/veri-akisi.png)

</details>

Raspberry Pi doğrudan mesh ağına katılamadığı için araya bir ESP32 köprü konuldu. Köprü ağın kök (root) düğümüdür ve ölçüm yapmaz. Mesh'ten gelen her mesajı tek satır hâlinde USB seri porta yazar.

---

## Donanım

| Bileşen | Adet | Görev |
|---|---|---|
| ESP32-WROOM-32D (DevKitC V1) | 3 | Kutu düğümleri (TB-1, TB-2, TB-3) |
| ESP32-S3 | 1 | Mesh köprüsü (root) |
| Raspberry Pi 5 | 1 | Dinleyici + veritabanı + web paneli |
| HC-SR04 ultrasonik sensör | 4 / kutu | Doluluk ölçümü |
| Hall efekt sensörü | 2 / kutu | Kutu varlığı ve kapak durumu |
| DS3231 RTC | 1 / kutu | Zaman damgası, gece/gündüz, "2 gündür açılmadı" takibi |
| 2 kanallı SSR röle modülü (active-low) | 1 / kutu | Kanal 1: sensör gücü, kanal 2: sokak lambası |
| 18650 Li-ion pil + güneş paneli | 1 / kutu | Şebekeden bağımsız besleme |
| MT3608 boost dönüştürücü | 1 / kutu | 3.7 V → 5 V (çıkışa tampon kondansatör eklendi) |

---

## Pin tablosu (kutu düğümü)

| Sinyal | ESP32 GPIO | Not |
|---|---|---|
| HC-SR04 #1 TRIG / ECHO | 5 / 4 | |
| HC-SR04 #2 TRIG / ECHO | 19 / 21 | |
| HC-SR04 #3 TRIG / ECHO | 22 / 23 | |
| HC-SR04 #4 TRIG / ECHO | 2 / 15 | |
| Hall – kutu varlığı | 36 | Kart üzerinde **VP** yazar, sadece giriş |
| Hall – kapak | 39 | Kart üzerinde **VN** yazar, sadece giriş |
| Röle 1 – sensör gücü | 14 | Active-low (LOW = açık) |
| Röle 2 – sokak lambası | 13 | Active-low (LOW = yanık) |
| DS3231 SDA | 16 | I2C |
| DS3231 SCL | 17 | I2C |
| DS3231 VCC | 3.3 V | 5 V verilmemeli |

Hall sensörleri LOW okuduğunda kutu **yerinde** / kapak **açık** kabul edilir.

---

## Durum kodları

| Kod | Durum | Ne zaman | Panel rengi |
|---|---|---|---|
| 0 | Normal | Aktif başka durum yok | Yeşil |
| 1 | Kutu dolu | 4 sensörün en az 3'ü ≤ 35 cm ölçtü | Kırmızı |
| 2 | Yabancı cisim | Bir sensörün önünde 5 dk boyunca ≤ 20 cm'de sabit cisim. O sensör devre dışı bırakılır | Sarı |
| 3 | Sensör hatası | Bir HC-SR04'ten echo dönmüyor (zaman aşımı) | Sarı |
| 4 | Kutu yerinde değil | Varlık hall sensörü kutuyu görmüyor | Sarı |
| 5 | Kapak 2 gündür açılmadı | Kutu kullanılmıyor ya da kapak sıkışmış olabilir | Sarı |
| 6 | Çalınma şüphesi | Kutu yok + kapak açık (bkz. [Bilinen sınırlamalar](#bilinen-sınırlamalar)) | Mor |
| 7 | RTC hatası | DS3231'e I2C üzerinden ulaşılamıyor | Sarı |

Kart rengi en kritik duruma göre seçilir: **mor (6) → kırmızı (1) → sarı (4, 7, 3, 2, 5) → yeşil (0)**.

---

## Çalışma mantığı

Kutu düğümleri **sürekli açık** (always-on) çalışır. Deep sleep denendi ama lamba rölesini ve hall okumalarını bozduğu için kaldırıldı (bkz. [Geliştirme süreci](#geliştirme-süreci)).

**Ölçüm kuralları (enerji tasarrufu):**

| Durum | Ne yapılır |
|---|---|
| Kutu yerinde değil | Sensörlere güç verilmez, kapak dinlenmez. Sadece durum 4 bildirilir |
| Kutu var, kapak kapalı | Ultrasonik ölçüm yapılmaz. Son bilinen doluluk ile "hayattayım" (heartbeat) mesajı gider |
| Kutu var, kapak açıldı | Röle ile sensörlere güç verilir, 4 sensör okunur (son ölçümden en az 60 sn geçtiyse) |
| Açılış (boot) | Referans için bir kez zorunlu ölçüm |

**Zamanlama (`node.ino` sabitleri):**

| Sabit | Değer | Anlamı |
|---|---|---|
| `REPORT_INTERVAL_SEC` | 120 sn | Mesh'e periyodik rapor. Test değeri, sahada 3600 sn (1 saat) planlandı |
| `MEASURE_COOLDOWN_SEC` | 60 sn | Kapak art arda açılırsa ölçümler arası en az süre |
| `LID_CHECK_INTERVAL` | 200 ms | Kapak hall sensörünü yoklama sıklığı |
| `LAMP_CHECK_INTERVAL` | 10 sn | Lamba (gece/gündüz) kontrolü |
| `OBSTACLE_TIME_SEC` | 300 sn | Yabancı cisim için bekleme süresi |
| `LID_NO_OPEN_DAYS` | 2 gün | Durum 5 eşiği |
| `NIGHT_START_HOUR` / `NIGHT_END_HOUR` | 20 / 6 | Lambanın yandığı saat aralığı |

Güç tarafında ESP32 80 MHz'e düşürüldü, WiFi gönderim gücü 8.5 dBm'e çekildi ve ölçüm sırasında sensör rölesi tek başına çalıştırılarak ani akım çekişi azaltıldı.

---

## Mesaj biçimi

Kutu → mesh (JSON, broadcast):

```json
{"id":"TB-1","statuses":[1],"full":3,"fillpct":75,"lamp":0,"night":0,"ts":1780573023}
```

| Alan | Açıklama |
|---|---|
| `id` | Kutu kimliği (`BOX_ID`) |
| `statuses` | Aktif durum kodları dizisi, hiçbiri yoksa `[0]` |
| `full` | 4 sensörden kaçının "dolu" ölçtüğü |
| `fillpct` | Doluluk yüzdesi (`full × 25`) |
| `lamp` / `night` | Lamba yanık mı / şu an gece mi (1/0) |
| `ts` | DS3231'den Unix zamanı (RTC yoksa gönderilmez) |

Köprü → Raspberry Pi (USB seri, satır satır):

```
MSG|<gönderen_mesh_id>|<json>
```

`MSG|` ile başlamayan satırlar köprünün kendi durum çıktısıdır (bağlı kutu sayısı, topoloji JSON'u vb.). Listener bunları `[BRIDGE]` etiketiyle loga yazar.

---

## Repo yapısı

```
.
├── firmware/
│   ├── node/node.ino                  # Kutu düğümü (TB-1/2/3 aynı kod, sadece BOX_ID değişir)
│   ├── bridge/bridge.ino              # Mesh köprüsü (ROOT), Pi'ye USB ile bağlı
│   └── tests/bridge_fake_sender/      # Mesh olmadan Pi tarafını test etmek için sahte köprü
├── raspberry-pi/
│   ├── listener.py                    # Seri portu dinler, mesajları ayrıştırır, DB'ye yazar
│   ├── db.py                          # SQLite şeması ve sorgular
│   ├── web.py                         # Flask web paneli + REST API
│   ├── boxes.json                     # Kutu adı, mahalle, koordinat
│   ├── requirements.txt
│   └── systemd/                       # cop-listener.service, cop-web.service
└── docs/img/                          # Diyagramlar ve panel görüntüsü
```

---

## Kurulum

### 1. Firmware (Arduino IDE)

**Kart paketi:** ESP32 by Espressif, **sürüm 3.0.7**. 3.1.x ve sonrası painlessMesh ile ESP32-S3'te çöküyor, bkz. sorun #9.

**Kütüphaneler:**

| Kütüphane | Not |
|---|---|
| painlessMesh | Kütüphane yöneticisinden |
| AsyncTCP | Yöneticide uyumlu sürüm bulunamadı, GitHub'dan zip olarak indirilip eklendi |
| ArduinoJson | painlessMesh bağımlılığı |
| RTClib | DS3231 için (Adafruit) |

**Kutu düğümü (`firmware/node/node.ino`):**

1. `BOX_ID` değerini kutuya göre ayarla: `"TB-1"`, `"TB-2"` veya `"TB-3"`.
2. **İlk yüklemede RTC saatini kur:** Bilgisayar saatinin doğru olduğundan emin ol, `// #define FORCE_RTC_SET` satırının başındaki `//` işaretini kaldır, derle ve yükle. Seri monitörde doğru saati gördükten sonra satırı tekrar yoruma al ve bir kez daha yükle. Yoruma almazsan her resette saat derleme anına geri döner.
3. Mesh adı ve şifresi (`MESH_PREFIX`, `MESH_PASSWORD`) köprüyle aynı olmalı. Kendi kurulumunda varsayılan şifreyi değiştir.

**Köprü (`firmware/bridge/bridge.ino`):** ESP32-S3'e yükle ve USB ile Raspberry Pi'ye bağla.

### 2. Raspberry Pi 5

```bash
# Gerekli paketler
sudo apt install python3-flask python3-serial sqlite3
sudo usermod -aG dialout $USER        # seri port izni (oturumu kapatıp aç)

# Dosyalar
mkdir -p ~/cop_kutusu
cp raspberry-pi/*.py raspberry-pi/boxes.json ~/cop_kutusu/
cd ~/cop_kutusu
python3 db.py                          # veritabanını oluşturur

# Elle deneme
python3 listener.py                    # bir terminalde
python3 web.py                         # diğerinde → http://<pi-ip>:5000
```

> Dosya yolları `db.py` (`DB_PATH`) ve servis dosyalarında `/home/samet/cop_kutusu` olarak geçiyor. Farklı kullanıcı adı kullanıyorsan bu yolları değiştir.

**Otomatik başlatma (systemd):**

```bash
sudo cp raspberry-pi/systemd/*.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now cop-listener cop-web
```

`listener.py` köprünün portunu kendisi bulur (`/dev/ttyACM*` ve `/dev/ttyUSB*`). Bağlantı koparsa 5 saniyede bir yeniden dener.

**Kutu konumları:** `boxes.json` içindeki koordinatlar Malatya için örnek değerlerdir. Gerçek konumları girip sayfayı yenilemek yeterli.

---

## Test

**Donanım olmadan (sanal seri port):**

```bash
socat -d -d pty,raw,echo=0 pty,raw,echo=0      # iki /dev/pts/N verir
# listener'ı birine bağla, diğerine elle mesaj yaz:
echo 'MSG|2847291|{"id":"TB-1","statuses":[1],"fillpct":75,"ts":1780573023}' > /dev/pts/N
```

**Mesh olmadan, gerçek köprüyle:** `firmware/tests/bridge_fake_sender` sketch'ini köprüye yükle. 5 saniyede bir sırayla TB-1/2/3 adına rastgele durum gönderir.

**Sık kullanılan komutlar:**

| Komut | Ne işe yarar |
|---|---|
| `sudo journalctl -u cop-listener -f` | Canlı log (`[RX]`, `[DB]`, `[BRIDGE]` satırları) |
| `sudo systemctl status cop-listener cop-web` | Servisler çalışıyor mu |
| `ls /dev/ttyUSB* /dev/ttyACM*` | Köprü hangi portta |
| `stty -F /dev/ttyUSB0 115200 && cat /dev/ttyUSB0` | Ham seri çıktıyı izle (önce servisi durdur) |
| `sqlite3 ~/cop_kutusu/data.db "SELECT * FROM box_state;"` | Kutuların son durumu |
| `curl -s localhost:5000/api/boxes` | API çıktısı |

---

## Web paneli ve REST API

Panel 30 saniyede bir kendini yeniler. 15 dakikadır veri gelmeyen kutu "sessiz", 1 saattir gelmeyen "çevrimdışı" olarak işaretlenir. Karta tıklayınca kutunun son 20 kaydı açılır.

| Uç nokta | Döndürdüğü |
|---|---|
| `GET /` | Panel (HTML) |
| `GET /api/boxes` | Tüm kutuların güncel durumu + `boxes.json` bilgileri |
| `GET /api/full` | Dolu kutular (toplama listesi) |
| `GET /api/problems` | Sorunlu kutular |
| `GET /api/box/<id>/history` | Kutunun son 20 mesajı |

---

## Geliştirme süreci

**Başlangıç tasarımı (Mayıs 2026 öncesi).** İlk sürümde kutular EBYTE E220-900T22D LoRa modülleriyle haberleşiyor, aralarında gradient routing ile köprü kuracak, enerji için deep sleep'te bekleyip kapak hall sensörüyle uyanıyordu. Ölçüm, durum tespiti ve LoRa'dan yayın hazırdı. Eksik kalan kısım gradient routing'di.

**LoRa'dan ESP-MESH'e (13 Mayıs).** Testlerde LoRa yayınlarının kabaca 10'da 1'i alıcıya ulaşmıyordu. Tek seferlik bir "dolu" ya da "çalındı" mesajının kaybolması kabul edilemezdi. Danışman da gradient routing'in proje süresine sığmayacağını söyleyince WiFi tabanlı **painlessMesh**'e geçildi. Raspberry Pi mesh'e katılamadığı için Pi'ye USB ile bağlı bir **köprü ESP32** eklendi.

**Mesh testleri.** 3 kutu + 1 köprüyle laptop üzerinde denendi. İlk denemede uzak kutu, aradaki kutuyu aracı olarak kullanmadı. Sebebi, painlessMesh'in varsayılan olarak düz (flat) ağ kurmasıydı. Köprüye `setRoot(true)` + `setContainsRoot(true)`, kutulara `setContainsRoot(true)` eklenince ağaç topolojisi oluştu. Sahada yürüyerek yapılan testte `subConnectionJson` çıktısı `uzak kutu → ara kutu → köprü` yolunu gösterdi ve çok sıçramalı iletim doğrulandı.

**Deep sleep'ten always-on'a.** Saat başı senkron uyanıp 1 dakika mesh kurma tasarımı yazıldı (testte 2 dakikada bir). Ancak deep sleep'te GPIO'lar boşa düştüğü için lamba rölesi bırakılıyordu. Kapak açık kaldığında uyan-uyu döngüsüne girilip lamba yanıp sönüyordu. Danışman 3 kutuluk prototipte akım tüketiminin önemsiz olduğunu belirtti. Kod deep sleep olmadan, eski sürüm temel alınarak baştan yazıldı.

**Güç sorunları.** Röle modülünün active-low olduğu fark edildi (sinyal pinine GND verince tetikleniyor). Röle başlangıçta yüksek akım çektiği için iki kanalın aynı anda açılması engellendi, ölçüm sırasında lamba kapatıldı. ESP'den tiz ses gelip sürekli resetlenmesinin sebebi brown-out'tu. Laptoptan beslenince sorun kayboldu. Bu, MT3608'in 18650'den 5 V'a çıkarken yeterli akımı veremediğini gösterdi. Çıkışa kondansatör eklenerek çözüldü. RTC'deki I2C NACK hatalarının sebebi SDA–SCL arasındaki kısa devreydi.

**Raspberry Pi tarafı (16–17 Mayıs).** SQLite + Flask + USB seri mimarisi seçildi. Kutular henüz hazır olmadığı için `socat` ile sanal port ve `bridge_fake_sender` sketch'iyle uçtan uca test edildi. Sırasıyla dinleyici, veritabanı, web paneli (harita, kartlar, geçmiş penceresi, sessizlik rozetleri), `boxes.json` ve systemd servisleri kuruldu.

**Tüm parçalarla entegrasyon (20 Mayıs).** Kalan malzemeler gelince ESP32-S3 köprü `tcp_alloc` assert hatasıyla sürekli yeniden başlamaya girdi. ESP32 kart paketi 3.0.7'ye düşürülünce çözüldü. Köprünün bir seferinde `/dev/ttyUSB1` olarak gelmesi üzerine listener'a otomatik port bulma eklendi. Mesajlar tek durumdan çoklu duruma (`statuses` dizisi) geçti ve doluluk yüzdesi, lamba ve gece bilgileri eklendi.

**RTC ve ölçüm koşulları (1–4 Haziran).** Üç kutunun RTC saatleri yanlıştı. TB-2/TB-1 her açılışta saati derleme anına çekiyordu, TB-3 ise hiç ayarlanmadığı için 2000 yılını gösteriyordu. Kontrollü tek seferlik ayar için `FORCE_RTC_SET` eklendi. TB-3'teki `[RTC] HATA`, kapak kapanınca I2C kablosunun yerinden oynamasından kaynaklanıyordu. Bu yazılım değil, bağlantı sorunuydu. Son olarak ultrasonik ölçüm "kutu yerinde + kapak açık" koşuluna bağlandı.

**Dokümantasyon (5–8 Haziran).** Teknik doküman, literatür taraması ve kaynakça hazırlandı, Pi'deki son kod sürümleri toparlandı.

---

## Karşılaşılan sorunlar ve çözümleri

| # | Sorun | Sebep | Çözüm |
|---|---|---|---|
| 1 | LoRa mesajlarının ~%10'u kayboluyor | Tek yönlü yayın, alındı onayı yok | painlessMesh (WiFi mesh) ile değiştirildi |
| 2 | painlessMesh derlenmiyor | AsyncTCP bağımlılığı | AsyncTCP GitHub'dan elle kuruldu |
| 3 | Uzak kutu, ara kutuyu köprü olarak kullanmıyor | Varsayılan flat mesh | Köprüde `setRoot(true)` + `setContainsRoot(true)`, kutularda `setContainsRoot(true)` |
| 4 | Deep sleep'te lamba sönüyor, kapak açıkken uyan-uyu döngüsü | Uykuda GPIO'lar boşa düşüyor | Deep sleep kaldırıldı, always-on mimari |
| 5 | Röle ters çalışıyor | Modül active-low | Aktif etmek için pin LOW yapılıyor |
| 6 | Röle açılırken ESP resetleniyor | Röle bobininin ani akımı | Aynı anda tek kanal, ölçümde lamba kapalı |
| 7 | Tiz ses + sürekli reset (brown-out) | MT3608 3.7 V girişte yeterli akım vermiyor | Çıkışa tampon kondansatör eklendi |
| 8 | DS3231 I2C NACK hataları | SDA–SCL kısa devresi | Kablolama düzeltildi |
| 9 | ESP32-S3 köprü sürekli yeniden başlıyor (`tcp_alloc` assert) | painlessMesh ↔ ESP32 core 3.1+ uyumsuzluğu | Kart paketi **3.0.7**'ye düşürüldü |
| 10 | `cat /dev/ttyUSB0` boş görünüyor | Port baud hızı ayarlı değil | `stty -F /dev/ttyUSB0 115200` |
| 11 | `journalctl`'de listener logu yok | Python çıktısı tamponlanıyor | Servise `Environment=PYTHONUNBUFFERED=1` |
| 12 | Servis 36 kez yeniden başladı | Pi'ye bozuk kopyalanmış `listener.py` | Dosya yeniden yazıldı |
| 13 | Köprü bazen `/dev/ttyUSB1` oluyor | Linux port numarası takma sırasına göre değişiyor | `listener.py` portu otomatik buluyor (`find_port`) |
| 14 | TB-1/TB-2 RTC saati yanlış | `rtc.adjust()` her açılışta derleme saatini yazıyordu | Ayar `FORCE_RTC_SET` ile tek seferliğe bağlandı |
| 15 | TB-3 RTC 2000 yılını gösteriyor | RTC hiç ayarlanmamış | Aynı `FORCE_RTC_SET` yöntemi |
| 16 | TB-3 `[RTC] HATA` | Kapak kapanınca I2C kablosu oynuyor | Fiziksel bağlantı sağlamlaştırıldı |
| 17 | Kodda GPIO 36/39 var, kartta yok | Kartta VP/VN olarak etiketli | Bağlantı doğru, değişiklik gerekmedi |

---

## Bilinen sınırlamalar

- **Durum 6 (çalınma şüphesi) son firmware'de tetiklenmiyor.** Enerji tasarrufu güncellemesinde "kutu yerinde değil" dalı kapak okunmadan erken döndüğü için `kutu yok + kapak açık` kontrolü artık çalışmıyor. Web paneli ve veritabanı durum 6'yı destekliyor. Firmware'de bu kontrol `if (!binPresent)` bloğunun içine geri eklenmeli.
- `REPORT_INTERVAL_SEC` hâlâ test değerinde (120 sn).
- Kutu kimliği firmware'de sabit (`BOX_ID`). Sahaya yeni kutu eklerken WiFi portalı üzerinden kimlik/mesh bilgisi girme fikri konuşuldu, uygulanmadı.
- Panelde kullanıcı girişi yok. Yerel ağda çalışacak şekilde tasarlandı.

**Gelecek çalışmalar:** Daha fazla düğümle saha denemesi, doluluk geçmişinden tahmin ve toplama rotası optimizasyonu, e-posta/SMS bildirimi, ölçülmüş enerji bütçesine göre güç optimizasyonu.

---

## Geliştirenler

**Proje ekibi**

- Devrim Daşkıran
- Abdulsamet Korkmaz
- Arda Kora
- Bedirhan Omurca
- Yiğitcan Arka

**Danışman ve değerlendiren öğretim elemanları**

- Yakup Kılıçarslan (danışman)
- Recep Yavuz Turan
- Adem Yavuz Vural
- Memduh Emrah Özcan
- Sevcan Turan

Bitirme projesi · Çanakkale Onsekiz Mart Üniversitesi · Elektronik ve Otomasyon / Mekatronik Programı · 2026
