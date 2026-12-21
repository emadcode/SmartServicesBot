import unittest
from unittest.mock import patch
from smart_core import noor


class NoraGroqTest(unittest.TestCase):
    @patch.object(noor, "post")
    def test_chat_excludes_memory_and_history(self, post):
        post.return_value.json.return_value = {"choices":[{"message":{"content":"رد"}}]}
        prompt = "نور\nSAVED_MEMORIES:\nprivate memory\nLIVE_DATABASE_SNAPSHOT: {\"orders\":5}\n\nRECENT_CONVERSATION:\nold question\n\nEmad: سؤال 01012345678\nNora:"
        self.assertEqual(noor.brain("groq", "test", 5, prompt), "رد")
        self.assertEqual(post.call_args.args[0],"https://api.groq.com/openai/v1/chat/completions")
        body = post.call_args.kwargs["json"]
        self.assertEqual(body["model"],"openai/gpt-oss-20b")
        text = body["messages"][0]["content"]
        for value in ("private memory","old question","01012345678"):
            self.assertNotIn(value,text)
        self.assertIn("سؤال",text)
        self.assertIn("orders",text)
