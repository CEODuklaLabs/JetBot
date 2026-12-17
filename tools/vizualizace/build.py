"""Build one self-contained HTML page that visualises the blocker network.

Reads the network, the labels and the recorded frames, runs the network with
OpenCV (the same way the robot does) and writes sit-vizualizace.html next to
this file. Needs opencv-python, numpy and onnx on the PC.

python tools/vizualizace/build.py [folder with the recorded frames]

The frames are not in git (data/ is ignored); the default folder is data/.
"""

import base64
import csv
import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
import onnx
from onnx import numpy_helper, shape_inference

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
FRAMES = Path(sys.argv[1]) if len(sys.argv) > 1 else PROJECT / "data"
MODEL = PROJECT / "models" / "blocker.onnx"
THRESHOLDS = PROJECT / "models" / "blocker.json"
DIRECTIONS = ("forward", "left", "right")
# The diverging pair of the reference palette, as BGR for OpenCV:
# blue #257de0 (for blocking, also the sequential hue) and red #ec4647 (against).
BLUE_BGR = (224, 125, 37)
RED_BGR = (71, 70, 236)

sys.path.insert(0, str(PROJECT))
from jetbot_web.netdetector import (
	INPUT_SIZE,
	ROI_TOP,
	NetDetector,
	preprocess,
)

SESSIONS = [
	(
		"session-20261203-122217",
		FRAMES / "session-20261203-122217",
		PROJECT / "labels" / "session-20261203-122217.csv",
		"učení a test",
	),
	(
		"session-20261203-123316",
		FRAMES / "session-20261203-123316",
		PROJECT / "labels" / "session-20261203-123316.csv",
		"učení a test",
	),
	(
		"field-session-20261203-203722",
		FRAMES / "field" / "session-20261203-203722",
		PROJECT / "labels" / "field-session-20261203-203722.csv",
		"nová data",
	),
]


def dims_of(value):
	return [d.dim_value for d in value.type.tensor_type.shape.dim]


def attributes(node):
	return {a.name: onnx.helper.get_attribute_value(a) for a in node.attribute}


def describe_graph():
	"""Blocks (Conv1, Fire2 ... FC) with their layers, shapes and costs."""
	model = onnx.load(MODEL)
	inferred = shape_inference.infer_shapes(model)
	shapes = {}
	for value in (
		list(inferred.graph.value_info)
		+ list(inferred.graph.input)
		+ list(inferred.graph.output)
	):
		shapes[value.name] = dims_of(value)
	weights = {i.name: numpy_helper.to_array(i) for i in model.graph.initializer}
	nodes = list(model.graph.node)

	def conv_info(node):
		kernel = weights[node.input[1]]
		out = shapes[node.output[0]]
		group = int(attributes(node).get("group", 1))
		return {
			"kernel": int(kernel.shape[2]),
			"stride": int(attributes(node).get("strides", [1, 1])[0]),
			"in": int(kernel.shape[1]) * group,
			"out": int(kernel.shape[0]),
			"params": sum(int(weights[i].size) for i in node.input if i in weights),
			"macs": int(out[1] * out[2] * out[3] * np.prod(kernel.shape[1:])),
		}

	blocks, members = [], []
	fire = 2
	last_conv = max(i for i, n in enumerate(nodes) if n.op_type == "Conv")
	for index, node in enumerate(nodes):
		members.append(node)
		if node.op_type == "MaxPool" and not blocks:
			name, kind = "Conv1", "conv"
		elif node.op_type == "Concat":
			name, kind = f"Fire{fire}", "fire"
			fire += 1
		elif index == last_conv + 1:
			name, kind = "Konv. 1×1", "head_conv"
		elif node.op_type == "Gemm":
			name, kind = "FC", "fc"
		else:
			continue
		# A max-pool closes Conv1, but the block's own output is the ReLU before it.
		out_node = nodes[index - 1] if node.op_type == "MaxPool" else node
		first = next(n for n in members if n.op_type in ("Conv", "Gemm"))
		pools = [n for n in members if n.op_type == "MaxPool"]
		pool = None
		if pools:
			pool_attrs = attributes(pools[0])
			pool = {
				"where": "after" if kind == "conv" else "before",
				"kernel": int(pool_attrs["kernel_shape"][0]),
				"stride": int(pool_attrs["strides"][0]),
				"from": shapes[pools[0].input[0]][1:],
				"to": shapes[pools[0].output[0]][1:],
				"tensor": pools[0].output[0],
			}
		convs = [conv_info(n) for n in members if n.op_type == "Conv"]
		if kind == "fc":
			params = sum(int(weights[i].size) for i in node.input if i in weights)
			macs = int(weights[node.input[1]].size)
		else:
			params = sum(c["params"] for c in convs)
			macs = sum(c["macs"] for c in convs)
		next_is_pool = index + 1 < len(nodes) and nodes[index + 1].op_type == "MaxPool"
		blocks.append(
			{
				"name": name,
				"kind": kind,
				"params": params,
				"macs": macs,
				"in_shape": shapes[first.input[0]][1:],
				"shape": shapes[out_node.output[0]][1:],
				"pool_after": next_is_pool or kind == "conv",
				"pool": pool,
				"convs": convs,
				"tensor": out_node.output[0],
			}
		)
		members = []

	gemm = next(n for n in nodes if n.op_type == "Gemm")
	fc_weight = weights[gemm.input[1]]
	if not attributes(gemm).get("transB", 0):
		fc_weight = fc_weight.T
	fc_bias = weights[gemm.input[2]]
	conv1_weight = weights[nodes[0].input[1]]
	ops = {}
	for node in nodes:
		ops[node.op_type] = ops.get(node.op_type, 0) + 1
	total = sum(int(w.size) for w in weights.values())
	assert total == sum(b["params"] for b in blocks), "every weight in one block"

	# Expose the block and max-pool outputs, so that OpenCV returns them.
	info = {v.name: v for v in inferred.graph.value_info}
	for block in blocks:
		if block["kind"] != "fc":
			model.graph.output.add().CopyFrom(info[block["tensor"]])
		if block["pool"]:
			model.graph.output.add().CopyFrom(info[block["pool"]["tensor"]])
	probe = Path(tempfile.gettempdir()) / "blocker-probe.onnx"
	onnx.save(model, probe)
	graph = {
		"blocks": blocks,
		"ops": ops,
		"total": total,
		"nodes": len(nodes),
		"fc_weight": fc_weight,
		"fc_bias": fc_bias,
		"conv1_weight": conv1_weight,
	}
	return graph, probe


def steps_of(blocks):
	"""The path of one frame: input, every block and max-pool, output."""
	shape = [3, INPUT_SIZE[1], INPUT_SIZE[0]]
	steps = [{"id": "input", "name": "Vstup", "kind": "input", "shape": shape}]
	pools = 0
	for block in blocks:
		pool = block["pool"]
		if pool:
			pools += 1
			pool_step = {
				"id": f"pool{pools}",
				"name": "MaxPool",
				"kind": "pool",
				"in_shape": pool["from"],
				"shape": pool["to"],
				"kernel": pool["kernel"],
				"stride": pool["stride"],
				"tensor": pool["tensor"],
			}
		if pool and pool["where"] == "before":
			steps.append(pool_step)
		step_id = "head" if block["kind"] == "head_conv" else block["name"].lower()
		steps.append({**block, "id": step_id, "pool": None})
		if pool and pool["where"] == "after":
			steps.append(pool_step)
	steps.append({"id": "output", "name": "Výstup", "kind": "output", "shape": [3]})
	return steps


def encode_png(image):
	_, data = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 9])
	return "data:image/png;base64," + base64.b64encode(data).decode()


def png_uri(values, size=None):
	"""One blue hue, opacity carries the value: it fades into any surface.

	Without a size the map keeps its own grid, one pixel per cell.
	"""
	values = np.clip(values.astype(np.float32), 0, 1)
	if size is None:
		big = values
	else:
		big = cv2.resize(values, size, interpolation=cv2.INTER_CUBIC)
	height, width = big.shape
	alpha = (np.clip(big, 0, 1) * 255).astype(np.uint8) // 8 * 8
	image = np.zeros((height, width, 4), np.uint8)
	image[..., :3] = BLUE_BGR
	image[..., 3] = alpha
	return encode_png(image)


def diverging_uri(values):
	"""Values from -1 to 1, one pixel per cell: blue for, red against, clear at 0."""
	big = values.astype(np.float32)
	image = np.zeros((*big.shape, 4), np.uint8)
	positive = big > 0
	image[positive, :3] = BLUE_BGR
	image[~positive, :3] = RED_BGR
	image[..., 3] = (np.clip(np.abs(big), 0, 1) * 255).astype(np.uint8)
	return encode_png(image)


def filters_uri(kernels, cell=24, gap=4, columns=8):
	"""The first layer's 3 x 3 RGB filters as a grid; grey is zero."""
	rows = math.ceil(len(kernels) / columns)
	height = rows * cell + (rows - 1) * gap
	width = columns * cell + (columns - 1) * gap
	image = np.zeros((height, width, 4), np.uint8)
	for index, kernel in enumerate(kernels):
		kernel = kernel / max(float(np.abs(kernel).max()), 1e-6)
		rgb = ((kernel.transpose(1, 2, 0) * 0.5 + 0.5) * 255).astype(np.uint8)
		big = cv2.resize(rgb[..., ::-1], (cell, cell), interpolation=cv2.INTER_NEAREST)
		row, column = divmod(index, columns)
		y, x = row * (cell + gap), column * (cell + gap)
		image[y : y + cell, x : x + cell, :3] = big
		image[y : y + cell, x : x + cell, 3] = 255
	return encode_png(image)


def jpg_uri(image, quality=80):
	_, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
	return "data:image/jpeg;base64," + base64.b64encode(data).decode()


def read_labels(path):
	"""Checked labels. As in training, (1, 1, 1) counts as (1, 0, 0)."""
	with open(path, newline="") as handle:
		labels = {
			row["file"]: tuple(int(row[d]) for d in DIRECTIONS)
			for row in csv.DictReader(handle)
		}
	return {k: (1, 0, 0) if v == (1, 1, 1) else v for k, v in labels.items()}


def evaluate(detector):
	"""Run the robot's own detector over every labelled frame."""
	results = []
	for name, folder, labels_path, _ in SESSIONS:
		labels = read_labels(labels_path)
		for file, label in sorted(labels.items()):
			frame = cv2.imread(str(folder / file))
			if frame is None:
				continue
			decision = tuple(int(v) for v in detector.detect(frame))
			probability = detector._probabilities(frame)
			results.append(
				{
					"session": name,
					"file": file,
					"path": folder / file,
					"label": label,
					"decision": decision,
					"prob": [round(float(p), 3) for p in probability],
				}
			)
	return results


def metrics_of(results):
	rows = []
	for name, _, _, role in SESSIONS:
		part = [r for r in results if r["session"] == name]
		row = {"session": name, "role": role, "frames": len(part), "dirs": {}}
		for i, direction in enumerate(DIRECTIONS):
			tp = sum(1 for r in part if r["label"][i] and r["decision"][i])
			fn = sum(1 for r in part if r["label"][i] and not r["decision"][i])
			fp = sum(1 for r in part if not r["label"][i] and r["decision"][i])
			tn = sum(1 for r in part if not r["label"][i] and not r["decision"][i])
			row["dirs"][direction] = {"tp": tp, "fn": fn, "fp": fp, "tn": tn}
		rows.append(row)
	return rows


def spread(items, count):
	if len(items) <= count:
		return list(items)
	step = len(items) / count
	return [items[int(step * i + step / 2)] for i in range(count)]


def pick_frames(results):
	"""A readable mix: clear frames, hits, missed obstacles and false alarms."""
	pool = [r for r in results if r["session"].startswith("field")] or results
	label, decision = "label", "decision"

	def hit(r, i):
		return r[label][i] and r[decision][i]

	groups = [
		("volno", [r for r in pool if not any(r[label]) and not any(r[decision])], 2),
		("vpred", [r for r in pool if hit(r, 0)], 2),
		("vlevo", [r for r in pool if hit(r, 1) and not r[label][0]], 1),
		("vpravo", [r for r in pool if hit(r, 2) and not r[label][0]], 1),
	]
	missed = [
		r for r in pool if any(r[label][i] and not r[decision][i] for i in range(3))
	]
	missed.sort(
		key=lambda r: min(
			r["prob"][i] for i in range(3) if r[label][i] and not r[decision][i]
		)
	)
	false_alarm = [
		r for r in pool if any(r[decision][i] and not r[label][i] for i in range(3))
	]
	false_alarm.sort(
		key=lambda r: (
			-max(r["prob"][i] for i in range(3) if r[decision][i] and not r[label][i])
		)
	)
	groups += [("nezachyceno", missed, 2), ("poplach", false_alarm, 2)]
	picked, seen = [], set()
	for kind, items, count in groups:
		chosen = (
			items[:count]
			if kind in ("nezachyceno", "poplach")
			else spread(items, count)
		)
		for r in chosen:
			if r["path"] not in seen:
				seen.add(r["path"])
				picked.append({**r, "kind": kind})
	return picked


def occlusion(net, blob, patch=24, stride=8):
	"""Drop of each output score (logit) when a square of the input is blanked.

	The logit does not saturate, so a decision made with probability 1.00 still
	shows which area it rests on.
	"""
	net.setInput(blob)
	base = net.forward().reshape(3).copy()
	_, _, height, width = blob.shape
	heat = np.zeros((3, height, width), np.float32)
	count = np.zeros((height, width), np.float32)
	for top in range(0, height - patch + 1, stride):
		for left in range(0, width - patch + 1, stride):
			masked = blob.copy()
			masked[:, :, top : top + patch, left : left + patch] = 0  # the mean colour
			net.setInput(masked)
			drop = base - net.forward().reshape(3)
			heat[:, top : top + patch, left : left + patch] += np.maximum(drop, 0)[
				:, None, None
			]
			count[top : top + patch, left : left + patch] += 1
	heat /= np.maximum(count, 1)
	peaks = [round(float(heat[i].max()), 3) for i in range(3)]
	# One scale for the three outputs, so that a weak response stays weak.
	return heat / max(float(heat.max()), 2.0), peaks


def baseline(probe, out_names, tensors):
	"""Average output of each layer over every labelled frame."""
	sums, count = {}, 0
	for _, folder, labels_path, _ in SESSIONS:
		for file in sorted(read_labels(labels_path)):
			image = cv2.imread(str(folder / file))
			if image is None:
				continue
			probe.setInput(preprocess(image))
			outputs = dict(zip(out_names, probe.forward(out_names)))
			for tensor in tensors:
				sums[tensor] = sums.get(tensor, 0) + outputs[tensor][0].astype(
					np.float64
				)
			count += 1
	return {t: (s / count).astype(np.float32) for t, s in sums.items()}, count


def channel_view(channels):
	"""Mean over channels and the six channels with the strongest mean."""
	count = channels.shape[0]
	mean = channels.mean(axis=0)
	# Contrast stretch of each map to its own range; the page says so.
	low, high = (float(v) for v in np.percentile(mean, (2, 99.5)))
	mean = (mean - low) / max(high - low, 1e-6)
	strength = channels.reshape(count, -1).mean(axis=1)
	top = np.argsort(strength)[::-1][:6]
	return {
		"mean": png_uri(mean),
		"top": [
			png_uri(channels[i] / max(float(channels[i].max()), 1e-6)) for i in top
		],
		"top_ids": [int(i) for i in top],
	}


def layer_view(tensor, average):
	"""The raw layer output, and where it is stronger than on the average frame.

	The raw maps are dominated by what every frame shares (for example the edges
	of the grid, where the convolutions see padding); the difference shows what
	is particular to this frame.
	"""
	channels = tensor[0]
	return {
		"active": round(float((channels > 0).mean()) * 100, 1),
		"raw": channel_view(channels),
		"dev": channel_view(np.maximum(channels - average, 0)),
	}


def score_view(weight, bias, features, logits):
	"""Split each score exactly into the share of every grid cell.

	score = sum over 32 channels x 5 x 13 cells of weight * value, plus the bias,
	so summing over the channels gives one number per cell.
	"""
	values = features[0]
	cells = (weight.reshape(3, *values.shape) * values[None]).sum(axis=1)
	scale = max(float(np.abs(cells).max()), 1e-6)
	logits = logits.reshape(3)
	parts = []
	for i in range(3):
		total = float(cells[i].sum() + bias[i])
		assert abs(total - float(logits[i])) < 1e-3 * max(1.0, abs(total)), "split"
		parts.append(
			{
				"map": diverging_uri(cells[i] / scale),
				"pos": round(float(cells[i][cells[i] > 0].sum()), 2),
				"neg": round(float(cells[i][cells[i] < 0].sum()), 2),
				"bias": round(float(bias[i]), 2),
				"score": round(total, 2),
			}
		)
	return parts


def main():
	graph, probe_path = describe_graph()
	blocks = graph["blocks"]
	thresholds = json.loads(THRESHOLDS.read_text())
	detector = NetDetector(str(MODEL), str(THRESHOLDS))
	print("hodnotim snimky ...")
	results = evaluate(detector)
	metrics = metrics_of(results)
	picked = pick_frames(results)
	print("snimku celkem:", len(results), " vybrano:", len(picked))

	probe = cv2.dnn.readNetFromONNX(str(probe_path))
	plain = cv2.dnn.readNetFromONNX(str(MODEL))
	out_names = list(probe.getUnconnectedOutLayersNames())
	head_tensor = next(b["tensor"] for b in blocks if b["kind"] == "head_conv")
	steps = steps_of(blocks)
	mapped = [s for s in steps if s.get("tensor") and s["kind"] != "fc"]
	print("prumerny snimek ...")
	average, average_count = baseline(probe, out_names, [s["tensor"] for s in mapped])
	frames = []
	for number, item in enumerate(picked):
		image = cv2.imread(str(item["path"]))
		top = int(image.shape[0] * ROI_TOP)
		blob = preprocess(image)
		probe.setInput(blob)
		by_name = dict(zip(out_names, probe.forward(out_names)))
		heat, peaks = occlusion(plain, blob)
		seen = cv2.resize(image[top:], INPUT_SIZE, interpolation=cv2.INTER_AREA)
		frames.append(
			{
				"id": number,
				"session": item["session"],
				"file": item["file"],
				"kind": item["kind"],
				"label": list(item["label"]),
				"decision": list(item["decision"]),
				"prob": item["prob"],
				"size": [image.shape[1], image.shape[0]],
				"roi_top": top,
				"full": jpg_uri(image),
				"crop": jpg_uri(image[top:]),
				"input": jpg_uri(seen, 90),
				"occlusion": [png_uri(heat[i], (336, 144)) for i in range(3)],
				"occlusion_peak": peaks,
				"layers": {
					s["id"]: layer_view(by_name[s["tensor"]], average[s["tensor"]])
					for s in mapped
				},
				"scores": score_view(
					graph["fc_weight"],
					graph["fc_bias"],
					by_name[head_tensor],
					by_name["output"],
				),
			}
		)
		print("  snimek", number + 1, "/", len(picked), item["kind"], item["file"])

	for item in blocks + steps:
		item.pop("tensor", None)
		if item.get("pool"):
			item["pool"].pop("tensor", None)
	data = {
		"model": {
			"file": "models/blocker.onnx",
			"bytes": MODEL.stat().st_size,
			"sha256": hashlib.sha256(MODEL.read_bytes()).hexdigest(),
			"params": graph["total"],
			"macs": sum(b["macs"] for b in blocks),
			"nodes": graph["nodes"],
			"ops": graph["ops"],
			"input": [3, INPUT_SIZE[1], INPUT_SIZE[0]],
			"thresholds": thresholds,
			"conv1_filters": filters_uri(graph["conv1_weight"]),
			"average_frames": average_count,
		},
		"blocks": blocks,
		"steps": steps,
		"frames": frames,
		"metrics": metrics,
	}
	for row in metrics:
		d = row["dirs"]
		print(
			row["session"],
			{
				k: f"miss {v['fn']}/{v['tp'] + v['fn']} fp {v['fp']}"
				for k, v in d.items()
			},
		)
	template = (HERE / "template.html").read_text(encoding="utf-8")
	script = (HERE / "app.js").read_text(encoding="utf-8")
	payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
	for marker in ("/*__DATA__*/", "/*__SCRIPT__*/"):
		assert template.count(marker) == 1, f"template must hold {marker} once"
	html = template.replace("/*__DATA__*/", payload).replace("/*__SCRIPT__*/", script)
	out = HERE / "sit-vizualizace.html"
	out.write_text(html, encoding="utf-8", newline="\n")
	probe_path.unlink(missing_ok=True)
	print("hotovo:", out, round(out.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
	main()
