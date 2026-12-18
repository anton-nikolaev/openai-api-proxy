"""T-CFG-xx: strict route configuration tests."""

import unittest

from openai_api_proxy.config import ConfigError, load_config_text


BASE = "upstream_url: https://upstream.example.invalid\nmodels:\n"


class ConfigTests(unittest.TestCase):
    def test_t_cfg_01_source_only_route_is_as_is(self):
        config = load_config_text(BASE + "  - source_model_id: source/model-a\n")
        route = config.resolve("source/model-a")
        self.assertEqual(route.source_model_id, "source/model-a")
        self.assertIsNone(route.request_overrides)
        self.assertEqual(route.target_model_id, "source/model-a")

    def test_t_cfg_02_overrides_and_target_id_are_optional_route_properties(self):
        config = load_config_text(
            BASE + "  - source_model_id: source/model-a\n"
            "    request_overrides:\n      options:\n        route: pool-a\n"
            "    target_model_id: client/model-a\n"
        )
        route = config.resolve("client/model-a")
        self.assertEqual(route.source_model_id, "source/model-a")
        self.assertEqual(route.request_overrides, {"options": {"route": "pool-a"}})
        self.assertEqual(route.target_model_id, "client/model-a")
        self.assertIs(config.resolve("source/model-a"), route)

    def test_t_cfg_03_upstream_origin_is_required_and_validated(self):
        for text in (
            "models:\n  - source_model_id: a\n",
            "upstream_url: https://host.example.invalid/v1\nmodels:\n  - source_model_id: a\n",
            "upstream_url: https://user:password@host.example.invalid\nmodels:\n  - source_model_id: a\n",
            "upstream_url: http://host.example.invalid\nmodels:\n  - source_model_id: a\n",
        ):
            with self.subTest(text=text), self.assertRaises(ConfigError):
                load_config_text(text)
        config = load_config_text(
            "upstream_url: http://127.0.0.1:8080\nmodels:\n  - source_model_id: a\n"
        )
        self.assertEqual(config.upstream_url, "http://127.0.0.1:8080")

    def test_t_cfg_04_unknown_or_duplicate_fields_fail(self):
        for text in (
            BASE + "  - source_model_id: a\n    pin: value\n",
            BASE + "  - source_model_id: a\n    source_model_id: b\n",
            BASE + "  - source_model_id: a\n  - source_model_id: a\n",
            "upstream_url: https://upstream.example.invalid\nunknown: value\nmodels:\n  - source_model_id: a\n",
        ):
            with self.subTest(text=text), self.assertRaises(ConfigError):
                load_config_text(text)

    def test_t_cfg_05_target_id_duplicates_and_source_collisions_fail(self):
        for text in (
            BASE + "  - source_model_id: a\n    target_model_id: common\n  - source_model_id: b\n    target_model_id: common\n",
            BASE + "  - source_model_id: source-a\n    target_model_id: target-a\n  - source_model_id: target-a\n",
        ):
            with self.subTest(text=text), self.assertRaises(ConfigError):
                load_config_text(text)

    def test_t_cfg_06_malformed_or_invalid_configuration_fails(self):
        for text in (
            "upstream_url: https://upstream.example.invalid\nmodels: [\n",
            BASE.replace("models:\n", "models: []\n"),
            BASE + "  - source_model_id: ''\n",
            BASE + "  - source_model_id: 123\n",
            BASE + "  - source_model_id: a\n    request_overrides:\n      model: injected\n",
            BASE + "  - source_model_id: a\\n    request_overrides: null\\n",
            BASE + "  - source_model_id: a\n    request_overrides:\n      value: .nan\n",
            "upstream_url: https://upstream.example.invalid\nlisten:\n  port: 70000\nmodels:\n  - source_model_id: a\n",
            "upstream_url: https://upstream.example.invalid\nlisten:\n  host: 0.0.0.0\nmodels:\n  - source_model_id: a\n",
        ):
            with self.subTest(text=text), self.assertRaises(ConfigError):
                load_config_text(text)


if __name__ == "__main__":
    unittest.main()
