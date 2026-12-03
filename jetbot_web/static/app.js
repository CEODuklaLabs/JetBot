const client = Math.random().toString(36).slice(2);
const buttons = document.querySelectorAll("button[data-direction]");
const message = document.getElementById("message");
const speed = document.getElementById("speed");
const video = document.getElementById("video");
const record = document.getElementById("record");
const keys = {
	ArrowUp: "forward",
	ArrowDown: "backward",
	ArrowLeft: "left",
	ArrowRight: "right",
	w: "forward",
	s: "backward",
	a: "left",
	d: "right",
};

// Shift or Caps Lock turns "w" into "W"; press and release must still match.
const directionOf = (key) => keys[key.length === 1 ? key.toLowerCase() : key];

let active = null;
let timer = null;
let pending = false;
let recording = false;

function post(path, body) {
	const abort = new AbortController();
	setTimeout(() => abort.abort(), 1000);
	return fetch(path, {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify(body),
		signal: abort.signal,
		keepalive: true,
	});
}

function stopRobot() {
	post("/api/stop", {}).catch(() => {
		message.textContent = "Spojení ztraceno";
	});
}

function endHold() {
	clearInterval(timer);
	active = null;
	for (const button of buttons) {
		button.classList.remove("active");
	}
}

function release() {
	if (active !== null) {
		endHold();
		stopRobot();
	}
}

async function send() {
	if (pending || active === null) {
		return;
	}
	const direction = active;
	pending = true;
	try {
		const response = await post("/api/drive", {
			client,
			direction,
			speed: Number(speed.value),
		});
		const { result } = await response.json();
		// A blocked direction needs a new press, so the robot never resumes by itself.
		if (result === "blocked" && active === direction) {
			endHold();
		}
	} catch {
		release();
	} finally {
		pending = false;
	}
}

function press(direction) {
	if (active === direction) {
		return;
	}
	release();
	active = direction;
	document.getElementById(direction).classList.add("active");
	timer = setInterval(send, 150);
	send();
}

for (const button of buttons) {
	const direction = button.dataset.direction;
	const releaseOwn = () => {
		if (active === direction) {
			release();
		}
	};
	button.addEventListener("pointerdown", (event) => {
		event.preventDefault();
		// Touch captures the pointer; let it go so that sliding off is noticed.
		if (button.hasPointerCapture(event.pointerId)) {
			button.releasePointerCapture(event.pointerId);
		}
		press(direction);
	});
	for (const name of ["pointerup", "pointercancel", "pointerleave"]) {
		button.addEventListener(name, releaseOwn);
	}
	button.addEventListener("contextmenu", (event) => event.preventDefault());
}

document.getElementById("stop").addEventListener("pointerdown", () => {
	endHold();
	stopRobot();
});

record.addEventListener("click", () => {
	record.blur(); // so the space bar keeps meaning STOP
	post("/api/record", { on: !recording }).catch(() => {
		message.textContent = "Spojení ztraceno";
	});
});

document.addEventListener("keydown", (event) => {
	if (event.key === " ") {
		event.preventDefault();
		endHold();
		stopRobot();
	} else if (directionOf(event.key)) {
		event.preventDefault();
		if (!event.repeat) {
			press(directionOf(event.key));
		}
	}
});
document.addEventListener("keyup", (event) => {
	if (directionOf(event.key) && directionOf(event.key) === active) {
		release();
	}
});
window.addEventListener("blur", release);
window.addEventListener("pagehide", release);
document.addEventListener("visibilitychange", release);

async function poll() {
	try {
		const abort = new AbortController();
		setTimeout(() => abort.abort(), 1000);
		const response = await fetch(`/api/status?client=${client}`, { signal: abort.signal });
		const status = await response.json();
		for (const [name, blocked] of Object.entries(status.blocked)) {
			document.getElementById(name).classList.toggle("blocked", blocked);
			document.getElementById(`zone-${name}`).classList.toggle("blocked", blocked);
		}
		recording = status.recording;
		record.classList.toggle("recording", recording);
		record.textContent = recording
			? `ZASTAVIT NAHRÁVÁNÍ (uloženo ${status.saved})`
			: `NAHRÁVAT SNÍMKY${status.saved ? ` (naposledy ${status.saved})` : ""}`;
		if (!status.camera_ok) {
			message.textContent = "Kamera neposílá obraz, jde jen couvat";
		} else if (status.busy) {
			message.textContent = "Řídí někdo jiný";
		} else {
			message.textContent = "Připraveno";
		}
	} catch {
		message.textContent = "Spojení ztraceno";
		release();
	}
	setTimeout(poll, 200);
}

video.addEventListener("error", () => {
	setTimeout(() => {
		video.src = `/stream.mjpg?${Date.now()}`;
	}, 1000);
});
poll();
