// =============================================
// Akilli Cop Kutusu - BRIDGE (Sunucu Tarafi)
// painlessMesh ROOT - Surekli acik kalir
// Laptopa/Pi'ye USB ile bagli
// Tum kutu mesajlarini Serial'a yazar
// =============================================
#include "painlessMesh.h"
#define MESH_PREFIX     "BinMesh"
#define MESH_PASSWORD   "binmesh1234"
#define MESH_PORT       5555
Scheduler userScheduler;
painlessMesh mesh;
// Her 5 saniyede HELLO yayini (kutular bridge'i tanisin)
Task taskAnnounce(TASK_SECOND * 5, TASK_FOREVER, []() {
  String msg = "BRIDGE_HELLO";
  mesh.sendBroadcast(msg);
});
// Her 30 saniyede durum yazdir
Task taskPrintStatus(TASK_SECOND * 30, TASK_FOREVER, []() {
  Serial.println();
  Serial.println("========== BRIDGE DURUMU ==========");
  Serial.printf("Bridge MESH ID   : %u\n", mesh.getNodeId());
  
  auto nodes = mesh.getNodeList(false);
  Serial.printf("Bagli kutu sayisi: %d\n", nodes.size());
  
  Serial.print("Kutu ID'leri     : ");
  for (auto &n : nodes) {
    Serial.printf("%u ", n);
  }
  Serial.println();
  
  String topo = mesh.subConnectionJson(false);
  Serial.print("Topoloji JSON    : ");
  Serial.println(topo);
  Serial.println("===================================");
  Serial.println();
});
void receivedCallback(uint32_t from, String &msg) {
  if (msg.indexOf("BRIDGE_HELLO") >= 0) return;
  
  // Pi tarafinin kolay parse etmesi icin tek satir format
  // Format: MSG|<mesh_id>|<json_payload>
  Serial.print("MSG|");
  Serial.print(from);
  Serial.print("|");
  Serial.println(msg);
}
void newConnectionCallback(uint32_t nodeId) {
  Serial.printf("[MESH] Yeni kutu baglandi: %u\n", nodeId);
}
void changedConnectionCallback() {
  Serial.println("[MESH] Baglantilar degisti");
}
void nodeTimeAdjustedCallback(int32_t offset) {
  Serial.printf("[MESH] Zaman senkron offset: %d\n", offset);
}
void setup() {
  Serial.begin(115200);
  delay(300);
  
  Serial.println();
  Serial.println("======================================");
  Serial.println("  BRIDGE (ROOT) - Surekli Acik");
  Serial.println("======================================");
  
  mesh.setDebugMsgTypes(ERROR | STARTUP);
  mesh.init(MESH_PREFIX, MESH_PASSWORD, &userScheduler, MESH_PORT);
  
  mesh.setRoot(true);
  mesh.setContainsRoot(true);
  
  mesh.onReceive(&receivedCallback);
  mesh.onNewConnection(&newConnectionCallback);
  mesh.onChangedConnections(&changedConnectionCallback);
  mesh.onNodeTimeAdjusted(&nodeTimeAdjustedCallback);
  
  userScheduler.addTask(taskAnnounce);
  taskAnnounce.enable();
  userScheduler.addTask(taskPrintStatus);
  taskPrintStatus.enable();
  
  Serial.printf("[INIT] Bridge basladi. MESH ID: %u (ROOT)\n", mesh.getNodeId());
  Serial.println("[INIT] Kutu mesajlari bekleniyor...");
}
void loop() {
  mesh.update();
}
