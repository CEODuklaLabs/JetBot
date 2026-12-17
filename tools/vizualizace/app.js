const DATA = JSON.parse(document.getElementById("data").textContent);

const SVGNS = "http://www.w3.org/2000/svg";
const nf = new Intl.NumberFormat("cs-CZ");
const nf1 = new Intl.NumberFormat("cs-CZ", { maximumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat("cs-CZ", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const DIRS = ["forward", "left", "right"];
const DIR_NAME = { forward: "Vpřed", left: "Vlevo", right: "Vpravo" };
const KIND_NAME = {
	volno: "Volno",
	vpred: "Překážka vpředu",
	vlevo: "Překážka vlevo",
	vpravo: "Překážka vpravo",
	nezachyceno: "Minutá překážka",
	poplach: "Falešný poplach",
};
const STEPS = DATA.steps;
const MAX_CHANNELS = Math.max(...STEPS.filter((s) => s.shape.length === 3).map((s) => s.shape[0]));
// The step of each block in the charts, e.g. "Konv. 1×1" -> "head".
const BLOCK_STEP = new Map(
	DATA.blocks.map((b) => [b.name, STEPS.find((s) => s.kind === b.kind && s.name === b.name).id]),
);

// view: "dev" = stronger than on the average frame, "raw" = the layer output itself.
const state = { frame: 0, step: "conv1", view: "dev" };

const $ = (selector) => document.querySelector(selector);

function h(tag, props = {}, ...children) {
	const node = document.createElement(tag);
	for (const [key, value] of Object.entries(props)) {
		if (value === false || value === null || value === undefined) continue;
		if (key === "text") {
			node.textContent = value;
		} else if (key.startsWith("on")) {
			node.addEventListener(key.slice(2), value);
		} else {
			node.setAttribute(key, value === true ? "" : value);
		}
	}
	node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
	return node;
}

function s(tag, props = {}, ...children) {
	const node = document.createElementNS(SVGNS, tag);
	for (const [key, value] of Object.entries(props)) {
		node.setAttribute(key, value);
	}
	node.append(...children.flat());
	return node;
}

function compact(value) {
	if (value >= 1e6) return `${nf1.format(value / 1e6)} mil.`;
	if (value >= 1e3) return `${nf1.format(value / 1e3)} tis.`;
	return nf.format(value);
}

function signed(value) {
	if (value > 0) return `+${nf2.format(value)}`;
	if (value < 0) return `−${nf2.format(-value)}`;
	return nf2.format(0);
}

function channels(count) {
	const word = count === 1 ? "kanál" : count >= 2 && count <= 4 ? "kanály" : "kanálů";
	return `${nf.format(count)} ${word}`;
}

function gridOf(shape) {
	return `${shape[1]}×${shape[2]}`;
}

function sizeOf(shape) {
	if (shape.length === 3) return `${shape[0]} × ${gridOf(shape)}`;
	const count = shape[0];
	return `${nf.format(count)} ${count >= 2 && count <= 4 ? "čísla" : "čísel"}`;
}

function sigmoid(value) {
	return 1 / (1 + Math.exp(-value));
}

// Tooltip, shared by charts and bars. Hover and keyboard focus both show it.
const tip = $("#tip");
function showTip(event, html) {
	tip.innerHTML = html;
	tip.hidden = false;
	const box = event.currentTarget.getBoundingClientRect();
	const x = event.clientX || box.left + box.width / 2;
	const y = event.clientY || box.top;
	tip.style.left = `${Math.min(x + 14, window.innerWidth - tip.offsetWidth - 8)}px`;
	tip.style.top = `${Math.max(y - tip.offsetHeight - 10, 8)}px`;
}
function hideTip() {
	tip.hidden = true;
}
function withTip(node, html) {
	node.addEventListener("mousemove", (e) => showTip(e, html));
	node.addEventListener("mouseleave", hideTip);
	node.addEventListener("focus", (e) => showTip(e, html));
	node.addEventListener("blur", hideTip);
	return node;
}

// A map laid over the network input in grey. Maps keep their own grid (pixelated).
function mapTile(frame, uri, label, smooth = false) {
	return h(
		"div",
		{ class: "tile", title: label },
		h("img", { class: "bg", src: frame.input, alt: "" }),
		h("img", { class: smooth ? "" : "px", src: uri, alt: label }),
	);
}

function frameNow() {
	return DATA.frames[state.frame];
}

// ---- header numbers -------------------------------------------------------------
function renderKpis() {
	const m = DATA.model;
	const items = [
		[nf.format(m.params), "parametrů (naučených čísel)"],
		[`${nf2.format(m.bytes / 1e6)} MB`, "velikost souboru"],
		[`${m.ops.Conv}`, "konvolučních vrstev"],
		[`${nf.format(Math.round(m.macs / 1e6))} mil.`, "operací na jeden snímek"],
		[`${m.input[1]}×${m.input[2]} → 3`, "vstup (barevný výřez) → počet výstupů"],
	];
	$("#kpis").append(
		...items.map(([value, label]) =>
			h(
				"div",
				{ class: "card kpi" },
				h("div", { class: "v", text: value }),
				h("div", { class: "l", text: label }),
			),
		),
	);
}

// ---- frame picker, view switch --------------------------------------------------
function renderStrip() {
	const strip = $("#strip");
	DATA.frames.forEach((frame, index) => {
		strip.append(
			h(
				"button",
				{
					type: "button",
					class: `thumb${frame.kind === "nezachyceno" ? " bad" : ""}`,
					"aria-pressed": "false",
					"data-index": index,
					onclick: () => selectFrame(index),
				},
				h("img", { src: frame.crop, alt: "" }),
				h("span", { text: KIND_NAME[frame.kind] }),
			),
		);
	});
}

function selectFrame(index) {
	state.frame = (index + DATA.frames.length) % DATA.frames.length;
	document.querySelectorAll(".thumb").forEach((button) => {
		button.setAttribute("aria-pressed", String(Number(button.dataset.index) === state.frame));
	});
	renderPath();
	renderLayer();
	renderDecision();
	updateHash();
}

function selectView(view) {
	state.view = view;
	document.querySelectorAll(".seg").forEach((button) => {
		button.setAttribute("aria-pressed", String(button.dataset.view === view));
	});
	const count = nf.format(DATA.model.average_frames);
	$("#view-note").textContent =
		view === "dev"
			? `Modrá = kde je odezva silnější než v průměru ze všech ${count} označených snímků. ` +
				"Ukazuje, čím je tenhle snímek zvláštní. Co mají všechny snímky společné, zmizí."
			: "Modrá = odezva vrstvy, jak je. Některé vzory svítí skoro u všech snímků, například " +
				"okraje mřížky (konvoluce 3×3 tam dopočítávají nulami) nebo tmavší rohy obrazu z kamery.";
	renderPath();
	renderLayer();
	updateHash();
}

function selectStep(id) {
	state.step = id;
	document.querySelectorAll(".step").forEach((button) => {
		button.setAttribute("aria-pressed", String(button.dataset.id === id));
	});
	renderLayer();
	highlightCharts();
	updateHash();
}

function updateHash() {
	const view = state.view === "raw" ? "&mapy=surove" : "";
	history.replaceState(null, "", `#snimek=${state.frame + 1}&krok=${state.step}${view}`);
}

// ---- 1. the path of one frame ---------------------------------------------------
function stepViz(step, frame) {
	if (step.kind === "input") {
		return h(
			"div",
			{ class: "tile" },
			h("img", { class: "px", src: frame.input, alt: "Vstup sítě" }),
		);
	}
	if (step.kind === "fc") {
		return h(
			"div",
			{ class: "mini", "aria-label": "Skóre" },
			DIRS.map((dir, i) =>
				h("span", { text: `${DIR_NAME[dir]} ${signed(frame.scores[i].score)}` }),
			),
		);
	}
	if (step.kind === "output") {
		return h(
			"div",
			{ class: "mini", "aria-label": "Pravděpodobnost blokování" },
			DIRS.map((dir, i) =>
				h("span", {
					class: frame.decision[i] ? "on" : "",
					text: `${DIR_NAME[dir]} ${nf2.format(frame.prob[i])}`,
				}),
			),
		);
	}
	return mapTile(frame, frame.layers[step.id][state.view].mean, `${step.name}: mapa odezvy`);
}

function stepGrid(step) {
	if (step.kind === "input") return `${step.shape[1]}×${step.shape[2]} bodů, RGB`;
	if (step.kind === "fc") return `${nf.format(step.in_shape[0])} → 3 skóre`;
	if (step.kind === "output") return "3 pravděpodobnosti";
	return `mřížka ${gridOf(step.shape)}`;
}

function renderPath() {
	const frame = frameNow();
	$("#path").replaceChildren(
		...STEPS.map((step) => {
			const hasChannels = step.shape.length === 3;
			return h(
				"li",
				{},
				h(
					"button",
					{
						type: "button",
						class: `step ${step.kind}`,
						"data-id": step.id,
						"aria-pressed": String(step.id === state.step),
						onclick: () => selectStep(step.id),
					},
					h("span", { class: "sname", text: step.name }),
					stepViz(step, frame),
					h("span", { class: "sgrid", text: stepGrid(step) }),
					h("span", { class: "sgrid", text: hasChannels ? channels(step.shape[0]) : " " }),
					hasChannels
						? h(
								"span",
								{ class: "chan" },
								h("i", { style: `width: ${(step.shape[0] / MAX_CHANNELS) * 100}%` }),
							)
						: null,
				),
			);
		}),
	);
}

function typicalRole(id) {
	if (id === "fire2" || id === "fire3") {
		return "V téhle hloubce síť obvykle skládá hrany do jednoduchých tvarů a textur.";
	}
	if (id === "fire4" || id === "fire5") {
		return "Tady už síť obvykle rozeznává delší čáry, rohy a výraznější textury.";
	}
	if (id === "fire6" || id === "fire7") {
		return (
			"Mřížka má už jen 5×13 políček a každé „vidí“ velký kus obrazu. " +
			"Vrstvy tu obvykle popisují složitější celky."
		);
	}
	return (
		"Nejhlubší a největší bloky sítě. Popisují, co a zhruba kde na obraze je; " +
		"z nich vychází rozhodnutí."
	);
}

function facts(step) {
	const rows = [];
	if (step.in_shape) rows.push(["Vstup", sizeOf(step.in_shape)]);
	if (step.kind !== "output") rows.push(["Výstup", sizeOf(step.shape)]);
	if (step.kind === "pool") rows.push(["Parametry", "0"]);
	if (step.params !== undefined) {
		const share = (step.params / DATA.model.params) * 100;
		rows.push(["Parametry", `${nf.format(step.params)} (${nf1.format(share)} %)`]);
		rows.push(["Operace", compact(step.macs)]);
	}
	if (!rows.length) return null;
	return h(
		"dl",
		{ class: "facts" },
		rows.map(([term, value]) => h("div", {}, h("dt", { text: term }), h("dd", { text: value }))),
	);
}

function fireDiagram(step) {
	const [squeeze, expand1, expand3] = step.convs;
	const bw = 112;
	const bh = 54;
	const boxes = [
		{ x: 0, y: 55, title: "vstup", lines: [channels(squeeze.in)] },
		{
			x: 148,
			y: 55,
			title: "squeeze 1×1",
			lines: [channels(squeeze.out), `${nf.format(squeeze.params)} par.`],
			strong: true,
		},
		{
			x: 296,
			y: 4,
			title: "expand 1×1",
			lines: [channels(expand1.out), `${nf.format(expand1.params)} par.`],
		},
		{
			x: 296,
			y: 108,
			title: "expand 3×3",
			lines: [channels(expand3.out), `${nf.format(expand3.params)} par.`],
		},
		{ x: 444, y: 55, title: "spojení", lines: [channels(step.shape[0])] },
	];
	const edges = [
		"M112,82 H146",
		"M260,82 H278 V31 H294",
		"M260,82 H278 V135 H294",
		"M408,31 H426 V82 H442",
		"M408,135 H426 V82 H442",
	];
	const svg = s(
		"svg",
		{
			viewBox: "0 0 560 166",
			role: "img",
			"aria-label":
				`Fire modul: ${channels(squeeze.in)} se stlačí na ${squeeze.out}, ` +
				`pak dvě větve po ${expand1.out} a spojení na ${step.shape[0]}`,
		},
		s(
			"defs",
			{},
			s(
				"marker",
				{
					id: "arrowhead",
					viewBox: "0 0 8 8",
					refX: 7,
					refY: 4,
					markerWidth: 7,
					markerHeight: 7,
					orient: "auto",
				},
				s("path", { d: "M0,0 L8,4 L0,8 z", fill: "var(--ink2)" }),
			),
		),
	);
	for (const d of edges) {
		svg.append(
			s("path", {
				d,
				fill: "none",
				stroke: "var(--ink2)",
				"stroke-width": 1.2,
				"marker-end": "url(#arrowhead)",
			}),
		);
	}
	for (const box of boxes) {
		svg.append(
			s("rect", {
				x: box.x + 0.5,
				y: box.y + 0.5,
				width: bw - 1,
				height: bh - 1,
				rx: 7,
				fill: "var(--surface)",
				stroke: box.strong ? "var(--series)" : "var(--axis)",
				"stroke-width": box.strong ? 2 : 1,
			}),
			s(
				"text",
				{
					x: box.x + 9,
					y: box.y + 18,
					style: "fill: var(--ink); font-weight: 600; font-size: 13px",
				},
				box.title,
			),
			...box.lines.map((line, i) =>
				s("text", { x: box.x + 9, y: box.y + 33 + i * 14, style: "font-size: 12px" }, line),
			),
		);
	}
	return svg;
}

function layerViz(step, index, frame) {
	const layer = frame.layers[step.id][state.view];
	const dev = state.view === "dev";
	const parts = [
		h("h4", {
			text: dev ? "Čím je vybraný snímek v této vrstvě jiný" : "Odezva na vybraný snímek",
		}),
	];
	if (step.kind === "pool") {
		const before = frame.layers[STEPS[index - 1].id][state.view];
		parts.push(
			h(
				"div",
				{ class: "pair" },
				h(
					"figure",
					{},
					mapTile(frame, before.mean, "Před zmenšením"),
					h("figcaption", { class: "cap", text: `před: mřížka ${gridOf(step.in_shape)}` }),
				),
				h(
					"figure",
					{},
					mapTile(frame, layer.mean, "Po zmenšení"),
					h("figcaption", { class: "cap", text: `po: mřížka ${gridOf(step.shape)}` }),
				),
			),
		);
	} else {
		parts.push(
			h(
				"figure",
				{},
				mapTile(frame, layer.mean, `${step.name}: průměr přes kanály`),
				h("figcaption", {
					class: "cap",
					text:
						`průměr přes všech ${channels(step.shape[0])} · ` +
						`nenulových čísel ${nf1.format(frame.layers[step.id].active)} %`,
				}),
			),
		);
	}
	parts.push(
		h(
			"figure",
			{},
			h(
				"div",
				{ class: "chans" },
				layer.top.map((uri, k) =>
					h(
						"div",
						{},
						mapTile(frame, uri, `${step.name}: kanál ${layer.top_ids[k]}`),
						h("div", { class: "cap", text: `kanál ${layer.top_ids[k]}` }),
					),
				),
			),
			h("figcaption", {
				class: "cap",
				text:
					(dev
						? "6 kanálů, které jsou proti průměrnému snímku nejvíc zesílené. "
						: "6 kanálů s nejsilnější průměrnou odezvou. ") +
					"Každá mapa má vlastní měřítko, barvy nejde porovnávat mezi mapami.",
			}),
		),
	);
	return parts;
}

function scoreTable(frame) {
	return h(
		"table",
		{},
		h(
			"thead",
			{},
			h(
				"tr",
				{},
				h("th", { text: "Směr" }),
				h("th", { text: "Modrá políčka" }),
				h("th", { text: "Červená" }),
				h("th", { text: "Posun" }),
				h("th", { text: "Skóre" }),
			),
		),
		h(
			"tbody",
			{},
			DIRS.map((dir, i) => {
				const sc = frame.scores[i];
				return h(
					"tr",
					{},
					h("td", { text: DIR_NAME[dir] }),
					h("td", { class: "num", text: signed(sc.pos) }),
					h("td", { class: "num", text: signed(sc.neg) }),
					h("td", { class: "num", text: signed(sc.bias) }),
					h("td", { class: "num", text: signed(sc.score) }),
				);
			}),
		),
	);
}

function sigmoidChart(frame) {
	const W = 360;
	const H = 190;
	const left = 36;
	const right = 12;
	const top = 12;
	const bottom = 34;
	const lo = -10;
	const hi = 10;
	const clamp = (v) => Math.max(lo, Math.min(hi, v));
	const x = (v) => left + ((W - left - right) * (clamp(v) - lo)) / (hi - lo);
	const y = (p) => top + (H - top - bottom) * (1 - p);
	const svg = s("svg", {
		viewBox: `0 0 ${W} ${H}`,
		role: "img",
		"aria-label": "Křivka sigmoid: jak se skóre převede na pravděpodobnost",
	});
	for (const p of [0, 0.5, 1]) {
		svg.append(
			s("line", {
				x1: left,
				x2: W - right,
				y1: y(p),
				y2: y(p),
				stroke: p === 0 ? "var(--axis)" : "var(--grid)",
			}),
			s("text", { x: left - 6, y: y(p) + 4, "text-anchor": "end" }, nf1.format(p)),
		);
	}
	for (const v of [-10, -5, 0, 5, 10]) {
		svg.append(s("text", { x: x(v), y: H - bottom + 15, "text-anchor": "middle" }, String(v)));
	}
	svg.append(s("text", { x: (left + W - right) / 2, y: H - 3, "text-anchor": "middle" }, "skóre"));
	let d = "";
	for (let i = 0; i <= 120; i += 1) {
		const v = lo + ((hi - lo) * i) / 120;
		d += `${i ? "L" : "M"}${x(v).toFixed(1)},${y(sigmoid(v)).toFixed(1)}`;
	}
	svg.append(s("path", { d, fill: "none", stroke: "var(--ink2)", "stroke-width": 1.5 }));
	// The curve rises, so the area above-left and below-right of a point on it is
	// empty. Near the edges the label flips sideways; labels that meet move apart.
	const placed = [];
	DIRS.forEach((dir, i) => {
		const score = frame.scores[i].score;
		const p = sigmoid(score);
		const on = frame.decision[i] === 1;
		const cx = x(score);
		const cy = y(p);
		const upper = p >= 0.5;
		let toLeft = !upper;
		if (toLeft && cx < left + 70) toLeft = false;
		if (!toLeft && cx > W - right - 70) toLeft = true;
		let ly = cy + (upper ? 17 : -9);
		while (placed.some((q) => Math.abs(q.x - cx) < 60 && Math.abs(q.y - ly) < 13)) {
			ly += upper ? 13 : -13;
		}
		placed.push({ x: cx, y: ly });
		svg.append(
			s("circle", {
				cx,
				cy,
				r: 5,
				fill: on ? "var(--series)" : "var(--surface)",
				stroke: on ? "var(--series)" : "var(--ink2)",
				"stroke-width": 1.5,
			}),
			s(
				"text",
				{
					x: cx + (toLeft ? -9 : 9),
					y: ly,
					"text-anchor": toLeft ? "end" : "start",
					style: "fill: var(--ink)",
				},
				`${DIR_NAME[dir]}${Math.abs(score) > hi ? " (mimo osu)" : ""}`,
			),
		);
	});
	return svg;
}

function decisionTable(frame) {
	return h(
		"table",
		{},
		h(
			"thead",
			{},
			h(
				"tr",
				{},
				h("th", { text: "Směr" }),
				h("th", { text: "Skóre" }),
				h("th", { text: "Pravděp." }),
				h("th", { text: "Práh" }),
				h("th", { text: "Robot" }),
			),
		),
		h(
			"tbody",
			{},
			DIRS.map((dir, i) => {
				const threshold = DATA.model.thresholds[dir];
				const byNet = frame.prob[i] >= threshold;
				const blocked = frame.decision[i] === 1;
				let verdict = blocked ? "blokuje" : "pustí dál";
				if (blocked && !byNet) verdict += " (pojistka)";
				return h(
					"tr",
					{},
					h("td", { text: DIR_NAME[dir] }),
					h("td", { class: "num", text: signed(frame.scores[i].score) }),
					h("td", { class: "num", text: nf2.format(frame.prob[i]) }),
					h("td", { class: "num", text: nf2.format(threshold) }),
					h("td", { class: "num", text: verdict }),
				);
			}),
		),
	);
}

// Text, extra figure and the view of the selected frame for each kind of step.
function explain(step, index, frame) {
	if (step.kind === "input") {
		const [w, hh] = frame.size;
		const cropH = hh - frame.roi_top;
		const [, inH, inW] = step.shape;
		return {
			kind: "obraz z kamery",
			text: [
				`Kamera dává snímek ${w}×${hh} bodů. Síť dostane jen spodních ` +
					`${Math.round((cropH / hh) * 100)} % (podlahu těsně před robotem), ` +
					`zmenšených na ${inW}×${inH} bodů.`,
				`Do šířky se obraz zmenší víc než do výšky (${w} → ${inW}, ${cropH} → ${inH}), ` +
					"takže věci vypadají užší a vyšší. Síť se učila na stejně upravených snímcích, " +
					"takže jí to nevadí.",
				"Každý bod jsou tři čísla: červená, zelená a modrá. Před vstupem se ještě " +
					"přepočítají stejně jako fotky, na kterých se síť původně učila (ImageNet): " +
					"od každé barvy se odečte průměr a vydělí se rozptylem.",
			],
			view: [
				h("h4", { text: "Co síť dostane" }),
				h("img", { class: "big", src: frame.input, alt: "Vstup sítě" }),
				h("div", {
					class: "cap",
					text: `Přesně těchto ${inW}×${inH} bodů, zobrazeno před přepočtem barev.`,
				}),
			],
		};
	}
	if (step.kind === "conv") {
		const c = step.convs[0];
		return {
			kind: "konvoluce + ReLU",
			text: [
				`${c.out} filtrů, každý velký ${c.kernel}×${c.kernel} bodů přes všechny tři barvy. ` +
					`Filtr se posouvá po obraze vždy o ${c.stride} body a v každém místě spočítá ` +
					"vážený součet: jak moc se tam vyskytuje jeho vzor. Posun o 2 body je důvod, " +
					`proč mřížka klesne na ${gridOf(step.shape)}.`,
				"Za konvolucí je ReLU: záporné odezvy změní na nulu, kladné nechá. Výstupem je " +
					`${c.out} map, jedna za každý filtr.`,
				`Parametry: ${c.out} filtrů × ${c.kernel}×${c.kernel}×${c.in} vah + ${c.out} posunů ` +
					`= ${nf.format(c.params)}.`,
				"Filtry síť převzala z učení na ImageNetu. Při doučení na vašich snímcích se " +
					"upravovaly jen s malým krokem učení.",
			],
			extra: h(
				"figure",
				{},
				h("img", {
					class: "filters",
					src: DATA.model.conv1_filters,
					alt: `${c.out} naučených filtrů ${c.kernel}×${c.kernel}`,
				}),
				h("figcaption", {
					class: "cap",
					text:
						`Všech ${c.out} naučených filtrů z vašeho souboru. Světlá barva = filtr ji chce, ` +
						"tmavá = nechce, šedá = je mu jedno. Každý filtr má vlastní měřítko.",
				}),
			),
			view: layerViz(step, index, frame),
		};
	}
	if (step.kind === "pool") {
		return {
			kind: "zmenšení",
			text: [
				`Zmenší mřížku z ${gridOf(step.in_shape)} na ${gridOf(step.shape)}. Okénko ` +
					`${step.kernel}×${step.kernel} se posouvá vždy o ${step.stride} políčka a z každé ` +
					`pozice nechá jen největší hodnotu. Počet kanálů (${step.shape[0]}) zůstává.`,
				"Nic se neučí a nemá žádné parametry. Síť si tak pamatuje, že vzor v okolí byl, " +
					"ale už ne přesně kde. Další vrstvy pak „vidí“ větší kus obrazu a počítají méně.",
			],
			view: layerViz(step, index, frame),
		};
	}
	if (step.kind === "fire") {
		const [squeeze, expand1, expand3] = step.convs;
		return {
			kind: "Fire modul",
			text: [
				`Nejdřív konvoluce 1×1 stlačí ${channels(squeeze.in)} na ${squeeze.out} (squeeze). ` +
					`Pak dvě větve vedle sebe: konvoluce 1×1 a 3×3, každá s ${expand1.out} filtry ` +
					`(expand). Výsledky se spojí na ${channels(step.shape[0])}. Za každou konvolucí je ReLU.`,
				`Drahá konvoluce 3×3 tak pracuje jen s ${squeeze.out} kanály místo ${squeeze.in} ` +
					`a vystačí si s ${nf.format(expand3.params)} parametry. Napřímo by jich ` +
					`potřebovala zhruba ${nf1.format(squeeze.in / squeeze.out)}× víc.`,
				typicalRole(step.id),
				"Co přesně hledá který kanál, se u vaší sítě nezkoumalo; popis je obvyklé chování " +
					"konvolučních sítí. Skutečnou odezvu na vybraný snímek vidíte vpravo.",
			],
			extra: fireDiagram(step),
			view: layerViz(step, index, frame),
		};
	}
	if (step.kind === "head_conv") {
		const c = step.convs[0];
		return {
			kind: "konvoluce 1×1 + ReLU, přidaná vaším projektem",
			text: [
				"Tuhle vrstvu přidává váš projekt (tools/model.py), stejně jako FC za ní. " +
					`Na každém políčku mřížky ${gridOf(step.shape)} vezme ${c.in} čísel z Fire9 ` +
					`a spočítá z nich ${c.out} nových. Konvoluce 1×1 se nedívá do okolí, ` +
					"jen přepočítává kanály v jednom místě.",
				"Původní SqueezeNet má na konci konvoluci na 1000 kategorií a výsledky zprůměruje " +
					"přes celou mřížku. Tím by se ztratilo, na které straně obrazu překážka je. " +
					"Vaše verze pozice zachovává, a proto může rozlišit vlevo, vpředu a vpravo.",
				`Parametry: ${c.out} × ${c.in} vah + ${c.out} posunů = ${nf.format(c.params)}.`,
				"Při učení se nejdřív 10 epoch učila jen tahle nová část (tato vrstva a FC), " +
					"zbytek sítě stál. Potom se 40 epoch doučovala celá síť, původní vrstvy " +
					"s menším krokem.",
			],
			view: layerViz(step, index, frame),
		};
	}
	if (step.kind === "fc") {
		const previous = STEPS[index - 1];
		return {
			kind: "Flatten + plně propojená vrstva",
			text: [
				`Flatten srovná ${sizeOf(previous.shape)} do jedné řady ${nf.format(step.in_shape[0])} ` +
					"čísel. Plně propojená vrstva pak pro každý směr vynásobí každé z nich vlastní " +
					"vahou, všechno sečte a přičte posun (bias). Vyjde skóre: kladné = spíš blokovat, " +
					"záporné = spíš volno.",
				`Parametry: 3 směry × ${nf.format(step.in_shape[0])} vah + 3 posuny = ` +
					`${nf.format(step.params)}.`,
				"Protože je to jen součet, dá se skóre přesně rozložit na příspěvky jednotlivých " +
					"políček mřížky. Mapy příspěvků jsou níž v části 2.",
				"Při učení tu byl ještě Dropout, který náhodně vypínal polovinu čísel, aby se síť " +
					"nenaučila snímky nazpaměť. V souboru pro robota už není.",
			],
			view: [h("h4", { text: "Skóre vybraného snímku" }), scoreTable(frame)],
		};
	}
	return {
		kind: "sigmoid a práh, v kódu robota",
		text: [
			"Tohle už není v souboru ONNX, dělá to kód robota (jetbot_web/netdetector.py).",
			"Funkce sigmoid převede skóre na pravděpodobnost od 0 do 1: skóre 0 dá 0,5, velké " +
				"kladné skóre se blíží 1, velké záporné 0.",
			"Pravděpodobnost se porovná s prahem ze souboru models/blocker.json. Od prahu výš " +
				"robot směr zablokuje.",
			"Navíc platí pojistka: když je obraz moc tmavý nebo úplně jednolitý (třeba zakrytá " +
				"kamera), robot zablokuje všechny směry, ať síť říká cokoli.",
		],
		view: [
			h("h4", { text: "Vybraný snímek na křivce" }),
			sigmoidChart(frame),
			h("div", { class: "cap", text: "Plný bod = robot směr blokuje." }),
			decisionTable(frame),
		],
	};
}

function renderLayer() {
	const index = STEPS.findIndex((step) => step.id === state.step);
	const step = STEPS[index];
	const frame = frameNow();
	const info = explain(step, index, frame);
	const previous = STEPS[index - 1];
	const next = STEPS[index + 1];
	$("#layer").replaceChildren(
		h(
			"div",
			{ class: "layer-head" },
			h(
				"button",
				{
					type: "button",
					class: "plain",
					disabled: !previous,
					onclick: () => selectStep(previous.id),
				},
				"← Předchozí",
			),
			h(
				"h3",
				{},
				`${step.name} `,
				h("small", { text: `${info.kind} · krok ${index + 1} z ${STEPS.length}` }),
			),
			h(
				"button",
				{ type: "button", class: "plain", disabled: !next, onclick: () => selectStep(next.id) },
				"Další →",
			),
		),
		h(
			"div",
			{ class: "layer-body" },
			h(
				"div",
				{},
				facts(step),
				info.text.map((text) => h("p", { text })),
				info.extra ? h("div", { class: "extra" }, info.extra) : null,
			),
			h("div", {}, info.view),
		),
	);
}

// ---- 2. the decision ------------------------------------------------------------
function isMissed(frame) {
	return frame.label.some((l, i) => l && !frame.decision[i]);
}

function renderDecision() {
	const frame = frameNow();
	const [w, hh] = frame.size;
	$("#frame").replaceChildren(
		h("img", { src: frame.full, alt: `Snímek ${frame.file}: ${KIND_NAME[frame.kind]}` }),
		s(
			"svg",
			{ viewBox: `0 0 ${w} ${hh}`, "aria-hidden": "true" },
			s("rect", {
				x: 0,
				y: 0,
				width: w,
				height: frame.roi_top,
				fill: "var(--surface)",
				opacity: 0.62,
			}),
			s("line", {
				x1: 0,
				x2: w,
				y1: frame.roi_top,
				y2: frame.roi_top,
				stroke: "var(--series)",
				"stroke-width": 3,
			}),
		),
	);
	$("#frame-note").textContent =
		`${frame.session} · ${frame.file} · síť hodnotí jen oblast pod modrou čarou`;

	const probs = $("#probs");
	probs.replaceChildren();
	DIRS.forEach((dir, i) => {
		const p = frame.prob[i];
		const threshold = DATA.model.thresholds[dir];
		const decision = frame.decision[i] === 1;
		const label = frame.label[i] === 1;
		const missed = label && !decision;
		const falseAlarm = !label && decision;
		probs.append(
			h(
				"div",
				{ class: "prow" },
				h("div", { class: "name", text: DIR_NAME[dir] }),
				withTip(
					h(
						"div",
						{
							class: "track",
							tabindex: 0,
							role: "img",
							"aria-label":
								`${DIR_NAME[dir]}: pravděpodobnost ${nf2.format(p)}, ` +
								`práh ${nf2.format(threshold)}`,
						},
						h("div", {
							class: `bar${decision ? " on" : ""}`,
							style: `width: ${Math.min(p, 1) * 100}%`,
						}),
						h("div", { class: "tick", style: `left: calc(${threshold * 100}% - 1px)` }),
					),
					`<b>${DIR_NAME[dir]}</b><br>pravděpodobnost blokování ${nf2.format(p)}` +
						`<br>práh ${nf2.format(threshold)} → ${decision ? "síť blokuje" : "síť pustí dál"}`,
				),
				h("div", { class: "val", text: nf2.format(p) }),
				h("div", {
					class: `verdict${missed ? " bad" : ""}`,
					text:
						`Štítek: ${label ? "blokováno" : "volno"} · Síť: ${decision ? "blokuje" : "volno"}` +
						(missed ? " · minutá překážka" : falseAlarm ? " · falešný poplach" : ""),
				}),
			),
		);
	});
	probs.append(
		h(
			"div",
			{ class: "axis" },
			h("div"),
			h(
				"div",
				{},
				[0, 0.5, 1].map((t) => h("span", { style: `left: ${t * 100}%`, text: nf1.format(t) })),
			),
			h("div"),
		),
		h(
			"div",
			{ class: "key" },
			isMissed(frame) ? "⚠ U tohoto snímku síť přehlédla překážku. " : "",
			"Sloupec = pravděpodobnost, že je směr blokovaný. Černá značka = práh, od kterého " +
				"síť blokuje. Modrý sloupec = síť blokuje.",
		),
	);

	$("#scores").replaceChildren(
		...DIRS.map((dir, i) => {
			const sc = frame.scores[i];
			const decision = frame.decision[i] === 1;
			return h(
				"figure",
				{},
				h(
					"figcaption",
					{},
					DIR_NAME[dir],
					h("small", {
						text:
							`modrá ${signed(sc.pos)} · červená ${signed(sc.neg)} · posun ${signed(sc.bias)}` +
							` = skóre ${signed(sc.score)}`,
					}),
					h("small", {
						text: `→ pravděpodobnost ${nf2.format(frame.prob[i])}, ${decision ? "blokuje" : "pustí dál"}`,
					}),
				),
				mapTile(frame, sc.map, `Příspěvky políček ke skóre: ${DIR_NAME[dir]}`),
			);
		}),
	);

	$("#occlusion").replaceChildren(
		...DIRS.map((dir, i) =>
			h(
				"figure",
				{},
				h(
					"figcaption",
					{},
					DIR_NAME[dir],
					h("small", {
						text:
							`pravděpodobnost ${nf2.format(frame.prob[i])} · ` +
							`největší pokles skóre ${nf1.format(frame.occlusion_peak[i])}`,
					}),
				),
				mapTile(frame, frame.occlusion[i], `Citlivost na zakrytí: ${DIR_NAME[dir]}`, true),
			),
		),
	);
}

// ---- 3. parameters and computation ----------------------------------------------
function niceMax(value) {
	const power = 10 ** Math.floor(Math.log10(value));
	for (const step of [1, 2, 5, 10]) {
		if (step * power >= value) return step * power;
	}
	return 10 * power;
}

function columnChart(host, key, title, subtitle, format) {
	const blocks = DATA.blocks;
	const W = 520;
	const H = 230;
	const left = 48;
	const right = 6;
	const top = 22;
	const bottom = 30;
	const max = niceMax(Math.max(...blocks.map((b) => b[key])));
	const slot = (W - left - right) / blocks.length;
	const barW = Math.min(24, slot - 6);
	const y = (v) => top + (H - top - bottom) * (1 - v / max);
	const svg = s("svg", {
		viewBox: `0 0 ${W} ${H}`,
		role: "img",
		"aria-label": `${title}: sloupcový graf`,
	});
	for (const t of [0, max / 2, max]) {
		svg.append(
			s("line", { x1: left, x2: W - right, y1: y(t), y2: y(t), stroke: "var(--grid)" }),
			s("text", { x: left - 6, y: y(t) + 4, "text-anchor": "end" }, format(t)),
		);
	}
	svg.append(s("line", { x1: left, x2: W - right, y1: y(0), y2: y(0), stroke: "var(--axis)" }));
	const biggest = blocks.reduce((a, b) => (b[key] > a[key] ? b : a));
	const total = blocks.reduce((sum, b) => sum + b[key], 0);
	blocks.forEach((b, i) => {
		const x = left + slot * i + (slot - barW) / 2;
		const top0 = y(b[key]);
		const r = Math.min(4, y(0) - top0);
		const id = BLOCK_STEP.get(b.name);
		// 4 px rounded data end, square at the baseline.
		const d =
			`M${x},${y(0)} V${top0 + r} Q${x},${top0} ${x + r},${top0} H${x + barW - r} ` +
			`Q${x + barW},${top0} ${x + barW},${top0 + r} V${y(0)} Z`;
		svg.append(s("path", { d, fill: "var(--series)", class: "colbar", "data-id": id }));
		svg.append(
			s(
				"text",
				{ x: x + barW / 2, y: H - 10, "text-anchor": "middle" },
				b.name.replace("Konv. ", ""),
			),
		);
		if (b === biggest) {
			svg.append(
				s(
					"text",
					{
						x: x + barW / 2,
						y: top0 - 6,
						"text-anchor": "middle",
						style: "fill: var(--ink); font-weight: 600",
					},
					format(b[key]),
				),
			);
		}
		const hit = s("rect", {
			x: left + slot * i,
			y: top,
			width: slot,
			height: H - top - bottom,
			fill: "transparent",
			class: "hit",
			tabindex: 0,
			role: "button",
			"aria-label": `${b.name}: ${format(b[key])}. Vybrat blok.`,
		});
		hit.addEventListener("click", () => selectStep(id));
		hit.addEventListener("keydown", (event) => {
			if (event.key === "Enter" || event.key === " ") {
				event.preventDefault();
				selectStep(id);
			}
		});
		withTip(
			hit,
			`<b>${b.name}</b><br>${nf.format(Math.round(b[key]))} ${key === "params" ? "parametrů" : "operací"}` +
				` (${nf1.format((b[key] / total) * 100)} % celku)<br>výstup ${sizeOf(b.shape)}`,
		);
		svg.append(hit);
	});
	host.append(h("figcaption", {}, title, h("small", { text: subtitle })), svg);
}

function highlightCharts() {
	const isBlock = [...BLOCK_STEP.values()].includes(state.step);
	document.querySelectorAll(".colbar").forEach((bar) => {
		const on = !isBlock || bar.dataset.id === state.step;
		bar.setAttribute("opacity", on ? 1 : 0.35);
	});
}

function renderCharts() {
	columnChart(
		$("#chart-params"),
		"params",
		"Parametry podle bloku",
		"Kde síť „ukládá“ naučené znalosti: hlavně v hlubokých vrstvách",
		compact,
	);
	columnChart(
		$("#chart-macs"),
		"macs",
		"Výpočet podle bloku",
		"Kde síť „počítá“ nejvíc: hlavně v mělkých vrstvách, kde je obraz velký",
		(v) => `${nf1.format(v / 1e6)} mil.`,
	);
}

function renderBlocksTable() {
	const total = DATA.model.params;
	$("#blocks-table").append(
		h(
			"table",
			{ class: "left2" },
			h(
				"thead",
				{},
				h(
					"tr",
					{},
					h("th", { text: "Blok" }),
					h("th", { text: "Výstup" }),
					h("th", { text: "Parametry" }),
					h("th", { text: "Podíl" }),
					h("th", { text: "Operace (mil.)" }),
				),
			),
			h(
				"tbody",
				{},
				DATA.blocks.map((b) =>
					h(
						"tr",
						{},
						h("td", { text: b.name }),
						h("td", { text: sizeOf(b.shape) }),
						h("td", { class: "num", text: nf.format(b.params) }),
						h("td", { class: "num", text: `${nf1.format((b.params / total) * 100)} %` }),
						h("td", { class: "num", text: nf1.format(b.macs / 1e6) }),
					),
				),
			),
		),
	);
	const button = $("#toggle-table");
	button.addEventListener("click", () => {
		const box = $("#blocks-table");
		box.hidden = !box.hidden;
		button.textContent = box.hidden ? "Zobrazit tabulku" : "Skrýt tabulku";
		button.setAttribute("aria-expanded", String(!box.hidden));
	});
}

// ---- 4. metrics -----------------------------------------------------------------
function renderMetrics() {
	const short = (name) => name.replace("session-20261203-", "").replace("field-", "field ");
	const rows = [];
	for (const m of DATA.metrics) {
		DIRS.forEach((dir, i) => {
			const d = m.dirs[dir];
			const positives = d.tp + d.fn;
			rows.push(
				h(
					"tr",
					{},
					h("td", { text: i === 0 ? `${short(m.session)} (${m.role})` : "" }),
					h("td", { text: DIR_NAME[dir] }),
					h("td", { class: "num", text: nf.format(positives) }),
					h("td", {
						class: "num",
						text: positives ? `${nf1.format((d.tp / positives) * 100)} %` : "–",
					}),
					h("td", {
						class: `num${d.fn ? " warn" : ""}`,
						text: d.fn ? `⚠ ${nf.format(d.fn)}` : "0",
					}),
					h("td", { class: "num", text: nf.format(d.fp) }),
				),
			);
		});
	}
	$("#metrics").append(
		h(
			"table",
			{ class: "left2" },
			h(
				"thead",
				{},
				h(
					"tr",
					{},
					h("th", { text: "Sada" }),
					h("th", { text: "Směr" }),
					h("th", { text: "Překážek ve štítcích" }),
					h("th", { text: "Zachyceno" }),
					h("th", { text: "Minuto" }),
					h("th", { text: "Falešné poplachy" }),
				),
			),
			h("tbody", {}, rows),
		),
	);
	const m = DATA.model;
	$("#footer").textContent =
		"Síť běží přes OpenCV stejně jako na robotovi (včetně pravidla „tma nebo jednolitý obraz " +
		`= blokuj vše“). Soubor ${m.file}, SHA-256 ${m.sha256.slice(0, 16)}…. Štítky jsou ` +
		"zkontrolované soubory ze složky labels; štítek (vpřed, vlevo, vpravo) = (1, 1, 1) se " +
		"hodnotí jako (1, 0, 0), stejně jako při učení sítě. Sady 122217 a 123316 posloužily " +
		"k učení, ladění prahů a vlastnímu testu. Sada field byla nahrána až po natrénování, " +
		"takže je to nejpoctivější číslo.";
}

// ---- start ----------------------------------------------------------------------
$("#path-intro").textContent =
	`Snímek prochází ${STEPS.length} kroky zleva doprava. Mřížka se zmenšuje (mapy jsou čím dál ` +
	"hrubší) a kanálů přibývá: síť ztrácí přesnou polohu a získává popis toho, co na obraze je. " +
	"Klikněte na krok a uvidíte, co dělá a jak na něj reaguje vybraný snímek.";

document.addEventListener("keydown", (event) => {
	if (event.altKey || event.ctrlKey || event.metaKey) return;
	if (event.key === "ArrowRight") selectFrame(state.frame + 1);
	if (event.key === "ArrowLeft") selectFrame(state.frame - 1);
});

renderKpis();
renderStrip();
renderCharts();
renderBlocksTable();
renderMetrics();
document.querySelectorAll(".seg").forEach((button) => {
	button.addEventListener("click", () => selectView(button.dataset.view));
});
// A link such as #snimek=7&krok=fire5&mapy=surove opens that frame, step and view.
const wanted = new URLSearchParams(location.hash.slice(1));
const wantedStep = wanted.get("krok");
if (STEPS.some((step) => step.id === wantedStep)) state.step = wantedStep;
if (wanted.get("mapy") === "surove") state.view = "raw";
state.frame = Math.max(0, (Number(wanted.get("snimek")) || 1) - 1) % DATA.frames.length;
selectView(state.view);
selectFrame(state.frame);
highlightCharts();
