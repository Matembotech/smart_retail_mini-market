import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/core/config/app_config.dart';
import 'package:smart_retail_pos/core/storage/key_value_store.dart';

import '../../support/fake_key_value_store.dart';

void main() {
  group('AppConfig', () {
    test('fromEnvironment uses default API_BASE_URL', () {
      final config = AppConfig.fromEnvironment();
      expect(config.apiBaseUrl, AppConfig.defaultApiBaseUrl);
    });

    test('fromValues uses provided API_BASE_URL', () {
      final config = AppConfig.fromValues(
        apiBaseUrl: 'http://test.local/api/v1',
      );
      expect(config.apiBaseUrl, 'http://test.local/api/v1');
    });

    test('normalizeBaseUrl trims trailing slashes', () {
      expect(
        AppConfig.normalizeBaseUrl('http://test.local:8000/'),
        'http://test.local:8000',
      );
      expect(
        AppConfig.normalizeBaseUrl('http://test.local:8000///'),
        'http://test.local:8000',
      );
    });

    test('normalizeBaseUrl returns default for empty string', () {
      expect(AppConfig.normalizeBaseUrl(''), AppConfig.defaultApiBaseUrl);
    });
  });
}
