"""
web.py — Flask web arayuzu
Coklu durum + Doluluk bari + Lamba ikonu + Tooltip
"""
import json
import os
import time
from flask import Flask, render_template_string, jsonify
import db

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BOXES_JSON_PATH = os.path.join(BASE_DIR, "boxes.json")

WARN_SECONDS = 15 * 60
OFFLINE_SECONDS = 60 * 60


STATUS_COLOR = {
    0: "ok",
    1: "full",
    2: "warn",
    3: "warn",
    4: "warn",
    5: "warn",
    6: "alert",
    7: "warn",
}

COLOR_PRIORITY = {
    "alert": 0,
    "full": 1,
    "warn": 2,
    "ok": 3,
    "offline": 4,
}


def load_boxes_meta():
    try:
        with open(BOXES_JSON_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as e:
        print(f"[boxes.json] JSON hatasi: {e}")
        return {}


def time_ago(ts):
    if ts is None:
        return "—"
    diff = int(time.time()) - ts
    if diff < 60:
        return f"{diff} sn once"
    if diff < 3600:
        return f"{diff // 60} dk once"
    if diff < 86400:
        return f"{diff // 3600} sa once"
    return f"{diff // 86400} gun once"


def silence_level(last_seen_at):
    if last_seen_at is None:
        return 2
    diff = int(time.time()) - last_seen_at
    if diff >= OFFLINE_SECONDS:
        return 2
    if diff >= WARN_SECONDS:
        return 1
    return 0


def most_critical_color(statuses):
    if not statuses:
        return "ok"
    colors = [STATUS_COLOR.get(s, "warn") for s in statuses]
    return min(colors, key=lambda c: COLOR_PRIORITY.get(c, 99))


TEMPLATE = """
<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cop Kutusu Yonetim Paneli</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
      integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY="
      crossorigin=""/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
        integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo="
        crossorigin=""></script>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, system-ui, sans-serif; background: #f4f6f8; color: #222; padding: 20px; }
  h1 { font-size: 22px; margin-bottom: 6px; }
  .subtitle { color: #666; font-size: 13px; margin-bottom: 24px; }

  .tabs { display: flex; gap: 4px; margin-bottom: 16px; border-bottom: 2px solid #e0e4e8; }
  .tab { padding: 10px 18px; cursor: pointer; border: none; background: none; font-size: 14px; font-weight: 500; color: #666; border-bottom: 2px solid transparent; margin-bottom: -2px; }
  .tab.active { color: #2c3e50; border-bottom-color: #3498db; }

  /* Tooltip destegi */
  .summary { display: flex; gap: 12px; margin-bottom: 20px; flex-wrap: wrap; }
  .stat {
    background: #fff; padding: 12px 18px; border-radius: 8px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.06);
    position: relative; cursor: help;
  }
  .stat .num { font-size: 24px; font-weight: 700; }
  .stat .lbl { font-size: 12px; color: #666; text-transform: uppercase; letter-spacing: 0.5px; }

  .stat .tooltip {
    visibility: hidden;
    opacity: 0;
    position: absolute;
    bottom: calc(100% + 8px);
    left: 50%;
    transform: translateX(-50%);
    background: #2c3e50;
    color: #fff;
    padding: 8px 12px;
    border-radius: 6px;
    font-size: 12px;
    white-space: nowrap;
    z-index: 100;
    transition: opacity 0.2s;
    max-width: 280px;
    white-space: normal;
    min-width: 120px;
    text-align: left;
    line-height: 1.5;
  }
  .stat .tooltip::after {
    content: '';
    position: absolute;
    top: 100%;
    left: 50%;
    transform: translateX(-50%);
    border: 6px solid transparent;
    border-top-color: #2c3e50;
  }
  .stat:hover .tooltip { visibility: visible; opacity: 1; }
  .stat .tooltip.empty { font-style: italic; color: #bbb; }

  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 14px; }
  .card { background: #fff; border-radius: 10px; padding: 16px; border-left: 5px solid #ccc; box-shadow: 0 1px 3px rgba(0,0,0,0.06); cursor: pointer; transition: transform 0.1s, box-shadow 0.1s; }
  .card:hover { transform: translateY(-2px); box-shadow: 0 4px 12px rgba(0,0,0,0.1); }
  .card.ok      { border-left-color: #2ecc71; }
  .card.full    { border-left-color: #e74c3c; }
  .card.warn    { border-left-color: #f39c12; }
  .card.alert   { border-left-color: #9b59b6; }
  .card.offline { border-left-color: #7f8c8d; opacity: 0.7; }

  .box-header {
    display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 4px;
  }
  .box-id { font-size: 18px; font-weight: 600; }
  .box-icons { display: flex; gap: 6px; font-size: 18px; }
  .icon-night, .icon-lamp-on, .icon-lamp-off { cursor: help; }
  .box-name { font-size: 13px; color: #888; margin-bottom: 10px; }

  /* Doluluk bari */
  .fill-section { margin-bottom: 12px; }
  .fill-label {
    display: flex; justify-content: space-between;
    font-size: 12px; color: #555; margin-bottom: 4px;
  }
  .fill-pct { font-weight: 600; font-size: 13px; }
  .fill-bar {
    width: 100%; height: 8px; background: #e9ecef;
    border-radius: 4px; overflow: hidden;
  }
  .fill-fill {
    height: 100%;
    background: linear-gradient(90deg, #2ecc71, #f39c12, #e74c3c);
    transition: width 0.3s;
  }

  /* Aktif durumlar */
  .statuses-list { margin-bottom: 10px; }
  .status-line { font-size: 14px; padding: 4px 0; display: flex; align-items: center; gap: 6px; }
  .status-line .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
  .status-line.ok      { color: #2ecc71; } .status-line.ok      .dot { background: #2ecc71; }
  .status-line.full    { color: #e74c3c; font-weight: 600; } .status-line.full    .dot { background: #e74c3c; }
  .status-line.warn    { color: #d68910; } .status-line.warn    .dot { background: #f39c12; }
  .status-line.alert   { color: #8e44ad; font-weight: 600; } .status-line.alert   .dot { background: #9b59b6; }
  .status-line.offline { color: #7f8c8d; } .status-line.offline .dot { background: #7f8c8d; }

  .meta { font-size: 12px; color: #888; line-height: 1.6; border-top: 1px solid #f0f0f0; padding-top: 8px; }

  .silence-badge { display: inline-block; font-size: 10px; padding: 2px 6px; border-radius: 4px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.5px; margin-left: 6px; }
  .silence-badge.warn    { background: #fff3cd; color: #856404; }
  .silence-badge.offline { background: #f8d7da; color: #721c24; }

  #map { height: 600px; border-radius: 10px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); }

  .modal-overlay { display: none; position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.5); z-index: 1000; align-items: center; justify-content: center; padding: 20px; }
  .modal-overlay.active { display: flex; }
  .modal { background: #fff; border-radius: 12px; max-width: 600px; width: 100%; max-height: 85vh; overflow: hidden; display: flex; flex-direction: column; }
  .modal-header { padding: 16px 20px; border-bottom: 1px solid #e0e4e8; display: flex; justify-content: space-between; align-items: center; }
  .modal-header h2 { font-size: 18px; }
  .modal-close { background: none; border: none; font-size: 24px; cursor: pointer; color: #888; line-height: 1; }
  .modal-body { padding: 20px; overflow-y: auto; flex: 1; }

  .history-item { padding: 10px 0; border-bottom: 1px solid #f0f0f0; display: flex; justify-content: space-between; align-items: center; }
  .history-item:last-child { border-bottom: none; }
  .history-status { font-weight: 500; display: flex; align-items: center; gap: 6px; }
  .history-status .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; }
  .history-status.ok      { color: #2ecc71; } .history-status.ok      .dot { background: #2ecc71; }
  .history-status.full    { color: #e74c3c; } .history-status.full    .dot { background: #e74c3c; }
  .history-status.warn    { color: #d68910; } .history-status.warn    .dot { background: #f39c12; }
  .history-status.alert   { color: #8e44ad; } .history-status.alert   .dot { background: #9b59b6; }
  .history-time { font-size: 12px; color: #888; }

  .empty { text-align: center; padding: 40px; color: #999; }

  .view { display: none; }
  .view.active { display: block; }
</style>
</head>
<body>
  <h1>🗑️ Cop Kutusu Yonetim Paneli</h1>
  <p class="subtitle">Otomatik yenileme: 30 sn · Son guncelleme: {{ now }}</p>

  <div class="summary">
    <div class="stat">
      <div class="num">{{ total }}</div>
      <div class="lbl">Toplam Kutu</div>
      <div class="tooltip {% if not box_list_all %}empty{% endif %}">
        {% if box_list_all %}{{ box_list_all }}{% else %}Henuz kutu yok{% endif %}
      </div>
    </div>
    <div class="stat">
      <div class="num" style="color:#e74c3c">{{ full_count }}</div>
      <div class="lbl">Dolu</div>
      <div class="tooltip {% if not box_list_full %}empty{% endif %}">
        {% if box_list_full %}{{ box_list_full }}{% else %}Dolu kutu yok{% endif %}
      </div>
    </div>
    <div class="stat">
      <div class="num" style="color:#f39c12">{{ problem_count }}</div>
      <div class="lbl">Sorunlu</div>
      <div class="tooltip {% if not box_list_problem %}empty{% endif %}">
        {% if box_list_problem %}{{ box_list_problem }}{% else %}Sorunlu kutu yok{% endif %}
      </div>
    </div>
    <div class="stat">
      <div class="num" style="color:#7f8c8d">{{ offline_count }}</div>
      <div class="lbl">Ofline/Sessiz</div>
      <div class="tooltip {% if not box_list_offline %}empty{% endif %}">
        {% if box_list_offline %}{{ box_list_offline }}{% else %}Tum kutular cevrimici{% endif %}
      </div>
    </div>
    <div class="stat">
      <div class="num" style="color:#2ecc71">{{ ok_count }}</div>
      <div class="lbl">Normal</div>
      <div class="tooltip {% if not box_list_ok %}empty{% endif %}">
        {% if box_list_ok %}{{ box_list_ok }}{% else %}Normal kutu yok{% endif %}
      </div>
    </div>
  </div>

  <div class="tabs">
    <button class="tab active" onclick="switchView('cards', event)">Kartlar</button>
    <button class="tab" onclick="switchView('map', event)">Harita</button>
  </div>

  <div id="view-cards" class="view active">
    {% if boxes %}
    <div class="grid">
      {% for box in boxes %}
      <div class="card {{ box.color }}" onclick="showHistory('{{ box.box_id }}', '{{ box.display_name }}')">
        <div class="box-header">
          <div class="box-id">
            {{ box.box_id }}
            {% if box.silence == 1 %}<span class="silence-badge warn">Sessiz</span>{% endif %}
            {% if box.silence == 2 %}<span class="silence-badge offline">Ofline</span>{% endif %}
          </div>
          <div class="box-icons">
            {% if box.night == 1 %}
              <span class="icon-night" title="Gece modu">🌙</span>
            {% elif box.night == 0 %}
              <span class="icon-night" title="Gunduz modu">☀️</span>
            {% endif %}
            {% if box.lamp == 1 %}
              <span class="icon-lamp-on" title="Lamba ACIK">💡</span>
            {% elif box.lamp == 0 %}
              <span class="icon-lamp-off" title="Lamba KAPALI" style="opacity:0.3">💡</span>
            {% endif %}
          </div>
        </div>
        <div class="box-name">{{ box.display_name }}</div>

        {% if box.fillpct is not none and box.silence != 2 %}
        <div class="fill-section">
          <div class="fill-label">
            <span>Doluluk</span>
            <span class="fill-pct">%{{ box.fillpct }}</span>
          </div>
          <div class="fill-bar">
            <div class="fill-fill" style="width: {{ box.fillpct }}%"></div>
          </div>
        </div>
        {% endif %}

        <div class="statuses-list">
          {% if box.silence == 2 %}
            <div class="status-line offline"><span class="dot"></span>Veri yok / Ofline</div>
          {% else %}
            {% for s in box.status_items %}
            <div class="status-line {{ s.color }}"><span class="dot"></span>{{ s.name }}</div>
            {% endfor %}
          {% endif %}
        </div>

        <div class="meta">
          Son veri: {{ box.last_seen_str }}<br>
          Mahalle: {{ box.neighborhood or '—' }}<br>
          Mesh node: {{ box.mesh_from or '—' }}
        </div>
      </div>
      {% endfor %}
    </div>
    {% else %}
    <div class="empty">
      Henuz hicbir kutudan veri alinmadi.
    </div>
    {% endif %}
  </div>

  <div id="view-map" class="view">
    <div id="map"></div>
  </div>

  <div class="modal-overlay" id="modal" onclick="if(event.target===this) closeModal()">
    <div class="modal">
      <div class="modal-header">
        <h2 id="modal-title">Gecmis</h2>
        <button class="modal-close" onclick="closeModal()">×</button>
      </div>
      <div class="modal-body" id="modal-body">
        Yukleniyor...
      </div>
    </div>
  </div>

<script>
const STATUS_NAMES = {{ status_names_json|safe }};
const STATUS_COLOR = {{ status_color_json|safe }};
const BOXES_DATA = {{ boxes_json|safe }};

let mapInstance = null;

function switchView(name, ev) {
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.getElementById('view-' + name).classList.add('active');
  if (ev) ev.target.classList.add('active');

  if (name === 'map') initMap();
}

function initMap() {
  if (mapInstance) {
    setTimeout(() => mapInstance.invalidateSize(), 100);
    return;
  }

  const located = BOXES_DATA.filter(b => b.lat && b.lon);
  let centerLat = 38.355, centerLon = 38.310;
  if (located.length > 0) {
    centerLat = located.reduce((s,b) => s + b.lat, 0) / located.length;
    centerLon = located.reduce((s,b) => s + b.lon, 0) / located.length;
  }

  mapInstance = L.map('map').setView([centerLat, centerLon], 13);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution: '© OpenStreetMap contributors',
    maxZoom: 19
  }).addTo(mapInstance);

  const colorMap = {
    'ok': '#2ecc71', 'full': '#e74c3c', 'warn': '#f39c12',
    'alert': '#9b59b6', 'offline': '#7f8c8d'
  };

  BOXES_DATA.forEach(box => {
    if (!box.lat || !box.lon) return;
    const color = colorMap[box.color] || '#7f8c8d';
    const marker = L.circleMarker([box.lat, box.lon], {
      radius: 12, fillColor: color, color: '#fff',
      weight: 2, opacity: 1, fillOpacity: 0.9
    }).addTo(mapInstance);

    let statusList = '';
    if (box.silence === 2) {
      statusList = '<span style="color:#7f8c8d">● Veri yok</span>';
    } else if (box.status_items && box.status_items.length > 0) {
      statusList = box.status_items.map(s =>
        `<span style="color:${colorMap[s.color]||'#888'}">● ${s.name}</span>`
      ).join('<br>');
    }

    let extraInfo = '';
    if (box.fillpct !== null && box.fillpct !== undefined) {
      extraInfo += `<br>Doluluk: %${box.fillpct}`;
    }
    if (box.lamp !== null && box.lamp !== undefined) {
      extraInfo += `<br>Lamba: ${box.lamp ? 'ACIK 💡' : 'KAPALI'}`;
    }

    const popupHtml = `
      <b>${box.box_id}</b> — ${box.display_name}<br>
      ${statusList}${extraInfo}<br>
      <small>${box.last_seen_str}</small><br>
      <a href="#" onclick="showHistory('${box.box_id}','${box.display_name}');return false;">Gecmisi gor</a>
    `;
    marker.bindPopup(popupHtml);
  });
}

async function showHistory(boxId, displayName) {
  document.getElementById('modal-title').textContent = `${boxId} — ${displayName}`;
  document.getElementById('modal-body').innerHTML = 'Yukleniyor...';
  document.getElementById('modal').classList.add('active');

  try {
    const resp = await fetch(`/api/box/${boxId}/history`);
    const items = await resp.json();
    if (items.length === 0) {
      document.getElementById('modal-body').innerHTML = '<div class="empty">Henuz gecmis yok.</div>';
      return;
    }

    let html = '';
    items.forEach(item => {
      const statusName = STATUS_NAMES[item.status] || `Bilinmeyen(${item.status})`;
      const colorClass = STATUS_COLOR[item.status] || 'warn';
      const dt = new Date(item.received_at * 1000);
      const dtStr = dt.toLocaleString('tr-TR');
      html += `
        <div class="history-item">
          <span class="history-status ${colorClass}"><span class="dot"></span>${statusName}</span>
          <span class="history-time">${dtStr}</span>
        </div>
      `;
    });
    document.getElementById('modal-body').innerHTML = html;
  } catch (err) {
    document.getElementById('modal-body').innerHTML = `<div class="empty">Hata: ${err.message}</div>`;
  }
}

function closeModal() {
  document.getElementById('modal').classList.remove('active');
}

document.addEventListener('keydown', e => {
  if (e.key === 'Escape') closeModal();
});

setTimeout(() => location.reload(), 30000);
</script>
</body>
</html>
"""


def enrich_box(box, meta):
    box_id = box["box_id"]
    info = meta.get(box_id, {})

    statuses = box.get("statuses") or [box.get("status", 0)]
    if not isinstance(statuses, list):
        statuses = [statuses]
    box["statuses"] = statuses

    box["status_items"] = []
    for s in statuses:
        box["status_items"].append({
            "code": s,
            "name": db.STATUS_NAMES.get(s, f"Bilinmeyen({s})"),
            "color": STATUS_COLOR.get(s, "warn"),
        })

    box["status_name"] = box["status_items"][0]["name"] if box["status_items"] else "—"

    box["last_seen_str"] = time_ago(box.get("last_seen_at"))
    box["display_name"] = info.get("name", "—")
    box["neighborhood"] = info.get("neighborhood", "")
    box["lat"] = info.get("lat")
    box["lon"] = info.get("lon")

    sil = silence_level(box.get("last_seen_at"))
    box["silence"] = sil
    if sil == 2:
        box["color"] = "offline"
    else:
        box["color"] = most_critical_color(statuses)

    return box


def box_names_str(boxes):
    """Tooltip icin: TB-1 (Merkez), TB-2 (...) gibi virgulle ayrilmis liste."""
    items = []
    for b in boxes:
        name = b.get("display_name", "")
        if name and name != "—":
            items.append(f"{b['box_id']} ({name})")
        else:
            items.append(b["box_id"])
    return ", ".join(items)


@app.route("/")
def index():
    meta = load_boxes_meta()
    boxes = db.get_all_boxes()

    for b in boxes:
        enrich_box(b, meta)

    seen_ids = {b["box_id"] for b in boxes}
    for box_id, info in meta.items():
        if box_id not in seen_ids:
            ghost = {
                "box_id": box_id, "status": 0, "statuses": [0],
                "fillpct": None, "lamp": None, "night": None,
                "last_box_ts": None, "last_seen_at": None, "mesh_from": None,
            }
            enrich_box(ghost, meta)
            ghost["color"] = "offline"
            ghost["silence"] = 2
            boxes.append(ghost)

    def sort_key(b):
        statuses = b["statuses"]
        if b["silence"] == 2:
            return (10, b["box_id"])
        if 6 in statuses:
            return (0, b["box_id"])
        if 1 in statuses:
            return (1, b["box_id"])
        if any(s > 1 for s in statuses):
            return (2, b["box_id"])
        return (3, b["box_id"])
    boxes.sort(key=sort_key)

    # Kategorize et (tooltip icin)
    all_boxes = boxes
    full_boxes = [b for b in boxes if 1 in b["statuses"] and b["silence"] != 2]
    problem_boxes = [b for b in boxes if any(s > 1 for s in b["statuses"]) and b["silence"] != 2]
    ok_boxes = [b for b in boxes if b["statuses"] == [0] and b["silence"] != 2]
    offline_boxes = [b for b in boxes if b["silence"] == 2]

    return render_template_string(
        TEMPLATE,
        boxes=boxes,
        total=len(boxes),
        full_count=len(full_boxes),
        problem_count=len(problem_boxes),
        ok_count=len(ok_boxes),
        offline_count=len(offline_boxes),
        box_list_all=box_names_str(all_boxes),
        box_list_full=box_names_str(full_boxes),
        box_list_problem=box_names_str(problem_boxes),
        box_list_ok=box_names_str(ok_boxes),
        box_list_offline=box_names_str(offline_boxes),
        now=time.strftime("%Y-%m-%d %H:%M:%S"),
        status_names_json=json.dumps(db.STATUS_NAMES),
        status_color_json=json.dumps(STATUS_COLOR),
        boxes_json=json.dumps(boxes),
    )


@app.route("/api/boxes")
def api_boxes():
    meta = load_boxes_meta()
    boxes = db.get_all_boxes()
    for b in boxes:
        enrich_box(b, meta)
    return jsonify(boxes)


@app.route("/api/full")
def api_full():
    return jsonify(db.get_full_boxes())


@app.route("/api/problems")
def api_problems():
    return jsonify(db.get_problem_boxes())


@app.route("/api/box/<box_id>/history")
def api_history(box_id):
    return jsonify(db.get_box_history(box_id, 20))


if __name__ == "__main__":
    db.init_db()
    app.run(host="0.0.0.0", port=5000, debug=False)
