import json
import unittest
from unittest.mock import Mock
from backend import generation


def tool(name="memory.read", args=None):
    return "<may-ui>"+json.dumps({"type":"system.tool","name":name,"args":args or {}})+"</may-ui>"


class GenerationLoopTests(unittest.TestCase):
    def run_turn(self, replies, runtime=None, quota=True):
        events=[]; requests=[]; closed=[]
        runtime=runtime or Mock()
        charge=Mock(return_value=quota)
        def stream(row,messages):
            index=len(requests)
            requests.append(list(messages))
            try:
                for chunk in replies[index]:
                    yield {"type":"delta","text":chunk}
            finally:
                closed.append(index)
        generation.run({}, "system", [{"role":"user","content":"question"}],
                       runtime, {}, "question", charge=charge, emit=events.append,
                       stream_fn=stream)
        return events,requests,closed,charge,runtime

    def test_plain_answer_does_not_need_extra_model_call(self):
        events,requests,closed,charge,runtime=self.run_turn([["hello"," world"]])
        self.assertEqual(len(requests),1)
        self.assertEqual(closed,[0])
        charge.assert_not_called()
        runtime.invoke.assert_not_called()
        self.assertEqual("".join(x["text"] for x in events if x["type"]=="delta"),"hello world")
        self.assertEqual(events[-1]["reason"],"completed")

    def test_tool_outcome_reaches_next_round(self):
        runtime=Mock()
        runtime.invoke.return_value=({"fact":"verified"},None,None)
        call=tool()
        events,requests,closed,charge,_=self.run_turn([[call[:5],call[5:]],["answer"]],runtime)
        self.assertEqual(len(requests),2)
        self.assertEqual(closed,[0,1])
        self.assertIn("verified",requests[1][-1]["content"])
        charge.assert_called_once()
        runtime.invoke.assert_called_once()
        self.assertEqual(events[-1]["reason"],"completed")
        self.assertFalse(any("system.tool" in e.get("text","") for e in events))

    def test_quota_blocks_tool_execution(self):
        events,requests,closed,charge,runtime=self.run_turn([[tool()]],quota=False)
        self.assertEqual(len(requests),1)
        runtime.invoke.assert_not_called()
        self.assertTrue(any(e["type"]=="warning" for e in events))

    def test_approval_stops_generation(self):
        runtime=Mock()
        runtime.invoke.return_value=({"status":"pending_confirmation"},{"id":"p"},None)
        events,requests,closed,charge,_=self.run_turn([[tool()]],runtime)
        self.assertEqual(len(requests),1)
        self.assertTrue(any(e["type"]=="confirmation_required" for e in events))
        self.assertEqual(events[-1]["reason"],"awaiting_approval")

    def test_round_limit_never_executes_last_request(self):
        runtime=Mock()
        runtime.invoke.return_value=({},None,None)
        events,requests,closed,charge,_=self.run_turn([[tool()],[tool()],[tool()]],runtime)
        self.assertEqual(len(requests),3)
        self.assertEqual(runtime.invoke.call_count,2)
        self.assertEqual(charge.call_count,2)
        self.assertTrue(any(e["type"]=="warning" for e in events))


if __name__=="__main__":
    unittest.main()
