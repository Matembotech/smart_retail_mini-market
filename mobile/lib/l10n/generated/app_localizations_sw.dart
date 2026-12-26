// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Swahili (`sw`).
class AppLocalizationsSw extends AppLocalizations {
  AppLocalizationsSw([String locale = 'sw']) : super(locale);

  @override
  String get appTitle => 'Usimamizi wa Duka Mahiri';

  @override
  String get appNameShort => 'Smart Retail POS';

  @override
  String get welcomeBack => 'Karibu Tena!';

  @override
  String get signInSubtitle => 'Ingia ili kuendelea';

  @override
  String get splashTitle => 'Usimamizi wa\nDuka Mahiri';

  @override
  String get splashManage => 'Simamia';

  @override
  String get splashSell => 'Uza';

  @override
  String get splashGrow => 'Kukua';

  @override
  String get splashLoading => 'Inapakia biashara yako...';

  @override
  String get splashContinue => 'Endelea';

  @override
  String get commonRetry => 'Jaribu Tena';

  @override
  String get commonCancel => 'Ghairi';

  @override
  String get commonSave => 'Hifadhi';

  @override
  String get commonContinue => 'Endelea';

  @override
  String get commonLoading => 'Inapakia…';

  @override
  String get showPassword => 'Onyesha nenosiri';

  @override
  String get hidePassword => 'Ficha nenosiri';

  @override
  String get networkOffline =>
      'Hakuna mtandao — mauzo yanahifadhiwa hapa na yatasawazishwa kiotomatiki.';

  @override
  String get networkOnline => 'Mtandaoni';

  @override
  String syncPendingSales(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Mauzo $count yanasubiri kusawazishwa',
      one: 'Mauzo 1 yanasubiri kusawazishwa',
      zero: 'Hakuna mauzo yanayosubiri kusawazishwa',
    );
    return '$_temp0';
  }

  @override
  String get errorUnexpected => 'Hitilafu imetokea. Tafadhali jaribu tena.';

  @override
  String get errorNetwork =>
      'Imeshindikana kufikia seva. Angalia mtandao na ujaribu tena.';

  @override
  String get errorTimeout => 'Ombi limechelewa. Tafadhali jaribu tena.';

  @override
  String get errorUnauthorized =>
      'Kipindi chako kimeisha. Tafadhali ingia tena.';

  @override
  String get salesHistoryTitle => 'Historia ya Mauzo';

  @override
  String get salesHistoryEmpty => 'Hakuna mauzo yaliyopita';

  @override
  String get salesHistoryEmptyHint => 'Mauzo yaliyokamilisha yatakuwa hapa.';
}
