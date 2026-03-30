
from flask import Flask, jsonify
import threading
import multiprocessing
import time
import math
import psutil
import os
import requests

app = Flask(__name__)

# Simple in-memory mock of GCP autoscaler state for demo/testing
GCP_STATE = {
    "template_name": "autoscale-template-prod",
    "instance_count": 1,
    "min_instances": 1,
    "max_instances": 5,
    "scaling_events": 0,
    "status": "active"
}
GCP_LOCK = threading.Lock()

def cpu_stress(duration=10, target_load=0.8):
    end_time = time.time() + duration
    interval = 0.1  # 100ms control window

    while time.time() < end_time:
        start = time.time()

        # Busy work for target_load % of interval
        while (time.time() - start) < interval * target_load:
            math.sqrt(12345)

        # Sleep for remaining interval
        time.sleep(interval * (1 - target_load))

@app.route("/")
def home():
    return """
<link rel="stylesheet" href="/static/dist/tailwind.css">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap" rel="stylesheet">

<style>
html, body {
    height: 100vh;
    width: 100vw;
    margin: 0;
    padding: 0;
    overflow: hidden; /* prevents screen overflow */
}
</style>

<div class="h-screen w-screen overflow-hidden bg-gradient-to-br from-slate-900 via-indigo-900 to-slate-900 text-white"
     style="font-family:Inter, sans-serif;">

    <div class="h-full w-full max-w-screen-xl mx-auto flex flex-col px-4 py-3 gap-3">

        <!-- HEADER -->
        <div class="flex flex-col md:flex-row justify-between items-center gap-3">

            <div>
                <h1 class="text-xl md:text-2xl font-bold">
                    ☁️ Cloud Autoscaling Dashboard
                </h1>
                <p class="text-slate-300 text-xs md:text-sm">
                    Real-time CPU autoscaling monitor
                </p>
                <div class="flex justify-between w-50"><h3>Amandeep</h3><h3>G25AI1006</h3></div> 
            </div>

            <div class="flex gap-3">

                <button id="stressBtn" onclick="startStress()"
                    class="px-4 py-2 rounded-lg font-semibold
                           bg-gradient-to-r from-rose-500 to-red-600
                           hover:scale-105 transition shadow-lg">
                    🔥 Spike CPU
                </button>

                <button id="clearBtn" onclick="clearData()"
                    class="px-4 py-2 rounded-lg font-semibold
                           bg-gradient-to-r from-indigo-500 to-blue-600
                           hover:scale-105 transition shadow-lg">
                    🧹 Clear
                </button>

            </div>
        </div>

        <!-- MAIN CONTENT -->
        <div class="flex-1 grid lg:grid-cols-3 gap-3 overflow-hidden">

            <!-- CHART -->
            <div class="lg:col-span-2 bg-white/5 backdrop-blur-xl rounded-2xl p-4 shadow-2xl border border-white/10 flex flex-col">
                <h3 id="instanceName" class="text-slate-300 mb-2 text-sm">
                    Instance: Loading...
                </h3>
                <div class="flex-1">
                    <canvas id="cpuChart" class="w-full h-full"></canvas>
                </div>
            </div>

            <!-- SIDEBAR -->
            <div class="flex flex-col gap-3 overflow-hidden">

                <div class="flex-1 p-4 rounded-2xl bg-gradient-to-br from-cyan-500 to-blue-600 shadow-xl">
                    <h3 class="uppercase text-xs opacity-80">Template</h3>
                    <p id="gcp-template" class="text-xl font-bold mt-1">—</p>
                    <p class="text-xs opacity-80">Autoscaling active</p>
                </div>

                <div class="flex-1 p-4 rounded-2xl bg-gradient-to-br from-emerald-500 to-green-600 shadow-xl">
                    <h3 class="uppercase text-xs opacity-80">Instances</h3>
                    <p id="gcp-instances" class="text-xl font-bold mt-1">1</p>
                    <p class="text-xs opacity-80">Min 1 • Max 5</p>
                </div>

                <div class="flex-1 p-4 rounded-2xl bg-gradient-to-br from-purple-500 to-fuchsia-600 shadow-xl">
                    <h3 class="uppercase text-xs opacity-80">Scaling Events</h3>
                    <p id="gcp-scaling" class="text-xl font-bold mt-1">0</p>
                    <p class="text-xs opacity-80">Recent activity</p>
                </div>

            </div>
        </div>

        <!-- FOOTER -->
        <div class="text-xs text-slate-300 text-center">
            Autoscaling triggers above 70% CPU for 2 minutes • CPU spike sim ~10s
        </div>

    </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<script>
const ctx = document.getElementById('cpuChart').getContext('2d');
const cpuData = {
    labels: [],
    datasets: [{
        label: 'CPU Usage (%)',
        data: [],
        borderColor: '#fb7185',
        backgroundColor: '#fb7185',
        tension: 0.3,
        pointRadius: 2,
        fill: false
    }]
};

const chart = new Chart(ctx, {
    type: 'line',
    data: cpuData,
    options: {
        maintainAspectRatio: false,
        animation: false,
        plugins: { legend: { labels: { color: 'white' } } },
        scales: {
            x: { ticks: { color: 'white' } },
            y: {
                min: 0,
                max: 100,
                ticks: { color: 'white', callback: v => v + '%' }
            }
        }
    }
});

function updateCPU() {
    fetch('/cpu')
        .then(res => res.json())
        .then(data => {
            const now = new Date().toLocaleTimeString();
            cpuData.labels.push(now);
            cpuData.datasets[0].data.push(data.cpu);

            if (cpuData.labels.length > 20) {
                cpuData.labels.shift();
                cpuData.datasets[0].data.shift();
            }

            chart.update();
        });
}

function startStress() { fetch('/stress'); }

function clearData() {
    cpuData.labels = [];
    cpuData.datasets[0].data = [];
    chart.update();
}

function updateGCPDashboard() {
    fetch('/gcp-status')
        .then(r => r.json())
        .then(data => {
            document.getElementById('gcp-template').textContent = data.template_name || 'demo-template';
            document.getElementById('gcp-instances').textContent = data.instance_count || '1';
            document.getElementById('gcp-scaling').textContent = data.scaling_events || '0';
        });
}

function updateInstance() {
    fetch('/instance')
        .then(r => r.json())
        .then(data => {
            document.getElementById('instanceName').innerText = 'Instance: ' + (data.instance || 'Local Machine');
        });
}

setInterval(updateCPU, 1000);
setInterval(updateGCPDashboard, 5000);
setInterval(updateInstance, 2000);
</script>
"""



@app.route("/cpu")
def cpu():
    # short non-blocking sample so UI updates smoothly
    return jsonify({"cpu": psutil.cpu_percent(interval=0.1)})

@app.route("/gcp-status")
def gcp_status():
    return jsonify(get_gcp_status_data())


def get_instance_name():
    try:
        response = requests.get(
            "http://metadata.google.internal/computeMetadata/v1/instance/name",
            headers={"Metadata-Flavor": "Google"},
            timeout=1
        )
        return response.text
    except Exception:
        return "Local Machine"


@app.route("/instance")
def instance():
    # Combine instance metadata with autoscaling status
    gcp = get_gcp_status_data()
    return jsonify({
        "instance": get_instance_name(),
        "template_name": gcp.get("template_name"),
        "instance_count": gcp.get("instance_count"),
        "scaling_events": gcp.get("scaling_events"),
        "status": gcp.get("status")
    })


def get_gcp_status_data():
    # Return a snapshot of the mock GCP state (thread-safe)
    with GCP_LOCK:
        return dict(GCP_STATE)


def simulate_scale_out():
    # Simulate adding one instance (scale out) and increment scaling events
    with GCP_LOCK:
        if GCP_STATE["instance_count"] < GCP_STATE["max_instances"]:
            GCP_STATE["instance_count"] += 1
            GCP_STATE["scaling_events"] += 1


def schedule_scale_down(delay=30):
    # After `delay` seconds, scale back down to min_instances
    def _down():
        time.sleep(delay)
        with GCP_LOCK:
            GCP_STATE["instance_count"] = GCP_STATE["min_instances"]
    t = threading.Thread(target=_down)
    t.daemon = True
    t.start()

@app.route("/stress")
def stress():
    core_count = os.cpu_count()

    # Use processes instead of threads so CPU-bound work uses multiple cores
    processes = []
    for _ in range(core_count):
        p = multiprocessing.Process(target=cpu_stress)
        p.daemon = True
        p.start()
        processes.append(p)

    # Simulate a scaling event in the mock GCP state
    simulate_scale_out()
    # schedule a scale-down back to min after a grace period (demo)
    schedule_scale_down(delay=30)

    return jsonify({
        "status": f"CPU stressed to ~80% on {core_count} cores for 10 seconds",
        "simulated_gcp": get_gcp_status_data()
    })


@app.route("/health")
def health():
    return "OK", 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

print("Amandeep")
