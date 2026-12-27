import json
import unittest
from unittest.mock import Mock
from backend import generation


def tool(name="memory.read", args=None):
    return "<may-ui>"+json.dumps({"type":"system.tool","name":name,"args":args or {}})+"</may-ui>"


class GenerationLoopTests(unittest.TestCase):
    def run_turn(self, replies, runtime=None, quota=True, **kwargs):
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
                       stream_fn=stream, **kwargs)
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
        self.assertEqual(events[-1]["reason"],"quota")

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
        rounds=generation.MAX_TOOL_ROUNDS
        events,requests,closed,charge,_=self.run_turn([[tool("memo.get",{"id":str(i)})] for i in range(rounds+1)],runtime)
        self.assertEqual(len(requests),rounds+1)
        self.assertEqual(runtime.invoke.call_count,rounds)
        self.assertEqual(charge.call_count,rounds)
        self.assertTrue(any(e["type"]=="warning" for e in events))
        self.assertEqual(events[-1]["reason"],"tool_limit")

    def test_progressive_multiple_steps_and_final_answer(self):
        runtime=Mock();runtime.invoke.side_effect=[({"id":"one"},None,None),({"id":"two"},None,None),({"id":"three"},None,None),({"id":"four"},None,None)]
        events,requests,closed,charge,_=self.run_turn([[tool("memo.get",{"id":str(i)})] for i in range(4)]+[["done"]],runtime)
        self.assertEqual(runtime.invoke.call_count,4)
        self.assertEqual(len(requests),5)
        self.assertIn("four",requests[-1][-1]["content"])
        self.assertEqual(events[-1]["reason"],"completed")

    def test_repeated_calls_are_not_executed_again(self):
        runtime=Mock();runtime.invoke.return_value=({},None,None)
        events,requests,closed,charge,_=self.run_turn([[tool()],[tool()],["summarize"]],runtime)
        runtime.invoke.assert_called_once()
        self.assertIn("不重复执行",requests[-1][-1]["content"])
        self.assertIn("工具执行阶段已结束",requests[-1][0]["content"])
        self.assertEqual(events[-1]["reason"],"completed")

    def test_cancellation_closes_stream_and_blocks_followup(self):
        calls=[False,False,True]
        events,requests,closed,charge,runtime=self.run_turn([[tool(),"later"]],cancelled=lambda:calls.pop(0) if calls else True)
        runtime.invoke.assert_not_called()
        self.assertEqual(closed,[0]);self.assertEqual(events[-1]["reason"],"cancelled")

    def test_elapsed_budget_blocks_actions(self):
        now=[0,0,181]
        events,requests,closed,charge,runtime=self.run_turn([[tool()]],clock=lambda:now.pop(0) if now else 181)
        runtime.invoke.assert_not_called()
        self.assertEqual(closed,[0]);self.assertEqual(events[-1]["reason"],"timeout")

    def test_approval_stops_further_nonapproval_tool_execution(self):
        runtime=Mock();runtime.invoke.return_value=({}, {"id":"p"}, None)
        events,requests,closed,charge,_=self.run_turn([[tool("mio.save",{"key":"a"*64}),tool("memory.read")]],runtime)
        runtime.invoke.assert_called_once()
        self.assertEqual(events[-1]["reason"],"awaiting_approval")

    def test_recoverable_model_tool_error_is_returned_to_model(self):
        runtime=Mock();runtime.invoke.side_effect=generation.ModelError("mock tool failure")
        events,requests,closed,charge,_=self.run_turn([[tool()],["could not verify"]],runtime)
        self.assertIn("mock tool failure",requests[-1][-1]["content"])
        self.assertEqual(events[-1]["reason"],"completed")


if __name__=="__main__":
    unittest.main()
