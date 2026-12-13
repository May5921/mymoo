import unittest, json
from backend.ui import Parser,validate,validate_many
from backend.storage import validate_threads

CHOICE={"type":"choice","title":"Plan","options":[{"id":"a","label":"A"},{"id":"b","label":"B"}]}

class UITest(unittest.TestCase):
    def test_stream_split_at_every_character(self):
        p=Parser();out=[]
        raw="Before <may-ui>"+json.dumps(CHOICE)+"</may-ui> after"
        for char in raw:out+=p.feed(char)
        out+=p.finish()
        self.assertEqual("".join(x["text"] for x in out if x["type"]=="delta"),"Before  after")
        self.assertEqual([x["item"] for x in out if x["type"]=="component"],[validate(CHOICE)])
    def test_invalid_and_partial_hidden(self):
        p=Parser();out=p.feed("hello<may-ui>{broken}</may-ui>ok<may-ui>private")+p.finish()
        self.assertEqual("".join(x["text"] for x in out if x["type"]=="delta"),"hellook")
        self.assertEqual(sum(x["type"]=="warning" for x in out),2)
    def test_limits(self):
        p=Parser();raw="<may-ui>"+json.dumps(CHOICE)+"</may-ui>"
        out=p.feed(raw*4)+p.finish()
        self.assertEqual(sum(x["type"]=="component" for x in out),3)
        with self.assertRaises(ValueError):validate_many([CHOICE]*4)
        with self.assertRaises(ValueError):validate(dict(CHOICE,options=[{"id":"a","label":"A"}]*2))
        with self.assertRaises(ValueError):validate({"type":"chart","title":"x","kind":"bar","data":[{"label":"a","value":float("nan")}]})
        with self.assertRaises(ValueError):validate({"type":"html","title":"x"})
    def test_schema_discards_executable_fields(self):
        self.assertNotIn("script",validate(dict(CHOICE,script="alert(1)")))
        self.assertEqual(validate({"type":"document","title":"Draft","body":"text"})["body"],"text")
        self.assertEqual(validate({"type":"form","title":"Form","fields":[{"id":"n","label":"Name","type":"text","required":True}]})["fields"][0]["required"],True)
    def test_history_validation(self):
        thread={"id":"t","title":"x","updated":1,"messages":[{"id":"m","role":"assistant","content":"hello","components":[CHOICE]}]}
        self.assertIn("choice",validate_threads([thread]))
        thread["messages"][0]["components"]=[{"type":"html","title":"x"}]
        with self.assertRaises(ValueError):validate_threads([thread])
