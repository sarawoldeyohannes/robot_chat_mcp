from flask import Flask, render_template_string, request, jsonify
import threading
import time
import math
import re

app = Flask(__name__)

state = {
    "x": 0.0,
    "y": 0.0,
    "path": [(0.0, 0.0)],
    "queue": [],
    "moving": False
}

lock = threading.Lock()


CHAT_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Robot Chat Interface</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            margin: 30px;
            background: #f7f7f7;
        }
        h1 {
            margin-bottom: 20px;
        }
        .status-row {
            margin-bottom: 15px;
        }
        .status {
            display: inline-block;
            padding: 6px 12px;
            border-radius: 6px;
            background: #dff0d8;
            color: #2e7d32;
            font-weight: bold;
            margin-left: 10px;
        }
        .chat-box {
            background: white;
            border: 1px solid #ccc;
            border-radius: 8px;
            padding: 15px;
            height: 450px;
            overflow-y: auto;
            margin-bottom: 15px;
        }
        .msg {
            margin-bottom: 10px;
            line-height: 1.4;
        }
        .input-row {
            display: flex;
            gap: 10px;
        }
        input[type="text"] {
            flex: 1;
            padding: 10px;
            font-size: 16px;
        }
        button {
            padding: 10px 18px;
            font-size: 16px;
            cursor: pointer;
        }
    </style>
</head>
<body>
    <h1>Robot Chat Interface</h1>

    <div class="status-row">
        <button disabled>Connect</button>
        <span class="status">Connected</span>
    </div>

    <div class="chat-box" id="chatBox"></div>

    <div class="input-row">
        <input id="userInput" type="text" placeholder="Type a message, e.g. Go to (4,4), then go to (8,9)" />
        <button onclick="sendMessage()">Send</button>
    </div>

    <script>
        const chatBox = document.getElementById("chatBox");
        const userInput = document.getElementById("userInput");

        function appendMessage(sender, text) {
            const div = document.createElement("div");
            div.className = "msg";
            div.innerHTML = "<strong>" + sender + ":</strong> " + text;
            chatBox.appendChild(div);
            chatBox.scrollTop = chatBox.scrollHeight;
        }

        async function sendMessage() {
            const text = userInput.value.trim();
            if (!text) return;

            appendMessage("User", text);
            userInput.value = "";

            const res = await fetch("/chat", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({message: text})
            });

            const data = await res.json();
            appendMessage("Robot", data.reply);
        }

        userInput.addEventListener("keydown", function(e) {
            if (e.key === "Enter") {
                sendMessage();
            }
        });

        appendMessage("Robot", "Hello! I am Sara's Robot");
    </script>
</body>
</html>
"""


VIZ_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Robot Trajectory Visualization</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            margin: 30px;
            background: #f7f7f7;
            text-align: center;
        }
        h1 {
            margin-bottom: 10px;
        }
        .pos-box {
            margin: 20px auto;
            width: 500px;
            background: #eaeaea;
            padding: 10px;
            border-radius: 6px;
            font-size: 22px;
        }
        canvas {
            background: white;
            border: 1px solid #ccc;
        }
        .legend {
            margin-top: 10px;
            font-size: 16px;
        }
        .blue {
            color: blue;
            font-weight: bold;
        }
        .red {
            color: red;
            font-weight: bold;
        }
    </style>
</head>
<body>
    <h1>Robot Trajectory Visualization</h1>
    <div class="pos-box" id="posText">Current Position: x=0.00, y=0.00</div>
    <h3>Robot Trajectory</h3>
    <canvas id="plot" width="700" height="500"></canvas>
    <div class="legend">
        <span class="blue">Trajectory</span> |
        <span class="red">Current Position</span>
    </div>

    <script>
        const canvas = document.getElementById("plot");
        const ctx = canvas.getContext("2d");
        const posText = document.getElementById("posText");

        function toCanvas(x, y) {
            const margin = 60;
            const minVal = 0;
            const maxVal = 10;
            const px = margin + (x - minVal) / (maxVal - minVal) * (canvas.width - 2 * margin);
            const py = canvas.height - margin - (y - minVal) / (maxVal - minVal) * (canvas.height - 2 * margin);
            return [px, py];
        }

        function drawAxes() {
            const margin = 60;
            ctx.strokeStyle = "#aaa";
            ctx.lineWidth = 1;

            // grid
            for (let i = 0; i <= 10; i++) {
                let x = margin + i * (canvas.width - 2 * margin) / 10;
                let y = margin + i * (canvas.height - 2 * margin) / 10;

                ctx.beginPath();
                ctx.moveTo(x, margin);
                ctx.lineTo(x, canvas.height - margin);
                ctx.stroke();

                ctx.beginPath();
                ctx.moveTo(margin, y);
                ctx.lineTo(canvas.width - margin, y);
                ctx.stroke();
            }

            // axes
            ctx.strokeStyle = "#444";
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.moveTo(margin, canvas.height - margin);
            ctx.lineTo(canvas.width - margin, canvas.height - margin);
            ctx.stroke();

            ctx.beginPath();
            ctx.moveTo(margin, margin);
            ctx.lineTo(margin, canvas.height - margin);
            ctx.stroke();

            ctx.fillStyle = "#222";
            ctx.font = "16px Arial";
            ctx.fillText("X Position", canvas.width / 2 - 30, canvas.height - 15);

            ctx.save();
            ctx.translate(18, canvas.height / 2 + 30);
            ctx.rotate(-Math.PI / 2);
            ctx.fillText("Y Position", 0, 0);
            ctx.restore();

            for (let i = 0; i <= 10; i++) {
                let x = margin + i * (canvas.width - 2 * margin) / 10;
                let y = canvas.height - margin - i * (canvas.height - 2 * margin) / 10;
                ctx.fillText(i.toString(), x - 5, canvas.height - margin + 20);
                ctx.fillText(i.toString(), margin - 25, y + 5);
            }
        }

        function drawState(path, currentX, currentY) {
            ctx.clearRect(0, 0, canvas.width, canvas.height);
            drawAxes();

            if (path.length > 1) {
                ctx.strokeStyle = "blue";
                ctx.lineWidth = 3;
                ctx.beginPath();
                let [sx, sy] = toCanvas(path[0][0], path[0][1]);
                ctx.moveTo(sx, sy);

                for (let i = 1; i < path.length; i++) {
                    let [px, py] = toCanvas(path[i][0], path[i][1]);
                    ctx.lineTo(px, py);
                }
                ctx.stroke();

                for (let i = 0; i < path.length; i++) {
                    let [px, py] = toCanvas(path[i][0], path[i][1]);
                    ctx.fillStyle = "blue";
                    ctx.beginPath();
                    ctx.arc(px, py, 4, 0, Math.PI * 2);
                    ctx.fill();
                }
            }

            let [cx, cy] = toCanvas(currentX, currentY);
            ctx.fillStyle = "red";
            ctx.beginPath();
            ctx.arc(cx, cy, 7, 0, Math.PI * 2);
            ctx.fill();
        }

        async function refresh() {
            const res = await fetch("/state");
            const data = await res.json();

            posText.innerText = `Current Position: x=${data.x.toFixed(2)}, y=${data.y.toFixed(2)}`;
            drawState(data.path, data.x, data.y);
        }

        setInterval(refresh, 100);
        refresh();
    </script>
</body>
</html>
"""


def extract_coordinates(text):
    # supports: (3,4), 3,4, 3 4, go to 3 4, move to 3,4 then 8,9
    matches = re.findall(r'\(?\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*\)?', text)
    coords = []
    for x, y in matches:
        x = max(0.0, min(10.0, float(x)))
        y = max(0.0, min(10.0, float(y)))
        coords.append((x, y))
    return coords


def robot_worker():
    while True:
        target = None

        with lock:
            if state["queue"]:
                target = state["queue"].pop(0)
                state["moving"] = True
            else:
                state["moving"] = False

        if target is None:
            time.sleep(0.05)
            continue

        tx, ty = target

        while True:
            with lock:
                cx, cy = state["x"], state["y"]

            dx = tx - cx
            dy = ty - cy
            dist = math.sqrt(dx * dx + dy * dy)

            if dist < 0.05:
                with lock:
                    state["x"], state["y"] = tx, ty
                    if not state["path"] or state["path"][-1] != (tx, ty):
                        state["path"].append((tx, ty))
                break

            step = 0.10
            nx = cx + step * dx / dist
            ny = cy + step * dy / dist

            with lock:
                state["x"], state["y"] = nx, ny
                state["path"].append((nx, ny))

            time.sleep(0.03)


threading.Thread(target=robot_worker, daemon=True).start()


@app.route("/")
def chat_page():
    return render_template_string(CHAT_HTML)


@app.route("/viz")
def viz_page():
    return render_template_string(VIZ_HTML)


@app.route("/state")
def get_state():
    with lock:
        return jsonify({
            "x": state["x"],
            "y": state["y"],
            "path": state["path"][-500:]
        })


@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json()
    user_msg = data.get("message", "").strip()
    msg_lower = user_msg.lower()

    coords = extract_coordinates(user_msg)

    with lock:
        current_x = state["x"]
        current_y = state["y"]

    if coords:
        with lock:
            for c in coords:
                state["queue"].append(c)

        parts = [f"Moving to ({x:.1f}, {y:.1f})" for x, y in coords]
        reply = " ".join(parts)
        return jsonify({"reply": reply})

    if "current location" in msg_lower or "where are you" in msg_lower:
        reply = f"My current location is ({current_x:.1f}, {current_y:.1f})."
        return jsonify({"reply": reply})

    if "hello" in msg_lower or "hi" in msg_lower:
        return jsonify({"reply": "Hello! Tell me where to move using coordinates like (3, 5)."})

    if "jump" in msg_lower:
        return jsonify({"reply": "I cannot really jump, but I can move to any valid (x, y) point from 0 to 10."})

    if "name" in msg_lower:
        return jsonify({"reply": "I am your robot assistant. I can chat and move to requested coordinates."})

    return jsonify({
        "reply": "I can answer simple questions and move to coordinates. Try: 'Go to (4,4), then go to (8,9)' or 'What is your current location?'"
    })


if __name__ == "__main__":
    app.run(debug=True)
