"""Build-time: write a tiny MatMul/Conv ONNX model plus a numpy reference output."""
import json
import os
import sys

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

out_dir = sys.argv[1]
os.makedirs(out_dir, exist_ok=True)
rng = np.random.default_rng(42)
x = rng.standard_normal((1, 1, 32, 32)).astype(np.float32)
k = rng.standard_normal((4, 1, 3, 3)).astype(np.float32) * 0.3
w1 = rng.standard_normal((4 * 30 * 30, 64)).astype(np.float32) * 0.02
b1 = rng.standard_normal((64,)).astype(np.float32) * 0.1
w2 = rng.standard_normal((64, 10)).astype(np.float32) * 0.1

nodes = [
    helper.make_node("Conv", ["x", "k"], ["c"]),
    helper.make_node("Relu", ["c"], ["r"]),
    helper.make_node("Reshape", ["r", "shape"], ["f"]),
    helper.make_node("MatMul", ["f", "w1"], ["m1"]),
    helper.make_node("Add", ["m1", "b1"], ["a1"]),
    helper.make_node("Tanh", ["a1"], ["t1"]),
    helper.make_node("MatMul", ["t1", "w2"], ["y"]),
]
inits = [numpy_helper.from_array(a, n) for a, n in
         [(k, "k"), (w1, "w1"), (b1, "b1"), (w2, "w2"), (np.array([1, -1], np.int64), "shape")]]
graph = helper.make_graph(
    nodes, "kmproof_tiny",
    [helper.make_tensor_value_info("x", TensorProto.FLOAT, [1, 1, 32, 32])],
    [helper.make_tensor_value_info("y", TensorProto.FLOAT, [1, 10])], inits)
model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], producer_name="km-proof")
model.ir_version = 8
onnx.checker.check_model(model)
onnx.save(model, os.path.join(out_dir, "tiny.onnx"))

# numpy reference (valid conv, no padding)
c = np.zeros((1, 4, 30, 30), np.float32)
for o in range(4):
    for i in range(3):
        for j in range(3):
            c[0, o] += k[o, 0, i, j] * x[0, 0, i:i + 30, j:j + 30]
y = np.tanh(np.maximum(c, 0).reshape(1, -1) @ w1 + b1) @ w2
json.dump({"input_name": "x", "input": x.tolist(), "output": y.ravel().tolist(),
           "checksum": float(y.sum())}, open(os.path.join(out_dir, "tiny_ref.json"), "w"))
print("wrote tiny.onnx", os.path.getsize(os.path.join(out_dir, "tiny.onnx")), "bytes; checksum", float(y.sum()))
