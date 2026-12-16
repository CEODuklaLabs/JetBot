"""Pretrained SqueezeNet with three outputs: block forward, left, right."""

import torch
from torch import nn
from torchvision.models import SqueezeNet1_1_Weights, squeezenet1_1

from jetbot_web.netdetector import INPUT_SIZE

INPUT_SHAPE = (1, 3, INPUT_SIZE[1], INPUT_SIZE[0])


def build(pretrained=True):
	"""Return the network; its outputs are logits in the order of Detection."""
	weights = SqueezeNet1_1_Weights.IMAGENET1K_V1 if pretrained else None
	features = squeezenet1_1(weights=weights).features
	# 512 maps of 5 x 13. The head keeps their positions: averaging them all would
	# lose which side of the picture the line is on.
	head = nn.Sequential(
		nn.Conv2d(512, 32, 1),
		nn.ReLU(),
		nn.Flatten(),
		nn.Dropout(0.5),
		nn.Linear(32 * 5 * 13, 3),
	)
	return nn.Sequential(features, head)


def export(net, path):
	# The old exporter and opset 9, because the robot has OpenCV 4.1.1.
	net.eval()
	torch.onnx.export(
		net,
		torch.zeros(INPUT_SHAPE),
		path,
		opset_version=9,
		input_names=["input"],
		output_names=["output"],
		dynamo=False,
	)
