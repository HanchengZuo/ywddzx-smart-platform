import unittest
from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock, patch

from openai.types.completion_usage import CompletionUsage

import ai_routing
from ai_usage import deepseek_price_band, measure_provider_usage


class AiProviderMeteringTests(unittest.TestCase):
    time = datetime.fromisoformat('2026-12-11T09:00:00+08:00')
    usage = {
        'prompt_tokens': 1000, 'completion_tokens': 40,
        'prompt_cache_hit_tokens': 200, 'prompt_cache_miss_tokens': 800,
        'completion_tokens_details': {'reasoning_tokens': 30},
    }

    def test_flash_pricing_includes_cached_input_and_does_not_double_count_reasoning(self):
        for time, expected in ((self.time, '0.001928'), (self.time.replace(hour=12), '0.000964')):
            details, input_cost, output_cost = measure_provider_usage('deepseek-v4-flash', {'usage': self.usage}, time)
            self.assertTrue(details['priced'])
            self.assertEqual(details['completion_tokens'], 40)
            self.assertEqual(details['reasoning_tokens'], 30)
            self.assertEqual(input_cost + output_cost, Decimal(expected))

    def test_price_bands_use_beijing_and_exclude_holidays_and_weekends(self):
        for utc, band in (
            ('2026-12-11T00:59:59+00:00','off_peak'), ('2026-12-11T01:00:00+00:00','peak'),
            ('2026-12-11T04:00:00+00:00','off_peak'), ('2026-12-11T06:00:00+00:00','peak'),
            ('2026-12-11T10:00:00+00:00','off_peak'), ('2026-10-01T02:00:00+00:00','off_peak'),
            ('2026-10-10T02:00:00+00:00','off_peak'),
        ):
            self.assertEqual(deepseek_price_band(datetime.fromisoformat(utc)), band)

    def test_missing_or_invalid_cache_split_is_not_passed_off_as_a_bill(self):
        for usage in ({'prompt_tokens': 1000, 'completion_tokens': 40},
                      {**self.usage, 'prompt_cache_hit_tokens': 300}):
            details, amount, _ = measure_provider_usage('deepseek-flash', {'usage': usage}, self.time)
            self.assertTrue(details['measured'])
            self.assertFalse(details['priced'])
            self.assertEqual(amount, 0)
        alternative = {'prompt_tokens': 1000, 'prompt_tokens_details': {'cached_tokens': 200}, 'completion_tokens': 40}
        self.assertTrue(measure_provider_usage('deepseek-flash', {'usage': alternative}, self.time)[0]['priced'])
        self.assertFalse(measure_provider_usage('glm-5.3', {'usage': self.usage}, self.time)[0]['priced'])
        self.assertFalse(measure_provider_usage('deepseek-flash', None, self.time)[0]['measured'])

    def test_openai_sdk_retains_deepseek_usage_extensions(self):
        usage = CompletionUsage.model_validate(dict(self.usage, total_tokens=1040))
        details, _, _ = measure_provider_usage('deepseek-flash', {'usage': usage}, self.time)
        self.assertEqual((details['cache_hit_tokens'], details['cache_miss_tokens'], details['reasoning_tokens']),
                         (200, 800, 30))

    def test_routed_api_is_metered_before_a_feature_can_reject_the_result(self):
        client, record = Mock(), Mock()
        create = client.chat.completions.create
        response = {'usage': self.usage, 'choices': []}
        create.return_value = response
        with patch.object(ai_routing, '_usage_recorder', record), patch.object(ai_routing, '_loader', lambda: {}):
            token = ai_routing.set_ai_metering_actor(7)
            try:
                with ai_routing.model_scope('safety_insights'):
                    self.assertIs(ai_routing.create_ai_completion(client), response)
                    self.assertEqual(record.call_args.args[1:3], ('safety_insights', 7))
                    self.assertIs(record.call_args.args[4], response)
                    create.side_effect = TimeoutError()
                    with self.assertRaises(TimeoutError):
                        ai_routing.create_ai_completion(client)
                    self.assertIsNone(record.call_args.args[4])
            finally:
                ai_routing.reset_ai_metering_actor(token)
        self.assertEqual(record.call_count, 2)
