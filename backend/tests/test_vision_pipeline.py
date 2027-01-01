import unittest

import numpy as np

from app.vision import POSE_CONNECTIONS, POSE_NAMES, _assign_teams, _pose_bbox, update_player_tracks


class VisionPipelineTests(unittest.TestCase):
    def test_pose_landmark_schema_has_33_points(self):
        self.assertEqual(len(POSE_NAMES), 33)
        self.assertIn("left_wrist", POSE_NAMES)
        self.assertIn("right_ankle", POSE_NAMES)
        self.assertIn((11, 13), POSE_CONNECTIONS)
        self.assertIn((25, 27), POSE_CONNECTIONS)

    def test_pose_bbox_uses_visible_landmarks(self):
        points = [
            {"x": 20.0, "y": 30.0, "visibility": 0.9},
            {"x": 80.0, "y": 100.0, "visibility": 0.8},
            {"x": 500.0, "y": 500.0, "visibility": 0.1},
        ]
        box = _pose_bbox(points, 200, 200)
        self.assertEqual(box, {"x": 20, "y": 30, "width": 60, "height": 70})

    def test_different_jersey_colors_split_into_two_teams(self):
        players = [
            {"jersey_color": {"h": 0, "s": 220, "v": 210}},
            {"jersey_color": {"h": 110, "s": 220, "v": 210}},
        ]
        _assign_teams(players)
        self.assertEqual({p["team"] for p in players}, {"team_a", "team_b"})

    def test_similar_jersey_colors_are_not_forced_into_teams(self):
        players = [
            {"jersey_color": {"h": 10, "s": 200, "v": 180}},
            {"jersey_color": {"h": 11, "s": 202, "v": 182}},
        ]
        _assign_teams(players)
        self.assertEqual({p["team"] for p in players}, {"unknown"})

    def test_tracking_keeps_id_for_nearby_player(self):
        tracker = {"tracks": {}, "next_id": 1, "frame_index": 0}
        first = [{"bbox": {"x": 100, "y": 100, "width": 50, "height": 120},
                  "jersey_color": None, "team": "unknown"}]
        update_player_tracks(first, tracker, (720, 1280, 3))
        first_id = first[0]["track_id"]
        second = [{"bbox": {"x": 104, "y": 102, "width": 50, "height": 120},
                   "jersey_color": None, "team": "unknown"}]
        update_player_tracks(second, tracker, (720, 1280, 3))
        self.assertEqual(second[0]["track_id"], first_id)


if __name__ == "__main__":
    unittest.main()
