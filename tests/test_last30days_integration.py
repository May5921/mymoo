import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from backend.mio_public import last30days_board

class Last30daysIntegration(unittest.TestCase):
    def test_disabled(self):
        with patch.dict(os.environ, {"MAY_LAST30DAYS_SNAPSHOT": ""}):
            self.assertIsNone(last30days_board())

    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "discovery.json"
            data = {"kind":"discovery","schema_version":"1.1","generated_at":datetime.now(timezone.utc).isoformat(),"outcome":"ok","results":[{"rank":2,"name":"Test topic","why_spiking":"Test evidence","evidence_urls":["https://example.org/research"]},{"rank":1,"name":"Invalid","evidence_urls":["javascript:alert(1)"]}]}
            with patch.dict(os.environ, {"MAY_LAST30DAYS_SNAPSHOT":str(path)}):
                path.write_text(json.dumps(data))
                board=last30days_board()
                self.assertEqual(board["status"],"live")
                self.assertEqual(len(board["items"]),1)
                self.assertEqual(board["items"][0]["rank"],2)
                self.assertEqual(board["items"][0]["evidenceUrls"],["https://example.org/research"])
                data["outcome"]="nothing-solid"
                data["results"]=[]
                path.write_text(json.dumps(data))
                self.assertEqual(last30days_board()["items"],[])
                path.write_text("broken")
                self.assertEqual(last30days_board()["status"],"unavailable")

if __name__=="__main__":
    unittest.main()
