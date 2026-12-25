import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:smart_retail_pos/l10n/generated/app_localizations.dart';

void main() {
  group('AppLocalizations', () {
    test('supports English and Swahili', () {
      expect(
        AppLocalizations.supportedLocales,
        containsAll(const <Locale>[Locale('en'), Locale('sw')]),
      );
    });

    test('loads English strings and plurals', () async {
      final en = await AppLocalizations.delegate.load(const Locale('en'));

      expect(en.appTitle, 'Smart Retail Management');
      expect(en.welcomeBack, 'Welcome Back!');
      expect(en.syncPendingSales(0), 'No sales waiting to sync');
      expect(en.syncPendingSales(1), '1 sale waiting to sync');
      expect(en.syncPendingSales(4), '4 sales waiting to sync');
      expect(en.showPassword, 'Show password');
    });

    test('loads Swahili strings and plurals', () async {
      final sw = await AppLocalizations.delegate.load(const Locale('sw'));

      expect(sw.appTitle, 'Usimamizi wa Duka Mahiri');
      expect(sw.welcomeBack, 'Karibu Tena!');
      expect(sw.syncPendingSales(0), 'Hakuna mauzo yanayosubiri kusawazishwa');
      expect(sw.syncPendingSales(1), 'Mauzo 1 yanasubiri kusawazishwa');
      expect(sw.syncPendingSales(3), 'Mauzo 3 yanasubiri kusawazishwa');
      expect(sw.hidePassword, 'Ficha nenosiri');
    });
  });
}
