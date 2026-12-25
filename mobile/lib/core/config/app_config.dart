import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// Runtime configuration supplied through `--dart-define` at build time.
///
/// Example:
/// `flutter run --dart-define=API_BASE_URL=http://192.168.1.189:8000/api/v1`
@immutable
class AppConfig {
  const AppConfig({
    required this.apiBaseUrl,
    required this.environment,
    required this.currencyCode,
    required this.timezone,
    this.connectTimeout = const Duration(seconds: 15),
    this.receiveTimeout = const Duration(seconds: 30),
    this.sendTimeout = const Duration(seconds: 30),
  });

  /// App version mirrored from `pubspec.yaml` (kept in sync manually).
  static const String appVersion = '0.1.0';

  /// Default base URL for the Android emulator loopback to the host machine.
  static const String defaultApiBaseUrl = 'http://10.0.2.2:8000/api/v1';

  /// Base URL for the backend API. Supplied via `--dart-define` at build time.
  /// Can be overridden at runtime through `AppConfig.fromValues()` for testing.
  final String apiBaseUrl;
  final String environment;
  final String currencyCode;
  final String timezone;
  final Duration connectTimeout;
  final Duration receiveTimeout;
  final Duration sendTimeout;

  bool get isProduction => environment == 'production';

  /// Reads compile-time values, falling back to safe development defaults.
  factory AppConfig.fromEnvironment() {
    return AppConfig.fromValues(
      apiBaseUrl: const String.fromEnvironment(
        'API_BASE_URL',
        defaultValue: defaultApiBaseUrl,
      ),
      environment: const String.fromEnvironment(
        'APP_ENV',
        defaultValue: 'development',
      ),
      currencyCode: const String.fromEnvironment(
        'DEFAULT_CURRENCY',
        defaultValue: 'TZS',
      ),
      timezone: const String.fromEnvironment(
        'APP_TIMEZONE',
        defaultValue: 'Africa/Dar_es_Salaam',
      ),
    );
  }

  /// Constructs [AppConfig] from explicit [String] values (used in tests).
  factory AppConfig.fromValues({
    String? apiBaseUrl,
    String environment = 'development',
    String currencyCode = 'TZS',
    String timezone = 'Africa/Dar_es_Salaam',
  }) {
    return AppConfig(
      apiBaseUrl: apiBaseUrl != null ? apiBaseUrl : defaultApiBaseUrl,
      environment: environment.trim().isEmpty
          ? 'development'
          : environment.trim(),
      currencyCode: currencyCode.trim().isEmpty ? 'TZS' : currencyCode.trim(),
      timezone: timezone.trim().isEmpty
          ? 'Africa/Dar_es_Salaam'
          : timezone.trim(),
    );
  }

  /// Normalises raw values so callers and tests can construct configs cleanly.
  static String normalizeBaseUrl(String raw) {
    final trimmed = raw.trim();
    if (trimmed.isEmpty) return defaultApiBaseUrl;
    return trimmed.replaceAll(RegExp(r'/+$'), '');
  }
}

final appConfigProvider = Provider<AppConfig>(
  (ref) => AppConfig.fromEnvironment(),
);
