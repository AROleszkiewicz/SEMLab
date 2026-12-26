"""Create a transient deterministic model to exercise prompts, bounds and tile edges."""

from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from onnx import TensorProto, helper, save
from semlab.segment import predict


def main():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.onnx"
        node = helper.make_node("Gather", ["image", "index"], ["mask"], axis=1)
        graph = helper.make_graph(
            [node],
            "positive-prompt",
            [helper.make_tensor_value_info("image", TensorProto.FLOAT, [1, 3, 128, 128])],
            [helper.make_tensor_value_info("mask", TensorProto.FLOAT, [1, 1, 128, 128])],
            [helper.make_tensor("index", TensorProto.INT64, [1], [1])],
        )
        save(helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=9), path)
        y, x = np.mgrid[:209, :281]
        marks = [dict(x=96, y=96, label="positive", radius=12), dict(x=2, y=2, label="negative")]
        mask, _ = predict(x + y, path, marks, tile=128, halo=16)
        assert np.array_equal(mask, 255 * ((x - 96) ** 2 + (y - 96) ** 2 <= 144))
        try:
            predict(x + y, path, marks + [dict(x=96, y=96, label="negative")], tile=128, halo=16)
        except ValueError as exc:
            assert "overlap" in str(exc)
        else:
            raise AssertionError("Conflicting prompts accepted")
        print("Native ONNX runtime: point prompt across four tiles and conflict rejection passed.")


if __name__ == "__main__":
    main()
