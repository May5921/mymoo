import unittest
from unittest.mock import patch
from backend import ui,imagegen
class OutputTest(unittest.TestCase):
    def test_calc(self):
        p={"type":"calculator","title":"Total","inputs":[{"id":"x","label":"X","min":0,"max":10,"step":1,"value":2}],"expression":{"op":"mul","args":[{"ref":"x"},3]}}
        self.assertEqual(ui.validate(p)["expression"],p["expression"])
        with self.assertRaises(ValueError):ui.validate(dict(p,expression={"op":"eval","args":[1,2]}))
        with self.assertRaises(ValueError):ui.validate(dict(p,expression={"ref":"unknown"}))
        self.assertEqual(ui.validate({"type":"memory","title":"Memory","body":"Preference"})["body"],"Preference")
    def test_image_config(self):
        with patch.dict("os.environ",{"MAY_IMAGE_URL":"http://example.com","MAY_IMAGE_KEY":"test","MAY_IMAGE_MODEL":"m"}):
            self.assertIsNone(imagegen.config())
        with patch.dict("os.environ",{"MAY_IMAGE_URL":"https://example.com/images","MAY_IMAGE_KEY":"test","MAY_IMAGE_MODEL":"m"}):
            self.assertEqual(imagegen.config()["model"],"m")
