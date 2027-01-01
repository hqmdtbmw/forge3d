"""Pixel/receipt plumbing tests only; synthetic fixtures are not proof images."""
import tempfile
from pathlib import Path
import unittest
from PIL import Image
from forge.world_capture import match_frame, COLORS, X, Y, make_html

class CaptureTests(unittest.TestCase):
    def test_pixel_and_phase_both_required(self):
        with tempfile.TemporaryDirectory() as td:
            td=Path(td)
            ref=Image.new("RGB",(32,24),(90,80,70))
            ref.save(td/"ref.png")
            frame=Image.new("RGB",(100,100))
            frame.paste(ref,(X,Y))
            frame.paste(COLORS["build-settled"],(24,16,56,48))
            frame.save(td/"frame.png")
            self.assertEqual(match_frame(td/"frame.png",td/"ref.png","build")["phase"],
                             "build-settled")
            self.assertIsNone(match_frame(td/"frame.png",td/"ref.png","edit"))
            frame.paste((255,255,255),(X,Y,X+32,Y+24))
            frame.save(td/"wrong.png")
            self.assertIsNone(match_frame(td/"wrong.png",td/"ref.png","build"))

    def test_no_scaling_of_source_image(self):
        html=make_html(1920,1080)
        self.assertIn("const W=1920,H=1080",html)
        self.assertIn('img.width=W;img.height=H',html)
        self.assertIn('s.phase===wanted',html)

if __name__ == "__main__":
    unittest.main()
