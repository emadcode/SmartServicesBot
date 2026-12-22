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

    def test_provider_errors_and_default_model(self):
        import os
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder, patch.dict(os.environ, {}, clear=True), patch.object(noor.requests, 'post') as post:
            noor._WORKING_GEMINI_BRAIN = None
            for code, reason in [(403,'auth'),(404,'model'),(429,'quota'),(500,'provider')]:
                post.reset_mock()
                post.return_value.status_code = code
                result = noor.route('brain',folder,{'gemini_api_key':'test'},'hello')
                self.assertEqual(result,(None,None))
                self.assertEqual(noor.STATUS['brain']['reason'],reason)
                self.assertIn('gemini-2.5-flash',post.call_args_list[0].args[0])
                if code == 404:
                    self.assertIn('gemini-flash-latest',post.call_args.args[0])
            post.return_value.status_code = 200
            post.return_value.json.return_value = {'candidates':[{'content':{'parts':[{'text':'تمام'}]}}]}
            self.assertEqual(noor.route('brain',folder,{'gemini_api_key':'test'},'hello')[0],'تمام')
            self.assertNotIn('reason',noor.STATUS['brain'])
