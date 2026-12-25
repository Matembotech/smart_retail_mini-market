import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/core/config/app_config.dart';

void main() {
  group('AppConfig', () {
    test(
      'fromValues applies Tanzania defaults and strips trailing slashes',
      () {
        final config = AppConfig.fromValues(
          apiBaseUrl: 'https://api.example.com/api/v1///',
        );

        expect(config.apiBaseUrl, 'https://api.example.com/api/v1');
        expect(config.currencyCode, 'TZS');
        expect(config.timezone, 'Africa/Dar_es_Salaam');
        expect(config.environment, 'development');
        expect(config.isProduction, isFalse);
      },
    );

    test('fromValues falls back for blank values', () {
      final config = AppConfig.fromValues(
        apiBaseUrl: '   ',
        environment: ' ',
        currencyCode: '',
        timezone: '',
      );

      expect(config.apiBaseUrl, AppConfig.defaultApiBaseUrl);
      expect(config.environment, 'development');
      expect(config.currencyCode, 'TZS');
      expect(config.timezone, 'Africa/Dar_es_Salaam');
    });

    test('isProduction reflects the environment', () {
      expect(
        AppConfig.fromValues(environment: 'production').isProduction,
        isTrue,
      );
      expect(
        AppConfig.fromValues(environment: 'staging').isProduction,
        isFalse,
      );
    });

    test('fromEnvironment uses the emulator loopback default', () {
      final config = AppConfig.fromEnvironment();

      expect(config.apiBaseUrl, AppConfig.defaultApiBaseUrl);
      expect(config.currencyCode, 'TZS');
      expect(config.timezone, 'Africa/Dar_es_Salaam');
    });

    test('normalizeBaseUrl keeps the root URL intact', () {
      expect(
        AppConfig.normalizeBaseUrl('http://localhost:8000'),
        'http://localhost:8000',
      );
      expect(AppConfig.normalizeBaseUrl(''), AppConfig.defaultApiBaseUrl);
    });
  });
}
