import unittest

import numpy as np

from app.vision import _decode_yolox


class YoloXDecodeTests(unittest.TestCase):
    def test_empty_predictions_return_no_detections(self):
        output = np.zeros((3549, 85), dtype=np.float32)
        result = _decode_yolox(output, 1.0, 416, 416, 0.25)
        self.assertEqual(result, [])

    def test_person_detection_is_decoded_to_source_coordinates(self):
        output = np.zeros((3549, 85), dtype=np.float32)
        output[0, 0:4] = [1.0, 1.0, float(np.log(4.0)), float(np.log(4.0))]
        output[0, 4] = 0.99
        output[0, 5] = 0.99
        result = _decode_yolox(output, 1.0, 416, 416, 0.25)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["label"], "person")
        self.assertGreater(result[0]["confidence"], 0.9)
        self.assertEqual(result[0]["bbox"], {"x": 0, "y": 0, "width": 24, "height": 24})

    def test_detections_are_scaled_back_to_original_frame(self):
        output = np.zeros((3549, 85), dtype=np.float32)
        output[0, 0:4] = [2.0, 2.0, float(np.log(4.0)), float(np.log(4.0))]
        output[0, 4] = 0.99
        output[0, 5] = 0.99
        result = _decode_yolox(output, 0.5, 832, 832, 0.25)
        self.assertEqual(result[0]["bbox"]["width"], 64)
        self.assertEqual(result[0]["bbox"]["height"], 64)


if __name__ == "__main__":
    unittest.main()
