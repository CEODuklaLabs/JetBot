const DIRECTIONS = ["forward", "left", "right"];
const KEYS = {
	w: "forward",
	arrowup: "forward",
	a: "left",
	arrowleft: "left",
	d: "right",
	arrowright: "right",
};

const frame = document.getElementById("frame");
const error = document.getElementById("error");
const progress = document.getElementById("progress");
const confirmButton = document.getElementById("confirm");

let items = [];
let index = 0;
let flags = {};
let ready = false; // never confirm a frame that is not on the screen yet
let saving = false;
const images = new Map(); // position -> promise of a local URL of the picture

// Some local connections on this PC stall or get reset; a new attempt works.
async function request(url, options) {
	for (let attempt = 1; ; attempt++) {
		try {
			const signal = AbortSignal.timeout(2000);
			const response = await fetch(url, { ...options, signal });
			if (!response.ok) {
				throw new Error(`${response.status} ${url}`);
			}
			return await response.blob();
		} catch (failure) {
			if (attempt === 4) {
				throw failure;
			}
		}
	}
}

function image(position) {
	if (!images.has(position)) {
		const item = items[position];
		const url = request(`/image/${item.session}/${item.file}`).then(URL.createObjectURL);
		// A failed download must not stay cached.
		url.catch(() => images.delete(position));
		images.set(position, url);
	}
	return images.get(position);
}

// Keep only the neighbours of the shown frame in memory.
function forgetFar() {
	for (const [position, url] of images) {
		if (Math.abs(position - index) > 2) {
			images.delete(position);
			url.then(URL.revokeObjectURL, () => {});
		}
	}
}

function render() {
	for (const direction of DIRECTIONS) {
		document.getElementById(direction).setAttribute("aria-pressed", String(flags[direction]));
		document.getElementById(`zone-${direction}`).classList.toggle("on", flags[direction]);
	}
	const item = items[index];
	const done = items.filter((entry) => entry.checked).length;
	const state = item.checked ? "už zkontrolován" : "zatím návrh";
	progress.textContent =
		`Snímek ${index + 1} / ${items.length} (${state}) · zkontrolováno ${done}` +
		` · ${item.session}/${item.file}`;
	confirmButton.disabled = !ready || saving;
}

async function show(position) {
	index = Math.max(0, Math.min(items.length - 1, position));
	const item = items[index];
	flags = Object.fromEntries(DIRECTIONS.map((direction) => [direction, item[direction]]));
	ready = false;
	frame.style.visibility = "hidden"; // the previous picture must not look current
	render();
	const wanted = index;
	try {
		const url = await image(wanted);
		if (wanted === index) {
			frame.src = url;
			if (wanted + 1 < items.length) {
				image(wanted + 1).catch(() => {});
			}
			forgetFar();
		}
	} catch {
		if (wanted === index) {
			error.textContent = `Snímek se nepodařilo načíst: ${item.file}. Obnov stránku.`;
		}
	}
}

function toggle(direction) {
	if (ready && !saving) {
		flags[direction] = !flags[direction];
		render();
	}
}

async function confirmFrame() {
	if (!ready || saving) {
		return;
	}
	saving = true;
	render();
	const item = items[index];
	let saved = true;
	try {
		// Saving the same frame twice does no harm, so it is safe to retry.
		await request("/api/save", {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({ session: item.session, file: item.file, ...flags }),
		});
	} catch {
		saved = false;
	}
	saving = false;
	if (!saved) {
		error.textContent = "Neuloženo. Běží program v terminálu?";
		render();
		return;
	}
	error.textContent = "";
	Object.assign(item, flags, { checked: true });
	if (index === items.length - 1) {
		render();
		error.textContent = "Poslední snímek uložen.";
		return;
	}
	show(index + 1);
}

function back() {
	if (!saving) {
		show(index - 1);
	}
}

frame.addEventListener("load", () => {
	ready = true;
	frame.style.visibility = "visible";
	error.textContent = "";
	render();
});
frame.addEventListener("error", () => {
	error.textContent = `Snímek se nepodařilo načíst: ${items[index].file}`;
});
for (const direction of DIRECTIONS) {
	document.getElementById(direction).addEventListener("click", () => toggle(direction));
}
confirmButton.addEventListener("click", confirmFrame);
document.getElementById("back").addEventListener("click", back);
document.addEventListener("keydown", (event) => {
	if (event.ctrlKey || event.altKey || event.metaKey) {
		return;
	}
	const key = event.key.toLowerCase();
	if (!(key in KEYS) && !["enter", " ", "backspace"].includes(key)) {
		return;
	}
	// Stops a focused button from also reacting to Enter or space.
	event.preventDefault();
	// A held key must not run through frames nobody looked at.
	if (event.repeat) {
		return;
	}
	if (key in KEYS) {
		toggle(KEYS[key]);
	} else if (key === "backspace") {
		back();
	} else {
		confirmFrame();
	}
});

async function start() {
	items = JSON.parse(await (await request("/api/items")).text());
	if (items.length === 0) {
		progress.textContent = "Žádné snímky.";
		return;
	}
	const first = items.findIndex((item) => !item.checked);
	show(first === -1 ? 0 : first);
}

start();
