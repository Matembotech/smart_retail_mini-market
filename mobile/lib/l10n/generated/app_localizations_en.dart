// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class AppLocalizationsEn extends AppLocalizations {
  AppLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get appTitle => 'Smart Retail Management';

  @override
  String get appNameShort => 'Smart Retail POS';

  @override
  String get welcomeBack => 'Welcome Back!';

  @override
  String get signInSubtitle => 'Sign in to continue';

  @override
  String get splashTitle => 'Smart Retail\nManagement';

  @override
  String get splashManage => 'Manage';

  @override
  String get splashSell => 'Sell';

  @override
  String get splashGrow => 'Grow';

  @override
  String get splashLoading => 'Loading your business...';

  @override
  String get splashContinue => 'Continue';

  @override
  String get commonRetry => 'Retry';

  @override
  String get commonCancel => 'Cancel';

  @override
  String get commonSave => 'Save';

  @override
  String get commonContinue => 'Continue';

  @override
  String get commonLoading => 'Loading…';

  @override
  String get showPassword => 'Show password';

  @override
  String get hidePassword => 'Hide password';

  @override
  String get networkOffline =>
      'Offline — sales are saved locally and will sync automatically.';

  @override
  String get networkOnline => 'Online';

  @override
  String syncPendingSales(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count sales waiting to sync',
      one: '1 sale waiting to sync',
      zero: 'No sales waiting to sync',
    );
    return '$_temp0';
  }

  @override
  String get errorUnexpected => 'Something went wrong. Please try again.';

  @override
  String get errorNetwork =>
      'Cannot reach the server. Check your connection and try again.';

  @override
  String get errorTimeout => 'The request timed out. Please try again.';

  @override
  String get errorUnauthorized =>
      'Your session has expired. Please sign in again.';

  @override
  String get salesHistoryTitle => 'Sales History';

  @override
  String get salesHistoryEmpty => 'No sales yet';

  @override
  String get salesHistoryEmptyHint => 'Completed sales will appear here.';
}
