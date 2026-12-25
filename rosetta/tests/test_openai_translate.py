import sys
from unittest import mock

from django.test import SimpleTestCase, override_settings

from rosetta.translate_utils import TranslationException, translate_by_openai


def _fake_openai_module(completion_text=None, chat_content=None, side_effect=None):
    fake_client = mock.MagicMock()
    if side_effect is not None:
        fake_client.completions.create.side_effect = side_effect
        fake_client.chat.completions.create.side_effect = side_effect
    else:
        comp_choice = mock.Mock()
        comp_choice.text = completion_text
        fake_client.completions.create.return_value = mock.Mock(choices=[comp_choice])

        chat_choice = mock.Mock()
        chat_choice.message.content = chat_content
        fake_client.chat.completions.create.return_value = mock.Mock(
            choices=[chat_choice]
        )

    fake_openai_cls = mock.Mock(return_value=fake_client)
    fake_module = mock.Mock(OpenAI=fake_openai_cls)
    return fake_module, fake_openai_cls, fake_client


class OpenAITranslateTest(SimpleTestCase):
    @override_settings(OPENAI_MODEL=None, OPENAI_BASE_URL=None)
    def test_default_legacy_model_uses_completions_api(self):
        fake_module, fake_openai_cls, fake_client = _fake_openai_module(
            completion_text="  Hola mundo  "
        )
        with mock.patch.dict(sys.modules, {"openai": fake_module}):
            result = translate_by_openai("Hello world", "en", "es", "sk-test")

        self.assertEqual(result, "Hola mundo")
        fake_openai_cls.assert_called_once_with(api_key="sk-test")
        fake_client.completions.create.assert_called_once()
        self.assertEqual(
            fake_client.completions.create.call_args.kwargs["model"],
            "gpt-3.5-turbo-instruct",
        )
        fake_client.chat.completions.create.assert_not_called()

    @override_settings(OPENAI_MODEL="gpt-4.1", OPENAI_BASE_URL="http://localhost:1234/v1")
    def test_modern_model_uses_chat_completions_api_and_base_url(self):
        fake_module, fake_openai_cls, fake_client = _fake_openai_module(
            chat_content="  Bonjour le monde  "
        )
        with mock.patch.dict(sys.modules, {"openai": fake_module}):
            result = translate_by_openai("Hello world", "en", "fr", "sk-test")

        self.assertEqual(result, "Bonjour le monde")
        fake_openai_cls.assert_called_once_with(
            api_key="sk-test", base_url="http://localhost:1234/v1"
        )
        fake_client.chat.completions.create.assert_called_once()
        kwargs = fake_client.chat.completions.create.call_args.kwargs
        self.assertEqual(kwargs["model"], "gpt-4.1")
        self.assertEqual(kwargs["messages"][0]["role"], "user")
        self.assertIn("Hello world", kwargs["messages"][0]["content"])
        fake_client.completions.create.assert_not_called()

    @override_settings(OPENAI_MODEL="gpt-4o-mini")
    def test_chat_completion_none_content_returns_empty_string(self):
        fake_module, _, _ = _fake_openai_module(chat_content=None)
        with mock.patch.dict(sys.modules, {"openai": fake_module}):
            result = translate_by_openai("Hello", "en", "de", "sk-test")
        self.assertEqual(result, "")

    @override_settings(OPENAI_MODEL="gpt-4.1")
    def test_openai_exception_wrapped_in_translation_exception(self):
        fake_module, _, _ = _fake_openai_module(side_effect=RuntimeError("API down"))
        with mock.patch.dict(sys.modules, {"openai": fake_module}):
            with self.assertRaisesRegex(TranslationException, "API down"):
                translate_by_openai("Hello", "en", "es", "sk-test")
